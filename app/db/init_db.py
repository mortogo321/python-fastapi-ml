from sqlalchemy import text

from app.db.base import engine
from app.models.document import Document


async def init_db() -> None:
    """Create the pgvector extension and the tables that do not exist yet."""
    async with engine.begin() as connection:
        # Several server processes can start at once. The lock lets one after the other do this.
        await connection.execute(text("SELECT pg_advisory_xact_lock(1)"))
        await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await connection.run_sync(Document.metadata.create_all)
