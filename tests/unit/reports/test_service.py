import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.documents.embeddings import HashEmbedder
from gridwise.energy_data.models import Geography, Indicator, Observation, Unit
from gridwise.organizations.models import Organization
from gridwise.reports.service import ReportError, ReportParameters, build_report
from gridwise.sources.models import DatasetRelease, DataSource


def _engine() -> Engine:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def _parameters() -> ReportParameters:
    return ReportParameters(
        indicator_id=uuid.uuid4(),
        geography_id=uuid.uuid4(),
        factor_id=uuid.uuid4(),
        guidance_query="compressed air",
    )


def test_rejects_empty_series() -> None:
    with Session(_engine()) as session:
        organization = Organization(name="Acme Industries", slug="acme")
        session.add(organization)
        session.commit()

        with pytest.raises(ReportError, match="No observations"):
            build_report(
                session,
                organization=organization,
                parameters=_parameters(),
                embedder=HashEmbedder(),
            )


def test_rejects_mixed_units() -> None:
    with Session(_engine()) as session:
        organization = Organization(name="Acme Industries", slug="acme")
        source = DataSource(
            publisher="EIA", name="test", source_type="api", official_url="https://example.com"
        )
        mwh = Unit(symbol="MWh", quantity_type="energy")
        kwh = Unit(symbol="kWh", quantity_type="energy")
        geography = Geography(code="US-TX", name="Texas", type="state", country_code="US")
        session.add_all([organization, source, mwh, kwh, geography])
        session.flush()

        release = DatasetRelease(
            data_source_id=source.id,
            external_release_id="release-1",
            checksum="e" * 64,
            schema_version="eia-v2",
        )
        indicator = Indicator(
            source_id=source.id,
            external_code="EBA.TX",
            name="Net generation",
            unit_id=mwh.id,
            frequency="monthly",
        )
        session.add_all([release, indicator])
        session.flush()

        for month, unit in ((1, mwh), (2, kwh)):
            session.add(
                Observation(
                    indicator_id=indicator.id,
                    geography_id=geography.id,
                    period_start=date(2024, month, 1),
                    period_end=date(2024, month, 28),
                    value=Decimal("1"),
                    unit_id=unit.id,
                    dataset_release_id=release.id,
                )
            )
        session.commit()

        with pytest.raises(ReportError, match="mixes units"):
            build_report(
                session,
                organization=organization,
                parameters=ReportParameters(
                    indicator_id=indicator.id,
                    geography_id=geography.id,
                    factor_id=uuid.uuid4(),
                    guidance_query="air",
                ),
                embedder=HashEmbedder(),
            )
