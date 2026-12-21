import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from gridwise.config import get_settings
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.audit import record_audit_event
from gridwise.identity.dependencies import (
    ApiKeyDep,
    OrganizationDep,
    SessionDep,
    require_role,
)
from gridwise.identity.models import ApiKey, Membership, Role
from gridwise.identity.schemas import (
    ApiKeyCreatedResponse,
    ApiKeyCreateRequest,
    ApiKeyResponse,
)

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["identity"])

AdminDep = Annotated[Membership, Depends(require_role(Role.ADMIN))]


def _key_response(api_key: ApiKey) -> ApiKeyResponse:
    return ApiKeyResponse(
        id=api_key.id,
        name=api_key.name,
        prefix=api_key.prefix,
        created_at=api_key.created_at,
        expires_at=api_key.expires_at,
        revoked_at=api_key.revoked_at,
    )


@router.get("/whoami")
def whoami(organization: OrganizationDep) -> dict[str, str]:
    return {
        "organization_id": str(organization.id),
        "organization_name": organization.name,
    }


@router.post(
    "/auth/api-keys", response_model=ApiKeyCreatedResponse, status_code=status.HTTP_201_CREATED
)
def create_api_key(
    request: ApiKeyCreateRequest,
    membership: AdminDep,
    api_key: ApiKeyDep,
    session: SessionDep,
) -> ApiKeyCreatedResponse:
    plaintext, prefix, key_hash = generate_api_key()
    new_key = ApiKey(
        user_id=api_key.user_id,
        organization_id=membership.organization_id,
        name=request.name,
        prefix=prefix,
        key_hash=key_hash,
        expires_at=request.expires_at,
    )
    session.add(new_key)
    session.flush()
    record_audit_event(
        session,
        organization_id=membership.organization_id,
        api_key_id=api_key.id,
        action="api_key.created",
        resource_type="api_key",
        resource_id=str(new_key.id),
    )
    session.commit()
    return ApiKeyCreatedResponse(
        id=new_key.id,
        name=new_key.name,
        prefix=new_key.prefix,
        plaintext=plaintext,
        expires_at=new_key.expires_at,
    )


@router.delete("/auth/api-keys/{key_id}", response_model=ApiKeyResponse)
def revoke_api_key(
    key_id: uuid.UUID,
    membership: AdminDep,
    api_key: ApiKeyDep,
    session: SessionDep,
) -> ApiKeyResponse:
    target = session.get(ApiKey, key_id)
    # 404 rather than 403 so other tenants' key ids are not confirmed to exist.
    if target is None or target.organization_id != membership.organization_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

    if target.revoked_at is None:
        target.revoked_at = datetime.now(UTC)
        record_audit_event(
            session,
            organization_id=membership.organization_id,
            api_key_id=api_key.id,
            action="api_key.revoked",
            resource_type="api_key",
            resource_id=str(target.id),
        )
        session.commit()
    return _key_response(target)
