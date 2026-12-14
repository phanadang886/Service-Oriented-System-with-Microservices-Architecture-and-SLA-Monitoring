"""Checks the verdict for the 50-client one-slot experiment.

The experiment only passes when the system accepted exactly one booking and
rejected every other client with SLOT_TAKEN. A timeout, a 503, or a second
201 must fail the run instead of being counted as contention.
"""
from load.contention import evaluate


def replies(accepted=1, rejected=49, code='SLOT_TAKEN', status=409, extra=()):
    return [(201, None) for _ in range(accepted)] + [(status, code) for _ in range(rejected)] + list(extra)


def test_one_accept_and_forty_nine_slot_taken_passes():
    ok, message = evaluate(replies(), confirmed=1, expected_users=50)
    assert ok, message


def test_a_second_accepted_booking_fails_the_run():
    ok, message = evaluate(replies(accepted=2, rejected=48), confirmed=2, expected_users=50)
    assert not ok
    assert '201' in message


def test_server_error_is_not_counted_as_contention():
    ok, message = evaluate(replies(rejected=48, extra=[(503, 'DEPENDENCY_UNAVAILABLE')]), confirmed=1, expected_users=50)
    assert not ok
    assert '503' in message


def test_wrong_409_code_fails_the_run():
    ok, message = evaluate(replies(rejected=49, code='SLOT_EXPIRED'), confirmed=0, expected_users=50)
    assert not ok
    assert 'SLOT_EXPIRED' in message


def test_database_must_hold_exactly_one_confirmed_row():
    ok, message = evaluate(replies(), confirmed=2, expected_users=50)
    assert not ok
    assert 'database' in message.lower()


def test_missing_replies_fail_the_run():
    ok, message = evaluate(replies(rejected=48), confirmed=1, expected_users=50)
    assert not ok
    assert '50' in message
