import pytest
from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.demo.seed import DemoAlreadySeeded, seed_demo
from gridwise.documents.embeddings import HashEmbedder
from gridwise.energy_data.models import Observation
from gridwise.organizations.models import Organization


def _engine() -> Engine:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_seed_creates_labelled_demo_data() -> None:
    with Session(_engine()) as session:
        result = seed_demo(session, embedder=HashEmbedder())
        session.commit()

        observations = session.scalar(select(func.count()).select_from(Observation))
        statuses = set(session.scalars(select(Observation.observation_status)))
        organization = session.get(Organization, result.organization_id)

    assert result.api_key.startswith("gw_")
    assert len(result.indicator_ids) == 3
    assert observations == 36
    assert statuses == {"synthetic"}
    assert organization is not None
    assert organization.name == "Acme Industries"


def test_seed_is_not_repeatable() -> None:
    with Session(_engine()) as session:
        seed_demo(session, embedder=HashEmbedder())
        session.commit()

        with pytest.raises(DemoAlreadySeeded):
            seed_demo(session, embedder=HashEmbedder())
