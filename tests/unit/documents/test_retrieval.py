from collections.abc import Sequence

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from gridwise.db import Base
from gridwise.documents.embeddings import HashEmbedder
from gridwise.documents.ingestion import ingest_text_document
from gridwise.documents.retrieval import search_chunks

COMPRESSED_AIR = """# Compressed Air

Leaks waste compressed air continuously. Detect leaks with ultrasonic sensors
during non-production hours and repair the largest ones first.
"""

SOLAR = """# Solar Tariffs

Net metering and time-of-use tariffs change the economics of rooftop solar.
"""


def _session() -> Session:
    engine: Engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def _ingest_all(session: Session, embedder: HashEmbedder) -> None:
    for title, text in (("Compressed Air", COMPRESSED_AIR), ("Solar Tariffs", SOLAR)):
        ingest_text_document(
            session,
            publisher="DOE",
            title=title,
            url=f"https://example.com/{title}",
            document_type="guidance",
            text=text,
            embedder=embedder,
        )
    session.commit()


def test_search_ranks_relevant_document_first() -> None:
    embedder = HashEmbedder()
    with _session() as session:
        _ingest_all(session, embedder)

        hits = search_chunks(session, "compressed air leaks", embedder=embedder)

    assert hits
    assert hits[0].document_title == "Compressed Air"
    assert hits[0].lexical_score > 0
    assert hits[0].section_path == "Compressed Air"


def test_search_with_no_documents_is_empty() -> None:
    embedder = HashEmbedder()
    with _session() as session:
        assert search_chunks(session, "anything", embedder=embedder) == []


def test_limit_is_respected() -> None:
    embedder = HashEmbedder()
    with _session() as session:
        _ingest_all(session, embedder)

        hits = search_chunks(session, "tariffs leaks", embedder=embedder, limit=1)

    assert len(hits) == 1


class OtherModelEmbedder:
    name = "other-model"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0, 0.0] for _ in texts]


def test_embeddings_from_another_model_are_not_compared() -> None:
    embedder = HashEmbedder()
    with _session() as session:
        _ingest_all(session, embedder)

        hits = search_chunks(session, "compressed air leaks", embedder=OtherModelEmbedder())

    assert hits
    assert all(hit.dense_score == 0.0 for hit in hits)
    assert hits[0].lexical_score > 0
