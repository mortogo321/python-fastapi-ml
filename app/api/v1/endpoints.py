import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.api.v1.schemas import (
    DocumentCreate,
    DocumentResponse,
    DocumentSearchRequest,
    DocumentSearchResponse,
    DocumentSearchResult,
    HealthCheck,
    LLMRequest,
    LLMResponse,
    OllamaHealthCheck,
)
from app.core.config import settings
from app.db.base import get_db
from app.services.document_service import document_service
from app.services.llm_service import LLMError, llm_service

logger = logging.getLogger(__name__)
router = APIRouter()

Database = Annotated[AsyncSession, Depends(get_db)]
# The ids that fit into the column
DocumentId = Annotated[int, Path(ge=1, le=2**31 - 1)]


@router.get("/health", tags=["Health"])
async def health_check() -> HealthCheck:
    """Report that the API is running."""
    return HealthCheck(status="healthy", environment=settings.ENVIRONMENT, version=__version__)


@router.get("/health/ollama", tags=["Health"])
async def ollama_health_check() -> OllamaHealthCheck:
    """Report whether Ollama is running and has the language model."""
    try:
        models = await llm_service.list_models()
    except LLMError as error:
        logger.warning("Ollama health check failed: %s", error)
        raise HTTPException(503, "Ollama does not answer.") from error
    # Ollama adds ":latest" to a name without a tag
    if not {settings.OLLAMA_MODEL, f"{settings.OLLAMA_MODEL}:latest"} & set(models):
        raise HTTPException(503, f"The model {settings.OLLAMA_MODEL} is not installed in Ollama.")
    return OllamaHealthCheck(status="healthy", model=settings.OLLAMA_MODEL, available_models=models)


@router.post("/llm/generate", tags=["LLM"])
async def generate_text(request: LLMRequest) -> LLMResponse:
    """Generate text with the local language model."""
    text = await llm_service.generate(
        request.prompt, request.system_prompt, request.temperature, request.max_tokens
    )
    return LLMResponse(response=text, model=settings.OLLAMA_MODEL)


@router.post("/documents", status_code=201, tags=["Documents"])
async def create_document(document: DocumentCreate, db: Database) -> DocumentResponse:
    """Store a document so that a search can find it by meaning."""
    created = await document_service.create_document(
        db, document.title, document.content, document.metadata
    )
    return DocumentResponse.model_validate(created)


@router.get("/documents", tags=["Documents"])
async def list_documents(
    db: Database,
    skip: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> list[DocumentResponse]:
    """List the documents, the newest first."""
    documents = await document_service.list_documents(db, skip, limit)
    return [DocumentResponse.model_validate(document) for document in documents]


@router.get("/documents/{document_id}", tags=["Documents"])
async def get_document(document_id: DocumentId, db: Database) -> DocumentResponse:
    """Get one document."""
    document = await document_service.get_document(db, document_id)
    if document is None:
        raise HTTPException(404, f"Document with id {document_id} not found")
    return DocumentResponse.model_validate(document)


@router.post("/documents/search", tags=["Documents"])
async def search_documents(request: DocumentSearchRequest, db: Database) -> DocumentSearchResponse:
    """Find the documents whose meaning is closest to the query."""
    found = await document_service.search_similar_documents(db, request.query, request.limit)
    return DocumentSearchResponse(
        query=request.query,
        results=[
            DocumentSearchResult(
                id=document.id,
                title=document.title,
                content=document.content,
                metadata=document.doc_metadata,
                similarity=similarity,
            )
            for document, similarity in found
        ],
        count=len(found),
    )


@router.delete("/documents/{document_id}", status_code=204, tags=["Documents"])
async def delete_document(document_id: DocumentId, db: Database) -> None:
    """Delete one document."""
    if not await document_service.delete_document(db, document_id):
        raise HTTPException(404, f"Document with id {document_id} not found")
