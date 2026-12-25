import json
from typing import Annotated, Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    """Settings from environment variables or the .env file. The README describes each one."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    APP_NAME: str = "FastAPI ML Demo"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"  # noqa: S105
    POSTGRES_DB: str = "fastapi_ml_db"

    OLLAMA_HOST: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    OLLAMA_TIMEOUT: float = Field(default=300, gt=0)

    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    # pgvector cannot index vectors with more than 2000 dimensions
    VECTOR_DIMENSION: int = Field(default=384, ge=1, le=2000)

    MAX_PROMPT_CHARS: int = Field(default=10000, ge=100, le=100000)
    MAX_CONTENT_CHARS: int = Field(default=50000, ge=100, le=500000)
    RATE_LIMIT_PER_MINUTE: int = Field(default=60, ge=1)

    # NoDecode, because pydantic-settings itself would accept nothing but a JSON list
    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:8000",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def split_origins(cls, value: Any) -> Any:
        """Accept a JSON list or addresses separated by commas."""
        if not isinstance(value, str):
            return value
        if value.lstrip().startswith("["):
            return json.loads(value)
        return [origin.strip() for origin in value.split(",") if origin.strip()]

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_SERVER,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        )


settings = Settings()
