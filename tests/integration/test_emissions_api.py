from collections.abc import Iterator
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from gridwise.api.main import create_app
from gridwise.db import Base, get_session
from gridwise.emissions.models import EmissionFactor
from gridwise.energy_data.models import Geography
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.models import ApiKey, Membership, Role, User
from gridwise.organizations.models import Organization
from gridwise.sources.models import DatasetRelease, DataSource


@pytest.fixture
def client_and_factor_id() -> Iterator[tuple[TestClient, str, str, str]]:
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
        source = DataSource(
            publisher="EPA", name="eGRID", source_type="xlsx", official_url="https://epa.gov/egrid"
        )
        geography = Geography(code="CAMX", name="CAMX", type="egrid_subregion", country_code="US")
        session.add_all([org, user, source, geography])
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
            external_release_id="eGRID2022",
            checksum="d" * 64,
            schema_version="egrid-csv-v1",
        )
        session.add(release)
        session.flush()
        factor = EmissionFactor(
            dataset_release_id=release.id,
            geography_id=geography.id,
            reporting_year=2022,
            pollutant="CO2",
            factor_value=Decimal("0.4"),
            factor_unit="kg CO2/MWh",
            factor_type="location-based grid average",
        )
        session.add(factor)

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
        ids = (str(factor.id), plaintext, other_plaintext)

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, *ids


def _body(factor_id: str, value: str = "125.5", unit: str = "MWh") -> dict[str, object]:
    return {
        "electricity_consumption": {"value": value, "unit": unit},
        "factor_id": factor_id,
    }


def test_calculate_requires_auth(client_and_factor_id: tuple[TestClient, str, str, str]) -> None:
    client, factor_id, _key, _other_key = client_and_factor_id

    assert client.post("/api/v1/emissions/calculate", json=_body(factor_id)).status_code == 401


def test_calculate_returns_trace(client_and_factor_id: tuple[TestClient, str, str, str]) -> None:
    client, factor_id, key, _other_key = client_and_factor_id

    response = client.post(
        "/api/v1/emissions/calculate",
        json=_body(factor_id),
        headers={"Authorization": f"Bearer {key}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert Decimal(str(body["result_value"])) == Decimal("50.20")
    assert body["result_unit"] == "kg CO2"
    assert body["factor_unit"] == "kg CO2/MWh"
    assert len(body["steps"]) == 3


def test_calculate_unknown_factor_is_404(
    client_and_factor_id: tuple[TestClient, str, str, str],
) -> None:
    client, _factor_id, key, _other_key = client_and_factor_id

    response = client.post(
        "/api/v1/emissions/calculate",
        json=_body("00000000-0000-0000-0000-000000000000"),
        headers={"Authorization": f"Bearer {key}"},
    )

    assert response.status_code == 404


def test_calculate_incompatible_unit_is_422(
    client_and_factor_id: tuple[TestClient, str, str, str],
) -> None:
    client, factor_id, key, _other_key = client_and_factor_id

    response = client.post(
        "/api/v1/emissions/calculate",
        json=_body(factor_id, unit="MW"),
        headers={"Authorization": f"Bearer {key}"},
    )

    assert response.status_code == 422


def test_calculation_is_persisted_and_retrievable(
    client_and_factor_id: tuple[TestClient, str, str, str],
) -> None:
    client, factor_id, key, _other_key = client_and_factor_id
    headers = {"Authorization": f"Bearer {key}"}

    created = client.post("/api/v1/emissions/calculate", json=_body(factor_id), headers=headers)
    calculation_id = created.json()["calculation_id"]
    fetched = client.get(f"/api/v1/emissions/calculations/{calculation_id}", headers=headers)

    assert fetched.status_code == 200
    body = fetched.json()
    assert body["id"] == calculation_id
    assert Decimal(str(body["result_value"])) == Decimal("50.20")
    assert body["input_payload"]["electricity_consumption"]["unit"] == "MWh"


def test_calculation_of_another_organization_is_hidden(
    client_and_factor_id: tuple[TestClient, str, str, str],
) -> None:
    client, factor_id, key, other_key = client_and_factor_id

    created = client.post(
        "/api/v1/emissions/calculate",
        json=_body(factor_id),
        headers={"Authorization": f"Bearer {key}"},
    )
    calculation_id = created.json()["calculation_id"]
    response = client.get(
        f"/api/v1/emissions/calculations/{calculation_id}",
        headers={"Authorization": f"Bearer {other_key}"},
    )

    assert response.status_code == 404


def test_unknown_calculation_is_404(
    client_and_factor_id: tuple[TestClient, str, str, str],
) -> None:
    client, _factor_id, key, _other_key = client_and_factor_id

    response = client.get(
        "/api/v1/emissions/calculations/00000000-0000-0000-0000-000000000000",
        headers={"Authorization": f"Bearer {key}"},
    )

    assert response.status_code == 404
