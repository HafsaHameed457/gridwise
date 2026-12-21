"""Track ingestion runs in the database so failures are visible and retryable."""

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from gridwise.sources.models import DataSource, IngestionJob

IngestRun = Callable[[], tuple[int, int]]


def run_ingestion_job(
    session: Session,
    *,
    source: DataSource,
    job_type: str,
    run: IngestRun,
) -> IngestionJob:
    """Execute run() and record its outcome.

    run() returns (records_inserted, records_skipped). On failure the data
    changes are rolled back but the failed job record is kept.
    """
    job = IngestionJob(data_source_id=source.id, job_type=job_type)
    session.add(job)
    session.commit()
    job_id = job.id

    try:
        inserted, skipped = run()
    except Exception as exc:
        session.rollback()
        failed = session.get(IngestionJob, job_id)
        if failed is not None:
            failed.status = "failed"
            failed.error_summary = str(exc)[:500]
            failed.finished_at = datetime.now(UTC)
            session.commit()
        raise

    finished = session.get(IngestionJob, job_id)
    assert finished is not None
    finished.status = "succeeded"
    finished.records_inserted = inserted
    finished.records_skipped = skipped
    finished.finished_at = datetime.now(UTC)
    session.commit()
    return finished
