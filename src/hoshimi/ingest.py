import json
import logging
from typing import Any, Protocol

import uvicorn
from fastapi import FastAPI, Request, Response
from kafka import KafkaProducer
from kafka.errors import KafkaError

from hoshimi.config import Settings, ingest_authorized, load_settings
from hoshimi.validate import parse_batch

logger = logging.getLogger("hoshimi.ingest")


class Producer(Protocol):
    def send_all(self, events: list[dict[str, Any]]) -> None: ...


class KafkaBatchProducer:
    def __init__(self, settings: Settings) -> None:
        self._topic = settings.kafka_topic
        self._producer = KafkaProducer(
            bootstrap_servers=settings.kafka_bootstrap.split(","),
            acks="all",
            retries=3,
            key_serializer=lambda key: key.encode(),
            value_serializer=lambda value: json.dumps(value, separators=(",", ":")).encode(),
        )

    def send_all(self, events: list[dict[str, Any]]) -> None:
        futures = [
            self._producer.send(self._topic, key=event["deviceId"], value=event) for event in events
        ]
        self._producer.flush(timeout=15)
        for future in futures:
            future.get(timeout=15)

    def close(self) -> None:
        self._producer.close()


def create_app(settings: Settings, producer: Producer) -> FastAPI:
    app = FastAPI()

    @app.post("/")
    async def ingest(request: Request) -> Response:
        if not ingest_authorized(request.headers.get("x-hoshi-telemetry-token"), settings):
            return Response(status_code=401)
        status, events = parse_batch(await request.body())
        if status != 200:
            return Response(status_code=status)
        if not events:
            return Response(status_code=204)
        try:
            producer.send_all(events)
        except (KafkaError, OSError, TimeoutError, RuntimeError):
            logger.exception("kafka 确认失败")
            return Response(status_code=503)
        logger.info("接收 %s 条", len(events))
        return Response(status_code=204)

    @app.get("/health")
    async def health() -> Response:
        return Response(status_code=204)

    return app


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    producer = KafkaBatchProducer(settings)
    uvicorn.run(create_app(settings, producer), host="0.0.0.0", port=settings.ingest_port)
