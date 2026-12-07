from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.exc import DBAPIError

from app.api.dependencies import DatabaseSession, require_permission
from app.core.errors import AppError
from app.core.permissions import PermissionCode
from app.db.models import User
from app.embeddings.types import EmbeddingError
from app.schemas.search import SearchRequest, SearchResponse
from app.services.search import search_authorized_chunks

router = APIRouter()
SearchUser = Annotated[
    User,
    Depends(require_permission(PermissionCode.DOCUMENT_READ)),
]


@router.post("/search", response_model=SearchResponse)
async def search_enterprise_knowledge(
    payload: SearchRequest,
    session: DatabaseSession,
    user: SearchUser,
) -> SearchResponse:
    try:
        return await search_authorized_chunks(
            session,
            user=user,
            request=payload,
        )
    except EmbeddingError as error:
        raise AppError(
            status_code=503 if error.retryable else 422,
            code=error.code,
            title="Knowledge search is unavailable",
            detail=error.detail,
        ) from error
    except DBAPIError as error:
        raise AppError(
            status_code=503,
            code="search_index_unavailable",
            title="Knowledge search is unavailable",
            detail="The enterprise search index could not complete the request.",
        ) from error
