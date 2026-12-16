"""Run 50 simultaneous periodic bookings for one start time.

The periodic endpoint chooses among all eligible general-practice doctors for
the requested start time. With six seeded periodic doctors, the expected
result is six HTTP 201 responses and 44 HTTP 409 PERIODIC_SLOT_UNAVAILABLE
responses. 409 is a business capacity result, not a 5xx failure.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

import httpx
import psycopg


def dsn() -> str:
    host = os.getenv("POSTGRES_HOST_OVERRIDE", "127.0.0.1")
    port = os.getenv("POSTGRES_PORT", "5432").split(":")[-1]
    return f"postgresql://app:{os.environ['POSTGRES_PASSWORD']}@{host}:{port}/booking_db"


def confirmed_for_start(start_time: str) -> int:
    with psycopg.connect(dsn()) as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM appointments WHERE scheduled_at = %s AND status = 'CONFIRMED' AND appointment_type = 'PERIODIC'",
            (start_time,),
        )
        return int(cursor.fetchone()[0])


async def run(args: argparse.Namespace) -> int:
    pool = json.loads(Path(args.pool).read_text(encoding="utf-8"))
    users = pool["users"][: args.users]
    if len(users) < args.users:
        raise RuntimeError(f"pool has {len(users)} users, need {args.users}")

    async with httpx.AsyncClient(base_url=args.gateway, timeout=args.timeout) as http:
        tokens: list[str] = []
        for user in users:
            reply = await http.post("/api/auth/login", json={"email": user["email"], "password": user["password"]})
            reply.raise_for_status()
            tokens.append(reply.json()["access_token"])

        availability = await http.get("/api/booking/periodic/slots", params={"date": pool["dates"][0]}, headers={"Authorization": f"Bearer {tokens[0]}"})
        availability.raise_for_status()
        items = availability.json().get("items", [])
        if not items:
            raise RuntimeError("no periodic slot is available for the selected date")
        start_time = items[0]["start_time"]

        async def book(index: int, token: str) -> tuple[int, str | None]:
            try:
                reply = await http.post(
                    "/api/booking/periodic/appointments",
                    json={"start_time": start_time},
                    headers={"Authorization": f"Bearer {token}", "X-Request-ID": f"periodic-contention-{uuid4().hex[:12]}-{index}"},
                )
            except httpx.HTTPError as error:
                return 0, type(error).__name__
            try:
                payload = reply.json()
            except ValueError:
                return reply.status_code, f"non_json:{reply.text[:80]}"
            return reply.status_code, payload.get("code") if isinstance(payload, dict) else None

        replies = await asyncio.gather(*(book(index, token) for index, token in enumerate(tokens)))

    confirmed = await asyncio.to_thread(confirmed_for_start, start_time)
    accepted = sum(status == 201 for status, _ in replies)
    rejected = sum(status == 409 for status, _ in replies)
    status_counts = {str(status): sum(value == status for value, _ in replies) for status in sorted({value for value, _ in replies})}
    codes = {str(code): sum(value == code for _, value in replies) for code in sorted({value for _, value in replies if value})}
    ok = accepted == 6 and rejected == args.users - 6 and confirmed == 6 and all(
        status == 201 or (status == 409 and code == "PERIODIC_SLOT_UNAVAILABLE") for status, code in replies
    )
    print(json.dumps({"start_time": start_time, "users": args.users, "accepted": accepted, "rejected": rejected, "status_counts": status_counts, "response_codes": codes, "confirmed_rows": confirmed, "pass": ok}, indent=2))
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pool", required=True)
    parser.add_argument("--gateway", required=True)
    parser.add_argument("--users", type=int, default=50)
    parser.add_argument("--timeout", type=float, default=30.0)
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
