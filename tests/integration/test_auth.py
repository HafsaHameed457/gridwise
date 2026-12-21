from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from gridwise.api.main import create_app
from gridwise.db import Base, get_session
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.models import ApiKey, Membership, Role, User
from gridwise.organizations.models import Organization


@pytest.fixture
def client_and_keys() -> Iterator[tuple[TestClient, dict[str, str]]]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    keys: dict[str, str] = {}
    with factory() as session:
        org = Organization(name="Acme Industries", slug="acme")
        user = User(email="analyst@acme.example")
        session.add_all([org, user])
        session.flush()
        session.add(Membership(user_id=user.id, organization_id=org.id, role=Role.ADMIN))

        def add_key(name: str, **kwargs: Any) -> None:
            plaintext, prefix, key_hash = generate_api_key()
            keys[name] = plaintext
            session.add(
                ApiKey(
                    organization_id=org.id,
                    user_id=user.id,
                    name=name,
                    prefix=prefix,
                    key_hash=key_hash,
                    **kwargs,
                )
            )

        add_key("valid")
        add_key("revoked", revoked_at=datetime.now(UTC))
        add_key("expired", expires_at=datetime(2000, 1, 1, tzinfo=UTC))
        session.commit()

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, keys


def test_whoami_with_valid_key(client_and_keys: tuple[TestClient, dict[str, str]]) -> None:
    client, keys = client_and_keys

    response = client.get("/api/v1/whoami", headers={"Authorization": f"Bearer {keys['valid']}"})

    assert response.status_code == 200
    assert response.json()["organization_name"] == "Acme Industries"


def test_whoami_without_key_is_rejected(
    client_and_keys: tuple[TestClient, dict[str, str]],
) -> None:
    client, _ = client_and_keys

    assert client.get("/api/v1/whoami").status_code == 401


def test_whoami_with_unknown_key_is_rejected(
    client_and_keys: tuple[TestClient, dict[str, str]],
) -> None:
    client, _ = client_and_keys

    response = client.get("/api/v1/whoami", headers={"Authorization": "Bearer gw_unknown"})

    assert response.status_code == 401


def test_whoami_with_revoked_key_is_rejected(
    client_and_keys: tuple[TestClient, dict[str, str]],
) -> None:
    client, keys = client_and_keys

    response = client.get("/api/v1/whoami", headers={"Authorization": f"Bearer {keys['revoked']}"})

    assert response.status_code == 401


def test_whoami_with_expired_key_is_rejected(
    client_and_keys: tuple[TestClient, dict[str, str]],
) -> None:
    client, keys = client_and_keys

    response = client.get("/api/v1/whoami", headers={"Authorization": f"Bearer {keys['expired']}"})

    assert response.status_code == 401
