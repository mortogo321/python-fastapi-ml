"""Adds sample documents, so that there is something to search: make seed"""

import asyncio

from app.db.base import SessionLocal, engine
from app.services.document_service import document_service

# Title, content and metadata
DOCUMENTS = [
    (
        "Introduction to Machine Learning",
        "Machine learning is a branch of artificial intelligence. Instead of following rules that "
        "a programmer wrote, a system finds patterns in data and improves with experience.",
        "category: AI, level: beginner",
    ),
    (
        "FastAPI Framework",
        "FastAPI is a web framework for building APIs with Python. It uses standard type hints to "
        "check requests and to write the interactive documentation.",
        "category: Web Development, level: intermediate",
    ),
    (
        "Vector Databases",
        "A vector database stores lists of numbers that stand for the meaning of texts or images, "
        "and quickly finds the ones that are closest to each other.",
        "category: Database, level: advanced",
    ),
    (
        "Natural Language Processing",
        "Natural language processing helps computers to understand and write human language. It "
        "draws on computer science and linguistics.",
        "category: AI, level: intermediate",
    ),
    (
        "Docker Containers",
        "Docker packs an application together with everything it depends on into a container, "
        "which then runs the same way on every machine.",
        "category: DevOps, level: beginner",
    ),
]


async def seed() -> None:
    async with SessionLocal() as db:
        for title, content, metadata in DOCUMENTS:
            document = await document_service.create_document(db, title, content, metadata)
            print(f"Added document {document.id}: {title}")
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed())
