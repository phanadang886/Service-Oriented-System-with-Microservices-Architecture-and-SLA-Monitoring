"""Verdict for the 50-client one-slot experiment.

Only one client may get 201; every other client must get 409 SLOT_TAKEN and
PostgreSQL must hold exactly one CONFIRMED row. Anything else -- a timeout,
a 503 from a slow dependency, a different 409 code -- means the experiment
measured something else, so it fails instead of being reported as
contention.
"""
from __future__ import annotations

ACCEPTED = 201
CONFLICT = 409
CONFLICT_CODE = "SLOT_TAKEN"


def evaluate(
    replies: list[tuple[int, str | None]],
    confirmed: int,
    expected_users: int,
) -> tuple[bool, str]:
    if len(replies) != expected_users:
        return False, f"expected {expected_users} replies, got {len(replies)}"
    accepted = [status for status, _ in replies if status == ACCEPTED]
    if accepted != [ACCEPTED]:
        return False, f"expected exactly one 201, got {len(accepted)}"
    unexpected = [
        (status, code) for status, code in replies
        if status != ACCEPTED and (status != CONFLICT or code != CONFLICT_CODE)
    ]
    if unexpected:
        status, code = unexpected[0]
        return False, f"{len(unexpected)} replies were not {CONFLICT} {CONFLICT_CODE}: first {status} {code}"
    if confirmed != 1:
        return False, f"database holds {confirmed} confirmed bookings, expected 1"
    return True, f"1 accepted, {expected_users - 1} {CONFLICT_CODE}, 1 confirmed row"
