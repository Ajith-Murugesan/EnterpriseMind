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
    groq_base_url: str = "https://api.groq.com/openai/v1"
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
