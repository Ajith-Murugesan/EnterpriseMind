from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.rag import RagCitation, RagOutcome


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=160)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=160)


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    status: str
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    items: list[ConversationResponse]
    page: int
    page_size: int
    total: int


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    sequence: int
    role: str
    content: str
    status: str
    client_request_id: str | None
    parent_message_id: str | None
    model_name: str | None
    prompt_name: str | None
    prompt_version: int | None
    token_usage: dict[str, object] | None
    error_code: str | None
    created_at: datetime
    completed_at: datetime | None
    citations: list[RagCitation] = Field(default_factory=list)
    citation_status: str = "none"
    rag_outcome: RagOutcome | None = None


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse]


class ChatStreamRequest(BaseModel):
    content: str = Field(min_length=1, max_length=20000)
    client_request_id: str = Field(min_length=8, max_length=100)
    web_search: bool = False


class GroundedChatRequest(ChatStreamRequest):
    collection_ids: list[str] = Field(default_factory=list, max_length=25)
    document_ids: list[str] = Field(default_factory=list, max_length=50)


class MessageListResponse(BaseModel):
    items: list[MessageResponse]
