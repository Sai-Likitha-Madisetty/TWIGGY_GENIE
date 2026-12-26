from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "sqlite:///./twiggy.db"
    jwt_secret: str = "development-only-change-me"
    jwt_expire_minutes: int = 60 * 24 * 7
    frontend_origins: str = "http://localhost:3000"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    mcp_issuer_url: str = "http://localhost:8000"
    mcp_resource_url: str = "http://localhost:8000/mcp"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.app_env.lower() in {"production", "prod"} and (
            len(self.jwt_secret) < 32
            or self.jwt_secret.startswith(("development-only", "replace-this", "change-me"))
        ):
            raise ValueError("Production requires a JWT_SECRET of at least 32 characters")
        return self

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
