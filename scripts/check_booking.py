"""Run the Week 2 Booking acceptance check on the isolated Compose stack."""

import asyncio
import json
import secrets
from collections import Counter
from datetime import datetime, timezone
from uuid import uuid4

import httpx
from dotenv import dotenv_values
from redis.asyncio import Redis


async def verify_booking(http: httpx.AsyncClient, redis: Redis, stream: str) -> None:
    async def request(method: str, path: str, status: int, **kwargs):
        reply = await http.request(method, path, **kwargs)
        assert reply.status_code == status, (path.split("?")[0], reply.status_code, status)
        return reply

    async def register() -> dict[str, str]:
        credentials = {"email": f"week2-{uuid4().hex}@example.com", "password": secrets.token_urlsafe(24)}
        await request("POST", "/api/auth/register", 201, json={**credentials, "full_name": "Booking Smoke Test"})
        login = await request("POST", "/api/auth/login", 200, json=credentials)
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    doctors = (await request("GET", "/api/catalog/doctors?limit=2", 200)).json()["items"]
    doctor_id = doctors[0]["id"]
    slots = (await request("GET", f"/api/catalog/doctors/{doctor_id}/slots?limit=100", 200)).json()["items"]
    future = [s for s in slots if s["is_available"] and datetime.fromisoformat(s["start_time"]) > datetime.now(timezone.utc)]
    assert future, "Seed the isolated stack with current time slots before checking Booking"
    # Seed may already have booked some slots. Prefer one not present in any prior smoke-test event.
    taken = {
        json.loads(fields["event"])["payload"]["slot_id"]
        for _, fields in await redis.xrange(stream) if "event" in fields
    }
    left, right = await register(), await register()
    for number, slot in enumerate(future):
        if slot["id"] in taken:
            continue
        prefix = f"week2-{uuid4().hex[:10]}-{number}"
        payload = {"doctor_id": doctor_id, "slot_id": slot["id"], "note": "Integration test"}
        responses = await asyncio.gather(*(
            http.post("/api/booking/appointments", json=payload, headers={**headers, "X-Request-ID": f"{prefix}-{i}"})
            for i, headers in enumerate((left, right))
        ))
        counts = Counter(r.status_code for r in responses)
        if counts == {409: 2} and all(r.json().get("code") == "SLOT_TAKEN" for r in responses):
            continue
        assert counts == {201: 1, 409: 1}, [(r.status_code, r.text) for r in responses]
        break
    else:
        raise AssertionError("No unbooked slot available")

    winner = next(i for i, reply in enumerate(responses) if reply.status_code == 201)
    created = responses[winner].json()
    assert created["status"] == "CONFIRMED" and created["slot"]["id"] == slot["id"]
    assert responses[1 - winner].json()["code"] == "SLOT_TAKEN"
    owner, other = (left, right) if winner == 0 else (right, left)
    request_id = f"{prefix}-{winner}"
    assert responses[winner].headers["x-request-id"] == request_id
    print(f"Concurrent POST: 1 HTTP 201, 1 HTTP 409 SLOT_TAKEN; request_id={request_id}")

    detail_path = f"/api/booking/appointments/{created['id']}"
    assert (await request("GET", detail_path, 200, headers=owner)).json()["id"] == created["id"]
    await request("GET", detail_path, 404, headers=other)
    await request("PATCH", f"{detail_path}/cancel", 404, headers=other)
    cancelled = await request("PATCH", f"{detail_path}/cancel", 200, headers=owner, json={"reason": "Smoke test"})
    assert cancelled.json()["status"] == "CANCELLED" and cancelled.json()["cancel_reason"] == "Smoke test"
    duplicate = await request("PATCH", f"{detail_path}/cancel", 409, headers=owner)
    assert duplicate.json()["code"] == "ALREADY_CANCELLED"
    result = (await request("GET", "/api/booking/appointments/my?status=CANCELLED&limit=1", 200, headers=owner)).json()
    assert result["total"] == 1 and result["items"][0]["id"] == created["id"]
    print("Ownership: detail/cancel by another user HTTP 404; owner cancel HTTP 200; repeat HTTP 409; filter correct")

    for _ in range(30):
        events = [json.loads(fields["event"]) for _, fields in await redis.xrange(stream) if "event" in fields]
        matching = list({
            e["event_id"]: e for e in events if e["payload"]["appointment_id"] == created["id"]
        }.values())
        if len(matching) >= 2:
            break
        await asyncio.sleep(0.3)
    assert [e["event_type"] for e in matching] == ["appointment.created", "appointment.cancelled"]
    assert matching[0]["request_id"] == request_id
    assert matching[1]["payload"]["cancel_reason"] == "Smoke test"
    print("Redis Stream: 1 distinct appointment.created, 1 distinct appointment.cancelled in order")

    rebooked = await request("POST", "/api/booking/appointments", 201, headers=other, json=payload)
    assert rebooked.json()["slot"]["id"] == slot["id"]
    await request("PATCH", f"/api/booking/appointments/{rebooked.json()['id']}/cancel", 200, headers=other)
    print("Rebook after cancel: HTTP 201")

    await request("POST", "/api/booking/appointments", 404, headers=owner,
                  json={"doctor_id": doctors[1]["id"], "slot_id": slot["id"]})
    print("Slot/doctor mismatch: HTTP 404")


async def main() -> None:
    async with (
        httpx.AsyncClient(base_url="http://127.0.0.1:18080", timeout=12) as http,
        Redis.from_url("redis://127.0.0.1:16379/0", decode_responses=True) as redis,
    ):
        await verify_booking(http, redis, dotenv_values(".env").get("BOOKING_EVENTS_STREAM") or "appointment_events")


if __name__ == "__main__":
    asyncio.run(main())
