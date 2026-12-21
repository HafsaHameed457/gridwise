"""Map fetched EIA payloads into the source registry and energy data tables."""

import calendar
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from gridwise.energy_data.models import Geography, Indicator, Observation, Unit
from gridwise.sources.connectors.eia import (
    EIA_V2_SCHEMA_VERSION,
    EiaParseError,
    parse_eia_v2_response,
)
from gridwise.sources.models import DataSource
from gridwise.sources.registry import register_release


@dataclass(frozen=True)
class EiaIngestionResult:
    indicator_id: uuid.UUID
    geography_id: uuid.UUID
    dataset_release_id: uuid.UUID
    inserted: int
    skipped: int


def parse_eia_period(period: str) -> tuple[date, date]:
    """Return (period_start, period_end) for annual, monthly, or daily EIA periods."""
    try:
        if len(period) == 4:
            year = int(period)
            return date(year, 1, 1), date(year, 12, 31)
        parts = period.split("-")
        if len(parts) == 2:
            year, month = int(parts[0]), int(parts[1])
            return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])
        if len(parts) == 3:
            day = date.fromisoformat(period)
            return day, day
    except ValueError as exc:
        raise EiaParseError(f"Invalid EIA period {period!r}") from exc
    raise EiaParseError(f"Unsupported EIA period {period!r}")


def ingest_eia_payload(
    session: Session,
    payload: dict[str, Any],
    *,
    source: DataSource,
    indicator_code: str,
    indicator_name: str,
    geography_code: str,
    geography_name: str,
    unit_symbol: str,
    quantity_type: str,
    value_field: str,
    external_release_id: str,
    geography_type: str = "state",
    country_code: str = "US",
    reporting_year: int | None = None,
) -> EiaIngestionResult:
    """Store one EIA payload idempotently. The caller commits the transaction."""
    parsed = parse_eia_v2_response(payload, value_field=value_field)

    unit = session.scalar(select(Unit).where(Unit.symbol == unit_symbol))
    if unit is None:
        unit = Unit(symbol=unit_symbol, quantity_type=quantity_type)
        session.add(unit)
        session.flush()

    geography = session.scalar(select(Geography).where(Geography.code == geography_code))
    if geography is None:
        geography = Geography(
            code=geography_code,
            name=geography_name,
            type=geography_type,
            country_code=country_code,
        )
        session.add(geography)
        session.flush()

    indicator = session.scalar(
        select(Indicator).where(
            Indicator.source_id == source.id,
            Indicator.external_code == indicator_code,
        )
    )
    if indicator is None:
        indicator = Indicator(
            source_id=source.id,
            external_code=indicator_code,
            name=indicator_name,
            unit_id=unit.id,
            frequency=parsed.frequency or "unknown",
        )
        session.add(indicator)
        session.flush()

    release = register_release(
        session,
        source,
        external_release_id=external_release_id,
        checksum=parsed.checksum,
        schema_version=EIA_V2_SCHEMA_VERSION,
        reporting_year=reporting_year,
    )
    session.flush()

    existing_periods = set(
        session.scalars(
            select(Observation.period_start).where(
                Observation.indicator_id == indicator.id,
                Observation.geography_id == geography.id,
                Observation.dataset_release_id == release.id,
            )
        )
    )

    inserted = skipped = 0
    for observation in parsed.observations:
        period_start, period_end = parse_eia_period(observation.period)
        if observation.value is None or period_start in existing_periods:
            skipped += 1
            continue
        session.add(
            Observation(
                indicator_id=indicator.id,
                geography_id=geography.id,
                period_start=period_start,
                period_end=period_end,
                value=observation.value,
                unit_id=unit.id,
                dataset_release_id=release.id,
                observation_status="reported",
            )
        )
        existing_periods.add(period_start)
        inserted += 1

    return EiaIngestionResult(
        indicator_id=indicator.id,
        geography_id=geography.id,
        dataset_release_id=release.id,
        inserted=inserted,
        skipped=skipped,
    )
