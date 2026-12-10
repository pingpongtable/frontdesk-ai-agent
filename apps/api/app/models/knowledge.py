import uuid
from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Text
from sqlmodel import Field, SQLModel

from app.models._base import EMBEDDING_DIM, created_at_field, id_field, pg_enum
from app.models.enums import DocumentStatus


class KbDocument(SQLModel, table=True):
    __tablename__ = "kb_documents"

    id: uuid.UUID = id_field()
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", ondelete="CASCADE", index=True)
    title: str = Field(max_length=500)
    source_type: str = Field(default="text", max_length=20)  # text | upload | url
    source_uri: str | None = Field(default=None, max_length=2000)
    content_hash: str | None = Field(default=None, max_length=64)
    status: DocumentStatus = Field(
        default=DocumentStatus.pending, sa_type=pg_enum(DocumentStatus, "document_status")
    )
    error: str | None = Field(default=None, sa_type=Text)
    content: str | None = Field(default=None, sa_type=Text)  # extracted text, for re-ingest
    file_name: str | None = Field(default=None, max_length=300)
    mime_type: str | None = Field(default=None, max_length=100)
    size_bytes: int | None = None
    storage_key: str | None = Field(default=None, max_length=300)  # original file, if any
    uploaded_by_account_id: uuid.UUID | None = Field(
        default=None, foreign_key="accounts.id", ondelete="SET NULL"
    )
    created_at: datetime = created_at_field()
    updated_at: datetime = created_at_field()


class KbChunk(SQLModel, table=True):
    __tablename__ = "kb_chunks"

    id: uuid.UUID = id_field()
    document_id: uuid.UUID = Field(foreign_key="kb_documents.id", ondelete="CASCADE", index=True)
    chunk_index: int
    content: str = Field(sa_type=Text)
    token_count: int = 0
    embedding: list[float] | None = Field(default=None, sa_type=Vector(EMBEDDING_DIM))
    attributes: dict[str, Any] = Field(default_factory=dict, sa_type=JSON)
    created_at: datetime = created_at_field()
