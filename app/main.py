import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api.v1.endpoints import health_check, router
from app.core.config import settings
from app.db.base import engine
from app.db.init_db import init_db
from app.middleware.error_handler import ErrorHandlerMiddleware
from app.middleware.rate_limiter import RateLimiterMiddleware
from app.middleware.request_logger import RequestLoggerMiddleware
from app.services.llm_service import LLMError

# Uvicorn sets up only its own loggers
logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("app").setLevel(settings.LOG_LEVEL)
if settings.LOG_LEVEL == "DEBUG":
    # SQLAlchemy logs each statement at this level
    logging.getLogger("sqlalchemy.engine").setLevel(logging.INFO)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await init_db()
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.APP_NAME,
    version=__version__,
    description=(
        "Stores documents, finds them by meaning with PostgreSQL and pgvector, "
        "and generates text with a local language model in Ollama."
    ),
    license_info={"name": "MIT License", "identifier": "MIT"},
    openapi_tags=[
        {"name": "Health", "description": "Whether the API and Ollama are running"},
        {"name": "LLM", "description": "Text from the local language model"},
        {"name": "Documents", "description": "Documents and the search by meaning"},
    ],
    lifespan=lifespan,
)

# The last one added runs first, so every response is logged and has the CORS headers
app.add_middleware(ErrorHandlerMiddleware)
app.add_middleware(RateLimiterMiddleware)
app.add_middleware(RequestLoggerMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    # Together with "*", this would let every website send requests with the user's cookies
    allow_credentials="*" not in settings.CORS_ORIGINS,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api/v1")
# The same check at an address without a version, for Docker and other probes
app.get("/api/health", tags=["Health"])(health_check)


@app.exception_handler(LLMError)
async def llm_error(request: Request, error: LLMError) -> JSONResponse:
    logger.error("Ollama request failed on %s: %s", request.url.path, error)
    return JSONResponse({"detail": "The language model did not answer."}, status_code=502)


@app.get("/", tags=["Root"])
async def root() -> dict[str, object]:
    """Show where the documentation and the health check are."""
    return {
        "name": settings.APP_NAME,
        "version": __version__,
        "environment": settings.ENVIRONMENT,
        "documentation": {
            "swagger_ui": app.docs_url,
            "redoc": app.redoc_url,
            "openapi_json": app.openapi_url,
        },
        "health": "/api/v1/health",
        "api_version": "v1",
    }
