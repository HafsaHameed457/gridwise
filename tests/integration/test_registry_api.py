from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from gridwise.api.main import create_app
from gridwise.db import Base, get_session
from gridwise.energy_data.models import Geography, Indicator, Unit
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.models import ApiKey, Membership, Role, User
from gridwise.organizations.models import Organization
from gridwise.sources.models import DatasetRelease, DataSource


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
            name="EIA electricity",
            source_type="api",
            official_url="https://www.eia.gov/opendata/",
        )
        geography = Geography(code="TX", name="Texas", type="state", country_code="US")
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
            external_release_id="eia-elec-2024",
            reporting_year=2024,
            checksum="a" * 64,
            schema_version="eia-v2",
        )
        indicator = Indicator(
            source_id=source.id,
            external_code="EIA.ELEC.TX.1.ALL.GENERATION",
            name="Texas electric utility generation",
            unit_id=unit.id,
            frequency="monthly",
        )
        session.add_all([release, indicator])
        session.commit()

        ids = {
            "source_id": str(source.id),
            "release_id": str(release.id),
            "indicator_id": str(indicator.id),
            "geography_id": str(geography.id),
            "api_key": plaintext,
        }

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, ids


def _headers(ids: dict[str, str]) -> dict[str, str]:
    return {"Authorization": f"Bearer {ids['api_key']}"}


def test_registry_requires_auth(client_and_ids: tuple[TestClient, dict[str, str]]) -> None:
    client, _ids = client_and_ids

    assert client.get("/api/v1/sources").status_code == 401


def test_sources_and_releases(client_and_ids: tuple[TestClient, dict[str, str]]) -> None:
    client, ids = client_and_ids
    headers = _headers(ids)

    sources = client.get("/api/v1/sources", headers=headers)
    source = client.get(f"/api/v1/sources/{ids['source_id']}", headers=headers)
    releases = client.get(f"/api/v1/sources/{ids['source_id']}/releases", headers=headers)
    missing = client.get("/api/v1/sources/00000000-0000-0000-0000-000000000000", headers=headers)

    assert sources.status_code == 200
    assert sources.json()[0]["name"] == "EIA electricity"
    assert source.json()["publisher"] == "EIA"
    assert [release["external_release_id"] for release in releases.json()] == ["eia-elec-2024"]
    assert missing.status_code == 404


def test_indicators_and_geographies(
    client_and_ids: tuple[TestClient, dict[str, str]],
) -> None:
    client, ids = client_and_ids
    headers = _headers(ids)

    indicators = client.get("/api/v1/indicators", headers=headers)
    filtered = client.get(f"/api/v1/indicators?source_id={ids['source_id']}", headers=headers)
    none_matching = client.get(
        "/api/v1/indicators?source_id=00000000-0000-0000-0000-000000000000", headers=headers
    )
    geographies = client.get("/api/v1/geographies", headers=headers)

    assert indicators.status_code == 200
    assert indicators.json()[0]["external_code"] == "EIA.ELEC.TX.1.ALL.GENERATION"
    assert len(filtered.json()) == 1
    assert none_matching.json() == []
    assert geographies.json()[0]["code"] == "TX"
