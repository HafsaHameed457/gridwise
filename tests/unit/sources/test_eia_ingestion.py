from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.energy_data.models import Observation
from gridwise.sources.connectors.eia import EiaParseError
from gridwise.sources.ingestion import EiaIngestionResult, ingest_eia_payload, parse_eia_period
from gridwise.sources.models import DataSource

PAYLOAD: dict[str, Any] = {
    "response": {
        "frequency": "monthly",
        "dateFormat": "YYYY-MM",
        "data": [
            {
                "period": "2024-01",
                "location": "TX",
                "generation": "100.5",
                "generation-units": "thousand megawatthours",
            },
            {
                "period": "2024-02",
                "location": "TX",
                "generation": "95.25",
                "generation-units": "thousand megawatthours",
            },
            {
                "period": "2024-03",
                "location": "TX",
                "generation": "",
                "generation-units": "thousand megawatthours",
            },
        ],
    }
}


def _engine() -> Engine:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def _ingest(session: Session) -> EiaIngestionResult:
    source = session.scalar(select(DataSource).where(DataSource.name == "EIA electricity"))
    if source is None:
        source = DataSource(
            publisher="EIA",
            name="EIA electricity",
            source_type="api",
            official_url="https://www.eia.gov/opendata/",
        )
        session.add(source)
        session.flush()
    return ingest_eia_payload(
        session,
        PAYLOAD,
        source=source,
        indicator_code="EIA.ELEC.TX.1.ALL.GENERATION",
        indicator_name="Texas electric utility generation",
        geography_code="TX",
        geography_name="Texas",
        unit_symbol="thousand MWh",
        quantity_type="energy",
        value_field="generation",
        external_release_id="eia-elec-2024",
        reporting_year=2024,
    )


def test_ingest_stores_observations() -> None:
    with Session(_engine()) as session:
        result = _ingest(session)
        session.commit()

        values = session.scalars(select(Observation.value).order_by(Observation.period_start)).all()

    assert result.inserted == 2
    assert result.skipped == 1  # empty value is not stored
    assert values == [Decimal("100.5"), Decimal("95.25")]


def test_ingest_is_idempotent() -> None:
    with Session(_engine()) as session:
        _ingest(session)
        session.commit()

        second = _ingest(session)
        session.commit()

        count = session.scalar(select(func.count()).select_from(Observation))

    assert second.inserted == 0
    assert second.skipped == 3
    assert count == 2


def test_parse_eia_period() -> None:
    assert parse_eia_period("2024") == (date(2024, 1, 1), date(2024, 12, 31))
    assert parse_eia_period("2024-02") == (date(2024, 2, 1), date(2024, 2, 29))
    assert parse_eia_period("2024-02-10") == (date(2024, 2, 10), date(2024, 2, 10))
    with pytest.raises(EiaParseError):
        parse_eia_period("2024/01")
