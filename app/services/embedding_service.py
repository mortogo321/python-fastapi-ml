import asyncio
import logging
import threading
from typing import TYPE_CHECKING

from app.core.config import settings

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Turns text into vectors with a sentence-transformers model.

    The model loads with the first text, because that takes several seconds.
    """

    def __init__(self) -> None:
        self.model: SentenceTransformer | None = None
        # One text at a time: the model must load only once, and it already uses all processor cores
        self._lock = threading.Lock()

    async def embed_document(self, text: str) -> list[float]:
        return await asyncio.to_thread(self._embed, text, is_query=False)

    async def embed_query(self, text: str) -> list[float]:
        return await asyncio.to_thread(self._embed, text, is_query=True)

    def _embed(self, text: str, is_query: bool) -> list[float]:
        with self._lock:
            if self.model is None:
                name = settings.EMBEDDING_MODEL
                logger.info("Loading the embedding model %s", name)
                from sentence_transformers import SentenceTransformer

                try:
                    # Without this option, every start asks Hugging Face for a newer version. When
                    # there is no internet, that takes more than a minute.
                    self.model = SentenceTransformer(name, local_files_only=True)
                except OSError:
                    logger.info("The model is not on this computer, so it is downloaded")
                    self.model = SentenceTransformer(name)
            encode = self.model.encode_query if is_query else self.model.encode_document
            vector: list[float] = encode(text).tolist()
            return vector


embedding_service = EmbeddingService()
