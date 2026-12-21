from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from gridwise.api.main import create_app
from gridwise.db import Base, get_session
from gridwise.documents.embeddings import HashEmbedder
from gridwise.documents.ingestion import ingest_text_document
from gridwise.emissions.models import EmissionFactor
from gridwise.energy_data.models import Geography, Indicator, Observation, Unit
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.models import ApiKey, Membership, Role, User
from gridwise.llm import LlmError, Narrator, get_narrator
from gridwise.organizations.models import Organization
from gridwise.sources.models import DatasetRelease, DataSource

GUIDANCE = """# Compressed Air Systems

Leaks waste compressed air. Detect leaks with ultrasonic sensors.
"""


@pytest.fixture
def client_and_ids() -> Iterator[tuple[TestClient, dict[str, str]]]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    ids: dict[str, str] = {}
    with factory() as session:
        org = Organization(name="Acme Industries", slug="acme")
        user = User(email="analyst@acme.example")
        unit = Unit(symbol="MWh", quantity_type="energy")
        source = DataSource(
            publisher="EIA",
            name="test source",
            source_type="api",
            official_url="https://example.com",
        )
        geography = Geography(code="US-TX", name="Texas", type="state", country_code="US")
        session.add_all([org, user, unit, source, geography])
        session.flush()

        session.add(Membership(user_id=user.id, organization_id=org.id, role=Role.MEMBER))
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
            checksum="f" * 64,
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
            "api_key": plaintext,
            "other_api_key": other_plaintext,
        }

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, ids


def _body(ids: dict[str, str]) -> dict[str, Any]:
    return {
        "indicator_id": ids["indicator_id"],
        "geography_id": ids["geography_id"],
        "factor_id": ids["factor_id"],
        "guidance_query": "compressed air leaks",
    }


def _override_narrator(client: TestClient, narrator: Narrator | None) -> None:
    app = client.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_narrator] = lambda: narrator


def test_report_creation_requires_auth(
    client_and_ids: tuple[TestClient, dict[str, str]],
) -> None:
    client, ids = client_and_ids

    assert client.post("/api/v1/reports", json=_body(ids)).status_code == 401


def test_report_is_generated_and_retrievable(
    client_and_ids: tuple[TestClient, dict[str, str]],
) -> None:
    client, ids = client_and_ids
    headers = {"Authorization": f"Bearer {ids['api_key']}"}

    created = client.post("/api/v1/reports", json=_body(ids), headers=headers)

    assert created.status_code == 201
    body = created.json()
    artifact = body["artifact"]
    assert "Total electricity: **200 MWh**" in artifact
    assert "Estimated emissions:" in artifact
    assert "kg CO2" in artifact
    assert "Compressed Air Systems" in artifact
    assert "Synthetic facility data: not used" in artifact
    assert body["reproducibility_manifest"]["embedding_model"] == "hash-v1"
    assert body["reproducibility_manifest"]["calculation_engine_version"] == "0.1.0"

    fetched = client.get(f"/api/v1/reports/{body['id']}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["artifact"] == artifact


def test_report_of_another_organization_is_hidden(
    client_and_ids: tuple[TestClient, dict[str, str]],
) -> None:
    client, ids = client_and_ids
    created = client.post(
        "/api/v1/reports",
        json=_body(ids),
        headers={"Authorization": f"Bearer {ids['api_key']}"},
    )

    response = client.get(
        f"/api/v1/reports/{created.json()['id']}",
        headers={"Authorization": f"Bearer {ids['other_api_key']}"},
    )

    assert response.status_code == 404


def test_report_includes_llm_narrative_when_requested(
    client_and_ids: tuple[TestClient, dict[str, str]],
) -> None:
    client, ids = client_and_ids
    _override_narrator(client, lambda prompt: "Generated summary text.")

    created = client.post(
        "/api/v1/reports",
        json={**_body(ids), "narrative": True},
        headers={"Authorization": f"Bearer {ids['api_key']}"},
    )

    assert created.status_code == 201
    body = created.json()
    assert "AI-generated summary" in body["artifact"]
    assert "Generated summary text." in body["artifact"]
    assert body["reproducibility_manifest"]["llm_narrative"] is True


def test_report_falls_back_when_narrative_fails(
    client_and_ids: tuple[TestClient, dict[str, str]],
) -> None:
    client, ids = client_and_ids

    def broken(prompt: str) -> str:
        raise LlmError("provider down")

    _override_narrator(client, broken)

    created = client.post(
        "/api/v1/reports",
        json={**_body(ids), "narrative": True},
        headers={"Authorization": f"Bearer {ids['api_key']}"},
    )

    assert created.status_code == 201
    body = created.json()
    assert "AI-generated summary" not in body["artifact"]
    assert body["reproducibility_manifest"]["llm_narrative"] is False
