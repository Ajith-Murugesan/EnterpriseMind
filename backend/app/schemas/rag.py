from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class RagOutcome(StrEnum):
    ANSWERED = "answered"
    NO_EVIDENCE = "no_evidence"
    BELOW_THRESHOLD = "below_threshold"
    UNSUPPORTED_SCOPE = "unsupported_scope"
    UNANSWERABLE = "unanswerable"
    RETRIEVAL_FAILED = "retrieval_failed"
    GENERATION_FAILED = "generation_failed"
    CITATION_INVALID = "citation_invalid"


class RagQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    mode: Literal["semantic", "hybrid"] = "hybrid"
    collection_ids: list[str] = Field(default_factory=list, max_length=25)
    document_ids: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Question must contain non-whitespace characters.")
        return normalized


class RagEvidence(BaseModel):
    evidence_id: str
    document_id: str
    chunk_id: str
    filename: str
    score: float
    excerpt: str
    page_number: int | None
    section: str | None
    chunk_index: int


class RagCitation(BaseModel):
    evidence_id: str
    document_id: str
    chunk_id: str
    filename: str
    page_number: int | None
    section: str | None
    chunk_index: int
    score: float
    excerpt: str
    document_url: str
    source_url: str | None = None


class GroundedModelAnswer(BaseModel):
    answer: str = Field(min_length=1, max_length=12000)
    supported: bool
    uncertainty: str | None = Field(default=None, max_length=2000)
    citation_ids: list[str] = Field(default_factory=list, max_length=25)


class RagQueryResponse(BaseModel):
    outcome: RagOutcome
    answer: str
    uncertainty: str | None = None
    next_steps: list[str] = Field(default_factory=list)
    citations: list[RagCitation] = Field(default_factory=list)
    evidence: list[RagEvidence] = Field(default_factory=list)
    model: str | None = None
    trace_id: str | None = None


class RagSourceResponse(RagCitation):
    content: str
