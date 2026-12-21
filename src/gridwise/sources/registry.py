from sqlalchemy import select
from sqlalchemy.orm import Session

from gridwise.sources.models import DatasetRelease, DataSource


def register_release(
    session: Session,
    source: DataSource,
    *,
    external_release_id: str,
    checksum: str,
    schema_version: str,
    reporting_year: int | None = None,
) -> DatasetRelease:
    """Register a dataset release, idempotently by (source, external release id)."""
    existing = session.scalar(
        select(DatasetRelease).where(
            DatasetRelease.data_source_id == source.id,
            DatasetRelease.external_release_id == external_release_id,
        )
    )
    if existing is not None:
        return existing

    release = DatasetRelease(
        data_source_id=source.id,
        external_release_id=external_release_id,
        reporting_year=reporting_year,
        checksum=checksum,
        schema_version=schema_version,
    )
    session.add(release)
    return release
