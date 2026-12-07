from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    collection_id: str | None
    filename: str
    extension: str
    detected_mime_type: str
    size_bytes: int
    checksum_sha256: str
    status: str
    active_attempt_id: str | None
    replaces_document_id: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class UploadResult(BaseModel):
    filename: str
    accepted: bool
    document: DocumentResponse | None = None
    error_code: str | None = None
    detail: str | None = None


class UploadBatchResponse(BaseModel):
    results: list[UploadResult]
    accepted_count: int
    rejected_count: int


class ProcessingAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    attempt_number: int
    status: str
    extraction_metadata: dict[str, object]
    chunk_count: int
    error_code: str | None
    error_detail: str | None
    started_at: datetime
    completed_at: datetime | None


class DocumentDetailResponse(DocumentResponse):
    attempts: list[ProcessingAttemptResponse]


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    page: int
    page_size: int
    total: int


class DocumentPreviewResponse(BaseModel):
    document_id: str
    attempt_id: str
    text: str
    truncated: bool


class CollectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=500)


class CollectionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    name: str
    description: str
    created_at: datetime
    updated_at: datetime


class CollectionShareRequest(BaseModel):
    email: EmailStr
    permission: str = Field(pattern="^(read|manage)$")
