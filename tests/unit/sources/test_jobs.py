import pytest
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.scheduler import run_scheduled
from gridwise.sources.jobs import run_ingestion_job
from gridwise.sources.models import DataSource, IngestionJob


def _engine() -> Engine:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def _source(session: Session) -> DataSource:
    source = DataSource(
        publisher="EIA", name="test", source_type="api", official_url="https://example.com"
    )
    session.add(source)
    session.commit()
    return source


def test_job_records_success() -> None:
    with Session(_engine()) as session:
        source = _source(session)

        job = run_ingestion_job(session, source=source, job_type="test", run=lambda: (3, 1))

        assert job.status == "succeeded"
        assert job.records_inserted == 3
        assert job.records_skipped == 1
        assert job.finished_at is not None


def test_job_records_failure() -> None:
    with Session(_engine()) as session:
        source = _source(session)

        def boom() -> tuple[int, int]:
            raise RuntimeError("source down")

        with pytest.raises(RuntimeError):
            run_ingestion_job(session, source=source, job_type="test", run=boom)

        job = session.scalars(select(IngestionJob)).one()

        assert job.status == "failed"
        assert job.error_summary is not None
        assert "source down" in job.error_summary


def test_scheduler_runs_requested_iterations() -> None:
    calls: list[int] = []

    runs = run_scheduled(lambda: calls.append(1), interval_seconds=0, iterations=3)

    assert runs == 3
    assert len(calls) == 3
