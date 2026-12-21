from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from gridwise.api.main import create_app
from gridwise.db import Base, get_session
from gridwise.documents.embeddings import HashEmbedder
from gridwise.documents.ingestion import ingest_text_document
from gridwise.identity.api_keys import generate_api_key
from gridwise.identity.models import ApiKey, Membership, Role, User
from gridwise.organizations.models import Organization

DOCUMENT = """# Compressed Air Systems

Leaks waste compressed air. Detect leaks with ultrasonic sensors.
"""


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
        ingest_text_document(
            session,
            publisher="DOE",
            title="Compressed Air Systems",
            url="https://example.com/compressed-air",
            document_type="guidance",
            text=DOCUMENT,
            embedder=HashEmbedder(),
        )
        session.commit()

    def override() -> Iterator[Session]:
        with factory() as session:
            yield session

    app = create_app()
    app.dependency_overrides[get_session] = override
    with TestClient(app) as client:
        yield client, plaintext


def test_search_requires_auth(client_and_key: tuple[TestClient, str]) -> None:
    client, _key = client_and_key

    response = client.post("/api/v1/knowledge/search", json={"query": "air leaks"})

    assert response.status_code == 401


def test_search_returns_ranked_hits(client_and_key: tuple[TestClient, str]) -> None:
    client, key = client_and_key

    response = client.post(
        "/api/v1/knowledge/search",
        json={"query": "compressed air leaks"},
        headers={"Authorization": f"Bearer {key}"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["query"] == "compressed air leaks"
    assert body["hits"]
    first = body["hits"][0]
    assert first["document_title"] == "Compressed Air Systems"
    assert first["section_path"] == "Compressed Air Systems"
    assert first["lexical_score"] > 0
