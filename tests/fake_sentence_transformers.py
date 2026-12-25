"""
A stand-in for the sentence-transformers package, so that the tests need no embedding model.

Its vectors count the words of a text, so texts that share words are close to each other.
"""

import re
import time
import zlib
from array import array

from app.core.config import settings


def embed(text: str) -> array[float]:
    vector = array("f", [0] * settings.VECTOR_DIMENSION)
    for word in re.findall(r"\w+", text.lower()):
        vector[zlib.crc32(word.encode()) % len(vector)] += 1
    return vector


class SentenceTransformer:
    installed = True
    loaded: list[str] = []
    downloaded: list[str] = []

    def __init__(self, name: str, local_files_only: bool = False) -> None:
        time.sleep(0.05)
        if not local_files_only:
            self.downloaded.append(name)
        elif not self.installed:
            raise OSError(f"Cannot find {name} on this computer")
        self.loaded.append(name)

    def encode_document(self, text: str) -> array[float]:
        return embed(text)

    def encode_query(self, text: str) -> array[float]:
        return embed(text)
