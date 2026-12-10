import logging
from typing import Any

import httpx
from psycopg.types.json import Json

from hoshimi.config import Settings

logger = logging.getLogger("hoshimi.alerts")
EVAL_FILTER = "(session_id IS NULL OR session_id NOT LIKE 'eval:%%')"
WINDOW = "at > now() - interval '1 hour'"


def _silenced(conn, rule: str, subject: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM alert_sent WHERE rule = %s AND subject = %s AND until > now()",
        (rule, subject),
    ).fetchone()
    return row is not None


def _remember(conn, settings: Settings, rule: str, subject: str) -> None:
    conn.execute(
        """
        INSERT INTO alert_sent (rule, subject, until)
        VALUES (%s, %s, now() + make_interval(secs => %s))
        ON CONFLICT (rule, subject) DO UPDATE SET until = EXCLUDED.until
        """,
        (rule, subject, settings.silence_seconds),
    )


def collect(conn, settings: Settings) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    crashes = conn.execute(
        f"""
        SELECT app_version, device_id
        FROM events
        WHERE name = 'app_crash' AND {WINDOW} AND {EVAL_FILTER}
        GROUP BY app_version, device_id
        """,
    ).fetchall()
    by_version: dict[str, list[str]] = {}
    for version, device_id in crashes:
        by_version.setdefault(version, []).append(device_id)
    for version, devices in by_version.items():
        if len(devices) >= settings.crash_devices:
            alerts.append(
                {
                    "rule": "crash_devices",
                    "subject": version,
                    "appVersion": version,
                    "deviceIds": devices,
                    "count": len(devices),
                }
            )

    failures = conn.execute(
        f"""
        SELECT coalesce(props->>'purpose', ''),
               coalesce(props->>'model', ''),
               count(*) FILTER (WHERE (props->>'ok')::boolean)::int,
               count(*)::int
        FROM events
        WHERE name = 'model_result' AND {WINDOW} AND {EVAL_FILTER}
        GROUP BY 1, 2
        """,
    ).fetchall()
    for purpose, model, ok_count, samples in failures:
        if samples < settings.min_samples:
            continue
        rate = (samples - ok_count) / samples
        if rate >= settings.fail_rate:
            alerts.append(
                {
                    "rule": "model_fail_rate",
                    "subject": f"{purpose}|{model}",
                    "purpose": purpose,
                    "model": model,
                    "rate": rate,
                    "samples": samples,
                }
            )

    for span, limit in (
        ("turn", settings.turn_p95_ms),
        ("first_sentence", settings.first_sentence_p95_ms),
    ):
        row = conn.execute(
            f"""
            SELECT percentile_cont(0.95) WITHIN GROUP (
                     ORDER BY (props->>'durationMs')::double precision
                   ),
                   count(*)::int
            FROM events
            WHERE name = 'span' AND props->>'span' = %s AND {WINDOW} AND {EVAL_FILTER}
            """,
            (span,),
        ).fetchone()
        if row and row[1] >= settings.min_samples and row[0] is not None and row[0] >= limit:
            alerts.append({"rule": "latency", "subject": span, "span": span, "p95": row[0]})

    tokens = conn.execute(
        f"""
        SELECT trace_id,
               sum(coalesce((props->>'promptTokens')::double precision, 0)
                 + coalesce((props->>'completionTokens')::double precision, 0))
        FROM events
        WHERE name = 'model_result' AND trace_id IS NOT NULL AND {WINDOW} AND {EVAL_FILTER}
        GROUP BY trace_id
        HAVING sum(coalesce((props->>'promptTokens')::double precision, 0)
                 + coalesce((props->>'completionTokens')::double precision, 0)) >= %s
        """,
        (settings.token_limit,),
    ).fetchall()
    for trace_id, total in tokens:
        alerts.append(
            {"rule": "token_limit", "subject": trace_id, "traceId": trace_id, "tokens": total}
        )

    tool_rows = conn.execute(
        f"""
        SELECT trace_id, (props->>'seq')::int, coalesce(props->>'tool', '')
        FROM events
        WHERE name = 'span' AND props->>'span' = 'tool' AND {WINDOW} AND {EVAL_FILTER}
          AND props->>'seq' ~ '^[0-9]+$'
        ORDER BY trace_id, (props->>'seq')::int
        """,
    ).fetchall()
    current = None
    last_tool = None
    streak = 0
    best: dict[str, tuple[str, int]] = {}
    for trace_id, _seq, tool in tool_rows:
        if trace_id != current:
            current = trace_id
            last_tool = None
            streak = 0
        if tool == last_tool:
            streak += 1
        else:
            last_tool = tool
            streak = 1
        kept = best.get(trace_id)
        if kept is None or streak > kept[1]:
            best[trace_id] = (tool, streak)
    for trace_id, (tool, count) in best.items():
        if count >= settings.tool_streak:
            alerts.append(
                {
                    "rule": "tool_loop",
                    "subject": trace_id,
                    "traceId": trace_id,
                    "tool": tool,
                    "count": count,
                }
            )

    for kind, where in (
        ("knowledge", "name = 'span' AND props->>'span' = 'knowledge'"),
        ("knowledge_search", "name = 'feature' AND props->>'feature' = 'knowledge_search'"),
    ):
        row = conn.execute(
            f"""
            SELECT count(*) FILTER (WHERE props->>'n' = '0')::int, count(*)::int
            FROM events
            WHERE {where} AND {WINDOW} AND {EVAL_FILTER}
            """,
        ).fetchone()
        if row and row[1] >= settings.min_samples and row[0] / row[1] >= settings.empty_rate:
            alerts.append(
                {
                    "rule": "empty_retrieval",
                    "subject": kind,
                    "kind": kind,
                    "rate": row[0] / row[1],
                    "samples": row[1],
                }
            )
    return alerts


def _log(conn, item: dict[str, Any], payload: dict[str, Any]) -> None:
    conn.execute(
        "INSERT INTO alert_log (at, rule, subject, payload) VALUES (now(), %s, %s, %s)",
        (item["rule"], item["subject"], Json(payload)),
    )


def dispatch(conn, settings: Settings) -> None:
    pending = [item for item in collect(conn, settings) if not _silenced(conn, item["rule"], item["subject"])]
    if not pending:
        return
    for item in pending:
        payload = {key: value for key, value in item.items() if key != "subject"}
        if settings.webhook:
            try:
                response = httpx.post(settings.webhook, json=payload, timeout=10)
                response.raise_for_status()
            except httpx.HTTPError:
                logger.exception("webhook 发送失败 rule=%s", item["rule"])
                continue
        _log(conn, item, payload)
        _remember(conn, settings, item["rule"], item["subject"])
    conn.commit()


def retain(conn, settings: Settings) -> None:
    conn.execute(
        "DELETE FROM events WHERE at < now() - make_interval(days => %s)",
        (settings.event_retain_days,),
    )
    conn.execute(
        "DELETE FROM scenes WHERE at < now() - make_interval(days => %s)",
        (settings.text_retain_days,),
    )
    conn.execute(
        "DELETE FROM replays WHERE at < now() - make_interval(days => %s)",
        (settings.text_retain_days,),
    )
    conn.execute(
        "DELETE FROM alert_log WHERE at < now() - make_interval(days => %s)",
        (settings.event_retain_days,),
    )
    conn.commit()
