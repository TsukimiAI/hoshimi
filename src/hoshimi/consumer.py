import json
import logging
import time
from typing import Any, Protocol

import psycopg
from kafka import KafkaConsumer, KafkaProducer
from kafka.errors import KafkaError

from hoshimi.config import Settings
from hoshimi.store import REJECTED, apply_event

logger = logging.getLogger("hoshimi.consumer")


class Retry(Exception):
    pass


class DeadLetter(Protocol):
    def send(self, body: dict[str, Any]) -> None: ...


def decode(raw: bytes | None) -> dict | None:
    if not raw:
        return None
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(event, dict) or not isinstance(event.get("id"), str):
        return None
    return event


def failure_kind(error: BaseException) -> str:
    if isinstance(error, (KeyError, TypeError, ValueError, UnicodeError)):
        return "message"
    if isinstance(error, (psycopg.errors.DataError, psycopg.errors.NotNullViolation, psycopg.errors.UniqueViolation)):
        return "message"
    if isinstance(error, psycopg.errors.CheckViolation) and "no partition" not in str(error).lower():
        return "message"
    return "transient"


def bump(attempts: dict[tuple[int, int], int], partition: int, offset: int, limit: int) -> str:
    key = (partition, offset)
    attempts[key] = attempts.get(key, 0) + 1
    if attempts[key] >= limit:
        attempts.pop(key, None)
        return "dlq"
    return "retry"


def rewind_points(pending: dict[int, list[tuple[int, bool]]]) -> dict[int, int]:
    seeks: dict[int, int] = {}
    for partition, items in pending.items():
        for offset, done in items:
            if not done:
                seeks[partition] = offset
                break
    return seeks


def dead_letter_body(message, reason: str, error: BaseException | None = None) -> dict[str, Any]:
    raw = message.value
    if isinstance(raw, bytes):
        text: str | None = raw.decode("utf-8", "replace")
    else:
        text = raw
    body: dict[str, Any] = {
        "reason": reason,
        "topic": message.topic,
        "partition": message.partition,
        "offset": message.offset,
        "value": text,
    }
    if error is not None:
        body["error"] = type(error).__name__
    return body


class KafkaDeadLetter:
    def __init__(self, settings: Settings) -> None:
        self._topic = f"{settings.kafka_topic}.dlq"
        self._producer = KafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap.split(","),
            acks="all",
            retries=3,
            value_serializer=lambda value: json.dumps(value, separators=(",", ":")).encode(),
        )

    def send(self, body: dict[str, Any]) -> None:
        future = self._producer.send(self._topic, value=body)
        self._producer.flush(timeout=15)
        future.get(timeout=15)

    def close(self) -> None:
        self._producer.close()


def consume_once(consumer: KafkaConsumer, conn, dlq: DeadLetter, attempts: dict[tuple[int, int], int], limit: int) -> None:
    records = consumer.poll(timeout_ms=1000)
    if not records:
        return
    try:
        rejected = _batch(conn, records)
    except Exception:
        conn.rollback()
        _individually(consumer, conn, dlq, records, attempts, limit)
        return
    if not _publish(dlq, rejected, "rejected"):
        _seek(consumer, _pending(records, rejected))
        raise Retry()
    consumer.commit()


def _batch(conn, records) -> list:
    rejected = []
    with conn.transaction():
        for messages in records.values():
            for message in messages:
                if _apply(conn, message) == REJECTED:
                    rejected.append(message)
    return rejected


def _apply(conn, message) -> str:
    event = decode(message.value)
    if event is None:
        return REJECTED
    return apply_event(conn, event)


def _individually(consumer, conn, dlq: DeadLetter, records, attempts, limit: int) -> None:
    pending = {tp: [(message.offset, False) for message in messages] for tp, messages in records.items()}
    for tp, messages in records.items():
        for message in messages:
            try:
                outcome = _apply(conn, message)
                if outcome == REJECTED and not _publish(dlq, [message], "rejected"):
                    _seek(consumer, pending)
                    raise Retry()
            except Retry:
                raise
            except Exception as error:
                if failure_kind(error) != "message":
                    _seek(consumer, pending)
                    raise
                if bump(attempts, message.partition, message.offset, limit) == "retry":
                    _seek(consumer, pending)
                    raise Retry() from error
                if not _publish(dlq, [message], "message", error):
                    _seek(consumer, pending)
                    raise Retry() from error
            _mark(pending, tp, message.offset)
    consumer.commit()


def _publish(dlq: DeadLetter, messages, reason: str, error: BaseException | None = None) -> bool:
    try:
        for message in messages:
            dlq.send(dead_letter_body(message, reason, error))
        return True
    except (KafkaError, OSError, TimeoutError, RuntimeError):
        logger.exception("死信发送失败")
        return False


def _pending(records, rejected) -> dict:
    rejected_ids = {(message.partition, message.offset) for message in rejected}
    return {
        tp: [(message.offset, (message.partition, message.offset) not in rejected_ids) for message in messages]
        for tp, messages in records.items()
    }


def _mark(pending, tp, offset: int) -> None:
    pending[tp] = [(item_offset, True if item_offset == offset else done) for item_offset, done in pending[tp]]


def _seek(consumer, pending) -> None:
    points = rewind_points({tp.partition: items for tp, items in pending.items()})
    for tp in pending:
        offset = points.get(tp.partition)
        if offset is not None:
            consumer.seek(tp, offset)


def run_consumer(settings: Settings, database_url: str, stop) -> None:
    from hoshimi.db import connect

    consumer = KafkaConsumer(
        settings.kafka_topic,
        bootstrap_servers=settings.kafka_bootstrap.split(","),
        group_id=settings.consumer_group,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    dlq = KafkaDeadLetter(settings)
    attempts: dict[tuple[int, int], int] = {}
    conn = connect(database_url)
    try:
        while not stop.is_set():
            try:
                consume_once(consumer, conn, dlq, attempts, settings.dlq_attempts)
            except Retry:
                time.sleep(1)
            except Exception:
                logger.exception("消费连接中断")
                time.sleep(1)
                conn.close()
                conn = connect(database_url)
    finally:
        consumer.close()
        dlq.close()
        conn.close()
