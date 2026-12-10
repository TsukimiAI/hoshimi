import logging
import threading

import uvicorn

from hoshimi.alerts import dispatch, retain
from hoshimi.config import load_settings
from hoshimi.consumer import run_consumer
from hoshimi.db import apply_schema, connect, pool
from hoshimi.queries import create_query_app
from hoshimi.runtime_settings import effective_settings

logger = logging.getLogger("hoshimi.worker")


def _maintain(database_url: str, settings, stop: threading.Event) -> None:
    while not stop.wait(60):
        try:
            with connect(database_url) as conn:
                current = effective_settings(conn, settings)
                retain(conn, current)
                dispatch(conn, current)
        except Exception:
            logger.exception("清理或告警失败")


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    with connect(settings.database_url) as conn:
        apply_schema(conn)
    stop = threading.Event()
    threads = [
        threading.Thread(target=run_consumer, args=(settings, settings.database_url, stop), daemon=True),
        threading.Thread(target=_maintain, args=(settings.database_url, settings, stop), daemon=True),
    ]
    for thread in threads:
        thread.start()
    connections = pool(settings.database_url)
    try:
        uvicorn.run(
            create_query_app(connections, settings),
            host="127.0.0.1",
            port=settings.worker_port,
        )
    finally:
        stop.set()
        connections.close()
