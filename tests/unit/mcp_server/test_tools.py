from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from gridwise.config import get_settings
from gridwise.db import Base
from gridwise.documents.embeddings import HashEmbedder
from gridwise.documents.ingestion import ingest_text_document
from gridwise.emissions.models import EmissionFactor
from gridwise.energy_data.models import Geography, Indicator, Observation, Unit
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.models import ApiKey, Membership, Role, User
from gridwise.mcp_server import server
from gridwise.organizations.models import Organization
from gridwise.reports.service import ReportParameters, build_report
from gridwise.sources.models import DatasetRelease, DataSource

GUIDANCE = """# Compressed Air Systems

Leaks waste compressed air. Detect leaks with ultrasonic sensors.
"""


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, str]]:
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'mcp.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    ids: dict[str, str] = {}
    with factory() as session:
        org = Organization(name="Acme Industries", slug="acme")
        user = User(email="analyst@acme.example")
        unit = Unit(symbol="MWh", quantity_type="energy")
        source = DataSource(
            publisher="EIA", name="test", source_type="api", official_url="https://example.com"
        )
        geography = Geography(code="US-TX", name="Texas", type="state", country_code="US")
        session.add_all([org, user, unit, source, geography])
        session.flush()

        session.add(Membership(user_id=user.id, organization_id=org.id, role=Role.ADMIN))
        plaintext, prefix, key_hash = generate_api_key()
        session.add(
            ApiKey(
                user_id=user.id,
                organization_id=org.id,
                name="test key",
                prefix=prefix,
                key_hash=key_hash,
            )
        )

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

        for month in (1, 2):
            session.add(
                Observation(
                    indicator_id=indicator.id,
                    geography_id=geography.id,
                    period_start=date(2024, month, 1),
                    period_end=date(2024, month, 28),
                    value=Decimal("100"),
                    unit_id=unit.id,
                    dataset_release_id=release.id,
                )
            )
        factor = EmissionFactor(
            dataset_release_id=release.id,
            geography_id=geography.id,
            reporting_year=2024,
            pollutant="CO2",
            factor_value=Decimal("0.4"),
            factor_unit="kg CO2/MWh",
            factor_type="location-based grid average",
        )
        session.add(factor)
        ingest_text_document(
            session,
            publisher="DOE",
            title="Compressed Air Systems",
            url="https://example.com/compressed-air",
            document_type="guidance",
            text=GUIDANCE,
            embedder=HashEmbedder(),
        )
        session.flush()

        report = build_report(
            session,
            organization=org,
            parameters=ReportParameters(
                indicator_id=indicator.id,
                geography_id=geography.id,
                factor_id=factor.id,
                guidance_query="compressed air",
            ),
            embedder=HashEmbedder(),
        )

        other_org = Organization(name="Other Industries", slug="other")
        other_user = User(email="analyst@other.example")
        session.add_all([other_org, other_user])
        session.flush()
        session.add(
            Membership(user_id=other_user.id, organization_id=other_org.id, role=Role.ADMIN)
        )
        other_plaintext, other_prefix, other_hash = generate_api_key()
        session.add(
            ApiKey(
                user_id=other_user.id,
                organization_id=other_org.id,
                name="other key",
                prefix=other_prefix,
                key_hash=other_hash,
            )
        )
        session.commit()

        ids = {
            "indicator_id": str(indicator.id),
            "geography_id": str(geography.id),
            "factor_id": str(factor.id),
            "report_id": str(report.id),
            "api_key": plaintext,
            "other_api_key": other_plaintext,
        }

    monkeypatch.setattr(server, "get_session_factory", lambda: factory)
    monkeypatch.setenv("GRIDWISE_API_KEY", ids["api_key"])
    get_settings.cache_clear()
    yield ids
    get_settings.cache_clear()


def test_get_energy_series(world: dict[str, str]) -> None:
    result = server.get_energy_series(world["indicator_id"], world["geography_id"])

    assert len(result["points"]) == 2
    assert result["points"][0]["unit"] == "MWh"
    assert result["points"][0]["period_start"] == "2024-01-01"


def test_calculate_electricity_emissions(world: dict[str, str]) -> None:
    result = server.calculate_electricity_emissions("100", "MWh", world["factor_id"])

    assert result["result_unit"] == "kg CO2"
    assert result["normalized_value"] == "100.0" or result["normalized_value"] == "100"
    assert result["engine_version"] == "0.1.0"


def test_search_efficiency_guidance(world: dict[str, str]) -> None:
    result = server.search_efficiency_guidance("compressed air leaks")

    assert result["hits"]
    assert result["hits"][0]["document_title"] == "Compressed Air Systems"


def test_get_report(world: dict[str, str]) -> None:
    result = server.get_report(world["report_id"])

    assert result["id"] == world["report_id"]
    assert "Reproducibility manifest" in result["artifact"]


def test_get_report_of_other_organization_is_hidden(
    world: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GRIDWISE_API_KEY", world["other_api_key"])
    get_settings.cache_clear()

    with pytest.raises(ValueError, match="Report not found"):
        server.get_report(world["report_id"])


def test_invalid_api_key_is_rejected(
    world: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GRIDWISE_API_KEY", "gw_invalid")
    get_settings.cache_clear()

    with pytest.raises(ValueError, match="Invalid API key"):
        server.get_energy_series(world["indicator_id"], world["geography_id"])
