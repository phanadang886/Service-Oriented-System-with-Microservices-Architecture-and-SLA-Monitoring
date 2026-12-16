"""Verdict for the 50-client one-slot experiment.

Up to three clients may get 201; every other client must get 409 SLOT_FULL and
PostgreSQL must hold exactly three CONFIRMED rows. Anything else -- a timeout,
a 503 from a slow dependency, a different 409 code -- means the experiment
measured something else, so it fails instead of being reported as contention.
"""
from __future__ import annotations

ACCEPTED = 201
CONFLICT = 409
CONFLICT_CODE = "SLOT_FULL"
CAPACITY = 3


def evaluate(
    replies: list[tuple[int, str | None]],
    confirmed: int,
    expected_users: int,
    capacity: int = CAPACITY,
) -> tuple[bool, str]:
    if len(replies) != expected_users:
        return False, f"expected {expected_users} replies, got {len(replies)}"
    accepted = [status for status, _ in replies if status == ACCEPTED]
    if len(accepted) != capacity:
        return False, f"expected exactly {capacity} 201, got {len(accepted)}"
    unexpected = [
        (status, code) for status, code in replies
        if status != ACCEPTED and (status != CONFLICT or code != CONFLICT_CODE)
    ]
    if unexpected:
        status, code = unexpected[0]
        return False, f"{len(unexpected)} replies were not {CONFLICT} {CONFLICT_CODE}: first {status} {code}"
    if confirmed != capacity:
        return False, f"database holds {confirmed} confirmed bookings, expected {capacity}"
    return True, f"{capacity} accepted, {expected_users - capacity} {CONFLICT_CODE}, {capacity} confirmed rows"