from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.llm.types import ChatMessage, CompletionResponse


class ModelConfigurationUpdate(BaseModel):
    provider: str = Field(pattern="^(fake|groq)$")
    default_model: str = Field(min_length=1, max_length=120)
    allowed_models: list[str] = Field(min_length=1)
    temperature: float = Field(ge=0, le=2)
    max_tokens: int = Field(ge=1, le=32768)
    timeout_seconds: float = Field(gt=0, le=300)
    max_retries: int = Field(ge=0, le=5)

    @model_validator(mode="after")
    def validate_default_model(self) -> "ModelConfigurationUpdate":
        if self.default_model not in self.allowed_models:
            raise ValueError("The default model must be present in allowed_models.")
        if len(set(self.allowed_models)) != len(self.allowed_models):
            raise ValueError("allowed_models cannot contain duplicate entries.")
        return self


class ModelConfigurationResponse(ModelConfigurationUpdate):
    model_config = ConfigDict(from_attributes=True)

    id: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PromptVersionCreate(BaseModel):
    template: str = Field(min_length=1, max_length=50000)
    required_variables: list[str] = Field(default_factory=list)
    environment: str = Field(default="development", min_length=1, max_length=30)
    activate: bool = False


class PromptVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    environment: str
    version: int
    template: str
    required_variables: list[str]
    is_active: bool
    created_at: datetime


class PromptRenderRequest(BaseModel):
    environment: str = "development"
    variables: dict[str, Any] = Field(default_factory=dict)


class PromptRenderResponse(BaseModel):
    name: str
    version: int
    environment: str
    content: str


class CompletionExecutionRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    model: str | None = None
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=32768)
    prompt_name: str | None = None
    prompt_version: int | None = None
    prompt_environment: str = "development"
    prompt_variables: dict[str, Any] = Field(default_factory=dict)


class CompletionExecutionResponse(BaseModel):
    trace_id: str
    completion: CompletionResponse
