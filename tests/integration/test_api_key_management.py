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
        acme = Organization(name="Acme Industries", slug="acme")
        other = Organization(name="Other Industries", slug="other")
        admin = User(email="admin@acme.example")
        member = User(email="member@acme.example")
        other_admin = User(email="admin@other.example")
        session.add_all([acme, other, admin, member, other_admin])
        session.flush()

        session.add_all(
            [
                Membership(user_id=admin.id, organization_id=acme.id, role=Role.ADMIN),
                Membership(user_id=member.id, organization_id=acme.id, role=Role.MEMBER),
                Membership(user_id=other_admin.id, organization_id=other.id, role=Role.ADMIN),
            ]
        )
        for label, user, org in (
            ("admin", admin, acme),
            ("member", member, acme),
            ("other_admin", other_admin, other),
        ):
            plaintext, prefix, key_hash = generate_api_key()
            keys[label] = plaintext
            session.add(
                ApiKey(
                    user_id=user.id,
                    organization_id=org.id,
                    name=f"{label} key",
                    prefix=prefix,
                    key_hash=key_hash,
                )
            )
        keys["acme_org_id"] = str(acme.id)
        session.commit()

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, keys


def _headers(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def test_requires_auth(client_and_keys: tuple[TestClient, dict[str, str]]) -> None:
    client, _keys = client_and_keys

    assert client.post("/api/v1/auth/api-keys", json={"name": "ci"}).status_code == 401


def test_admin_creates_key_and_it_authenticates(
    client_and_keys: tuple[TestClient, dict[str, str]],
) -> None:
    client, keys = client_and_keys
    headers = _headers(keys["admin"])

    created = client.post("/api/v1/auth/api-keys", json={"name": "ci"}, headers=headers)

    assert created.status_code == 201
    plaintext = created.json()["plaintext"]
    assert plaintext.startswith("gw_")

    whoami = client.get("/api/v1/whoami", headers=_headers(plaintext))
    assert whoami.status_code == 200
    assert whoami.json()["organization_name"] == "Acme Industries"

    events = client.get(
        f"/api/v1/organizations/{keys['acme_org_id']}/audit-events", headers=headers
    )
    assert "api_key.created" in [event["action"] for event in events.json()]


def test_member_cannot_create_key(
    client_and_keys: tuple[TestClient, dict[str, str]],
) -> None:
    client, keys = client_and_keys

    response = client.post(
        "/api/v1/auth/api-keys", json={"name": "ci"}, headers=_headers(keys["member"])
    )

    assert response.status_code == 403


def test_admin_revokes_key(client_and_keys: tuple[TestClient, dict[str, str]]) -> None:
    client, keys = client_and_keys
    headers = _headers(keys["admin"])
    created = client.post("/api/v1/auth/api-keys", json={"name": "to-revoke"}, headers=headers)
    key_id = created.json()["id"]
    plaintext = created.json()["plaintext"]

    revoked = client.delete(f"/api/v1/auth/api-keys/{key_id}", headers=headers)

    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None
    assert client.get("/api/v1/whoami", headers=_headers(plaintext)).status_code == 401


def test_cannot_revoke_another_organizations_key(
    client_and_keys: tuple[TestClient, dict[str, str]],
) -> None:
    client, keys = client_and_keys
    created = client.post(
        "/api/v1/auth/api-keys",
        json={"name": "other key"},
        headers=_headers(keys["other_admin"]),
    )
    key_id = created.json()["id"]

    response = client.delete(f"/api/v1/auth/api-keys/{key_id}", headers=_headers(keys["admin"]))

    assert response.status_code == 404
