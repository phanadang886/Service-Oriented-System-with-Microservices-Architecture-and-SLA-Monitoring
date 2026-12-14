"""Locust scenario for the MedBooking SLO load test.

Run it with the phase runner so the three phases from README §7.1 are kept:

    python load/pool.py --users 200
    python load/run_phases.py --users 200

Starting Locust by hand (locust -f load/locustfile.py) also works, but the
phases then have to be driven from the web UI.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from locust import HttpUser, between, task

from load.accounts import account_for

POOL_PATH = Path(os.getenv("LOAD_POOL", Path(__file__).with_name(".pool.json")))


def read_pool() -> dict:
    if not POOL_PATH.exists():
        raise RuntimeError(f"Load data set missing: run python load/pool.py first ({POOL_PATH})")
    return json.loads(POOL_PATH.read_text(encoding="utf-8"))


POOL = read_pool()
SHARED_SLOT = os.getenv("LOAD_SHARED_SLOT_ID", "")
_lock = threading.Lock()
_account_lock = threading.Lock()
_account_index = 0


def next_account() -> dict:
    """Hand each spawned user its own account instead of a random one."""
    global _account_index
    with _account_lock:
        index = _account_index
        _account_index += 1
    return account_for(index, POOL["users"], strict=True)
# One slot may hold only one CONFIRMED appointment, so the shared-slot test
# must hand out the same slot id to every user without any client-side guard.


class PatientUser(HttpUser):
    """A patient browsing doctors, booking and cancelling its own slots.

    Reads dominate the traffic mix. The write path books one of the user's own
    fresh slots, then cancels it, so the next booking is a real insert again
    instead of a 409 on a slot this user already owns.
    """

    wait_time = between(0.2, 1.0)
    token: str | None = None
    account: dict | None = None

    def on_start(self) -> None:
        account = next_account()
        self.account = account
        self._free = list(account["slots"])
        response = self.client.post(
            "/api/auth/login",
            json={"email": account["email"], "password": account["password"]},
            name="/api/auth/login",
        )
        if response.status_code == 200:
            self.token = response.json()["access_token"]
            self.client.headers.update({"Authorization": f"Bearer {self.token}"})

    def _next_slot(self) -> str:
        with _lock:
            if not self._free:
                self._free = list(self.account["slots"])
            return self._free.pop(0)

    @task(6)
    def list_doctors(self) -> None:
        self.client.get("/api/catalog/doctors?limit=20", name="/api/catalog/doctors")

    @task(3)
    def read_slots(self) -> None:
        self.client.get(
            f"/api/catalog/doctors/{self.account['doctor_id']}/slots?limit=50",
            name="/api/catalog/doctors/[id]/slots",
        )

    @task(2)
    def read_my_appointments(self) -> None:
        self.client.get("/api/booking/appointments/my?limit=20", name="/api/booking/appointments/my")

    @task(2)
    def book_and_cancel(self) -> None:
        slot_id = SHARED_SLOT or self._next_slot()
        response = self.client.post(
            "/api/booking/appointments",
            json={"doctor_id": self.account["doctor_id"], "slot_id": slot_id, "note": "Locust"},
            name="/api/booking/appointments",
        )
        if response.status_code == 201 and not SHARED_SLOT:
            appointment = response.json()["id"]
            self.client.patch(
                f"/api/booking/appointments/{appointment}/cancel",
                json={"reason": "Locust cleanup"},
                name="/api/booking/appointments/[id]/cancel",
            )

    @task(1)
    def read_me(self) -> None:
        self.client.get("/api/auth/me", name="/api/auth/me")
