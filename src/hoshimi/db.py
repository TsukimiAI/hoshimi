from pathlib import Path

import psycopg
from psycopg_pool import ConnectionPool

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(database_url: str) -> psycopg.Connection:
    return psycopg.connect(database_url)


def apply_schema(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA_PATH.read_text())
    conn.commit()


def pool(database_url: str) -> ConnectionPool:
    return ConnectionPool(database_url, min_size=1, max_size=4, open=True)
