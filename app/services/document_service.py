from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.services.embedding_service import embedding_service


class DocumentService:
    """Stores documents and finds them by meaning."""

    async def create_document(
        self, db: AsyncSession, title: str, content: str, metadata: str | None = None
    ) -> Document:
        document = Document(
            title=title,
            content=content,
            doc_metadata=metadata,
            embedding=await embedding_service.embed_document(content),
        )
        db.add(document)
        await db.commit()
        return document

    async def get_document(self, db: AsyncSession, document_id: int) -> Document | None:
        return await db.get(Document, document_id)

    async def list_documents(self, db: AsyncSession, skip: int, limit: int) -> Sequence[Document]:
        """Return the newest documents first."""
        documents = await db.scalars(
            select(Document).order_by(Document.id.desc()).offset(skip).limit(limit)
        )
        return documents.all()

    async def search_similar_documents(
        self, db: AsyncSession, query: str, limit: int
    ) -> list[tuple[Document, float]]:
        """Return the closest documents, each with its cosine similarity to the query."""
        distance = Document.embedding.cosine_distance(await embedding_service.embed_query(query))
        rows = await db.execute(select(Document, 1 - distance).order_by(distance).limit(limit))
        return [(document, similarity) for document, similarity in rows]

    async def delete_document(self, db: AsyncSession, document_id: int) -> bool:
        """Delete a document. Return False if it does not exist."""
        deleted_id = await db.scalar(
            delete(Document).where(Document.id == document_id).returning(Document.id)
        )
        await db.commit()
        return deleted_id is not None


document_service = DocumentService()
