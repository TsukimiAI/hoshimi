import json

from hoshimi.validate import parse_batch


def event(**overrides):
    item = {
        "id": "e1",
        "at": "2026-12-08T08:00:00Z",
        "deviceId": "dev",
        "appVersion": "1.0.0",
        "os": "darwin 25.2.0",
        "arch": "arm64",
        "locale": "zh-CN",
        "name": "app_start",
        "props": {"voice": True},
    }
    item.update(overrides)
    return item


def body(events):
    return json.dumps({"events": events}).encode()


def test_skips_bad_event_and_keeps_the_rest():
    status, events = parse_batch(body([event(), event(id="e2", props={"n": {"bad": True}}), {"id": "x"}]))
    assert status == 200
    assert [item["id"] for item in events] == ["e1"]


def test_rejects_mixed_devices_and_oversize_and_invalid_json():
    assert parse_batch(body([event(), event(id="e2", deviceId="other")]))[0] == 400
    assert parse_batch(body([event(id=str(i)) for i in range(5001)]))[0] == 400
    assert parse_batch(b"not-json")[0] == 400
    assert parse_batch(body([])) == (200, [])


def test_rejects_unparsed_time_and_non_scalar_props():
    status, events = parse_batch(body([event(at="yesterday"), event(id="e2", props={"n": float("nan")})]))
    assert status == 200
    assert events == []
