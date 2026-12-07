from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    mode: Literal["semantic", "hybrid"] = "hybrid"
    top_k: int | None = Field(default=None, ge=1, le=100)
    min_score: float | None = Field(default=None, ge=0, le=1)
    collection_ids: list[str] = Field(default_factory=list, max_length=25)
    document_ids: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Search query must contain non-whitespace characters.")
        return normalized


class SearchResult(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    collection_id: str | None
    content: str
    score: float
    page_number: int | None
    section: str | None
    chunk_index: int
    metadata: dict[str, object]


class SearchResponse(BaseModel):
    query: str
    effective_query: str
    mode: Literal["semantic", "hybrid"]
    model: str
    model_version: str
    dimension: int
    results: list[SearchResult]
