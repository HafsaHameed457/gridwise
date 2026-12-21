import uuid
from datetime import date

from fastapi import APIRouter, Query
from sqlalchemy import select

from gridwise.config import get_settings
from gridwise.energy_data.models import Geography, Indicator
from gridwise.energy_data.schemas import (
    GeographyResponse,
    IndicatorResponse,
    SeriesPointResponse,
    SeriesResponse,
)
from gridwise.energy_data.series import get_series
from gridwise.identity.dependencies import OrganizationDep, SessionDep

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["energy"])


@router.get("/indicators", response_model=list[IndicatorResponse])
def list_indicators(
    _organization: OrganizationDep,
    session: SessionDep,
    source_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[IndicatorResponse]:
    stmt = select(Indicator).order_by(Indicator.external_code).limit(limit).offset(offset)
    if source_id is not None:
        stmt = stmt.where(Indicator.source_id == source_id)
    indicators = session.scalars(stmt).all()
    return [
        IndicatorResponse(
            id=indicator.id,
            source_id=indicator.source_id,
            external_code=indicator.external_code,
            name=indicator.name,
            unit_id=indicator.unit_id,
            frequency=indicator.frequency,
            geography_level=indicator.geography_level,
        )
        for indicator in indicators
    ]


@router.get("/geographies", response_model=list[GeographyResponse])
def list_geographies(
    _organization: OrganizationDep,
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[GeographyResponse]:
    geographies = session.scalars(
        select(Geography).order_by(Geography.code).limit(limit).offset(offset)
    ).all()
    return [
        GeographyResponse(
            id=geography.id,
            code=geography.code,
            name=geography.name,
            type=geography.type,
            parent_id=geography.parent_id,
            country_code=geography.country_code,
        )
        for geography in geographies
    ]


@router.get("/series", response_model=SeriesResponse)
def read_series(
    indicator_id: uuid.UUID,
    geography_id: uuid.UUID,
    _organization: OrganizationDep,
    session: SessionDep,
    start: date | None = None,
    end: date | None = None,
) -> SeriesResponse:
    series = get_series(
        session,
        indicator_id=indicator_id,
        geography_id=geography_id,
        start=start,
        end=end,
    )
    return SeriesResponse(
        indicator_id=series.indicator_id,
        geography_id=series.geography_id,
        points=[
            SeriesPointResponse(
                period_start=point.period_start,
                period_end=point.period_end,
                value=point.value,
                unit=point.unit_symbol,
                observation_status=point.observation_status,
            )
            for point in series.points
        ],
    )
