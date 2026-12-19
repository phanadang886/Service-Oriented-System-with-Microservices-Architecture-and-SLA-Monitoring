import os
from uuid import UUID

import httpx
from fastapi import Request
from pydantic import BaseModel, ValidationError

from services.common.errors import AppException
from services.common.schemas import CurrentUser


class DoctorAccounts(BaseModel):
    ids: list[UUID]


async def _ensure_current_role(request: Request, user: CurrentUser, allowed: set[str], message: str) -> None:
    base = os.getenv("AUTH_INTERNAL_URL", "http://auth-service:8001").rstrip("/")
    try:
        response = await request.app.state.auth_http.get(f"{base}/api/auth/me", headers={
            "Authorization": request.headers["Authorization"], "X-Request-ID": request.state.request_id,
        })
        if response.status_code in (401, 403, 404):
            raise AppException(403, "Tài khoản không còn quyền quản trị", "FORBIDDEN")
        response.raise_for_status()
        account = CurrentUser.model_validate_json(response.content)
    except (httpx.HTTPError, ValidationError) as exc:
        raise AppException(503, "Không xác minh được quyền quản trị", "DEPENDENCY_UNAVAILABLE") from exc
    if account.id != user.id or account.role not in allowed:
        raise AppException(403, "Tài khoản không còn quyền quản trị", "FORBIDDEN")


async def ensure_current_admin(request: Request, user: CurrentUser) -> None:
    await _ensure_current_role(request, user, {"ADMIN"}, "Tài khoản không còn quyền quản trị")


async def ensure_current_staff(request: Request, user: CurrentUser) -> None:
    await _ensure_current_role(request, user, {"ADMIN", "RECEPTIONIST"}, "Tài khoản không còn quyền nhân viên")


async def record_audit(
    request: Request, user: CurrentUser, action: str, target_type: str,
    target_id: str | None = None, details: dict | None = None,
) -> None:
    """Best-effort cross-service audit write."""
    try:
        base = os.getenv("AUTH_INTERNAL_URL", "http://auth-service:8001").rstrip("/")
        response = await request.app.state.auth_http.post(
            f"{base}/internal/audit",
            json={"actor_id": user.id, "actor_role": user.role, "action": action,
                  "target_type": target_type, "target_id": target_id, "details": details or {}},
            headers={"X-Request-ID": request.state.request_id},
        )
        response.raise_for_status()
    except Exception:
        return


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
