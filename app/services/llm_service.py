import asyncio

import httpx
from ollama import AsyncClient, Message, Options, ResponseError

from app.core.config import settings

CONNECT_SECONDS = 5
# The client raises ConnectionError when nothing answers at OLLAMA_HOST
OLLAMA_ERRORS = (ResponseError, ConnectionError, httpx.HTTPError)


class LLMError(Exception):
    """Ollama refused a request or did not answer. The message is for the log."""


class LLMService:
    """Talks to the language model in Ollama."""

    def __init__(self) -> None:
        self.client = AsyncClient(
            host=settings.OLLAMA_HOST,
            timeout=httpx.Timeout(settings.OLLAMA_TIMEOUT, connect=CONNECT_SECONDS),
        )

    async def generate(
        self, prompt: str, system_prompt: str | None, temperature: float, max_tokens: int | None
    ) -> str:
        messages = [Message(role="user", content=prompt)]
        if system_prompt:
            messages.insert(0, Message(role="system", content=system_prompt))
        try:
            response = await self.client.chat(
                model=settings.OLLAMA_MODEL,
                messages=messages,
                options=Options(temperature=temperature, num_predict=max_tokens),
            )
        except OLLAMA_ERRORS as error:
            raise LLMError(repr(error)) from error
        return response.message.content or ""

    async def list_models(self) -> list[str]:
        """Return the names of the models that are installed in Ollama."""
        try:
            async with asyncio.timeout(CONNECT_SECONDS):
                response = await self.client.list()
        except (*OLLAMA_ERRORS, TimeoutError) as error:
            raise LLMError(repr(error)) from error
        return [entry.model for entry in response.models if entry.model]


llm_service = LLMService()
