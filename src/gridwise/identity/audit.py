import uuid

from sqlalchemy.orm import Session

from gridwise.identity.models import AuditEvent


def record_audit_event(
    session: Session,
    *,
    organization_id: uuid.UUID,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    api_key_id: uuid.UUID | None = None,
) -> AuditEvent:
    """Stage an audit event on the session; the caller controls the transaction."""
    event = AuditEvent(
        organization_id=organization_id,
        api_key_id=api_key_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
    )
    session.add(event)
    return event
