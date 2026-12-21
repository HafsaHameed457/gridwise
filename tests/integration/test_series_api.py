from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from gridwise.api.main import create_app
from gridwise.db import Base, get_session
from gridwise.energy_data.models import Geography, Indicator, Observation, Unit
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.models import ApiKey, Membership, Role, User
from gridwise.organizations.models import Organization
from gridwise.sources.models import DatasetRelease, DataSource


@pytest.fixture
def client_and_ids() -> Iterator[tuple[TestClient, str, str, str]]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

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
            checksum="b" * 64,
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
        session.add(
            Observation(
                indicator_id=indicator.id,
                geography_id=geography.id,
                period_start=date(2024, 1, 1),
                period_end=date(2024, 1, 31),
                value=Decimal("10.5"),
                unit_id=unit.id,
                dataset_release_id=release.id,
            )
        )
        session.commit()
        ids = (str(indicator.id), str(geography.id), plaintext)

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, *ids


def test_series_endpoint_requires_auth(
    client_and_ids: tuple[TestClient, str, str, str],
) -> None:
    client, indicator_id, geography_id, _key = client_and_ids

    response = client.get(f"/api/v1/series?indicator_id={indicator_id}&geography_id={geography_id}")

    assert response.status_code == 401


def test_series_endpoint_returns_points(client_and_ids: tuple[TestClient, str, str, str]) -> None:
    client, indicator_id, geography_id, key = client_and_ids

    response = client.get(
        f"/api/v1/series?indicator_id={indicator_id}&geography_id={geography_id}",
        headers={"Authorization": f"Bearer {key}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["indicator_id"] == indicator_id
    assert len(body["points"]) == 1
    assert body["points"][0]["unit"] == "MWh"
    assert Decimal(str(body["points"][0]["value"])) == Decimal("10.5")
