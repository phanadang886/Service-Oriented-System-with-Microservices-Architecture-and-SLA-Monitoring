"""Week 4 task 59: 50 clients book the same slot at once.

Everything runs through the gateway, so the check covers Nginx, Booking and
the per-slot transaction lock together. Pass condition: three HTTP 201, 47 HTTP
409 SLOT_FULL, and exactly three CONFIRMED rows for the slot in booking_db.

    python scripts/check_slot_contention.py --users 50
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from load.contention import CAPACITY, evaluate


def dsn(port: str | None) -> str:
    password = os.environ["POSTGRES_PASSWORD"]
    host = os.getenv("POSTGRES_HOST_OVERRIDE", "127.0.0.1")
    port = port or os.getenv("POSTGRES_PORT", "5432").split(":")[-1]
    return f"postgresql://app:{password}@{host}:{port}/booking_db"


def count_confirmed(port: str | None, slot_id: str) -> int:
    with psycopg.connect(dsn(port)) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT count(*) FROM appointments WHERE slot_id = %s AND status = 'CONFIRMED'",
                (slot_id,),
            )
            return cursor.fetchone()[0]


def pick_free_slot(port: str | None, candidates: list[str]) -> str:
    """Return the first candidate with free capacity.

    A previous run leaves its three confirmed bookings in place as evidence,
    so a rerun must skip a full slot and report a failure for the wrong reason.
    """
    with psycopg.connect(dsn(port)) as connection:
        with connection.cursor() as cursor:
            for slot_id in candidates:
                cursor.execute(
                    "SELECT count(*) FROM appointments WHERE slot_id = %s AND status = 'CONFIRMED'",
                    (slot_id,),
                )
                if cursor.fetchone()[0] < CAPACITY:
                    return slot_id
    raise RuntimeError("every candidate slot is already at capacity")


async def login_all(http: httpx.AsyncClient, users: list[dict]) -> list[dict[str, str]]:
    """Log in one account at a time.

    Login is test setup, not the experiment. The demo Auth pool (10 + 20
    overflow) cannot serve 50 simultaneous logins, and a failed setup would
    be reported as a Booking failure. Contention is measured only on the
    appointment request below.
    """
    headers = []
    for user in users:
        reply = await http.post(
            "/api/auth/login", json={"email": user["email"], "password": user["password"]},
        )
        reply.raise_for_status()
        headers.append({"Authorization": f"Bearer {reply.json()['access_token']}"})
    return headers


async def run(args: argparse.Namespace) -> int:
    pool = json.loads(Path(args.pool).read_text(encoding="utf-8"))
    users = pool["users"][: args.users]
    if len(users) < args.users:
        print(f"pool has {len(users)} users, need {args.users}", file=sys.stderr)
        return 2
    doctor_id = None
    slot_id = None
    # Select one doctor that still has a free candidate after earlier tests.
    # Every request below uses that doctor's slot; mixing slots from other
    # doctors with one doctor would turn this into a SLOT_NOT_FOUND test.
    for user in users:
        try:
            slot_id = await asyncio.to_thread(pick_free_slot, args.db_port, list(user["slots"]))
            doctor_id = user["doctor_id"]
            break
        except RuntimeError:
            continue
    if not slot_id or not doctor_id:
        raise RuntimeError("every candidate slot is already at capacity")

    async with httpx.AsyncClient(base_url=args.gateway, timeout=args.timeout) as http:
        headers = await login_all(http, users)

        async def book(index: int, auth: dict[str, str]) -> tuple[int, str | None]:
            request_id = f"contention-{uuid4().hex[:12]}-{index}"
            try:
                reply = await http.post(
                    "/api/booking/appointments",
                    json={"doctor_id": doctor_id, "slot_id": slot_id, "note": "50-client contention"},
                    headers={**auth, "X-Request-ID": request_id},
                )
            except httpx.HTTPError as error:
                return 0, type(error).__name__
            if not reply.content:
                return reply.status_code, None
            try:
                payload = reply.json()
            except ValueError:
                # Gateways may return an HTML/plain-text 502/503. Keep it in
                # the result so the contention check reports the real failure
                # instead of crashing while parsing the body.
                return reply.status_code, f"non_json:{reply.text[:80]}"
            return reply.status_code, payload.get("code") if isinstance(payload, dict) else None

        replies = await asyncio.gather(*(book(index, auth) for index, auth in enumerate(headers)))

    confirmed = await asyncio.to_thread(count_confirmed, args.db_port, slot_id)

    ok, message = evaluate(list(replies), confirmed, args.users)
    print(json.dumps({
        "slot_id": slot_id, "doctor_id": doctor_id, "users": args.users,
        "accepted": sum(1 for status, _ in replies if status == 201),
        "rejected": sum(1 for status, _ in replies if status == 409),
        "status_counts": {str(status): sum(1 for value, _ in replies if value == status) for status in sorted({value for value, _ in replies})},
        "response_codes": {str(code): sum(1 for _, value in replies if value == code) for code in sorted({value for _, value in replies if value})},
        "confirmed_rows": confirmed, "pass": ok, "message": message,
    }, indent=2))
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="50 clients contend for one slot.")
    parser.add_argument("--pool", default=str(ROOT / "load" / ".pool-contention.json"))
    parser.add_argument("--gateway", default=os.getenv("LOAD_BASE_URL", "http://127.0.0.1:18080"))
    parser.add_argument("--db-port", default=os.getenv("POSTGRES_PORT"))
    parser.add_argument("--users", type=int, default=50)
    parser.add_argument("--timeout", type=float, default=30.0)
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
