import os
from dataclasses import dataclass


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"{name} 为空，进程不启动")
    return value


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return int(raw)


def _float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return float(raw)


@dataclass(frozen=True)
class Settings:
    telemetry_token: str
    query_token: str
    kafka_bootstrap: str
    database_url: str
    kafka_topic: str
    kafka_partitions: int
    consumer_group: str
    dlq_attempts: int
    webhook: str
    event_retain_days: int
    text_retain_days: int
    crash_devices: int
    fail_rate: float
    min_samples: int
    turn_p95_ms: float
    first_sentence_p95_ms: float
    token_limit: float
    tool_streak: int
    empty_rate: float
    silence_seconds: int
    ingest_port: int
    worker_host: str
    worker_port: int


def load_settings() -> Settings:
    return Settings(
        telemetry_token=_required("HOSHIMI_TELEMETRY_TOKEN"),
        query_token=os.environ.get("HOSHIMI_QUERY_TOKEN", "").strip() or _required("HOSHIMI_TELEMETRY_TOKEN"),
        kafka_bootstrap=os.environ.get("HOSHIMI_KAFKA_BOOTSTRAP", "localhost:9092").strip(),
        database_url=os.environ.get(
            "HOSHIMI_DATABASE_URL",
            "postgresql://hoshimi:hoshimi@localhost:5433/hoshimi",
        ).strip(),
        kafka_topic=os.environ.get("HOSHIMI_KAFKA_TOPIC", "hoshi.telemetry").strip(),
        kafka_partitions=_int("HOSHIMI_KAFKA_PARTITIONS", 3),
        consumer_group=os.environ.get("HOSHIMI_CONSUMER_GROUP", "hoshimi").strip(),
        dlq_attempts=_int("HOSHIMI_DLQ_ATTEMPTS", 5),
        webhook=os.environ.get("HOSHIMI_WEBHOOK", "").strip(),
        event_retain_days=_int("HOSHIMI_EVENT_RETAIN_DAYS", 180),
        text_retain_days=_int("HOSHIMI_TEXT_RETAIN_DAYS", 30),
        crash_devices=_int("HOSHIMI_CRASH_DEVICES", 3),
        fail_rate=_float("HOSHIMI_FAIL_RATE", 0.5),
        min_samples=_int("HOSHIMI_MIN_SAMPLES", 5),
        turn_p95_ms=_float("HOSHIMI_TURN_P95_MS", 60_000),
        first_sentence_p95_ms=_float("HOSHIMI_FIRST_SENTENCE_P95_MS", 30_000),
        token_limit=_float("HOSHIMI_TOKEN_LIMIT", 100_000),
        tool_streak=_int("HOSHIMI_TOOL_STREAK", 5),
        empty_rate=_float("HOSHIMI_EMPTY_RATE", 0.8),
        silence_seconds=_int("HOSHIMI_SILENCE_SECONDS", 3600),
        ingest_port=_int("HOSHIMI_INGEST_PORT", 8081),
        worker_host=os.environ.get("HOSHIMI_WORKER_HOST", "127.0.0.1").strip() or "127.0.0.1",
        worker_port=_int("HOSHIMI_WORKER_PORT", 8082),
    )


def ingest_authorized(header: str | None, settings: Settings) -> bool:
    return bool(header) and header == settings.telemetry_token
