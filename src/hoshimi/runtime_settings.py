import json
from dataclasses import replace
from typing import Any

from psycopg.types.json import Json

from hoshimi.config import Settings

EDITABLE = (
    "crash_devices",
    "fail_rate",
    "min_samples",
    "turn_p95_ms",
    "first_sentence_p95_ms",
    "token_limit",
    "tool_streak",
    "empty_rate",
    "silence_seconds",
    "event_retain_days",
    "text_retain_days",
    "webhook",
)
INT_FIELDS = {
    "crash_devices",
    "min_samples",
    "tool_streak",
    "silence_seconds",
    "event_retain_days",
    "text_retain_days",
}
MIN1_FLOATS = {"turn_p95_ms", "first_sentence_p95_ms", "token_limit"}
RATES = {"fail_rate", "empty_rate"}


def _body(conn) -> dict[str, Any]:
    row = conn.execute("SELECT body FROM app_settings WHERE id = 1").fetchone()
    if row is None:
        return {}
    value = row[0]
    if isinstance(value, str):
        value = json.loads(value)
    return value if isinstance(value, dict) else {}


def public_settings(settings: Settings) -> dict[str, Any]:
    return {key: getattr(settings, key) for key in EDITABLE}


def effective_settings(conn, base: Settings) -> Settings:
    stored = _body(conn)
    if not stored:
        return base
    return replace(base, **{key: stored[key] for key in EDITABLE if key in stored})


def _number(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError
    return float(value)


def validate_settings(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict) or set(payload) != set(EDITABLE):
        raise ValueError
    cleaned: dict[str, Any] = {}
    for key in INT_FIELDS:
        value = payload[key]
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError
        cleaned[key] = value
    for key in MIN1_FLOATS:
        value = _number(payload[key])
        if value < 1:
            raise ValueError
        cleaned[key] = value
    for key in RATES:
        value = _number(payload[key])
        if value < 0 or value > 1:
            raise ValueError
        cleaned[key] = value
    webhook = payload["webhook"]
    if not isinstance(webhook, str) or (webhook and not webhook.startswith(("http://", "https://"))):
        raise ValueError
    cleaned["webhook"] = webhook
    return cleaned


def save_settings(conn, base: Settings, payload: Any) -> Settings:
    cleaned = validate_settings(payload)
    stored = {key: value for key, value in cleaned.items() if value != getattr(base, key)}
    conn.execute(
        """
        INSERT INTO app_settings (id, body) VALUES (1, %s)
        ON CONFLICT (id) DO UPDATE SET body = EXCLUDED.body
        """,
        (Json(stored),),
    )
    conn.commit()
    return replace(base, **stored)
