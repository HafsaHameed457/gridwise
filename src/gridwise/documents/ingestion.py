import hashlib
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from gridwise.documents.chunking import chunk_markdown
from gridwise.documents.embeddings import Embedder
from gridwise.documents.models import Document, DocumentChunk


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def ingest_text_document(
    session: Session,
    *,
    publisher: str,
    title: str,
    url: str,
    document_type: str,
    text: str,
    publication_date: date | None = None,
    version: str | None = None,
    max_chars: int = 1200,
    embedder: Embedder | None = None,
) -> Document:
    """Store a document and its chunks, idempotently by content hash."""
    content_hash = text_hash(text)
    existing = session.scalar(select(Document).where(Document.content_hash == content_hash))
    if existing is not None:
        return existing

    document = Document(
        publisher=publisher,
        title=title,
        url=url,
        document_type=document_type,
        publication_date=publication_date,
        version=version,
        content_hash=content_hash,
    )
    session.add(document)
    session.flush()

    for chunk in chunk_markdown(text, max_chars=max_chars):
        embedding = embedder.embed([chunk.text])[0] if embedder is not None else None
        session.add(
            DocumentChunk(
                document_id=document.id,
                chunk_index=chunk.index,
                text=chunk.text,
                section_path=chunk.section_path,
                content_hash=text_hash(chunk.text),
                embedding=embedding,
                embedding_model=embedder.name if embedder is not None else None,
            )
        )
    return document
