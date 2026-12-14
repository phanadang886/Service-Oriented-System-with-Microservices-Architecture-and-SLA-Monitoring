"""Run the Week 2 Booking acceptance check on the isolated Compose stack."""

import argparse
import asyncio
import secrets
from collections import Counter
from datetime import datetime, timezone
from uuid import uuid4

import httpx

if __package__:
    from .demo_profile import demo_profile
else:
    from demo_profile import demo_profile


async def verify_booking(http: httpx.AsyncClient) -> None:
    async def request(method: str, path: str, status: int, **kwargs):
        reply = await http.request(method, path, **kwargs)
        assert reply.status_code == status, (path.split("?")[0], reply.status_code, status)
        return reply

    async def register() -> dict[str, str]:
        credentials = {"email": f"week2-{uuid4().hex}@example.com", "password": secrets.token_urlsafe(24)}
        await request("POST", "/api/auth/register", 201, json={**credentials, "full_name": "Booking Smoke Test"})
        login = await request("POST", "/api/auth/login", 200, json=credentials)
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        saved = await request("PUT", "/api/auth/me/profile", 200, headers=headers, json=demo_profile("Booking Smoke Test"))
        return {"Authorization": "Bearer " + saved.json()["session"]["access_token"]}

    doctors = (await request("GET", "/api/catalog/doctors?limit=2", 200)).json()["items"]
    doctor_id = doctors[0]["id"]
    slots = (await request("GET", f"/api/catalog/doctors/{doctor_id}/slots?upcoming=true&limit=100", 200)).json()["items"]
    future = [s for s in slots if s["is_available"] and datetime.fromisoformat(s["start_time"]) > datetime.now(timezone.utc)]
    assert future, "Seed the isolated stack with current time slots before checking Booking"
    # Seed may have booked some slots. Try another if both clients receive SLOT_TAKEN.
    left, right = await register(), await register()
    for number, slot in enumerate(future):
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

    # The worker deletes acknowledged stream entries. Verify the durable records
    # of the fresh patient before making any further bookings with this account.
    for _ in range(30):
        logs = (await request("GET", "/api/notification/logs?limit=3", 200, headers=owner)).json()
        if logs["total"] >= 2:
            break
        await asyncio.sleep(0.3)
    assert logs["total"] == 2, logs
    assert [(entry["event_type"], entry["status"]) for entry in logs["items"]] == [
        ("appointment.cancelled", "SENT"), ("appointment.created", "SENT"),
    ], logs
    assert len({entry["event_id"] for entry in logs["items"]}) == 2, logs
    print("Notification API: one SENT record each for creation and cancellation")

    rebooked = await request("POST", "/api/booking/appointments", 201, headers=other, json=payload)
    assert rebooked.json()["slot"]["id"] == slot["id"]
    await request("PATCH", f"/api/booking/appointments/{rebooked.json()['id']}/cancel", 200, headers=other)
    print("Rebook after cancel: HTTP 201")

    await request("POST", "/api/booking/appointments", 404, headers=owner,
                  json={"doctor_id": doctors[1]["id"], "slot_id": slot["id"]})
    print("Slot/doctor mismatch: HTTP 404")


async def main(gateway: str) -> None:
    async with httpx.AsyncClient(base_url=gateway, timeout=12) as http:
        await verify_booking(http)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", default="http://127.0.0.1:18080", help="Gateway URL of the isolated test stack")
    asyncio.run(main(parser.parse_args().gateway))
