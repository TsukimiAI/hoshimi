from pathlib import Path

import psycopg
from psycopg_pool import ConnectionPool

MIGRATIONS_DIR = Path(__file__).with_name("migrations")
SCHEMA_LOCK = 824612
MAINTAIN_LOCK = 824611


def connect(database_url: str) -> psycopg.Connection:
    return psycopg.connect(database_url)


def apply_schema(conn: psycopg.Connection) -> None:
    conn.execute("SELECT pg_advisory_lock(%s)", (SCHEMA_LOCK,))
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
              version int PRIMARY KEY,
              applied_at timestamptz NOT NULL DEFAULT now()
            )
            """
        )
        applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = int(path.name.split("_", 1)[0])
            if version in applied:
                continue
            conn.execute(path.read_text())
            conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.rollback()
        conn.execute("SELECT pg_advisory_unlock(%s)", (SCHEMA_LOCK,))
        conn.commit()


def pool(database_url: str) -> ConnectionPool:
    return ConnectionPool(database_url, min_size=1, max_size=4, open=True)
