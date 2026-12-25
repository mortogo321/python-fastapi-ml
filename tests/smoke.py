"""Checks the running Docker stack from the outside. Not part of the normal tests: make smoke"""

import httpx2
import pytest

URL = "http://localhost:8000/api/v1"


def test_finds_a_sample_document_by_its_meaning() -> None:
    query = {"query": "How do I ship my program to another server?", "limit": 1}
    # The first search also loads the embedding model
    response = httpx2.post(f"{URL}/documents/search", json=query, timeout=60).raise_for_status()
    assert response.json()["results"][0]["title"] == "Docker Containers"


def test_generates_text() -> None:
    health = httpx2.get(f"{URL}/health/ollama", timeout=10)
    if health.status_code == 503:
        pytest.skip(health.json()["detail"])

    body = {"prompt": "What is the capital of France? Answer with one word.", "temperature": 0}
    response = httpx2.post(f"{URL}/llm/generate", json=body, timeout=300).raise_for_status()
    assert "Paris" in response.json()["response"]
