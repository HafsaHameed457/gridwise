import json
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.sources.connectors.eia import EIA_V2_SCHEMA_VERSION, parse_eia_v2_response
from gridwise.sources.models import DataSource
from gridwise.sources.registry import register_release

FIXTURE = Path(__file__).parents[2] / "fixtures" / "eia" / "electricity_rto_monthly.json"


def _engine() -> Engine:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def _payload() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return loaded


def test_register_release_is_idempotent() -> None:
    engine = _engine()
    parsed = parse_eia_v2_response(_payload())

    with Session(engine) as session:
        source = DataSource(
            publisher="U.S. Energy Information Administration",
            name="EIA electricity RTO",
            source_type="api",
            official_url="https://www.eia.gov/opendata/",
        )
        session.add(source)
        session.flush()

        first = register_release(
            session,
            source,
            external_release_id="eia-rto-2024-01",
            checksum=parsed.checksum,
            schema_version=EIA_V2_SCHEMA_VERSION,
        )
        session.commit()
        second = register_release(
            session,
            source,
            external_release_id="eia-rto-2024-01",
            checksum=parsed.checksum,
            schema_version=EIA_V2_SCHEMA_VERSION,
        )

        assert first.id == second.id
        assert first.checksum == parsed.checksum
        assert source.releases == [first]
