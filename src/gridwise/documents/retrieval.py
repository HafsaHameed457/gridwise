"""Hybrid retrieval: dense cosine similarity + BM25 lexical scoring, fused with RRF.

This runs in Python over the candidate chunk set. Once deployed on Postgres the
same contract can be backed by pgvector and full-text search with SQL-side
ranking; scores and result shape stay the same.
"""

import math
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from gridwise.documents.embeddings import Embedder, cosine_similarity
from gridwise.documents.models import DocumentChunk
from gridwise.documents.text import tokenize

_BM25_K1 = 1.5
_BM25_B = 0.75
_RRF_K = 60
# Upper bound on chunks scored in Python per query. On Postgres the GIN
# full-text index narrows this to matching chunks first; the cap keeps
# worst-case latency bounded for very common terms.
_CANDIDATE_LIMIT = 1000


@dataclass(frozen=True)
class SearchHit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    document_url: str
    section_path: str
    text: str
    dense_score: float
    lexical_score: float
    fused_score: float


def _bm25_scores(query_terms: Sequence[str], documents: Sequence[Sequence[str]]) -> list[float]:
    count = len(documents)
    if count == 0:
        return []
    avgdl = sum(len(doc) for doc in documents) / count
    unique_terms = set(query_terms)
    scores: list[float] = []
    for doc in documents:
        score = 0.0
        dl = len(doc)
        for term in unique_terms:
            tf = doc.count(term)
            if tf == 0:
                continue
            df = sum(1 for other in documents if term in other)
            idf = math.log((count - df + 0.5) / (df + 0.5) + 1)
            denominator = tf + _BM25_K1 * (1 - _BM25_B + _BM25_B * dl / avgdl) if avgdl else tf
            score += idf * (tf * (_BM25_K1 + 1)) / denominator
        scores.append(score)
    return scores


def _rrf_weights(scores: Sequence[float]) -> dict[int, float]:
    ranking = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
    return {index: 1.0 / (_RRF_K + rank) for rank, index in enumerate(ranking, start=1)}


def _dense_score(query_vector: Sequence[float], chunk: DocumentChunk, embedder_name: str) -> float:
    # Only compare vectors produced by the same embedding model.
    if not chunk.embedding or chunk.embedding_model != embedder_name:
        return 0.0
    embedding = chunk.embedding
    if len(embedding) != len(query_vector):
        return 0.0
    return cosine_similarity(query_vector, embedding)


def _candidate_chunks(session: Session, query: str) -> list[DocumentChunk]:
    """Cheaply narrow the chunks that need scoring.

    On Postgres, full-text search uses the GIN index on the chunk text, so only
    matching rows are loaded. Other dialects (used in tests) scan at most
    _CANDIDATE_LIMIT rows. Scoring then runs in Python over this candidate set.
    """
    stmt = (
        select(DocumentChunk)
        .options(joinedload(DocumentChunk.document))
        .order_by(DocumentChunk.id)
        .limit(_CANDIDATE_LIMIT)
    )
    if session.get_bind().dialect.name == "postgresql":
        tsquery = func.plainto_tsquery("english", query)
        tsvector = func.to_tsvector("english", DocumentChunk.text)
        stmt = stmt.where(tsvector.op("@@")(tsquery))

    chunks = list(session.scalars(stmt))
    if chunks:
        return chunks

    # No lexical match (or non-Postgres): fall back to a bounded scan so
    # dense-only matches still have a chance.
    return list(
        session.scalars(
            select(DocumentChunk)
            .options(joinedload(DocumentChunk.document))
            .order_by(DocumentChunk.id)
            .limit(_CANDIDATE_LIMIT)
        )
    )


def search_chunks(
    session: Session,
    query: str,
    *,
    embedder: Embedder,
    limit: int = 10,
) -> list[SearchHit]:
    """Rank chunks for a query. Returns at most limit hits with a non-zero signal."""
    chunks = _candidate_chunks(session, query)
    if not chunks:
        return []

    query_vector = embedder.embed([query])[0]
    query_terms = tokenize(query)
    tokenized = [tokenize(chunk.text) for chunk in chunks]

    dense_scores = [_dense_score(query_vector, chunk, embedder.name) for chunk in chunks]
    lexical_scores = _bm25_scores(query_terms, tokenized)

    dense_rank = _rrf_weights(dense_scores)
    lexical_rank = _rrf_weights(lexical_scores)
    fused = [
        dense_rank.get(index, 0.0) + lexical_rank.get(index, 0.0) for index in range(len(chunks))
    ]

    hits = [
        SearchHit(
            chunk_id=chunk.id,
            document_id=chunk.document.id,
            document_title=chunk.document.title,
            document_url=chunk.document.url,
            section_path=chunk.section_path,
            text=chunk.text,
            dense_score=dense_scores[index],
            lexical_score=lexical_scores[index],
            fused_score=fused[index],
        )
        for index, chunk in enumerate(chunks)
        if dense_scores[index] > 0 or lexical_scores[index] > 0
    ]
    hits.sort(key=lambda hit: (-hit.fused_score, -hit.dense_score, str(hit.chunk_id)))
    return hits[:limit]
