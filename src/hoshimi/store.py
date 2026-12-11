from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo

import psycopg
from psycopg.types.json import Json

from hoshimi.partitions import ensure_month
from hoshimi.validate import parse_at

Outcome = Literal["inserted", "duplicate", "rejected"]
INSERTED: Outcome = "inserted"
DUPLICATE: Outcome = "duplicate"
REJECTED: Outcome = "rejected"

SHANGHAI = ZoneInfo("Asia/Shanghai")
SCENE_HIDDEN = ("user", "reply")
REPLAY_HIDDEN = ("messages", "output", "args", "text")


def is_eval(event: dict[str, Any]) -> bool:
    session_id = event.get("sessionId")
    return isinstance(session_id, str) and session_id.startswith("eval:")


def visible_props(event: dict[str, Any]) -> dict[str, Any]:
    props = dict(event["props"])
    hidden = SCENE_HIDDEN if event["name"] == "scene" else REPLAY_HIDDEN if event["name"] == "replay" else ()
    for key in hidden:
        props.pop(key, None)
    return props


def _number(props: dict[str, Any], key: str) -> float:
    value = props.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return float(value)


def _text(props: dict[str, Any], key: str) -> str | None:
    value = props.get(key)
    if isinstance(value, str):
        return value
    return None


def apply_event(conn, event: dict[str, Any]) -> Outcome:
    at = parse_at(event.get("at"))
    if at is None:
        return REJECTED
    try:
        with conn.transaction():
            return _apply(conn, event, at)
    except psycopg.errors.CheckViolation as error:
        if "no partition" not in str(error).lower():
            raise
    ensure_month(conn, at)
    with conn.transaction():
        return _apply(conn, event, at)


def _apply(conn, event: dict[str, Any], at: datetime) -> Outcome:
    inserted = conn.execute(
        """
        INSERT INTO events (
          id, at, received_at, device_id, app_version, os, arch, locale, name, trace_id, session_id, props
        ) VALUES (
          %s, %s, now(), %s, %s, %s, %s, %s, %s, %s, %s, %s
        )
        ON CONFLICT (id, at) DO NOTHING
        RETURNING id
        """,
        (
            event["id"],
            at,
            event["deviceId"],
            event["appVersion"],
            event["os"],
            event["arch"],
            event["locale"],
            event["name"],
            event.get("traceId"),
            event.get("sessionId"),
            Json(visible_props(event)),
        ),
    ).fetchone()
    if inserted is None:
        return DUPLICATE
    _insert_body(conn, event, at)
    if not is_eval(event):
        _count_day(conn, event, at)
    return INSERTED


def _insert_body(conn, event: dict[str, Any], at: datetime) -> None:
    props = event["props"]
    if event["name"] == "scene":
        ok = props.get("ok")
        conn.execute(
            """
            INSERT INTO scenes (id, trace_id, session_id, device_id, at, purpose, ok, user_text, reply)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (
                event["id"],
                event.get("traceId"),
                event.get("sessionId"),
                event["deviceId"],
                at,
                _text(props, "purpose"),
                ok if isinstance(ok, bool) else None,
                _text(props, "user"),
                _text(props, "reply"),
            ),
        )
    elif event["name"] == "replay":
        conn.execute(
            """
            INSERT INTO replays (
              id, trace_id, session_id, device_id, at, kind, tool, source, messages, args, output, body_text
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (
                event["id"],
                event.get("traceId"),
                event.get("sessionId"),
                event["deviceId"],
                at,
                _text(props, "kind"),
                _text(props, "tool"),
                _text(props, "source"),
                _text(props, "messages"),
                _text(props, "args"),
                _text(props, "output"),
                _text(props, "text"),
            ),
        )


def _count_day(conn, event: dict[str, Any], at: datetime) -> None:
    day = at.astimezone(SHANGHAI).date()
    install = event["name"] == "app_start" and event["props"].get("first") is True
    conn.execute(
        """
        INSERT INTO device_days (device_id, day, first)
        VALUES (%s, %s, %s)
        ON CONFLICT (device_id, day) DO UPDATE
        SET first = true
        WHERE NOT device_days.first AND EXCLUDED.first
        """,
        (event["deviceId"], day, install),
    )
    conn.execute(
        """
        INSERT INTO daily_versions (day, device_id, app_version)
        VALUES (%s, %s, %s)
        ON CONFLICT DO NOTHING
        """,
        (day, event["deviceId"], event["appVersion"]),
    )
    if event["name"] != "model_result":
        return
    props = event["props"]
    ok = props.get("ok") is True
    purpose = _text(props, "purpose") or ""
    model = _text(props, "model") or ""
    conn.execute(
        """
        INSERT INTO daily (
          day, purpose, model, ok_count, fail_count, prompt_tokens, completion_tokens, cached_tokens
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (day, purpose, model) DO UPDATE SET
          ok_count = daily.ok_count + EXCLUDED.ok_count,
          fail_count = daily.fail_count + EXCLUDED.fail_count,
          prompt_tokens = daily.prompt_tokens + EXCLUDED.prompt_tokens,
          completion_tokens = daily.completion_tokens + EXCLUDED.completion_tokens,
          cached_tokens = daily.cached_tokens + EXCLUDED.cached_tokens
        """,
        (
            day,
            purpose,
            model,
            1 if ok else 0,
            0 if ok else 1,
            _number(props, "promptTokens"),
            _number(props, "completionTokens"),
            _number(props, "cachedTokens"),
        ),
    )
