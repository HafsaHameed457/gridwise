from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from gridwise.db import get_session
from gridwise.identity.models import ApiKey, Membership, Role
from gridwise.identity.roles import role_at_least
from gridwise.identity.service import resolve_api_key
from gridwise.organizations.models import Organization

bearer_scheme = HTTPBearer(auto_error=False)

SessionDep = Annotated[Session, Depends(get_session)]
CredentialsDep = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]


def get_current_api_key(credentials: CredentialsDep, session: SessionDep) -> ApiKey:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing API key")
    api_key = resolve_api_key(session, credentials.credentials)
    if api_key is None:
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


def get_current_membership(api_key: ApiKeyDep, session: SessionDep) -> Membership:
    membership = session.scalar(
        select(Membership).where(
            Membership.user_id == api_key.user_id,
            Membership.organization_id == api_key.organization_id,
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="API key user is not a member of the organization",
        )
    return membership


MembershipDep = Annotated[Membership, Depends(get_current_membership)]


def require_role(minimum: Role) -> Callable[..., Membership]:
    """Return a dependency that requires at least the given role in the organization."""

    def dependency(membership: MembershipDep) -> Membership:
        if not role_at_least(membership.role, minimum):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role '{minimum.value}' or higher",
            )
        return membership

    return dependency
