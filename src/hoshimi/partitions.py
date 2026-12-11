from datetime import datetime, timedelta, timezone

import psycopg
from psycopg import sql

LIST_PARTITIONS = """
SELECT child.relname
FROM pg_inherits
JOIN pg_class child ON child.oid = pg_inherits.inhrelid
WHERE pg_inherits.inhparent = 'events'::regclass
"""


def month_bounds(at: datetime) -> tuple[datetime, datetime]:
    utc = at.astimezone(timezone.utc)
    start = datetime(utc.year, utc.month, 1, tzinfo=timezone.utc)
    if utc.month == 12:
        end = datetime(utc.year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        end = datetime(utc.year, utc.month + 1, 1, tzinfo=timezone.utc)
    return start, end


def partition_name(at: datetime) -> str:
    start, _end = month_bounds(at)
    return f"events_{start.year:04d}{start.month:02d}"


def ensure_month(conn, at: datetime) -> None:
    start, end = month_bounds(at)
    name = partition_name(at)
    try:
        with conn.transaction():
            conn.execute(
                sql.SQL("CREATE TABLE IF NOT EXISTS {} PARTITION OF events FOR VALUES FROM ({}) TO ({})").format(
                    sql.Identifier(name),
                    sql.Literal(start),
                    sql.Literal(end),
                )
            )
    except psycopg.errors.DuplicateTable:
        pass


def ensure_window(conn, retain_days: int, now: datetime | None = None) -> None:
    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(days=retain_days)
    cursor, _end = month_bounds(cutoff)
    _start, final = month_bounds(current)
    while cursor <= final:
        ensure_month(conn, cursor)
        cursor = month_bounds(cursor)[1]


def drop_expired(conn, retain_days: int, now: datetime | None = None) -> None:
    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(days=retain_days)
    for (name,) in conn.execute(LIST_PARTITIONS).fetchall():
        parsed = _month_name(name)
        if parsed is None:
            continue
        if month_bounds(parsed)[1] < cutoff:
            conn.execute(sql.SQL("DROP TABLE {}").format(sql.Identifier(name)))


def _month_name(name: str) -> datetime | None:
    token = name.removeprefix("events_")
    if name == token or len(token) != 6 or not token.isdigit():
        return None
    year, month = int(token[:4]), int(token[4:])
    if month < 1 or month > 12:
        return None
    return datetime(year, month, 1, tzinfo=timezone.utc)
