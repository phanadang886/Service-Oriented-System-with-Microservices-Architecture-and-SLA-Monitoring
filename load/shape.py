"""Three-phase Locust load profile.

The README (§7.1) requires three phases, because a single ramp only shows
the cold-start slope, not the steady limit:

1. ramp from 1 user up to the base load,
2. hold the base load for five minutes,
3. ramp again towards the peak to find where the SLO breaks.

This module keeps the arithmetic out of ``locustfile.py`` so it can be tested
without starting a load test.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

HOLD_SPAWN_RATE = 5.0


@dataclass(frozen=True)
class PhaseConfig:
    base_users: int = 50
    peak_users: int = 200
    ramp_seconds: int = 120
    hold_seconds: int = 300
    ramp2_seconds: int = 180

    @classmethod
    def from_env(cls) -> "PhaseConfig":
        return cls(
            base_users=int(os.getenv("LOAD_BASE_USERS", "50")),
            peak_users=int(os.getenv("LOAD_PEAK_USERS", "200")),
            ramp_seconds=int(os.getenv("LOAD_RAMP_SECONDS", "120")),
            hold_seconds=int(os.getenv("LOAD_HOLD_SECONDS", "300")),
            ramp2_seconds=int(os.getenv("LOAD_RAMP2_SECONDS", "180")),
        )

    @property
    def total_seconds(self) -> int:
        return self.ramp_seconds + self.hold_seconds + self.ramp2_seconds


def target_at(elapsed: float, config: PhaseConfig) -> tuple[int, float] | None:
    """Return ``(users, spawn_rate)`` for a second of the run, or None to stop.

    ``elapsed`` is seconds since the load generator started. Users never
    decrease, so the profile can be replayed sequentially by a runner that
    only raises the user count.
    """
    ramp1_end = config.ramp_seconds
    hold_end = ramp1_end + config.hold_seconds
    stop_at = hold_end + config.ramp2_seconds

    if elapsed > stop_at:
        return None
    if elapsed < ramp1_end:
        # 1 user at t=0 so the first sample is never an empty run.
        users = 1 + (config.base_users - 1) * elapsed / max(1, ramp1_end)
        return int(users), max(1.0, (config.base_users - 1) / max(1, ramp1_end))
    if elapsed < hold_end:
        return config.base_users, HOLD_SPAWN_RATE
    users = config.base_users + (config.peak_users - config.base_users) * (
        elapsed - hold_end
    ) / max(1, config.ramp2_seconds)
    return int(users), max(1.0, (config.peak_users - config.base_users) / max(1, config.ramp2_seconds))
