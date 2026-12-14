"""Assign pool accounts to running Locust users.

The data set in `load/.pool.json` gives every account its own slots. Two
users sharing one account therefore share its slots, and a booking rejected
with 409 stops meaning "another patient was faster". One account per user
keeps the measurement honest.
"""
from __future__ import annotations


def account_for(index: int, users: list[dict], strict: bool = False) -> dict:
    """Return the account for virtual user `index`."""
    if not users:
        raise ValueError("the load data set has no accounts; run load/pool.py first")
    if index < 0:
        raise ValueError("account index must not be negative")
    if strict and index >= len(users):
        raise ValueError(
            f"{len(users)} accounts cannot serve user index {index}; "
            "prepare the pool with at least as many accounts as virtual users",
        )
    return users[index % len(users)]
