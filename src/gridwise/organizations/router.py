import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select

from gridwise.config import get_settings
from gridwise.identity.audit import record_audit_event
from gridwise.identity.dependencies import (
    ApiKeyDep,
    OrganizationDep,
    SessionDep,
    require_role,
)
from gridwise.identity.models import AuditEvent, Membership, Role
from gridwise.identity.schemas import AuditEventResponse
from gridwise.organizations.schemas import OrganizationResponse

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["organizations"])


def _assert_same_organization(organization_id: uuid.UUID, organization: OrganizationDep) -> None:
    # Return 404 rather than 403 so other tenants' ids are not confirmed to exist.
    if organization_id != organization.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")


@router.get("/organizations/{organization_id}", response_model=OrganizationResponse)
def get_organization(
    organization_id: uuid.UUID,
    organization: OrganizationDep,
    api_key: ApiKeyDep,
    session: SessionDep,
) -> OrganizationResponse:
    _assert_same_organization(organization_id, organization)
    record_audit_event(
        session,
        organization_id=organization.id,
        api_key_id=api_key.id,
        action="organization.read",
        resource_type="organization",
        resource_id=str(organization.id),
    )
    session.commit()
    return OrganizationResponse(id=organization.id, name=organization.name, slug=organization.slug)


@router.get(
    "/organizations/{organization_id}/audit-events",
    response_model=list[AuditEventResponse],
)
def list_audit_events(
    organization_id: uuid.UUID,
    organization: OrganizationDep,
    _membership: Annotated[Membership, Depends(require_role(Role.ADMIN))],
    session: SessionDep,
) -> list[AuditEventResponse]:
    _assert_same_organization(organization_id, organization)
    events = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.organization_id == organization.id)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id)
    ).all()
    return [
        AuditEventResponse(
            id=event.id,
            action=event.action,
            resource_type=event.resource_type,
            resource_id=event.resource_id,
            created_at=event.created_at,
        )
        for event in events
    ]
