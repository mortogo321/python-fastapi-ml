import importlib
import json
import math
import threading
from array import array
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app import main
from app.core.config import Settings, settings
from app.middleware import rate_limiter
from app.services.llm_service import LLMService, llm_service
from tests import fake_ollama
from tests.fake_sentence_transformers import SentenceTransformer, embed

DOCUMENT = {"title": "Office", "content": "The office opens at nine."}


def create(client: TestClient, title: str, content: str, metadata: str | None = None) -> Response:
    body = {"title": title, "content": content, "metadata": metadata}
    return client.post("/api/v1/documents", json=body)


def test_finds_the_closest_documents_first(client: TestClient) -> None:
    create(client, "Office", "The office opens at nine.")
    drill = create(client, "Drill", "Drill warranty: two years.", "tools").json()
    create(client, "Saw", "The saw has a warranty too.")

    response = client.post("/api/v1/documents/search", json={"query": "warranty drill", "limit": 2})

    body = response.json()
    assert (response.status_code, body["query"], body["count"]) == (200, "warranty drill", 2)
    assert [result["title"] for result in body["results"]] == ["Drill", "Saw"]
    closest = body["results"][0]
    # The query has two of the document's four words, so the vectors are 45 degrees apart
    assert closest.pop("similarity") == pytest.approx(math.cos(math.radians(45)))
    assert closest == {key: drill[key] for key in ("id", "title", "content", "metadata")}


def test_stores_lists_and_deletes_documents(client: TestClient) -> None:
    created = create(client, "Office", "The office opens at nine.", "rules")
    assert created.status_code == 201
    office = created.json()
    assert (office["title"], office["content"]) == ("Office", "The office opens at nine.")
    assert office["metadata"] == "rules"
    drill = create(client, "Drill", "The warranty of the drill is two years.").json()

    assert client.get("/api/v1/documents").json() == [drill, office]
    assert client.get("/api/v1/documents?limit=1").json() == [drill]
    assert client.get("/api/v1/documents?skip=1").json() == [office]

    address = f"/api/v1/documents/{office['id']}"
    assert client.get(address).json() == office
    assert client.delete(address).status_code == 204
    assert client.get(address).status_code == 404
    assert client.delete(address).status_code == 404
    assert client.get("/api/v1/documents").json() == [drill]


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("documents", DOCUMENT | {"title": ""}),
        ("documents", DOCUMENT | {"title": "x" * 256}),
        ("documents", DOCUMENT | {"title": "NUL \0"}),
        ("documents", DOCUMENT | {"content": ""}),
        ("documents", DOCUMENT | {"content": "x" * (settings.MAX_CONTENT_CHARS + 1)}),
        ("documents", DOCUMENT | {"content": "NUL \0"}),
        ("documents", DOCUMENT | {"metadata": "NUL \0"}),
        ("documents/search", {"query": ""}),
        ("documents/search", {"query": "office", "limit": 0}),
        ("documents/search", {"query": "office", "limit": 51}),
        ("llm/generate", {"prompt": ""}),
        ("llm/generate", {"prompt": "x" * (settings.MAX_PROMPT_CHARS + 1)}),
        ("llm/generate", {"prompt": "Hello", "temperature": 2.1}),
        ("llm/generate", {"prompt": "Hello", "max_tokens": 0}),
    ],
)
def test_refuses_an_invalid_post(client: TestClient, path: str, body: dict[str, Any]) -> None:
    assert client.post(f"/api/v1/{path}", json=body).status_code == 422


@pytest.mark.parametrize("path", ["documents/0", f"documents/{2**31}", "documents?limit=101"])
def test_refuses_an_invalid_address(client: TestClient, path: str) -> None:
    assert client.get(f"/api/v1/{path}").status_code == 422


def test_tells_the_model_which_text_is_the_query(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Some models need the two marked in different ways."""
    monkeypatch.setattr(SentenceTransformer, "encode_query", lambda self, text: embed("query"))
    create(client, "Office", "The office opens at nine.")
    create(client, "Query", "query")
    response = client.post("/api/v1/documents/search", json={"query": "office", "limit": 1})
    assert response.json()["results"][0]["title"] == "Query"


def test_loads_the_embedding_model_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(SentenceTransformer, "loaded", [])
    monkeypatch.setattr(SentenceTransformer, "downloaded", [])
    with ThreadPoolExecutor() as pool:
        responses = pool.map(lambda title: create(client, title, "text"), ["A", "B", "C"])
    assert [response.status_code for response in responses] == [201, 201, 201]
    assert SentenceTransformer.loaded == [settings.EMBEDDING_MODEL]
    assert SentenceTransformer.downloaded == []


def test_downloads_an_embedding_model_that_is_missing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(SentenceTransformer, "installed", False)
    monkeypatch.setattr(SentenceTransformer, "downloaded", [])
    assert create(client, "Office", "The office opens at nine.").status_code == 201
    assert SentenceTransformer.downloaded == [settings.EMBEDDING_MODEL]


def test_health_answers_while_the_embedding_model_works(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    working, answered = threading.Event(), threading.Event()

    def wait_and_embed(model: SentenceTransformer, text: str) -> array[float]:
        working.set()
        assert answered.wait(timeout=3), "The API did not answer while the model worked"
        return embed(text)

    monkeypatch.setattr(SentenceTransformer, "encode_document", wait_and_embed)
    with ThreadPoolExecutor() as pool:
        response = pool.submit(create, client, "Office", "The office opens at nine.")
        assert working.wait(timeout=30)
        assert client.get("/api/health").json()["status"] == "healthy"
        answered.set()
        assert response.result().status_code == 201


@pytest.mark.parametrize(
    ("body", "messages", "options"),
    [
        (
            {"prompt": "Say hello"},
            [{"role": "user", "content": "Say hello"}],
            {"temperature": 0.7},
        ),
        (
            {"prompt": "Hi", "system_prompt": "Be brief", "temperature": 0, "max_tokens": 5},
            [{"role": "system", "content": "Be brief"}, {"role": "user", "content": "Hi"}],
            {"temperature": 0, "num_predict": 5},
        ),
    ],
)
def test_passes_the_prompt_on_to_ollama(
    client: TestClient,
    body: dict[str, Any],
    messages: list[dict[str, str]],
    options: dict[str, float],
) -> None:
    response = client.post("/api/v1/llm/generate", json=body)
    assert (response.status_code, response.json()["model"]) == (200, "llama3.2")
    # The stand-in answers with the request
    assert json.loads(response.json()["response"]) == {
        "model": "llama3.2",
        "messages": messages,
        "options": options,
    }


def test_reports_that_ollama_is_ready(client: TestClient) -> None:
    response = client.get("/api/v1/health/ollama")
    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "model": "llama3.2",
        "available_models": ["llama3.2:latest"],
    }


@pytest.mark.parametrize(
    ("setting", "value", "health", "log"),
    [
        ("OLLAMA_MODEL", "other", "The model other is not installed in Ollama.", "not found"),
        ("OLLAMA_HOST", "http://127.0.0.1:1", "Ollama does not answer.", "Failed to connect"),
        ("OLLAMA_TIMEOUT", 0.1, "Ollama does not answer.", "ReadTimeout"),
    ],
)
def test_explains_in_the_log_why_ollama_failed(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    setting: str,
    value: Any,
    health: str,
    log: str,
) -> None:
    monkeypatch.setattr(settings, setting, value)
    monkeypatch.setattr(llm_service, "client", LLMService().client)
    if setting == "OLLAMA_TIMEOUT":
        monkeypatch.setattr(fake_ollama, "DELAY_SECONDS", 0.5)

    response = client.get("/api/v1/health/ollama")
    assert (response.status_code, response.json()) == (503, {"detail": health})

    response = client.post("/api/v1/llm/generate", json={"prompt": "Hello"})
    assert response.status_code == 502
    assert response.json() == {"detail": "The language model did not answer."}
    assert log in caplog.text


def test_limits_the_posts_of_each_client(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 2)
    client = TestClient(main.app, client=("203.0.113.7", 50000))
    # Requests that are not valid count too, and they need neither a model nor the database
    assert client.post("/api/v1/llm/generate").status_code == 422
    assert client.post("/api/v1/llm/generate").status_code == 422

    headers = {"X-Forwarded-For": "203.0.113.8", "Origin": "https://example.com"}
    response = client.post("/api/v1/llm/generate", headers=headers)
    assert response.status_code == 429
    assert 0 < int(response.headers["Retry-After"]) <= 60
    assert response.headers["Access-Control-Allow-Origin"] == "https://example.com"

    assert client.get("/api/health").status_code == 200
    other = TestClient(main.app, client=("203.0.113.8", 50000))
    assert other.post("/api/v1/llm/generate").status_code == 422

    monkeypatch.setattr(rate_limiter, "WINDOW_SECONDS", 0)
    assert client.post("/api/v1/llm/generate").status_code == 422


def test_hides_the_details_of_an_unexpected_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def fail(model: SentenceTransformer, text: str) -> None:
        raise RuntimeError("Cannot read /app/huggingface")

    monkeypatch.setattr(SentenceTransformer, "encode_document", fail)
    response = create(client, "Office", "The office opens at nine.")
    assert (response.status_code, response.json()) == (500, {"detail": "Internal server error"})
    assert response.headers["Access-Control-Allow-Origin"] == "https://example.com"
    assert "Cannot read /app/huggingface" in caplog.text


def test_logs_each_request_as_json(client: TestClient, caplog: pytest.LogCaptureFixture) -> None:
    client.get("/api/health")
    entry = json.loads(caplog.messages[-1])
    assert entry.pop("duration_ms") > 0
    assert entry == {"method": "GET", "path": "/api/health", "status": 200, "client": "testclient"}


def test_lets_only_known_websites_read_the_answers(client: TestClient) -> None:
    def allowed(origin: str) -> str | None:
        response = client.get("/api/health", headers={"Origin": origin})
        return response.headers.get("Access-Control-Allow-Origin")

    assert allowed("https://example.org") == "https://example.org"
    assert allowed("https://example.net") is None


def test_takes_no_cookies_when_every_website_is_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "CORS_ORIGINS", ["*"])
    client = TestClient(importlib.reload(main).app, headers={"Origin": "https://example.net"})
    headers = client.get("/api/health", headers={"Cookie": "session=1"}).headers
    assert "Access-Control-Allow-Credentials" not in headers


def test_reads_the_websites_from_a_json_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", '["https://example.com", "https://example.org"]')
    assert Settings().CORS_ORIGINS == ["https://example.com", "https://example.org"]
