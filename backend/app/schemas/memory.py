from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MemoryPreferenceInput(BaseModel):
    value: str = Field(min_length=1, max_length=500)


class MemoryPreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    preference_key: str
    preference_value: str
    source: str
    created_at: datetime
    updated_at: datetime


class MemoryPreferenceListResponse(BaseModel):
    items: list[MemoryPreferenceResponse]


class ConversationMemorySummary(BaseModel):
    id: str
    source_start_sequence: int
    source_end_sequence: int
    content: str
    token_estimate: int
    prompt_name: str
    prompt_version: int
    created_at: datetime


class ConversationMemoryResponse(BaseModel):
    conversation_id: str
    inherited_from_other_conversations: bool = False
    summaries: list[ConversationMemorySummary]
    recent_message_limit: int
    recent_message_ttl_seconds: int


class MemoryCleanupRequest(BaseModel):
    dry_run: bool = True


class MemoryCleanupResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    dry_run: bool
    status: str
    counts: dict[str, int]
    error_detail: str | None
    started_at: datetime
    completed_at: datetime | None
