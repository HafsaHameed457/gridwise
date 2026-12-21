from pathlib import Path

from sqlalchemy import Engine, create_engine, func, select
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.documents.ingestion import ingest_text_document, text_hash
from gridwise.documents.models import Document, DocumentChunk

FIXTURE = Path(__file__).parents[2] / "fixtures" / "doe" / "compressed_air_guidance.md"


def _engine() -> Engine:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def _ingest(session: Session, text: str) -> Document:
    return ingest_text_document(
        session,
        publisher="U.S. Department of Energy",
        title="Compressed Air Systems: Efficiency Guidance",
        url="https://example.com/doe/compressed-air",
        document_type="guidance",
        text=text,
    )


def test_ingests_document_with_chunks() -> None:
    text = FIXTURE.read_text(encoding="utf-8")

    with Session(_engine()) as session:
        document = _ingest(session, text)
        session.commit()

        chunk_count = session.scalar(select(func.count()).select_from(DocumentChunk))

        assert document.content_hash == text_hash(text)
        assert document.visibility == "public"
        assert chunk_count is not None and chunk_count > 1
        assert document.chunks[0].section_path


def test_ingestion_is_idempotent_by_content_hash() -> None:
    text = FIXTURE.read_text(encoding="utf-8")

    with Session(_engine()) as session:
        first = _ingest(session, text)
        session.commit()
        second = _ingest(session, text)
        session.commit()

        chunk_count = session.scalar(select(func.count()).select_from(DocumentChunk))

        assert first.id == second.id
        assert chunk_count == len(first.chunks)
