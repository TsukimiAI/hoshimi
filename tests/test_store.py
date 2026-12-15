import os
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlparse

import psycopg
import pytest
from psycopg import sql

from hoshimi.alerts import collect, dispatch, retain
from hoshimi.config import Settings
from hoshimi.db import apply_schema
from hoshimi.labels import LabelRejected, create_label, delete_label, list_labels
from hoshimi.queries import (
    eval_regressions,
    incidents,
    list_devices,
    list_eval_candidates,
    list_eval_runs,
    list_logs,
    list_traces,
    overview,
    trace_detail,
)
from hoshimi.runtime_settings import effective_settings, public_settings, save_settings, validate_settings
from hoshimi.partitions import partition_name
from hoshimi.store import DUPLICATE, INSERTED, REJECTED, apply_event

def database_url() -> str:
    raw = os.environ.get("HOSHIMI_TEST_DATABASE_URL", "").strip() or "postgresql://hoshimi:hoshimi@localhost:5433/hoshimi_test"
    name = urlparse(raw).path.lstrip("/").split("/")[0]
    if name == "hoshimi" or not name.replace("_", "").isalnum():
        raise RuntimeError("测试不能连接观测库")
    return raw


DATABASE_URL = database_url()


def ensure_test_database(url: str) -> None:
    parsed = urlparse(url)
    name = parsed.path.lstrip("/").split("/")[0]
    admin = parsed._replace(path="/postgres").geturl()
    with psycopg.connect(admin, autocommit=True) as connection:
        exists = connection.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
        if exists is None:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))


def settings(**overrides) -> Settings:
    values = dict(
        telemetry_token="ingest-token",
        query_token="query-token",
        kafka_bootstrap="localhost:9092",
        database_url=DATABASE_URL,
        kafka_topic="hoshi.telemetry",
        kafka_partitions=3,
        consumer_group="hoshimi-test",
        dlq_attempts=5,
        webhook="http://example.test/hook",
        event_retain_days=180,
        text_retain_days=30,
        crash_devices=2,
        fail_rate=0.5,
        min_samples=2,
        turn_p95_ms=100,
        first_sentence_p95_ms=100,
        token_limit=50,
        tool_streak=3,
        empty_rate=0.5,
        silence_seconds=3600,
        ingest_port=8081,
        worker_host="127.0.0.1",
        worker_port=8082,
    )
    values.update(overrides)
    return Settings(**values)


def event(**overrides):
    item = {
        "id": "e1",
        "at": "2026-12-08T02:00:00+00:00",
        "deviceId": "dev",
        "appVersion": "1.0.0",
        "os": "darwin",
        "arch": "arm64",
        "locale": "zh-CN",
        "name": "model_result",
        "traceId": "t1",
        "sessionId": "s1",
        "props": {
            "purpose": "chat",
            "model": "m",
            "ok": True,
            "durationMs": 10,
            "enableSearch": False,
            "promptTokens": 10,
            "completionTokens": 4,
        },
    }
    item.update(overrides)
    return item


@pytest.fixture()
def conn():
    try:
        ensure_test_database(DATABASE_URL)
        connection = psycopg.connect(DATABASE_URL)
    except psycopg.OperationalError as error:
        pytest.skip(str(error))
    apply_schema(connection)
    connection.execute(
        "TRUNCATE events, scenes, replays, device_days, daily, daily_versions, alert_sent, alert_log, app_settings, eval_labels RESTART IDENTITY"
    )
    connection.commit()
    yield connection
    connection.close()


def test_duplicate_insert_does_not_double_count(conn):
    assert apply_event(conn, event()) == INSERTED
    assert apply_event(conn, event()) == DUPLICATE
    conn.commit()
    count, tokens = conn.execute("SELECT count(*), sum(prompt_tokens) FROM daily").fetchone()
    assert count == 1
    assert tokens == 10
    assert conn.execute("SELECT count(*) FROM device_days").fetchone()[0] == 1


def test_install_flag_upgrades_existing_day(conn):
    apply_event(conn, event(id="a", name="app_start", props={"voice": True}))
    apply_event(conn, event(id="b", name="app_start", props={"voice": True, "first": True}))
    conn.commit()
    assert conn.execute("SELECT first FROM device_days").fetchone()[0] is True


def test_scene_text_stays_out_of_events(conn):
    apply_event(
        conn,
        event(
            id="scene-1",
            name="scene",
            props={"user": "你好", "reply": "在", "purpose": "chat", "ok": True},
        ),
    )
    conn.commit()
    props = conn.execute("SELECT props FROM events WHERE id = 'scene-1'").fetchone()[0]
    assert "user" not in props
    assert "reply" not in props
    assert conn.execute("SELECT user_text, reply FROM scenes").fetchone() == ("你好", "在")


def test_eval_regression_lists_pass_to_fail(conn):
    def case(event_id, at, experiment, passed, trace):
        return event(
            id=event_id,
            at=at,
            name="eval_case",
            traceId=trace,
            sessionId=f"eval:{experiment}",
            props={
                "suite": "turns",
                "case": "g-weather",
                "assertion": "web_search",
                "passed": passed,
                "experimentId": experiment,
            },
        )

    apply_event(conn, case("a", "2026-12-08T01:00:00+00:00", "eval-old", True, "trace-old"))
    apply_event(conn, case("b", "2026-12-08T02:00:00+00:00", "eval-new", False, "trace-new"))
    conn.commit()
    runs = list_eval_runs(conn)
    assert [item["experimentId"] for item in runs] == ["eval-new", "eval-old"]
    rows = eval_regressions(conn, "eval-old", "eval-new")
    assert rows == [
        {
            "suite": "turns",
            "case": "g-weather",
            "assertion": "web_search",
            "fromTraceId": "trace-old",
            "toTraceId": "trace-new",
        }
    ]


def test_eval_candidates_skip_empty_dup_and_eval(conn):
    def scene(event_id, at, text, session, trace):
        return event(
            id=event_id,
            at=at,
            name="scene",
            traceId=trace,
            sessionId=session,
            props={"user": text, "reply": "在", "purpose": "chat", "ok": True},
        )

    apply_event(conn, scene("s1", "2026-12-08T01:00:00+00:00", "猫砂怎么清理", "chat-1", "t-old"))
    apply_event(conn, scene("s2", "2026-12-08T03:00:00+00:00", " 猫砂怎么清理 ", "chat-1", "t-new"))
    apply_event(conn, scene("s3", "2026-12-08T02:00:00+00:00", "   ", "chat-1", "t-blank"))
    apply_event(conn, scene("s4", "2026-12-08T04:00:00+00:00", "今天上海天气怎么样", "eval:run", "t-eval"))
    conn.commit()
    rows = list_eval_candidates(conn)
    assert rows == [
        {"at": "2026-12-08T03:00:00+00:00", "traceId": "t-new", "text": "猫砂怎么清理"}
    ]


def test_eval_session_is_stored_but_not_counted(conn):
    apply_event(conn, event(sessionId="eval:run-1"))
    conn.commit()
    assert conn.execute("SELECT count(*) FROM events").fetchone()[0] == 1
    assert conn.execute("SELECT count(*) FROM device_days").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM daily").fetchone()[0] == 0


def test_bad_timestamp_is_rejected(conn):
    assert apply_event(conn, event(at="not-a-time")) == REJECTED
    assert conn.execute("SELECT count(*) FROM events").fetchone()[0] == 0


def test_retain_keeps_daily_counts(conn):
    cutoff = datetime.now(timezone.utc) - timedelta(days=180)
    old_at = cutoff.replace(day=1, hour=0, minute=0, second=0, microsecond=0) - timedelta(days=32)
    name = partition_name(old_at)
    apply_event(conn, event(id="old", at=old_at.isoformat()))
    conn.commit()
    assert conn.execute("SELECT to_regclass(%s)", (name,)).fetchone()[0] is not None
    conn.execute(
        "INSERT INTO alert_log (at, rule, subject, payload) VALUES (%s, 'crash_devices', '1.0.0', '{}'::jsonb)",
        (old_at,),
    )
    conn.commit()
    retain(conn, settings(event_retain_days=180, text_retain_days=30))
    assert conn.execute("SELECT to_regclass(%s)", (name,)).fetchone()[0] is None
    assert conn.execute("SELECT count(*) FROM events").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM alert_log").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM device_days").fetchone()[0] == 1
    assert conn.execute("SELECT count(*) FROM daily").fetchone()[0] == 1


def test_overview_and_trace_keep_eval_and_model_calls_apart(conn):
    apply_event(
        conn,
        event(
            id="span",
            name="span",
            props={"span": "turn", "seq": 1, "offsetMs": 0, "durationMs": 20, "ok": True, "n": 2},
        ),
    )
    apply_event(conn, event(id="model", props={**event()["props"], "ttftMs": 12}))
    apply_event(
        conn,
        event(
            id="eval-feature",
            sessionId="eval:1",
            deviceId="other",
            name="feature",
            props={"feature": "wake", "ok": True},
        ),
    )
    apply_event(conn, event(id="wake", name="feature", props={"feature": "wake", "ok": True}))
    conn.commit()
    data = overview(conn, date(2026, 12, 8), date(2026, 12, 8))
    assert data["dau"] == [{"day": "2026-12-08", "devices": 1}]
    assert data["features"] == [{"feature": "wake", "devices": 1}]
    latency = {row["span"]: row for row in data["latency"]}
    assert latency["turn"]["n"] == 1
    assert latency["turn"]["p50"] == 20
    assert latency["turn"]["p95"] == 20
    assert latency["first_sentence"]["n"] == 0
    assert latency["first_sentence"]["p50"] is None
    assert latency["first_sentence"]["p95"] is None
    detail = trace_detail(conn, "t1")
    assert [item["operation"] for item in detail["spans"]] == ["invoke_agent"]
    assert detail["spans"][0]["n"] == 2
    assert detail["sessionId"] == "s1"
    assert detail["models"][0]["ttftMs"] == 12
    assert "offsetMs" not in detail["models"][0]
    assert detail["tags"] == ["chat"]
    listed = list_traces(conn, "dev", "")
    assert listed[0]["ok"] is True
    assert listed[0]["tags"] == ["chat"]


def test_devices_list_sessions_and_skip_eval(conn):
    apply_event(conn, event(id="solo", name="app_start", deviceId="solo", traceId=None, sessionId=None, props={"voice": True}))
    apply_event(
        conn,
        event(
            id="wx",
            name="span",
            deviceId="dev",
            sessionId="wechat",
            traceId="tw",
            props={"span": "wechat_model", "seq": 1, "offsetMs": 0, "durationMs": 5, "ok": False},
        ),
    )
    apply_event(conn, event(id="ev", sessionId="eval:9", traceId="te"))
    conn.commit()
    devices = {row["deviceId"]: row for row in list_devices(conn)}
    assert devices["solo"]["sessions"] == []
    wechat = devices["dev"]["sessions"]
    assert [row["sessionId"] for row in wechat] == ["wechat"]
    assert wechat[0]["name"] == "微信"
    assert list_traces(conn, "dev", "", ["wechat"])[0]["traceId"] == "tw"


def test_crash_alert_sends_once(conn, monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    apply_event(conn, event(id="c1", name="app_crash", at=now, deviceId="a", props={"process": "main", "reason": "crashed"}))
    apply_event(conn, event(id="c2", name="app_crash", at=now, deviceId="b", props={"process": "main", "reason": "oom"}))
    conn.commit()
    sent = []

    class Response:
        def raise_for_status(self):
            return None

    def post(url, json, timeout):
        sent.append(json)
        return Response()

    monkeypatch.setattr("hoshimi.alerts.httpx.post", post)
    current = settings()
    dispatch(conn, current)
    dispatch(conn, current)
    assert len(sent) == 1
    assert sent[0]["rule"] == "crash_devices"
    assert sent[0]["appVersion"] == "1.0.0"
    assert conn.execute("SELECT count(*) FROM alert_log").fetchone()[0] == 1
    assert collect(conn, current)[0]["count"] == 2


def test_incidents_skip_eval(conn):
    apply_event(
        conn,
        event(id="crash", name="app_crash", props={"process": "main", "reason": "crashed", "stack": "x"}),
    )
    failed = event()["props"] | {"ok": False, "errorKind": "timeout"}
    apply_event(conn, event(id="fail", props=failed))
    apply_event(conn, event(id="eval-fail", sessionId="eval:1", deviceId="other", props=failed | {"errorKind": "http"}))
    conn.commit()
    data = incidents(conn, date(2026, 12, 8), date(2026, 12, 8))
    assert len(data["crashes"]) == 1
    assert data["crashes"][0]["reason"] == "crashed"
    assert data["crashes"][0]["stack"] == "x"
    assert [row["traceId"] for row in data["failures"]] == ["t1"]
    assert data["failures"][0]["errorKind"] == "timeout"


def test_logs_clip_preview_and_skip_eval(conn):
    user = "你" * 100
    output = "出" * 100
    apply_event(
        conn,
        event(id="scene-log", name="scene", props={"user": user, "reply": "在", "purpose": "chat", "ok": True}),
    )
    apply_event(
        conn,
        event(id="replay-log", name="replay", props={"kind": "tool", "tool": "search", "output": output, "args": "{}"}),
    )
    apply_event(
        conn,
        event(
            id="eval-scene",
            sessionId="eval:1",
            name="scene",
            props={"user": "评测", "reply": "不出现", "purpose": "chat", "ok": True},
        ),
    )
    conn.commit()
    rows = {row["kind"]: row for row in list_logs(conn, date(2026, 12, 8), date(2026, 12, 8))}
    assert set(rows) == {"scene", "tool"}
    assert rows["scene"]["preview"] == user[:80]
    assert rows["scene"]["traceId"] == "t1"
    assert rows["tool"]["preview"] == f"search {output[:80]}"
    assert len(rows["tool"]["preview"]) == len("search ") + 80


def test_alert_log_without_webhook(conn):
    now = datetime.now(timezone.utc).isoformat()
    apply_event(conn, event(id="c1", name="app_crash", at=now, deviceId="a", props={"process": "main", "reason": "crashed"}))
    apply_event(conn, event(id="c2", name="app_crash", at=now, deviceId="b", props={"process": "main", "reason": "oom"}))
    conn.commit()
    current = settings(webhook="")
    dispatch(conn, current)
    dispatch(conn, current)
    assert conn.execute("SELECT count(*) FROM alert_log").fetchone()[0] == 1


def test_settings_keep_only_differences(conn):
    base = settings()
    payload = public_settings(base)
    payload["crash_devices"] = 1
    save_settings(conn, base, payload)
    body = conn.execute("SELECT body FROM app_settings WHERE id = 1").fetchone()[0]
    assert body == {"crash_devices": 1}
    current = effective_settings(conn, base)
    assert current.crash_devices == 1
    assert current.fail_rate == base.fail_rate

    payload["webhook"] = ""
    save_settings(conn, base, payload)
    body = conn.execute("SELECT body FROM app_settings WHERE id = 1").fetchone()[0]
    assert body["webhook"] == ""
    assert "fail_rate" not in body
    assert effective_settings(conn, base).webhook == ""

    payload["fail_rate"] = 1.5
    with pytest.raises(ValueError):
        validate_settings(payload)


def _label_scene(conn, trace: str, text: str) -> None:
    apply_event(
        conn,
        event(
            id=f"scene-{trace}",
            name="scene",
            traceId=trace,
            sessionId="chat-1",
            props={"user": text, "reply": "在", "purpose": "chat", "ok": True},
        ),
    )
    conn.commit()


def test_eval_label_saves_turn_and_kb(conn):
    _label_scene(conn, "trace-1", "猫砂怎么清理")
    saved = create_label(
        conn,
        {
            "traceId": "trace-1",
            "kind": "turn",
            "text": "猫砂怎么清理",
            "corpus": "none",
            "expect": {"knowledgeDetail": "无相关文档"},
        },
    )
    assert saved["id"] == "turn-trace-1"
    kb = create_label(
        conn,
        {
            "traceId": "trace-1",
            "kind": "kb",
            "text": "猫砂怎么清理",
            "docTitle": "养猫手册",
            "docText": "猫砂需要每天清理。",
            "expect": {"expectDocTitle": "养猫手册"},
        },
    )
    assert kb["id"] == "kb-trace-1"
    assert [item["kind"] for item in list_labels(conn)] == ["turn", "kb"]


def test_eval_label_rejects_duplicate_and_rewritten_text(conn):
    _label_scene(conn, "trace-1", "猫砂怎么清理")
    body = {
        "traceId": "trace-1",
        "kind": "turn",
        "text": "猫砂怎么清理",
        "corpus": "none",
        "expect": {"memoryEmpty": True},
    }
    create_label(conn, body)
    with pytest.raises(LabelRejected) as duplicated:
        create_label(conn, body)
    assert duplicated.value.status == 409
    with pytest.raises(LabelRejected) as rewritten:
        create_label(conn, {**body, "kind": "kb", "text": "改过的句子", "expect": {"expectEmpty": True}})
    assert rewritten.value.status == 400


def test_eval_label_delete(conn):
    _label_scene(conn, "trace-1", "猫砂怎么清理")
    create_label(
        conn,
        {
            "traceId": "trace-1",
            "kind": "kb",
            "text": "猫砂怎么清理",
            "expect": {"expectEmpty": True},
        },
    )
    assert delete_label(conn, "kb-trace-1") is True
    assert list_labels(conn) == []
