from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from gridwise.api.main import create_app
from gridwise.db import Base, get_session
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.models import ApiKey, Membership, Role, User
from gridwise.observability import REQUEST_ID_HEADER
from gridwise.organizations.models import Organization


@pytest.fixture
def client_and_key() -> Iterator[tuple[TestClient, str]]:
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
        session.add_all([org, user])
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
        session.commit()

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, plaintext


def test_request_id_is_generated_and_echoed(
    client_and_key: tuple[TestClient, str],
) -> None:
    client, _key = client_and_key

    generated = client.get("/health")
    echoed = client.get("/health", headers={REQUEST_ID_HEADER: "test-request-id"})

    assert generated.headers[REQUEST_ID_HEADER]
    assert echoed.headers[REQUEST_ID_HEADER] == "test-request-id"


def test_metrics_requires_auth(client_and_key: tuple[TestClient, str]) -> None:
    client, _key = client_and_key

    assert client.get("/metrics").status_code == 401


def test_metrics_reports_counters(client_and_key: tuple[TestClient, str]) -> None:
    client, key = client_and_key
    client.get("/health")

    response = client.get("/metrics", headers={"Authorization": f"Bearer {key}"})

    assert response.status_code == 200
    assert "http_requests_total" in response.text
    assert "http_request_duration_ms_avg" in response.text
