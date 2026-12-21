import uuid

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=50)


class SearchHitResponse(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    document_url: str
    section_path: str
    text: str
    dense_score: float
    lexical_score: float
    fused_score: float


class SearchResponse(BaseModel):
    query: str
    hits: list[SearchHitResponse]
