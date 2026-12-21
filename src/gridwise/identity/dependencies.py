from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from gridwise.db import get_session
from gridwise.identity.api_keys import hash_api_key
from gridwise.identity.models import ApiKey
from gridwise.organizations.models import Organization

bearer_scheme = HTTPBearer(auto_error=False)

SessionDep = Annotated[Session, Depends(get_session)]
CredentialsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def _is_expired(expires_at: datetime | None, now: datetime) -> bool:
    if expires_at is None:
        return False
    # SQLite returns naive datetimes; treat them as UTC.
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return expires_at <= now


def get_current_api_key(credentials: CredentialsDep, session: SessionDep) -> ApiKey:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing API key")
    key_hash = hash_api_key(credentials.credentials)
    api_key = session.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash))
    if (
        api_key is None
        or api_key.revoked_at is not None
        or _is_expired(api_key.expires_at, datetime.now(UTC))
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
    return api_key


ApiKeyDep = Annotated[ApiKey, Depends(get_current_api_key)]


def get_current_organization(api_key: ApiKeyDep, session: SessionDep) -> Organization:
    organization = session.get(Organization, api_key.organization_id)
    if organization is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Organization no longer exists"
        )
    return organization


OrganizationDep = Annotated[Organization, Depends(get_current_organization)]
