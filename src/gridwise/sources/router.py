import uuid

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from gridwise.config import get_settings
from gridwise.identity.dependencies import OrganizationDep, SessionDep
from gridwise.sources.models import DatasetRelease, DataSource
from gridwise.sources.schemas import DatasetReleaseResponse, DataSourceResponse

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["sources"])


def _source_response(source: DataSource) -> DataSourceResponse:
    return DataSourceResponse(
        id=source.id,
        publisher=source.publisher,
        name=source.name,
        source_type=source.source_type,
        official_url=source.official_url,
        status=source.status,
        created_at=source.created_at,
    )


def _release_response(release: DatasetRelease) -> DatasetReleaseResponse:
    return DatasetReleaseResponse(
        id=release.id,
        data_source_id=release.data_source_id,
        external_release_id=release.external_release_id,
        reporting_year=release.reporting_year,
        retrieved_at=release.retrieved_at,
        checksum=release.checksum,
        schema_version=release.schema_version,
        status=release.status,
        created_at=release.created_at,
    )


@router.get("/sources", response_model=list[DataSourceResponse])
def list_sources(
    _organization: OrganizationDep,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[DataSourceResponse]:
    sources = session.scalars(
        select(DataSource).order_by(DataSource.name).limit(limit).offset(offset)
    ).all()
    return [_source_response(source) for source in sources]


@router.get("/sources/{source_id}", response_model=DataSourceResponse)
def get_source(
    source_id: uuid.UUID,
    _organization: OrganizationDep,
    session: SessionDep,
) -> DataSourceResponse:
    source = session.get(DataSource, source_id)
    if source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    return _source_response(source)


@router.get("/sources/{source_id}/releases", response_model=list[DatasetReleaseResponse])
def list_source_releases(
    source_id: uuid.UUID,
    _organization: OrganizationDep,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[DatasetReleaseResponse]:
    if session.get(DataSource, source_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
    releases = session.scalars(
        select(DatasetRelease)
        .where(DatasetRelease.data_source_id == source_id)
        .order_by(DatasetRelease.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return [_release_response(release) for release in releases]
