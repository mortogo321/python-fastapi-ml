import asyncio
import os
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import create_async_engine

# The app reads its settings when it is imported. These win over the ones in a .env file.
os.environ |= {
    "POSTGRES_DB": "fastapi_ml_test",
    "OLLAMA_MODEL": "llama3.2",
    "VECTOR_DIMENSION": "384",
    "RATE_LIMIT_PER_MINUTE": "1000",
    "CORS_ORIGINS": "https://example.com, https://example.org",
    "LOG_LEVEL": "INFO",
}

from app.core.config import settings
from app.db.base import engine
from app.main import app
from app.models.document import Document
from app.services.embedding_service import embedding_service
from app.services.llm_service import LLMService, llm_service
from tests import fake_ollama, fake_sentence_transformers


@contextmanager
def serve(app: FastAPI) -> Iterator[str]:
    """Run an app on a free port and give its URL."""
    server = uvicorn.Server(uvicorn.Config(app, port=0, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            assert thread.is_alive(), "The server did not start"
            time.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join()


@pytest.fixture(scope="session")
def ollama_url() -> Iterator[str]:
    with serve(fake_ollama.app) as url:
        yield url


async def create_database() -> None:
    """Create a database for the tests only, so that they never touch your documents."""
    server = create_async_engine(
        settings.database_url.set(database="postgres"), isolation_level="AUTOCOMMIT"
    )
    async with server.connect() as connection:
        query = text("SELECT 1 FROM pg_database WHERE datname = :name")
        if not await connection.scalar(query, {"name": settings.POSTGRES_DB}):
            await connection.execute(text(f"CREATE DATABASE {settings.POSTGRES_DB}"))
    await server.dispose()


@pytest.fixture(scope="session")
def database() -> None:
    asyncio.run(create_database())


async def delete_documents() -> None:
    async with engine.begin() as connection:
        await connection.execute(delete(Document))


@pytest.fixture
def client(
    database: None, ollama_url: str, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """Start the app without documents, and with stand-ins for both models."""
    monkeypatch.setattr(settings, "OLLAMA_HOST", ollama_url)
    monkeypatch.setattr(llm_service, "client", LLMService().client)
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake_sentence_transformers)
    monkeypatch.setattr(embedding_service, "model", None)
    with TestClient(app, headers={"Origin": "https://example.com"}) as client:
        assert client.portal
        client.portal.call(delete_documents)
        yield client
