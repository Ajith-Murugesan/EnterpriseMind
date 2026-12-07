from functools import lru_cache

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_prefix="ENTERPRISEMIND_",
        extra="ignore",
    )

    app_name: str = "EnterpriseMind API"
    app_version: str = "0.1.0"
    environment: str = "development"
    docs_enabled: bool = True
    log_level: str = "INFO"
    observability_service_name: str = "enterprisemind-api"
    observability_sample_rate: float = Field(default=1.0, ge=0, le=1)
    langfuse_otel_endpoint: str | None = None
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None
    alert_provider_error_rate: float = Field(default=0.1, ge=0, le=1)
    alert_workflow_failure_rate: float = Field(default=0.1, ge=0, le=1)
    alert_p95_latency_ms: float = Field(default=5000, gt=0)
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])
    database_url: str = (
        "postgresql+asyncpg://enterprisemind:enterprisemind@localhost:5432/enterprisemind"
    )
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "development-only-change-me-at-least-32-bytes"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    refresh_cookie_name: str = "enterprisemind_refresh"
    refresh_cookie_secure: bool = False
    automatic_account_activation: bool = True
    llm_provider: str = "fake"
    groq_api_key: SecretStr | None = None
    groq_base_url: str = "https://api.groq.com"
    tavily_api_key: SecretStr | None = None
    tavily_max_results: int = Field(default=3, ge=1, le=5)
    llm_allowed_models: list[str] = Field(default_factory=lambda: ["fake-enterprise-model"])
    llm_default_model: str = "fake-enterprise-model"
    llm_temperature: float = Field(default=0.1, ge=0, le=2)
    llm_max_tokens: int = Field(default=2048, ge=1, le=32768)
    llm_timeout_seconds: float = Field(default=30, gt=0, le=300)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    structured_repair_attempts: int = Field(default=1, ge=0, le=2)
    conversation_soft_delete: bool = True
    conversation_page_size: int = Field(default=25, ge=1, le=100)
    conversation_context_tokens: int = Field(default=3000, ge=256, le=30000)
    conversation_summary_tokens: int = Field(default=500, ge=64, le=4000)
    memory_recent_message_limit: int = Field(default=20, ge=4, le=100)
    memory_recent_message_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    memory_workflow_state_ttl_seconds: int = Field(default=1800, ge=60, le=86400)
    memory_tool_result_ttl_seconds: int = Field(default=1800, ge=60, le=86400)
    conversation_retention_days: int = Field(default=365, ge=30, le=3650)
    deleted_conversation_grace_days: int = Field(default=30, ge=1, le=365)
    checkpoint_retention_days: int = Field(default=90, ge=7, le=3650)
    model_trace_retention_days: int = Field(default=90, ge=7, le=3650)
    guardrail_decision_retention_days: int = Field(default=365, ge=30, le=3650)
    document_storage_root: str = ".data/documents"
    document_max_file_bytes: int = Field(default=25 * 1024 * 1024, ge=1024)
    document_max_batch_files: int = Field(default=10, ge=1, le=100)
    document_max_text_characters: int = Field(default=10_000_000, ge=1000)
    document_chunk_size: int = Field(default=1200, ge=100, le=10000)
    document_chunk_overlap: int = Field(default=200, ge=0, le=5000)
    document_max_chunks: int = Field(default=5000, ge=1, le=50000)
    embedding_provider: str = "hash"
    embedding_model: str = "enterprisemind-hash-v1"
    embedding_model_version: str = "1"
    embedding_dimension: int = Field(default=384, ge=8, le=4096)
    embedding_normalize: bool = True
    embedding_batch_size: int = Field(default=32, ge=1, le=512)
    search_default_limit: int = Field(default=8, ge=1, le=50)
    search_max_limit: int = Field(default=25, ge=1, le=100)
    search_min_score: float = Field(default=0.15, ge=0, le=1)
    search_semantic_weight: float = Field(default=0.75, ge=0, le=1)
    search_query_rewrite_enabled: bool = False
    search_query_rewrite_max_terms: int = Field(default=64, ge=4, le=256)
    rag_top_k: int = Field(default=6, ge=1, le=25)
    rag_min_evidence_score: float = Field(default=0.2, ge=0, le=1)
    rag_context_tokens: int = Field(default=2400, ge=256, le=16000)
    rag_max_evidence_characters: int = Field(default=6000, ge=500, le=50000)
    tool_default_timeout_seconds: float = Field(default=10, gt=0, le=120)
    tool_max_calls_per_workflow: int = Field(default=8, ge=1, le=100)
    tool_max_recursion_depth: int = Field(default=2, ge=0, le=10)
    agent_max_nodes_per_workflow: int = Field(default=12, ge=2, le=100)
    agent_max_model_calls_per_workflow: int = Field(default=12, ge=1, le=100)
    agent_workflow_timeout_seconds: float = Field(default=60, gt=0, le=900)
    agent_node_timeout_seconds: float = Field(default=20, gt=0, le=300)
    agent_transient_retries: int = Field(default=1, ge=0, le=5)
    approval_expiry_minutes: int = Field(default=120, ge=5, le=10080)

    @model_validator(mode="after")
    def validate_document_configuration(self) -> "Settings":
        if self.document_chunk_overlap >= self.document_chunk_size:
            raise ValueError("Document chunk overlap must be smaller than chunk size.")
        return self

    @model_validator(mode="after")
    def validate_embedding_configuration(self) -> "Settings":
        if self.embedding_provider not in {"hash", "sentence-transformers"}:
            raise ValueError(
                "The embedding provider must be 'hash' or 'sentence-transformers'."
            )
        if self.search_default_limit > self.search_max_limit:
            raise ValueError("The default search limit cannot exceed the maximum.")
        if self.rag_top_k > self.search_max_limit:
            raise ValueError("The RAG result limit cannot exceed the search maximum.")
        return self

    @model_validator(mode="after")
    def validate_llm_configuration(self) -> "Settings":
        if self.llm_default_model not in self.llm_allowed_models:
            raise ValueError("The default LLM model must be present in the model allowlist.")
        if self.llm_provider == "groq" and (
            self.groq_api_key is None or not self.groq_api_key.get_secret_value()
        ):
            raise ValueError("ENTERPRISEMIND_GROQ_API_KEY is required for the Groq provider.")
        if self.llm_provider not in {"fake", "groq"}:
            raise ValueError("The LLM provider must be either 'fake' or 'groq'.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
