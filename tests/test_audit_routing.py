import pytest
from httpx import ASGITransport, AsyncClient
from services.auth.app.main import app


@pytest.mark.asyncio
async def test_gateway_cannot_route_internal_audit_writer():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/api/auth/internal/audit", json={})).status_code == 404
        assert (await client.post("/internal/audit", json={})).status_code == 422