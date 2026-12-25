from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings

# PostgreSQL cannot store the character U+0000
WITHOUT_NUL = r"^[^\x00]*$"


class HealthCheck(BaseModel):
    status: str
    environment: str
    version: str


class OllamaHealthCheck(BaseModel):
    status: str
    model: str
    available_models: list[str]


class LLMRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=settings.MAX_PROMPT_CHARS)
    system_prompt: str | None = Field(
        default=None, max_length=5000, description="Tells the model how to behave"
    )
    temperature: float = Field(
        default=0.7, ge=0, le=2, description="Higher values give more varied answers"
    )
    max_tokens: int | None = Field(
        default=None, ge=1, le=4096, description="Cuts the answer off after this many tokens"
    )


class LLMResponse(BaseModel):
    response: str
    model: str


class DocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255, pattern=WITHOUT_NUL)
    content: str = Field(min_length=1, max_length=settings.MAX_CONTENT_CHARS, pattern=WITHOUT_NUL)
    metadata: str | None = Field(
        default=None, max_length=5000, pattern=WITHOUT_NUL, description="Free text, not searched"
    )


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    content: str
    metadata: str | None = Field(validation_alias="doc_metadata")
    created_at: datetime
    updated_at: datetime


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=10000)
    limit: int = Field(default=5, ge=1, le=50, description="Largest number of results")


class DocumentSearchResult(BaseModel):
    id: int
    title: str
    content: str
    metadata: str | None
    similarity: float = Field(description="Cosine similarity: 1 means the same direction")


class DocumentSearchResponse(BaseModel):
    query: str
    results: list[DocumentSearchResult]
    count: int
