import uuid
from datetime import date

from fastapi import APIRouter

from gridwise.config import get_settings
from gridwise.energy_data.schemas import SeriesPointResponse, SeriesResponse
from gridwise.energy_data.series import get_series
from gridwise.identity.dependencies import OrganizationDep, SessionDep

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["energy"])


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
