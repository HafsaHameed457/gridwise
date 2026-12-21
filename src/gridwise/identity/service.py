from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from gridwise.identity.api_keys import hash_api_key
from gridwise.identity.models import ApiKey


def is_expired(expires_at: datetime | None, now: datetime) -> bool:
    if expires_at is None:
        return False
    # SQLite returns naive datetimes; treat them as UTC.
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    return expires_at <= now


def resolve_api_key(
    session: Session, plaintext: str, *, now: datetime | None = None
) -> ApiKey | None:
    """Return the active API key for a plaintext token, or None if unknown/revoked/expired."""
    key_hash = hash_api_key(plaintext)
    api_key = session.scalar(select(ApiKey).where(ApiKey.key_hash == key_hash))
    if api_key is None or api_key.revoked_at is not None:
        return None
    if is_expired(api_key.expires_at, now or datetime.now(UTC)):
        return None
    return api_key
