"""Checks the verdict for the 50-client one-slot capacity experiment.

The experiment only passes when the system accepted exactly three bookings and
rejected every other client with SLOT_FULL. A timeout, a 503, or a fourth 201
must fail the run instead of being counted as correct capacity handling.
"""
from load.contention import evaluate


def replies(accepted=3, rejected=47, code='SLOT_FULL', status=409, extra=()):
    return [(201, None) for _ in range(accepted)] + [(status, code) for _ in range(rejected)] + list(extra)


def test_three_accepts_and_forty_seven_slot_full_passes():
    ok, message = evaluate(replies(), confirmed=3, expected_users=50)
    assert ok, message


def test_a_fourth_accepted_booking_fails_the_run():
    ok, message = evaluate(replies(accepted=4, rejected=46), confirmed=4, expected_users=50)
    assert not ok
    assert '201' in message


def test_server_error_is_not_counted_as_capacity_handling():
    ok, message = evaluate(replies(rejected=46, extra=[(503, 'DEPENDENCY_UNAVAILABLE')]), confirmed=3, expected_users=50)
    assert not ok
    assert '503' in message


def test_wrong_409_code_fails_the_run():
    ok, message = evaluate(replies(rejected=47, code='SLOT_EXPIRED'), confirmed=0, expected_users=50)
    assert not ok
    assert 'SLOT_EXPIRED' in message


def test_database_must_hold_exactly_three_confirmed_rows():
    ok, message = evaluate(replies(), confirmed=2, expected_users=50)
    assert not ok
    assert 'database' in message.lower()


def test_missing_replies_fail_the_run():
    ok, message = evaluate(replies(rejected=46), confirmed=3, expected_users=50)
    assert not ok
    assert '50' in message