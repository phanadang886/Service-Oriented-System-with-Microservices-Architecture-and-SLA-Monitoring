"""Build a fresh load-test data set: users, doctors and unused slots.

Every Locust run must start from the same data state (README §7.2), otherwise
the second run only sees "slot already taken" and cannot be compared with the
first. This module creates a new block of slots on dates that no earlier run
touched, then spreads them over the virtual users.

Run it before every measurement:

    python load/pool.py --users 200 --out load/.pool.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time as clock
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.demo_profile import demo_profile

load_dotenv(ROOT / ".env")

LOAD_PASSWORD = "LoadPass123!"
SLOT_TIMES = [time(h, m) for h in (8, 9, 10, 14, 15, 16) for m in (0, 30)]
DOCTOR_COUNT = 12
# Each virtual user gets several slots: it books one, cancels it, books the
# next. That keeps the write path real instead of turning every later request
# into a 409, which would measure nothing (README §7.2).
SLOTS_PER_USER = 4


def distribute(total_users: int, doctor_ids: list[str]) -> list[dict]:
    """Give every user its own doctor and its own slot index.

    Two users never share a slot, so a booking failure means the system
    failed, not that the test data ran out.
    """
    if not doctor_ids:
        raise ValueError("doctor_ids must not be empty")
    group_size = max(1, -(-total_users // len(doctor_ids)))
    plan = []
    for index in range(total_users):
        position = index % len(doctor_ids)
        rank = index // len(doctor_ids)
        plan.append({"doctor_id": doctor_ids[position], "slot_index": rank, "user_index": index})
    return plan


def slots_needed_per_doctor(total_users: int, doctor_count: int) -> int:
    return max(1, -(-total_users // doctor_count)) * SLOTS_PER_USER


def fresh_dates(conn: psycopg.Connection, doctor_ids: list[str], days: int) -> list[date]:
    """Return weekdays inside the Booking API's fourteen-day acceptance window.

    The old runner started after the latest row in ``time_slots``.  That made
    a rerun drift past the API's 14-day guard and turn every write into
    ``SLOT_OUT_OF_RANGE``.  A load pool is disposable, so reusing unoccupied
    slots inside the window is more useful than inventing invalid dates.
    """
    today = datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=7))).date()
    window_end = today + timedelta(days=14)
    # Do not use today's early-morning slots: by the time a run starts they
    # may already be in the past even though the date itself is in range.
    start = today + timedelta(days=1)
    dates: list[date] = []
    while start <= window_end and len(dates) < days:
        if start.weekday() < 5:
            dates.append(start)
        start += timedelta(days=1)
    if len(dates) < days:
        raise RuntimeError(
            f"only {len(dates)} weekdays remain in the 14-day Booking window; "
            f"requested {days}"
        )
    return dates


def create_slots(
    conn: psycopg.Connection,
    doctor_ids: list[str],
    days: list[date],
    per_doctor: int,
    blocked: set[str] | None = None,
) -> dict[str, list[str]]:
    """Insert weekday slots and return ``{doctor_id: [slot_id, ...]}``."""
    blocked = blocked or set()
    created: dict[str, list[str]] = {}
    with conn.cursor() as cur:
        for doctor_id in doctor_ids:
            ids: list[str] = []
            for day in days:
                for start in SLOT_TIMES:
                    if len(ids) >= per_doctor:
                        break
                    begin = datetime.combine(day, start, tzinfo=timezone.utc)
                    end = begin + timedelta(minutes=30)
                    cur.execute(
                        "SELECT id, is_available FROM time_slots "
                        "WHERE doctor_id = %s AND start_time = %s",
                        (doctor_id, begin),
                    )
                    existing = cur.fetchone()
                    if existing:
                        if existing[1] and str(existing[0]) not in blocked:
                            ids.append(str(existing[0]))
                        continue
                    cur.execute(
                        """
                        INSERT INTO time_slots (id, doctor_id, start_time, end_time, is_available, created_at)
                        VALUES (gen_random_uuid(), %s, %s, %s, TRUE, now())
                        RETURNING id
                        """,
                        (doctor_id, begin, end),
                    )
                    ids.append(str(cur.fetchone()[0]))
                if len(ids) >= per_doctor:
                    break
            if len(ids) < per_doctor:
                raise RuntimeError(
                    f"doctor {doctor_id} has only {len(ids)} free slots in the 14-day window; "
                    f"need {per_doctor}"
                )
            created[doctor_id] = ids
    return created


def api(base_url: str, method: str, path: str, body: dict | None = None, token: str | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(base_url.rstrip("/") + path, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            return json.loads(response.read() or b"{}")
    except HTTPError as error:
        payload = error.read().decode(errors="replace")
        raise RuntimeError(f"{method} {path} -> {error.code}: {payload[:200]}") from error


def register_with_backoff(base_url: str, body: dict, attempts: int = 8) -> None:
    """Create one account, waiting out the gateway rate limit.

    Nginx allows 50 requests/second per IP. Preparing 200 accounts in a tight
    loop trips that limit and returns HTML 503, which is not a data error.
    """
    for attempt in range(attempts):
        try:
            api(base_url, "POST", "/api/auth/register", body)
            return
        except RuntimeError as error:
            text = str(error)
            if "409" in text:
                return  # already registered by an earlier run
            if "503" not in text and "429" not in text:
                raise
            clock.sleep(1 + attempt)
    raise RuntimeError(f"register kept returning 503 for {body['email']}")


def ensure_users(base_url: str, count: int, prefix: str) -> list[dict]:
    """Register the load accounts once; later runs just log in again."""
    users = []
    for index in range(count):
        email = f"{prefix}{index:03d}@load.example.com"
        name = f"Load User {index:03d}"
        register_with_backoff(base_url, {
            "email": email, "password": LOAD_PASSWORD, "full_name": name, "role": "PATIENT",
        })
        session = api(base_url, "POST", "/api/auth/login", {"email": email, "password": LOAD_PASSWORD})
        if not session["user"]["profile_complete"]:
            api(base_url, "PUT", "/api/auth/me/profile", demo_profile(name), session["access_token"])
        users.append({"email": email, "password": LOAD_PASSWORD})
    return users


def build(base_url: str, users: int, prefix: str) -> dict:
    password = os.environ["POSTGRES_PASSWORD"]
    host = os.getenv("POSTGRES_HOST_OVERRIDE", "127.0.0.1")
    port = os.getenv("POSTGRES_PORT", "5432").split(":")[-1]
    catalog_url = f"postgresql://app:{password}@{host}:{port}/catalog_db"
    booking_url = f"postgresql://app:{password}@{host}:{port}/booking_db"
    with psycopg.connect(booking_url) as booking_conn:
        with booking_conn.cursor() as cur:
            cur.execute("SELECT slot_id FROM appointments WHERE status = 'CONFIRMED'")
            blocked = {str(row[0]) for row in cur.fetchall()}
    with psycopg.connect(catalog_url) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM doctors WHERE is_active ORDER BY id LIMIT %s", (DOCTOR_COUNT,))
            doctor_ids = [row[0] for row in cur.fetchall()]
        per_doctor = slots_needed_per_doctor(users, len(doctor_ids))
        days = fresh_dates(conn, doctor_ids, -(-per_doctor // len(SLOT_TIMES)))
        pool = create_slots(conn, doctor_ids, days, per_doctor, blocked=blocked)
        conn.commit()

    accounts = ensure_users(base_url, users, prefix)
    plan = distribute(users, doctor_ids)
    for account, item in zip(accounts, plan):
        account["doctor_id"] = item["doctor_id"]
        start = item["slot_index"] * SLOTS_PER_USER
        account["slots"] = pool[item["doctor_id"]][start:start + SLOTS_PER_USER]
        account["note"] = item["user_index"]
    return {"base_url": base_url, "dates": [d.isoformat() for d in days], "users": accounts}


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare users and fresh slots for a Locust run.")
    parser.add_argument("--users", type=int, default=int(os.getenv("LOAD_PEAK_USERS", "200")))
    parser.add_argument("--out", default=str(ROOT / "load" / ".pool.json"))
    parser.add_argument("--base-url", default=os.getenv("LOAD_BASE_URL", "http://127.0.0.1:8080"))
    parser.add_argument("--prefix", default="load")
    args = parser.parse_args()

    payload = build(args.base_url, args.users, args.prefix)
    Path(args.out).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"{len(payload['users'])} users, dates {payload['dates']}, wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
