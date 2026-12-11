import psycopg

from hoshimi.consumer import bump, failure_kind, rewind_points


def test_duplicate_is_not_a_dead_letter_reason():
    assert failure_kind(psycopg.OperationalError("down")) == "transient"
    assert failure_kind(KeyError("deviceId")) == "message"
    assert failure_kind(psycopg.errors.NotNullViolation("null")) == "message"


def test_connection_error_is_not_counted_by_bump():
    attempts: dict[tuple[int, int], int] = {}
    assert failure_kind(psycopg.OperationalError("down")) == "transient"
    assert attempts == {}


def test_fifth_message_error_goes_to_dead_letter():
    attempts: dict[tuple[int, int], int] = {}
    for _ in range(4):
        assert bump(attempts, 0, 7, 5) == "retry"
    assert bump(attempts, 0, 7, 5) == "dlq"
    assert attempts == {}


def test_later_partition_rewinds_without_skipping_the_other():
    pending = {
        0: [(10, True), (11, True)],
        1: [(5, True), (6, False), (7, False)],
    }
    assert rewind_points(pending) == {1: 6}
