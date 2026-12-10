import json
import math
from datetime import datetime, timezone
from typing import Any

MAX_BATCH = 5000
REQUIRED = ("id", "at", "deviceId", "appVersion", "os", "arch", "locale", "name", "props")
STRING_FIELDS = ("id", "deviceId", "appVersion", "os", "arch", "locale", "name")


def parse_at(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def valid_props(props: Any) -> bool:
    if not isinstance(props, dict):
        return False
    for key, value in props.items():
        if not isinstance(key, str):
            return False
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            continue
        if isinstance(value, float):
            if not math.isfinite(value):
                return False
            continue
        if isinstance(value, str):
            continue
        return False
    return True


def accept_event(item: Any) -> dict[str, Any] | None:
    if not isinstance(item, dict):
        return None
    for key in REQUIRED:
        if key not in item:
            return None
    for key in STRING_FIELDS:
        if not isinstance(item[key], str) or not item[key]:
            return None
    at = parse_at(item["at"])
    if at is None or not valid_props(item["props"]):
        return None
    trace_id = item.get("traceId")
    session_id = item.get("sessionId")
    if trace_id is not None and not isinstance(trace_id, str):
        return None
    if session_id is not None and not isinstance(session_id, str):
        return None
    event: dict[str, Any] = {
        "id": item["id"],
        "at": at.isoformat(),
        "deviceId": item["deviceId"],
        "appVersion": item["appVersion"],
        "os": item["os"],
        "arch": item["arch"],
        "locale": item["locale"],
        "name": item["name"],
        "props": dict(item["props"]),
    }
    if trace_id:
        event["traceId"] = trace_id
    if session_id:
        event["sessionId"] = session_id
    return event


def parse_batch(body: bytes) -> tuple[int, list[dict[str, Any]]]:
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return 400, []
    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
        return 400, []
    events = payload["events"]
    if len(events) > MAX_BATCH:
        return 400, []
    device_ids = {
        item["deviceId"]
        for item in events
        if isinstance(item, dict) and isinstance(item.get("deviceId"), str) and item["deviceId"]
    }
    if len(device_ids) > 1:
        return 400, []
    accepted = [event for item in events if (event := accept_event(item)) is not None]
    return 200, accepted
