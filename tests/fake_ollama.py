"""
A stand-in for Ollama, so that the tests need no language model.

It answers with the request, which shows what the real model would be given.
"""

import time
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

DELAY_SECONDS = 0.0

app = FastAPI()


class ChatRequest(BaseModel):
    model: str
    messages: list[dict[str, Any]]
    options: dict[str, Any]


@app.get("/api/tags")
def tags() -> dict[str, Any]:
    time.sleep(DELAY_SECONDS)
    return {"models": [{"name": "llama3.2:latest", "model": "llama3.2:latest"}]}


@app.post("/api/chat", response_model=None)
def chat(request: ChatRequest) -> dict[str, Any] | JSONResponse:
    time.sleep(DELAY_SECONDS)
    if request.model != "llama3.2":
        return JSONResponse({"error": f"model '{request.model}' not found"}, status_code=404)
    answer = {"role": "assistant", "content": request.model_dump_json()}
    return {"model": request.model, "message": answer, "done": True}
