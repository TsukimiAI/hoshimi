import json
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from hoshimi.auth import query_authorized, same_token, set_session
from hoshimi.labels import LabelRejected, create_label, delete_label, list_labels
from hoshimi.config import Settings
from hoshimi.mapping import operation_name, retrieval_source
from hoshimi.runtime_settings import effective_settings, public_settings, save_settings
from hoshimi.validate import parse_at

STATIC_DIR = Path(__file__).with_name("static")
TRACE_LIMIT = 50
INCIDENT_LIMIT = 100
LOG_LIMIT = 100
EVAL_FILTER = "(session_id IS NULL OR session_id NOT LIKE 'eval:%%')"
DAY_SPAN = "((at AT TIME ZONE 'Asia/Shanghai')::date BETWEEN %s AND %s)"


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _props(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        loaded = json.loads(value)
        return loaded if isinstance(loaded, dict) else {}
    if isinstance(value, dict):
        return value
    return {}


def overview(conn, start: date, end: date) -> dict[str, Any]:
    dau = conn.execute(
        """
        SELECT day::text, count(*)::int
        FROM device_days
        WHERE day BETWEEN %s AND %s
        GROUP BY day
        ORDER BY day
        """,
        (start, end),
    ).fetchall()
    retention = conn.execute(
        """
        SELECT i.day::text,
               count(*)::int,
               count(*) FILTER (
                 WHERE EXISTS (
                   SELECT 1 FROM device_days d
                   WHERE d.device_id = i.device_id AND d.day = i.day + 1
                 )
               )::int,
               count(*) FILTER (
                 WHERE EXISTS (
                   SELECT 1 FROM device_days d
                   WHERE d.device_id = i.device_id AND d.day = i.day + 7
                 )
               )::int
        FROM device_days i
        WHERE i.first AND i.day BETWEEN %s AND %s
        GROUP BY i.day
        ORDER BY i.day
        """,
        (start, end),
    ).fetchall()
    versions = conn.execute(
        """
        SELECT day::text, app_version, count(*)::int
        FROM daily_versions
        WHERE day BETWEEN %s AND %s
        GROUP BY day, app_version
        ORDER BY day, app_version
        """,
        (start, end),
    ).fetchall()
    systems = conn.execute(
        f"""
        SELECT os, count(DISTINCT device_id)::int
        FROM events
        WHERE {DAY_SPAN} AND {EVAL_FILTER}
        GROUP BY os
        ORDER BY 2 DESC, 1
        """,
        (start, end),
    ).fetchall()
    features = conn.execute(
        f"""
        SELECT props->>'feature', count(DISTINCT device_id)::int
        FROM events
        WHERE name = 'feature' AND {DAY_SPAN} AND {EVAL_FILTER}
        GROUP BY 1
        ORDER BY 2 DESC, 1
        """,
        (start, end),
    ).fetchall()
    models = conn.execute(
        """
        SELECT day::text, purpose, model, ok_count::int, fail_count::int,
               prompt_tokens::float, completion_tokens::float, cached_tokens::float
        FROM daily
        WHERE day BETWEEN %s AND %s
        ORDER BY day, purpose, model
        """,
        (start, end),
    ).fetchall()
    return {
        "dau": [{"day": row[0], "devices": row[1]} for row in dau],
        "retention": [
            {"day": row[0], "installed": row[1], "d1": row[2], "d7": row[3]} for row in retention
        ],
        "versions": [{"day": row[0], "version": row[1], "devices": row[2]} for row in versions],
        "os": [{"os": row[0], "devices": row[1]} for row in systems],
        "features": [{"feature": row[0], "devices": row[1]} for row in features],
        "models": [
            {
                "day": row[0],
                "purpose": row[1],
                "model": row[2],
                "ok": row[3],
                "fail": row[4],
                "promptTokens": row[5],
                "completionTokens": row[6],
                "cachedTokens": row[7],
            }
            for row in models
        ],
        "latency": _latency(conn, start, end),
    }


def _latency(conn, start: date, end: date) -> list[dict[str, Any]]:
    rows = []
    for span in ("turn", "first_sentence"):
        row = conn.execute(
            f"""
            SELECT percentile_cont(0.5) WITHIN GROUP (
                     ORDER BY (props->>'durationMs')::double precision
                   ),
                   percentile_cont(0.95) WITHIN GROUP (
                     ORDER BY (props->>'durationMs')::double precision
                   ),
                   count(*)::int
            FROM events
            WHERE name = 'span' AND props->>'span' = %s AND {DAY_SPAN} AND {EVAL_FILTER}
            """,
            (span, start, end),
        ).fetchone()
        samples = row[2] if row else 0
        rows.append(
            {
                "span": span,
                "p50": row[0] if samples else None,
                "p95": row[1] if samples else None,
                "n": samples,
            }
        )
    return rows


def _before_clause() -> str:
    return "(%s::timestamptz IS NULL OR at < %s::timestamptz)"


def incidents(conn, start: date, end: date, crash_before=None, failure_before=None) -> dict[str, Any]:
    crashes = conn.execute(
        f"""
        SELECT at, device_id, app_version, props
        FROM events
        WHERE name = 'app_crash' AND {DAY_SPAN} AND {EVAL_FILTER}
          AND {_before_clause()}
        ORDER BY at DESC
        LIMIT {INCIDENT_LIMIT + 1}
        """,
        (start, end, crash_before, crash_before),
    ).fetchall()
    failures = conn.execute(
        f"""
        SELECT at, trace_id, device_id, props
        FROM events
        WHERE name = 'model_result'
          AND (props->>'ok')::boolean IS FALSE
          AND {DAY_SPAN} AND {EVAL_FILTER}
          AND {_before_clause()}
        ORDER BY at DESC
        LIMIT {INCIDENT_LIMIT + 1}
        """,
        (start, end, failure_before, failure_before),
    ).fetchall()
    more_crashes = len(crashes) > INCIDENT_LIMIT
    more_failures = len(failures) > INCIDENT_LIMIT
    crashes = crashes[:INCIDENT_LIMIT]
    failures = failures[:INCIDENT_LIMIT]
    crash_rows = []
    for at, device_id, app_version, props in crashes:
        body = _props(props)
        crash_rows.append(
            {
                "at": at.isoformat(),
                "deviceId": device_id,
                "appVersion": app_version,
                "process": body.get("process"),
                "reason": body.get("reason"),
                "stack": body.get("stack"),
            }
        )
    failure_rows = []
    for at, trace_id, device_id, props in failures:
        body = _props(props)
        failure_rows.append(
            {
                "at": at.isoformat(),
                "traceId": trace_id,
                "deviceId": device_id,
                "purpose": body.get("purpose"),
                "model": body.get("model"),
                "errorKind": body.get("errorKind"),
                "httpStatus": body.get("httpStatus"),
                "errorMessage": body.get("errorMessage"),
                "stack": body.get("stack"),
            }
        )
    return {
        "crashes": crash_rows,
        "failures": failure_rows,
        "moreCrashes": more_crashes,
        "moreFailures": more_failures,
    }


def list_alerts(conn, start: date, end: date, before=None, limit: int = INCIDENT_LIMIT) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT at, rule, subject, payload
        FROM alert_log
        WHERE {DAY_SPAN} AND {_before_clause()}
        ORDER BY at DESC
        LIMIT %s
        """,
        (start, end, before, before, limit),
    ).fetchall()
    listed = []
    for at, rule, subject, payload in rows:
        body = _props(payload)
        listed.append(
            {
                "at": at.isoformat(),
                "rule": rule,
                "subject": subject,
                "traceId": body.get("traceId"),
                "payload": body,
            }
        )
    return listed


TAG_ORDER = ("chat", "desk", "live", "tts", "screen", "vision", "transcribe", "wechat", "knowledge", "tool")

TAG_EXPR = {
    "chat": "bool_or((name = 'span' AND props->>'span' = 'turn') OR (name = 'model_result' AND props->>'purpose' = 'chat'))",
    "desk": "bool_or((name = 'span' AND props->>'span' = 'canvas') OR (name = 'model_result' AND props->>'purpose' = 'desk'))",
    "live": "bool_or((name = 'span' AND props->>'span' = 'asr') OR (name = 'feature' AND props->>'feature' = 'voice_session'))",
    "tts": "bool_or(name = 'span' AND props->>'span' = 'tts')",
    "screen": "bool_or(name = 'feature' AND props->>'feature' = 'screen_glance')",
    "vision": "bool_or((name = 'span' AND props->>'span' = 'vision') OR (name = 'model_result' AND props->>'purpose' = 'vision'))",
    "transcribe": "bool_or(session_id = 'transcribe')",
    "wechat": "bool_or(session_id = 'wechat' OR (name = 'span' AND props->>'span' IN ('wechat_read', 'wechat_model')) OR (name = 'feature' AND props->>'feature' IN ('wechat_sync', 'wechat_watch')))",
    "knowledge": "bool_or(name = 'span' AND props->>'span' = 'knowledge')",
    "tool": "bool_or(name = 'span' AND props->>'span' = 'tool')",
}


def _mark_tag(flags: set[str], name: str, session_id: str | None, props: dict[str, Any]) -> None:
    span = props.get("span")
    purpose = props.get("purpose")
    feature = props.get("feature")
    if (name == "span" and span == "turn") or (name == "model_result" and purpose == "chat"):
        flags.add("chat")
    if (name == "span" and span == "canvas") or (name == "model_result" and purpose == "desk"):
        flags.add("desk")
    if (name == "span" and span == "asr") or (name == "feature" and feature == "voice_session"):
        flags.add("live")
    if name == "span" and span == "tts":
        flags.add("tts")
    if name == "feature" and feature == "screen_glance":
        flags.add("screen")
    if (name == "span" and span == "vision") or (name == "model_result" and purpose == "vision"):
        flags.add("vision")
    if session_id == "transcribe":
        flags.add("transcribe")
    if session_id == "wechat" or (name == "span" and span in ("wechat_read", "wechat_model")) or (
        name == "feature" and feature in ("wechat_sync", "wechat_watch")
    ):
        flags.add("wechat")
    if name == "span" and span == "knowledge":
        flags.add("knowledge")
    if name == "span" and span == "tool":
        flags.add("tool")


def ordered_tags(flags: set[str]) -> list[str]:
    return [key for key in TAG_ORDER if key in flags]


def session_name(session_id: str, desk: bool) -> str:
    if session_id == "wechat":
        return "微信"
    if session_id == "transcribe":
        return "转写"
    if desk:
        return "工作台"
    return "对话"


def list_devices(conn) -> list[dict[str, Any]]:
    device_rows = conn.execute(
        """
        SELECT device_id, max(at)
        FROM events
        GROUP BY device_id
        ORDER BY max(at) DESC
        """
    ).fetchall()
    session_rows = conn.execute(
        """
        SELECT device_id,
               session_id,
               count(DISTINCT trace_id) FILTER (WHERE trace_id IS NOT NULL)::int,
               max(at),
               bool_or(
                 (name = 'span' AND props->>'span' = 'canvas')
                 OR (name = 'model_result' AND props->>'purpose' = 'desk')
               )
        FROM events
        WHERE session_id IS NOT NULL
          AND session_id <> ''
          AND session_id NOT LIKE 'eval:%%'
        GROUP BY device_id, session_id
        ORDER BY max(at) DESC
        """
    ).fetchall()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for device_id, session_id, traces, at, desk in session_rows:
        grouped.setdefault(device_id, []).append(
            {
                "sessionId": session_id,
                "name": session_name(session_id, bool(desk)),
                "lastAt": at.isoformat(),
                "traces": traces,
            }
        )
    return [
        {"deviceId": device_id, "lastAt": at.isoformat(), "sessions": grouped.get(device_id, [])}
        for device_id, at in device_rows
    ]


def list_traces(
    conn,
    device_id: str | None,
    session_id: str | None,
    tags: list[str] | None = None,
    before_at=None,
    before_id: str | None = None,
    limit: int = TRACE_LIMIT,
) -> list[dict[str, Any]]:
    selected = [key for key in TAG_ORDER if key in set(tags or [])]
    tag_select = ",\n".join(f"{TAG_EXPR[key]} AS tag_{key}" for key in TAG_ORDER)
    conditions = [TAG_EXPR[key] for key in selected]
    params: list[Any] = [device_id or "", device_id or "", session_id or "", session_id or ""]
    if before_at is not None:
        conditions.append("(min(at) < %s OR (min(at) = %s AND trace_id < %s))")
        params.extend([before_at, before_at, before_id or ""])
    having = ("HAVING " + " AND ".join(conditions)) if conditions else ""
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT trace_id,
               min(at),
               bool_and(
                 CASE
                   WHEN name = 'span' AND props->>'span' = 'turn' THEN (props->>'ok')::boolean
                   WHEN name = 'model_result' THEN (props->>'ok')::boolean
                   ELSE true
                 END
               ),
               coalesce(sum(
                 CASE WHEN name = 'model_result' THEN
                   coalesce((props->>'promptTokens')::double precision, 0)
                   + coalesce((props->>'completionTokens')::double precision, 0)
                 ELSE 0 END
               ), 0),
               max(
                 CASE WHEN name = 'span' AND props->>'span' = 'turn'
                   THEN (props->>'durationMs')::double precision
                 END
               ),
               min(device_id),
               min(session_id),
               {tag_select}
        FROM events
        WHERE trace_id IS NOT NULL
          AND (%s = '' OR device_id = %s)
          AND (%s = '' OR session_id = %s)
        GROUP BY trace_id
        {having}
        ORDER BY min(at) DESC, trace_id DESC
        LIMIT %s
        """,
        params,
    ).fetchall()
    listed = []
    for row in rows:
        flags = {key for key, marked in zip(TAG_ORDER, row[7:], strict=True) if marked}
        listed.append(
            {
                "traceId": row[0],
                "startedAt": row[1].isoformat(),
                "ok": row[2],
                "tokens": row[3],
                "durationMs": row[4],
                "deviceId": row[5],
                "sessionId": row[6],
                "tags": ordered_tags(flags),
            }
        )
    return listed


def trace_detail(conn, trace_id: str) -> dict[str, Any]:
    rows = conn.execute(
        """
        SELECT name, at, session_id, props
        FROM events
        WHERE trace_id = %s
        ORDER BY at, id
        """,
        (trace_id,),
    ).fetchall()
    spans = []
    models = []
    session_id = None
    flags: set[str] = set()
    for name, at, row_session, props in rows:
        if row_session and not str(row_session).startswith("eval:") and session_id is None:
            session_id = row_session
        if isinstance(props, str):
            props = json.loads(props)
        _mark_tag(flags, name, row_session, props)
        if name == "span" and "offsetMs" in props:
            span = {
                "span": props.get("span"),
                "operation": operation_name(name, props),
                "source": retrieval_source(props),
                "seq": props.get("seq"),
                "parentSeq": props.get("parentSeq"),
                "offsetMs": props.get("offsetMs"),
                "durationMs": props.get("durationMs"),
                "ok": props.get("ok"),
                "tool": props.get("tool"),
                "at": at.isoformat(),
            }
            for key in ("n", "ttsFirstMs", "ttsTotalMs", "errorMessage", "stack"):
                if key in props:
                    span[key] = props.get(key)
            spans.append(span)
        elif name == "model_result":
            model = {
                "operation": "inference",
                "purpose": props.get("purpose"),
                "model": props.get("model"),
                "ok": props.get("ok"),
                "durationMs": props.get("durationMs"),
                "promptTokens": props.get("promptTokens"),
                "completionTokens": props.get("completionTokens"),
                "errorKind": props.get("errorKind"),
                "httpStatus": props.get("httpStatus"),
                "at": at.isoformat(),
            }
            for key in ("ttftMs", "temperature", "enableSearch", "cachedTokens", "errorMessage", "stack"):
                if key in props:
                    model[key] = props.get(key)
            models.append(model)
    spans.sort(key=lambda item: (_num(item["offsetMs"]) or 0, _num(item["seq"]) or 0))
    return {"traceId": trace_id, "sessionId": session_id, "spans": spans, "models": models, "tags": ordered_tags(flags)}


def _clip(value: str | None) -> str:
    if not value:
        return ""
    return value[:80]


def list_logs(conn, start: date, end: date, before=None, limit: int = LOG_LIMIT) -> list[dict[str, Any]]:
    scenes = conn.execute(
        f"""
        SELECT at, trace_id, device_id, session_id, user_text
        FROM scenes
        WHERE {DAY_SPAN} AND {EVAL_FILTER} AND {_before_clause()}
        ORDER BY at DESC
        LIMIT %s
        """,
        (start, end, before, before, limit),
    ).fetchall()
    replay_rows = conn.execute(
        f"""
        SELECT at, trace_id, device_id, session_id, kind, tool, source, output, args, body_text
        FROM replays
        WHERE {DAY_SPAN} AND {EVAL_FILTER} AND {_before_clause()}
        ORDER BY at DESC
        LIMIT %s
        """,
        (start, end, before, before, limit),
    ).fetchall()
    rows: list[dict[str, Any]] = []
    for at, trace_id, device_id, session_id, user_text in scenes:
        rows.append(
            {
                "at": at.isoformat(),
                "traceId": trace_id,
                "deviceId": device_id,
                "sessionId": session_id,
                "kind": "scene",
                "preview": _clip(user_text),
            }
        )
    for at, trace_id, device_id, session_id, kind, tool, source, output, args, body_text in replay_rows:
        body = output or body_text or args or ""
        label = tool or source or ""
        clipped = _clip(body)
        rows.append(
            {
                "at": at.isoformat(),
                "traceId": trace_id,
                "deviceId": device_id,
                "sessionId": session_id,
                "kind": kind or "",
                "preview": f"{label} {clipped}".strip() if label else clipped,
            }
        )
    event_rows = conn.execute(
        f"""
        SELECT at, trace_id, device_id, session_id, name, props
        FROM events
        WHERE {DAY_SPAN} AND {EVAL_FILTER} AND {_before_clause()}
          AND (
            name = 'app_crash'
            OR (name = 'span' AND (props->>'ok')::boolean IS FALSE AND coalesce(props->>'errorMessage', '') <> '')
          )
        ORDER BY at DESC
        LIMIT %s
        """,
        (start, end, before, before, limit),
    ).fetchall()
    for at, trace_id, device_id, session_id, name, props in event_rows:
        body = _props(props)
        if name == "app_crash":
            rows.append(
                {
                    "at": at.isoformat(),
                    "traceId": trace_id,
                    "deviceId": device_id,
                    "sessionId": session_id,
                    "kind": "crash",
                    "preview": _clip(str(body.get("reason") or body.get("stack") or "")),
                }
            )
            continue
        rows.append(
            {
                "at": at.isoformat(),
                "traceId": trace_id,
                "deviceId": device_id,
                "sessionId": session_id,
                "kind": str(body.get("span") or "span"),
                "preview": _clip(str(body.get("errorMessage") or "")),
            }
        )
    rows.sort(key=lambda item: item["at"], reverse=True)
    return rows[:limit]


def replays(conn, trace_id: str) -> dict[str, Any]:
    scenes = conn.execute(
        """
        SELECT at, purpose, ok, user_text, reply
        FROM scenes
        WHERE trace_id = %s
        ORDER BY at, id
        """,
        (trace_id,),
    ).fetchall()
    replay_rows = conn.execute(
        """
        SELECT at, kind, tool, source, messages, args, output, body_text
        FROM replays
        WHERE trace_id = %s
        ORDER BY at, id
        """,
        (trace_id,),
    ).fetchall()
    return {
        "scenes": [
            {
                "at": row[0].isoformat(),
                "purpose": row[1],
                "ok": row[2],
                "user": row[3],
                "reply": row[4],
            }
            for row in scenes
        ],
        "replays": [
            {
                "at": row[0].isoformat(),
                "kind": row[1],
                "tool": row[2],
                "source": row[3],
                "messages": row[4],
                "args": row[5],
                "output": row[6],
                "text": row[7],
            }
            for row in replay_rows
        ],
    }


def _cursor(raw: str):
    if not raw:
        return None
    parsed = parse_at(raw)
    if parsed is None:
        raise HTTPException(status_code=400)
    return parsed


def list_eval_candidates(conn, limit: int = 50) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT at, trace_id, text
        FROM (
          SELECT DISTINCT ON (btrim(user_text))
                 at, trace_id, btrim(user_text) AS text
          FROM scenes
          WHERE {EVAL_FILTER}
            AND btrim(coalesce(user_text, '')) <> ''
          ORDER BY btrim(user_text), at DESC
        ) picked
        ORDER BY at DESC
        LIMIT %s
        """,
        (limit,),
    ).fetchall()
    return [
        {"at": at.isoformat(), "traceId": trace_id or "", "text": text}
        for at, trace_id, text in rows
    ]


def list_eval_runs(conn, limit: int = 20) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT props->>'experimentId', max(at)
        FROM events
        WHERE name = 'eval_case' AND props->>'experimentId' IS NOT NULL
        GROUP BY props->>'experimentId'
        ORDER BY max(at) DESC
        LIMIT %s
        """,
        (limit,),
    ).fetchall()
    return [{"experimentId": experiment_id, "at": at.isoformat()} for experiment_id, at in rows if experiment_id]


def eval_regressions(conn, earlier: str, later: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT prev.props->>'suite',
               prev.props->>'case',
               prev.props->>'assertion',
               prev.trace_id,
               nxt.trace_id
        FROM events prev
        JOIN events nxt
          ON nxt.name = 'eval_case'
         AND nxt.props->>'experimentId' = %s
         AND nxt.props->>'suite' = prev.props->>'suite'
         AND nxt.props->>'case' = prev.props->>'case'
         AND nxt.props->>'assertion' = prev.props->>'assertion'
        WHERE prev.name = 'eval_case'
          AND prev.props->>'experimentId' = %s
          AND prev.props->>'passed' = 'true'
          AND nxt.props->>'passed' = 'false'
        ORDER BY prev.props->>'suite', prev.props->>'case', prev.props->>'assertion'
        """,
        (later, earlier),
    ).fetchall()
    return [
        {
            "suite": suite,
            "case": case_id,
            "assertion": assertion,
            "fromTraceId": from_trace or "",
            "toTraceId": to_trace or "",
        }
        for suite, case_id, assertion, from_trace, to_trace in rows
    ]


def create_query_app(pool, settings: Settings) -> FastAPI:
    app = FastAPI()
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.middleware("http")
    async def require_query_token(request: Request, call_next):
        if request.url.path.startswith("/v1/") and request.url.path != "/v1/session":
            if not query_authorized(request, settings):
                return Response(status_code=401)
        return await call_next(request)

    @app.get("/health")
    def health() -> Response:
        with pool.connection() as conn:
            conn.execute("SELECT 1")
        return Response(status_code=204)

    @app.post("/v1/session")
    async def session(request: Request) -> Response:
        try:
            payload = await request.json()
        except Exception as error:
            raise HTTPException(status_code=400) from error
        token = payload.get("token") if isinstance(payload, dict) else None
        if not isinstance(token, str) or not same_token(token, settings.query_token):
            return Response(status_code=401)
        response = Response(status_code=204)
        set_session(response, token)
        return response

    @app.get("/")
    def index_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/incidents")
    def incidents_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/logs")
    def logs_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/settings")
    def settings_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/settings/notifications")
    def settings_notifications_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/devices")
    def devices_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/eval")
    def eval_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/traces")
    def traces_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/traces/{trace_id}")
    def trace_page(trace_id: str) -> FileResponse:
        del trace_id
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/v1/incidents")
    def incidents_route(
        start: date = Query(alias="from"),
        end: date = Query(alias="to"),
        crash_before: str = Query(default="", alias="crashBefore"),
        failure_before: str = Query(default="", alias="failureBefore"),
    ) -> dict[str, Any]:
        if end < start:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            return incidents(conn, start, end, _cursor(crash_before), _cursor(failure_before))

    @app.get("/v1/alerts")
    def alerts_route(
        start: date = Query(alias="from"),
        end: date = Query(alias="to"),
        before: str = "",
    ) -> dict[str, Any]:
        if end < start:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            rows = list_alerts(conn, start, end, _cursor(before), INCIDENT_LIMIT + 1)
        return {"alerts": rows[:INCIDENT_LIMIT], "more": len(rows) > INCIDENT_LIMIT}

    @app.get("/v1/logs")
    def logs_route(
        start: date = Query(alias="from"),
        end: date = Query(alias="to"),
        before: str = "",
    ) -> dict[str, Any]:
        if end < start:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            rows = list_logs(conn, start, end, _cursor(before), LOG_LIMIT + 1)
        return {"logs": rows[:LOG_LIMIT], "more": len(rows) > LOG_LIMIT}

    @app.get("/v1/settings")
    def settings_get() -> dict[str, Any]:
        with pool.connection() as conn:
            return public_settings(effective_settings(conn, settings))

    @app.put("/v1/settings")
    async def settings_put(request: Request) -> dict[str, Any]:
        try:
            payload = await request.json()
        except Exception as error:
            raise HTTPException(status_code=400) from error
        try:
            with pool.connection() as conn:
                saved = save_settings(conn, settings, payload)
        except ValueError as error:
            raise HTTPException(status_code=400) from error
        return public_settings(saved)

    @app.get("/v1/overview")
    def overview_route(
        start: date = Query(alias="from"),
        end: date = Query(alias="to"),
    ) -> dict[str, Any]:
        if end < start:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            return overview(conn, start, end)

    @app.get("/v1/devices")
    def devices_route() -> dict[str, Any]:
        with pool.connection() as conn:
            return {"devices": list_devices(conn)}

    @app.get("/v1/eval/candidates")
    def eval_candidates_route() -> dict[str, Any]:
        with pool.connection() as conn:
            return {"candidates": list_eval_candidates(conn)}

    @app.get("/v1/eval/labels")
    def eval_labels_route() -> dict[str, Any]:
        with pool.connection() as conn:
            return {"labels": list_labels(conn)}

    @app.post("/v1/eval/labels")
    async def eval_labels_create(request: Request) -> dict[str, Any]:
        try:
            body = await request.json()
        except Exception as error:
            raise HTTPException(status_code=400) from error
        with pool.connection() as conn:
            try:
                return create_label(conn, body)
            except LabelRejected as error:
                raise HTTPException(status_code=error.status, detail=error.detail) from error

    @app.delete("/v1/eval/labels/{label_id}")
    def eval_labels_delete(label_id: str) -> Response:
        with pool.connection() as conn:
            if not delete_label(conn, label_id):
                raise HTTPException(status_code=404)
        return Response(status_code=204)

    @app.get("/v1/eval/runs")
    def eval_runs_route() -> dict[str, Any]:
        with pool.connection() as conn:
            return {"runs": list_eval_runs(conn)}

    @app.get("/v1/eval/regressions")
    def eval_regressions_route(
        earlier: str = Query(default=""),
        later: str = Query(default=""),
    ) -> dict[str, Any]:
        with pool.connection() as conn:
            if not earlier or not later:
                runs = list_eval_runs(conn, 2)
                if len(runs) < 2:
                    return {"earlier": earlier, "later": later, "rows": []}
                later = later or runs[0]["experimentId"]
                earlier = earlier or runs[1]["experimentId"]
            return {"earlier": earlier, "later": later, "rows": eval_regressions(conn, earlier, later)}

    @app.get("/v1/traces")
    def traces_route(
        device_id: str = Query(default="", alias="deviceId"),
        session_id: str = Query(default="", alias="sessionId"),
        tag: list[str] = Query(default=[]),
        before: str = "",
        before_id: str = Query(default="", alias="beforeId"),
    ) -> dict[str, Any]:
        if not device_id and not session_id:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            rows = list_traces(conn, device_id, session_id, tag, _cursor(before), before_id, TRACE_LIMIT + 1)
        return {"traces": rows[:TRACE_LIMIT], "more": len(rows) > TRACE_LIMIT}

    @app.get("/v1/traces/{trace_id}")
    def trace_route(trace_id: str) -> dict[str, Any]:
        with pool.connection() as conn:
            return trace_detail(conn, trace_id)

    @app.get("/v1/replays/{trace_id}")
    def replay_route(trace_id: str) -> dict[str, Any]:
        with pool.connection() as conn:
            return replays(conn, trace_id)

    return app
