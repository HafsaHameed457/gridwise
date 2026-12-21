from fastapi import APIRouter

from gridwise.config import get_settings
from gridwise.documents.embeddings import get_embedder
from gridwise.documents.retrieval import search_chunks
from gridwise.documents.schemas import SearchHitResponse, SearchRequest, SearchResponse
from gridwise.identity.dependencies import OrganizationDep, SessionDep

router = APIRouter(prefix=get_settings().api_v1_prefix, tags=["knowledge"])


@router.post("/knowledge/search", response_model=SearchResponse)
def search_knowledge(
    request: SearchRequest,
    _organization: OrganizationDep,
    session: SessionDep,
) -> SearchResponse:
    hits = search_chunks(session, request.query, embedder=get_embedder(), limit=request.limit)
    return SearchResponse(
        query=request.query,
        hits=[
            SearchHitResponse(
                chunk_id=hit.chunk_id,
                document_id=hit.document_id,
                document_title=hit.document_title,
                document_url=hit.document_url,
                section_path=hit.section_path,
                text=hit.text,
                dense_score=hit.dense_score,
                lexical_score=hit.lexical_score,
                fused_score=hit.fused_score,
            )
            for hit in hits
        ],
    )
