import json
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from hoshimi.config import Settings, admin_authorized
from hoshimi.mapping import operation_name, retrieval_source
from hoshimi.runtime_settings import effective_settings, public_settings, save_settings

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


def incidents(conn, start: date, end: date) -> dict[str, Any]:
    crashes = conn.execute(
        f"""
        SELECT at, device_id, app_version, props
        FROM events
        WHERE name = 'app_crash' AND {DAY_SPAN} AND {EVAL_FILTER}
        ORDER BY at DESC
        LIMIT {INCIDENT_LIMIT}
        """,
        (start, end),
    ).fetchall()
    failures = conn.execute(
        f"""
        SELECT at, trace_id, device_id, props
        FROM events
        WHERE name = 'model_result'
          AND (props->>'ok')::boolean IS FALSE
          AND {DAY_SPAN} AND {EVAL_FILTER}
        ORDER BY at DESC
        LIMIT {INCIDENT_LIMIT}
        """,
        (start, end),
    ).fetchall()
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
            }
        )
    return {"crashes": crash_rows, "failures": failure_rows}


def list_alerts(conn, start: date, end: date) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT at, rule, subject, payload
        FROM alert_log
        WHERE {DAY_SPAN}
        ORDER BY at DESC
        """,
        (start, end),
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


def list_traces(conn, device_id: str | None, session_id: str | None) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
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
               min(session_id)
        FROM events
        WHERE trace_id IS NOT NULL
          AND (%s = '' OR device_id = %s)
          AND (%s = '' OR session_id = %s)
        GROUP BY trace_id
        ORDER BY min(at) DESC
        LIMIT %s
        """,
        (device_id or "", device_id or "", session_id or "", session_id or "", TRACE_LIMIT),
    ).fetchall()
    return [
        {
            "traceId": row[0],
            "startedAt": row[1].isoformat(),
            "ok": row[2],
            "tokens": row[3],
            "durationMs": row[4],
            "deviceId": row[5],
            "sessionId": row[6],
        }
        for row in rows
    ]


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
    for name, at, row_session, props in rows:
        if row_session and not str(row_session).startswith("eval:") and session_id is None:
            session_id = row_session
        if isinstance(props, str):
            props = json.loads(props)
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
            for key in ("n", "ttsFirstMs", "ttsTotalMs"):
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
            for key in ("ttftMs", "temperature", "enableSearch", "cachedTokens"):
                if key in props:
                    model[key] = props.get(key)
            models.append(model)
    spans.sort(key=lambda item: (_num(item["offsetMs"]) or 0, _num(item["seq"]) or 0))
    return {"traceId": trace_id, "sessionId": session_id, "spans": spans, "models": models}


def _clip(value: str | None) -> str:
    if not value:
        return ""
    return value[:80]


def list_logs(conn, start: date, end: date) -> list[dict[str, Any]]:
    scenes = conn.execute(
        f"""
        SELECT at, trace_id, device_id, session_id, user_text
        FROM scenes
        WHERE {DAY_SPAN} AND {EVAL_FILTER}
        ORDER BY at DESC
        LIMIT {LOG_LIMIT}
        """,
        (start, end),
    ).fetchall()
    replay_rows = conn.execute(
        f"""
        SELECT at, trace_id, device_id, session_id, kind, tool, source, output, args, body_text
        FROM replays
        WHERE {DAY_SPAN} AND {EVAL_FILTER}
        ORDER BY at DESC
        LIMIT {LOG_LIMIT}
        """,
        (start, end),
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
    rows.sort(key=lambda item: item["at"], reverse=True)
    return rows[:LOG_LIMIT]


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


def create_query_app(pool, settings: Settings) -> FastAPI:
    app = FastAPI()
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    def require_admin(request: Request) -> None:
        if not admin_authorized(request.headers.get("x-hoshi-admin-token"), settings):
            raise HTTPException(status_code=401)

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

    @app.get("/traces")
    def traces_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/traces/{trace_id}")
    def trace_page(trace_id: str) -> FileResponse:
        del trace_id
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/v1/incidents")
    def incidents_route(
        request: Request,
        start: date = Query(alias="from"),
        end: date = Query(alias="to"),
    ) -> dict[str, Any]:
        require_admin(request)
        if end < start:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            return incidents(conn, start, end)

    @app.get("/v1/alerts")
    def alerts_route(
        request: Request,
        start: date = Query(alias="from"),
        end: date = Query(alias="to"),
    ) -> dict[str, Any]:
        require_admin(request)
        if end < start:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            return {"alerts": list_alerts(conn, start, end)}

    @app.get("/v1/logs")
    def logs_route(
        request: Request,
        start: date = Query(alias="from"),
        end: date = Query(alias="to"),
    ) -> dict[str, Any]:
        require_admin(request)
        if end < start:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            return {"logs": list_logs(conn, start, end)}

    @app.get("/v1/settings")
    def settings_get(request: Request) -> dict[str, Any]:
        require_admin(request)
        with pool.connection() as conn:
            return public_settings(effective_settings(conn, settings))

    @app.put("/v1/settings")
    async def settings_put(request: Request) -> dict[str, Any]:
        require_admin(request)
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
        request: Request,
        start: date = Query(alias="from"),
        end: date = Query(alias="to"),
    ) -> dict[str, Any]:
        require_admin(request)
        if end < start:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            return overview(conn, start, end)

    @app.get("/v1/traces")
    def traces_route(
        request: Request,
        device_id: str = Query(default="", alias="deviceId"),
        session_id: str = Query(default="", alias="sessionId"),
    ) -> dict[str, Any]:
        require_admin(request)
        if not device_id and not session_id:
            raise HTTPException(status_code=400)
        with pool.connection() as conn:
            return {"traces": list_traces(conn, device_id, session_id)}

    @app.get("/v1/traces/{trace_id}")
    def trace_route(trace_id: str, request: Request) -> dict[str, Any]:
        require_admin(request)
        with pool.connection() as conn:
            return trace_detail(conn, trace_id)

    @app.get("/v1/replays/{trace_id}")
    def replay_route(trace_id: str, request: Request) -> dict[str, Any]:
        require_admin(request)
        with pool.connection() as conn:
            return replays(conn, trace_id)

    return app
