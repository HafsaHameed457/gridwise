import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import Select, select
from sqlalchemy.orm import Session, joinedload

from gridwise.energy_data.models import Observation


@dataclass(frozen=True)
class SeriesPoint:
    period_start: date
    period_end: date
    value: Decimal | None
    unit_symbol: str
    observation_status: str
    dataset_release_id: uuid.UUID


@dataclass(frozen=True)
class Series:
    indicator_id: uuid.UUID
    geography_id: uuid.UUID
    points: tuple[SeriesPoint, ...]


def _series_statement(
    *,
    indicator_id: uuid.UUID,
    geography_id: uuid.UUID,
    start: date | None,
    end: date | None,
) -> Select[Observation]:
    stmt = (
        select(Observation)
        .options(joinedload(Observation.unit))
        .where(
            Observation.indicator_id == indicator_id,
            Observation.geography_id == geography_id,
        )
        .order_by(Observation.period_start)
    )
    if start is not None:
        stmt = stmt.where(Observation.period_start >= start)
    if end is not None:
        stmt = stmt.where(Observation.period_start <= end)
    return stmt


def get_series(
    session: Session,
    *,
    indicator_id: uuid.UUID,
    geography_id: uuid.UUID,
    start: date | None = None,
    end: date | None = None,
) -> Series:
    """Return observations for one indicator/geography pair, ordered by period."""
    stmt = _series_statement(
        indicator_id=indicator_id, geography_id=geography_id, start=start, end=end
    )
    points = tuple(
        SeriesPoint(
            period_start=observation.period_start,
            period_end=observation.period_end,
            value=observation.value,
            unit_symbol=observation.unit.symbol,
            observation_status=observation.observation_status,
            dataset_release_id=observation.dataset_release_id,
        )
        for observation in session.scalars(stmt)
    )
    return Series(indicator_id=indicator_id, geography_id=geography_id, points=points)
