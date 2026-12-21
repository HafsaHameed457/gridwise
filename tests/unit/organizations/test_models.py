import uuid

import pytest
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.organizations.models import Organization


@pytest.fixture
def engine() -> Engine:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_organization_persists(engine: Engine) -> None:
    with Session(engine) as session:
        org = Organization(name="Acme Industries", slug="acme")
        session.add(org)
        session.commit()

        stored = session.get(Organization, org.id)

    assert stored is not None
    assert stored.name == "Acme Industries"
    assert stored.slug == "acme"
    assert isinstance(stored.id, uuid.UUID)
    assert stored.created_at is not None


def test_organization_slug_is_unique(engine: Engine) -> None:
    from sqlalchemy.exc import IntegrityError

    with Session(engine) as session:
        session.add(Organization(name="Acme Industries", slug="acme"))
        session.commit()

        session.add(Organization(name="Other Org", slug="acme"))
        with pytest.raises(IntegrityError):
            session.commit()
