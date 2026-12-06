from functools import lru_cache

from pydantic import Field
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
