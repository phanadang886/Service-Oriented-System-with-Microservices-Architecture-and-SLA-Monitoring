from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest

from scripts.check_booking import verify_booking


@pytest.mark.asyncio
@pytest.mark.parametrize("cancel_status", ["SENT", "FAILED"])
async def test_booking_smoke_checks_persisted_notifications(cancel_status):
    doctor, other_doctor, slot, appointment = (str(uuid4()) for _ in range(4))
    first, second = (str(uuid4()) for _ in range(2))
    scheduled = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    bookings = 0
    cancellations = 0
    notification_polls = 0
    logins = 0
    entries = [
        {"event_id": str(uuid4()), "event_type": "appointment.cancelled", "status": cancel_status},
        {"event_id": str(uuid4()), "event_type": "appointment.created", "status": "SENT"},
    ]

    def handle(request):
        nonlocal bookings, cancellations, notification_polls, logins
        path = request.url.path
        token = request.headers.get("Authorization")
        if path == "/api/catalog/doctors":
            return httpx.Response(200, json={"items": [{"id": doctor}, {"id": other_doctor}]})
        if path.endswith("/slots"):
            return httpx.Response(200, json={"items": [{"id": slot, "is_available": True, "start_time": scheduled}]})
        if path == "/api/auth/register":
            return httpx.Response(201)
        if path == "/api/auth/login":
            logins += 1
            user = first if logins == 1 else second
            return httpx.Response(200, json={"access_token": user})
        if path == "/api/auth/me/profile" and request.method == "PUT":
            return httpx.Response(200, json={"session": {"access_token": token.removeprefix("Bearer ")}})
        if path == "/api/booking/appointments":
            bookings += 1
            if bookings == 4:
                return httpx.Response(404)
            if bookings == 2:
                return httpx.Response(409, json={"code": "SLOT_TAKEN"})
            return httpx.Response(201, json={"id": appointment, "slot": {"id": slot}, "status": "CONFIRMED"},
                                  headers={"X-Request-ID": request.headers.get("X-Request-ID", "rebook")})
        if path == "/api/booking/appointments/my":
            return httpx.Response(200, json={"total": 1, "items": [{"id": appointment}]})
        if path == "/api/notification/logs":
            assert token == f"Bearer {first}"
            notification_polls += 1
            available = entries[max(0, 3 - notification_polls):]
            return httpx.Response(200, json={"total": len(available), "items": available})
        if token != f"Bearer {first}" and bookings < 3:
            return httpx.Response(404)
        if request.method == "GET":
            return httpx.Response(200, json={"id": appointment})
        cancellations += 1
        if cancellations == 2:
            return httpx.Response(409, json={"code": "ALREADY_CANCELLED"})
        return httpx.Response(200, json={"status": "CANCELLED", "cancel_reason": "Smoke test"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handle), base_url="http://test") as client:
        if cancel_status == "SENT":
            await verify_booking(client)
        else:
            with pytest.raises(AssertionError, match="FAILED"):
                await verify_booking(client)
    assert notification_polls == 3
