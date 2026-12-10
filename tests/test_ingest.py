from fastapi.testclient import TestClient

from hoshimi.config import Settings
from hoshimi.ingest import create_app
from tests.test_store import event, settings


class MemoryProducer:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.sent = []

    def send_all(self, events) -> None:
        if self.fail:
            raise RuntimeError("down")
        self.sent.extend(events)


def client(producer: MemoryProducer, current: Settings | None = None) -> TestClient:
    return TestClient(create_app(current or settings(), producer))


def test_rejects_wrong_token_and_accepts_ingest_token():
    producer = MemoryProducer()
    api = client(producer)
    body = {"events": [event()]}
    assert api.post("/", json=body, headers={"X-Hoshi-Telemetry-Token": "wrong-token"}).status_code == 401
    assert api.post("/", json=body, headers={"X-Hoshi-Telemetry-Token": "ingest-token"}).status_code == 204
    assert producer.sent[0]["id"] == "e1"


def test_kafka_failure_is_not_success():
    api = client(MemoryProducer(fail=True))
    response = api.post("/", json={"events": [event()]}, headers={"X-Hoshi-Telemetry-Token": "ingest-token"})
    assert response.status_code == 503
