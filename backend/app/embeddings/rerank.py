from typing import Protocol

from app.schemas.search import SearchResult


class SearchReranker(Protocol):
    async def rerank(
        self,
        *,
        query: str,
        results: list[SearchResult],
    ) -> list[SearchResult]: ...


class IdentitySearchReranker:
    async def rerank(
        self,
        *,
        query: str,
        results: list[SearchResult],
    ) -> list[SearchResult]:
        return results
