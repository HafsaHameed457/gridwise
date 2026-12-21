from collections.abc import Iterator
from dataclasses import dataclass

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


@dataclass
class SeededOrg:
    organization_id: str
    api_key: str


@pytest.fixture
def client_and_orgs() -> Iterator[tuple[TestClient, dict[str, SeededOrg]]]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    seeded: dict[str, SeededOrg] = {}
    with factory() as session:
        for slug, role in (("alpha", Role.ADMIN), ("beta", Role.MEMBER)):
            org = Organization(name=f"{slug.title()} Industries", slug=slug)
            user = User(email=f"{slug}@example.com")
            session.add_all([org, user])
            session.flush()
            session.add(Membership(user_id=user.id, organization_id=org.id, role=role))
            plaintext, prefix, key_hash = generate_api_key()
            session.add(
                ApiKey(
                    user_id=user.id,
                    organization_id=org.id,
                    name=f"{slug} key",
                    prefix=prefix,
                    key_hash=key_hash,
                )
            )
            seeded[slug] = SeededOrg(organization_id=str(org.id), api_key=plaintext)
        session.commit()

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, seeded


def _headers(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


def test_cannot_read_another_organization(
    client_and_orgs: tuple[TestClient, dict[str, SeededOrg]],
) -> None:
    client, orgs = client_and_orgs

    response = client.get(
        f"/api/v1/organizations/{orgs['beta'].organization_id}",
        headers=_headers(orgs["alpha"].api_key),
    )

    assert response.status_code == 404


def test_cannot_list_another_organizations_audit_events(
    client_and_orgs: tuple[TestClient, dict[str, SeededOrg]],
) -> None:
    client, orgs = client_and_orgs

    response = client.get(
        f"/api/v1/organizations/{orgs['beta'].organization_id}/audit-events",
        headers=_headers(orgs["alpha"].api_key),
    )

    assert response.status_code == 404


def test_member_cannot_list_audit_events(
    client_and_orgs: tuple[TestClient, dict[str, SeededOrg]],
) -> None:
    client, orgs = client_and_orgs

    response = client.get(
        f"/api/v1/organizations/{orgs['beta'].organization_id}/audit-events",
        headers=_headers(orgs["beta"].api_key),
    )

    assert response.status_code == 403


def test_reading_organization_is_audited_and_listable_by_admin(
    client_and_orgs: tuple[TestClient, dict[str, SeededOrg]],
) -> None:
    client, orgs = client_and_orgs
    alpha = orgs["alpha"]

    read = client.get(
        f"/api/v1/organizations/{alpha.organization_id}", headers=_headers(alpha.api_key)
    )
    events = client.get(
        f"/api/v1/organizations/{alpha.organization_id}/audit-events",
        headers=_headers(alpha.api_key),
    )

    assert read.status_code == 200
    assert read.json()["name"] == "Alpha Industries"
    assert events.status_code == 200
    assert [event["action"] for event in events.json()] == ["organization.read"]
