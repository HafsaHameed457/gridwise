from datetime import date
from decimal import Decimal

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.energy_data.models import Geography, Indicator, Observation, Unit
from gridwise.energy_data.series import get_series
from gridwise.sources.models import DatasetRelease, DataSource


def _engine() -> Engine:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def _seed(session: Session) -> tuple[Indicator, Geography]:
    unit = Unit(symbol="MWh", quantity_type="energy")
    source = DataSource(
        publisher="EIA", name="test source", source_type="api", official_url="https://example.com"
    )
    geography = Geography(code="US-TX", name="Texas", type="state", country_code="US")
    session.add_all([unit, source, geography])
    session.flush()

    release = DatasetRelease(
        data_source_id=source.id,
        external_release_id="release-1",
        checksum="a" * 64,
        schema_version="eia-v2",
    )
    indicator = Indicator(
        source_id=source.id,
        external_code="EBA.TX-ALL.NG",
        name="Net generation",
        unit_id=unit.id,
        frequency="monthly",
    )
    session.add_all([release, indicator])
    session.flush()

    for month, value in ((1, Decimal("10.5")), (2, None), (3, Decimal("12.0"))):
        session.add(
            Observation(
                indicator_id=indicator.id,
                geography_id=geography.id,
                period_start=date(2024, month, 1),
                period_end=date(2024, month, 28),
                value=value,
                unit_id=unit.id,
                dataset_release_id=release.id,
            )
        )
    session.commit()
    return indicator, geography


def test_series_returns_ordered_points_with_units() -> None:
    with Session(_engine()) as session:
        indicator, geography = _seed(session)

        series = get_series(session, indicator_id=indicator.id, geography_id=geography.id)

    assert [point.period_start for point in series.points] == [
        date(2024, 1, 1),
        date(2024, 2, 1),
        date(2024, 3, 1),
    ]
    assert {point.unit_symbol for point in series.points} == {"MWh"}
    assert series.points[1].value is None
    assert series.points[0].value == Decimal("10.5")


def test_series_filters_by_date_range() -> None:
    with Session(_engine()) as session:
        indicator, geography = _seed(session)

        series = get_series(
            session,
            indicator_id=indicator.id,
            geography_id=geography.id,
            start=date(2024, 2, 1),
            end=date(2024, 2, 29),
        )

    assert [point.period_start for point in series.points] == [date(2024, 2, 1)]


def test_series_for_unknown_indicator_is_empty() -> None:
    import uuid

    engine = _engine()
    with Session(engine) as session:
        _seed(session)

    with Session(engine) as session:
        series = get_series(session, indicator_id=uuid.uuid4(), geography_id=uuid.uuid4())

    assert series.points == ()
