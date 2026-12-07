import logging
import math
import re
from time import perf_counter

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.models import Document, DocumentChunk, User
from app.embeddings.providers import get_embedding_provider
from app.embeddings.types import EmbeddingError
from app.schemas.search import SearchRequest, SearchResponse, SearchResult
from app.services.document_access import accessible_documents

TERM_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
REWRITE_PREFIX = re.compile(
    r"^(?:please\s+)?(?:find|show|tell me|what is|what are|how do i|how can i)\s+",
    re.IGNORECASE,
)
logger = logging.getLogger(__name__)


async def search_authorized_chunks(
    session: AsyncSession,
    *,
    user: User,
    request: SearchRequest,
) -> SearchResponse:
    started_at = perf_counter()
    settings = get_settings()
    limit = request.top_k or settings.search_default_limit
    if limit > settings.search_max_limit:
        raise AppError(
            status_code=422,
            code="search_limit_exceeded",
            title="Search limit is too large",
            detail=f"Request at most {settings.search_max_limit} results.",
        )
    threshold = (
        request.min_score
        if request.min_score is not None
        else settings.search_min_score
    )
    provider = get_embedding_provider()
    effective_query = rewrite_search_query(
        request.query,
        enabled=settings.search_query_rewrite_enabled,
        max_terms=settings.search_query_rewrite_max_terms,
    )
    query_vector = await provider.embed_query(effective_query)
    if len(query_vector) != settings.embedding_dimension:
        raise EmbeddingError(
            code="embedding_dimension_mismatch",
            detail="Query embedding dimension does not match the search index.",
            retryable=False,
        )

    dialect = session.bind.dialect.name if session.bind is not None else ""
    if dialect == "postgresql":
        results = await _search_postgres(
            session,
            user=user,
            request=request,
            effective_query=effective_query,
            query_vector=query_vector,
            threshold=threshold,
            limit=limit,
        )
    else:
        results = await _search_portable(
            session,
            user=user,
            request=request,
            effective_query=effective_query,
            query_vector=query_vector,
            threshold=threshold,
            limit=limit,
        )
    response = SearchResponse(
        query=request.query,
        effective_query=effective_query,
        mode=request.mode,
        model=provider.descriptor.model,
        model_version=provider.descriptor.version,
        dimension=provider.descriptor.dimension,
        results=results,
    )
    logger.info(
        "enterprise_search_completed",
        extra={
            "search_mode": request.mode,
            "search_result_count": len(results),
            "search_duration_ms": round((perf_counter() - started_at) * 1000, 2),
            "embedding_model": provider.descriptor.model,
        },
    )
    return response


def rewrite_search_query(
    query: str,
    *,
    enabled: bool,
    max_terms: int,
) -> str:
    if not enabled:
        return query
    rewritten = REWRITE_PREFIX.sub("", query).strip()
    terms = rewritten.split()
    if len(terms) > max_terms:
        terms = terms[:max_terms]
    return " ".join(terms) or query


def _base_conditions(
    user: User,
    request: SearchRequest,
) -> list[object]:
    settings = get_settings()
    conditions: list[object] = [
        DocumentChunk.is_active.is_(True),
        DocumentChunk.embedding.is_not(None),
        DocumentChunk.embedding_dimension == settings.embedding_dimension,
        DocumentChunk.embedding_model == settings.embedding_model,
        DocumentChunk.embedding_version == settings.embedding_model_version,
        accessible_documents(user),
    ]
    if request.collection_ids:
        conditions.append(Document.collection_id.in_(request.collection_ids))
    if request.document_ids:
        conditions.append(Document.id.in_(request.document_ids))
    return conditions


async def _search_postgres(
    session: AsyncSession,
    *,
    user: User,
    request: SearchRequest,
    effective_query: str,
    query_vector: list[float],
    threshold: float,
    limit: int,
) -> list[SearchResult]:
    distance = DocumentChunk.embedding.cosine_distance(query_vector)
    semantic_score = 1 - distance
    score = semantic_score
    if request.mode == "hybrid":
        document_vector = func.to_tsvector("english", DocumentChunk.content)
        query = func.websearch_to_tsquery("english", effective_query)
        lexical_score = func.least(func.ts_rank_cd(document_vector, query) * 4, 1)
        weight = get_settings().search_semantic_weight
        score = semantic_score * weight + lexical_score * (1 - weight)
    statement = (
        select(DocumentChunk, Document, score.label("search_score"))
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(*_base_conditions(user, request), score >= threshold)
        .order_by(
            score.desc(),
            Document.id,
            DocumentChunk.chunk_index,
        )
        .limit(limit)
    )
    rows = (await session.execute(statement)).all()
    return [
        _result(chunk=chunk, document=document, score=float(search_score))
        for chunk, document, search_score in rows
    ]


async def _search_portable(
    session: AsyncSession,
    *,
    user: User,
    request: SearchRequest,
    effective_query: str,
    query_vector: list[float],
    threshold: float,
    limit: int,
) -> list[SearchResult]:
    rows = (
        await session.execute(
            select(DocumentChunk, Document)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(*_base_conditions(user, request))
        )
    ).all()
    query_terms = set(TERM_PATTERN.findall(effective_query.casefold()))
    ranked: list[tuple[float, DocumentChunk, Document]] = []
    for chunk, document in rows:
        vector = [float(value) for value in chunk.embedding]
        semantic_score = _cosine_similarity(query_vector, vector)
        score = semantic_score
        if request.mode == "hybrid":
            content_terms = set(TERM_PATTERN.findall(chunk.content.casefold()))
            lexical_score = (
                len(query_terms & content_terms) / len(query_terms)
                if query_terms
                else 0
            )
            weight = get_settings().search_semantic_weight
            score = semantic_score * weight + lexical_score * (1 - weight)
        if score >= threshold:
            ranked.append((score, chunk, document))
    ranked.sort(key=lambda item: (-item[0], item[2].id, item[1].chunk_index))
    return [
        _result(chunk=chunk, document=document, score=score)
        for score, chunk, document in ranked[:limit]
    ]


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise EmbeddingError(
            code="embedding_dimension_mismatch",
            detail="Stored embedding dimension does not match the query vector.",
            retryable=False,
        )
    denominator = math.sqrt(sum(value * value for value in left)) * math.sqrt(
        sum(value * value for value in right)
    )
    if denominator == 0:
        return 0
    similarity = sum(a * b for a, b in zip(left, right, strict=True)) / denominator
    return max(0.0, min(1.0, similarity))


def _result(
    *,
    chunk: DocumentChunk,
    document: Document,
    score: float,
) -> SearchResult:
    return SearchResult(
        chunk_id=chunk.id,
        document_id=document.id,
        filename=document.filename,
        collection_id=document.collection_id,
        content=chunk.content,
        score=round(score, 6),
        page_number=chunk.page_number,
        section=chunk.section,
        chunk_index=chunk.chunk_index,
        metadata=chunk.chunk_metadata,
    )
