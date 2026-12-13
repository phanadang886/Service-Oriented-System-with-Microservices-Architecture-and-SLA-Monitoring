import os
from uuid import UUID

import httpx
from fastapi import Request
from pydantic import BaseModel, ValidationError

from services.common.errors import AppException


class DoctorAccounts(BaseModel):
    ids: list[UUID]


async def valid_doctor_accounts(request: Request, linked_ids: list[str]) -> set[str]:
    candidates = set()
    for identifier in linked_ids:
        try:
            candidates.add(str(UUID(identifier)))
        except ValueError:
            continue
    identifiers = sorted(candidates)
    if not identifiers:
        return set()
    base_url = os.getenv("AUTH_INTERNAL_URL", "http://auth-service:8001").rstrip('/')
    result = set()
    try:
        for start in range(0, len(identifiers), 100):
            batch = identifiers[start:start + 100]
            response = await request.app.state.auth_http.post(
                f"{base_url}/internal/catalog/doctor-accounts", json={"ids": batch},
            )
            response.raise_for_status()
            verified = DoctorAccounts.model_validate_json(response.content)
            result.update({str(identifier) for identifier in verified.ids}.intersection(batch))
    except (httpx.HTTPError, ValidationError) as exc:
        raise AppException(503, "Không xác nhận được tài khoản bác sĩ", "DEPENDENCY_UNAVAILABLE") from exc
    return result
