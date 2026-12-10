import json
import logging
import time

from kafka import KafkaConsumer

from hoshimi.config import Settings
from hoshimi.store import apply_event

logger = logging.getLogger("hoshimi.consumer")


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


def consume_once(consumer: KafkaConsumer, conn) -> None:
    records = consumer.poll(timeout_ms=1000)
    if not records:
        return
    try:
        with conn.transaction():
            for messages in records.values():
                for message in messages:
                    event = decode(message.value)
                    if event is None:
                        logger.warning("跳过无法解析的消息")
                        continue
                    apply_event(conn, event)
        consumer.commit()
    except Exception:
        for partition, messages in records.items():
            if messages:
                consumer.seek(partition, messages[0].offset)
        raise


def run_consumer(settings: Settings, database_url: str, stop) -> None:
    from hoshimi.db import connect

    consumer = KafkaConsumer(
        settings.kafka_topic,
        bootstrap_servers=settings.kafka_bootstrap.split(","),
        group_id=settings.consumer_group,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    conn = connect(database_url)
    try:
        while not stop.is_set():
            try:
                consume_once(consumer, conn)
            except Exception:
                logger.exception("消费连接中断")
                time.sleep(1)
                conn.close()
                conn = connect(database_url)
    finally:
        consumer.close()
        conn.close()
