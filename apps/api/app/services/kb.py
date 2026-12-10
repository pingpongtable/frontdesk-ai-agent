"""Knowledge base: chunking, ingestion (embed + store) and retrieval."""

import hashlib
import re
import uuid
from dataclasses import dataclass

from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.embeddings import Embedder, cosine
from app.models import DocumentStatus, KbChunk, KbDocument, Package


@dataclass
class Passage:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    content: str
    score: float


def chunk_text(text: str, max_chars: int) -> list[str]:
    """Split on headings/paragraphs, packing paragraphs up to ``max_chars``."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n|(?=^#{1,6} )", text, flags=re.M)]
    chunks: list[str] = []
    current = ""
    for block in filter(None, blocks):
        while len(block) > max_chars:
            cut = block.rfind(" ", 0, max_chars)
            cut = cut if cut > max_chars // 2 else max_chars
            chunks.append(block[:cut].strip())
            block = block[cut:].strip()
        if current and len(current) + len(block) + 2 > max_chars:
            chunks.append(current)
            current = block
        else:
            current = f"{current}\n\n{block}" if current else block
    if current:
        chunks.append(current)
    return chunks


async def ingest_text(
    session: AsyncSession,
    embedder: Embedder,
    doc: KbDocument,
    text: str,
    max_chars: int,
) -> int:
    """Replace the document's chunks with freshly embedded ones. Returns tokens billed."""
    doc.status = DocumentStatus.processing
    doc.content_hash = hashlib.sha256(text.encode()).hexdigest()
    for old in (await session.exec(select(KbChunk).where(KbChunk.document_id == doc.id))).all():
        await session.delete(old)
    pieces = chunk_text(text, max_chars)
    try:
        vectors, tokens = await embedder.embed([f"{doc.title}\n\n{p}" for p in pieces])
    except Exception as exc:
        doc.status = DocumentStatus.failed
        doc.error = str(exc)[:1000]
        return 0
    for i, (piece, vector) in enumerate(zip(pieces, vectors, strict=True)):
        session.add(
            KbChunk(
                document_id=doc.id,
                chunk_index=i,
                content=piece,
                token_count=len(piece) // 4,
                embedding=vector,
            )
        )
    doc.status = DocumentStatus.ready
    doc.error = None
    return tokens


async def search(
    session: AsyncSession,
    workspace_id: uuid.UUID,
    query_vector: list[float],
    top_k: int,
) -> list[Passage]:
    """pgvector cosine search on Postgres; a Python scan elsewhere (SQLite tests)."""
    base = (
        select(KbChunk, KbDocument.title)
        .join(KbDocument, col(KbChunk.document_id) == col(KbDocument.id))
        .where(
            KbDocument.workspace_id == workspace_id,
            KbDocument.status == DocumentStatus.ready,
        )
    )
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
        distance = col(KbChunk.embedding).cosine_distance(query_vector)  # type: ignore[attr-defined]
        ranked = (
            select(KbChunk, KbDocument.title, distance)
            .join(KbDocument, col(KbChunk.document_id) == col(KbDocument.id))
            .where(
                KbDocument.workspace_id == workspace_id,
                KbDocument.status == DocumentStatus.ready,
            )
            .order_by(distance)
            .limit(top_k)
        )
        rows = (await session.exec(ranked)).all()
        return [
            Passage(c.id, c.document_id, title, c.content, 1 - float(d)) for c, title, d in rows
        ]
    scored = [
        Passage(c.id, c.document_id, title, c.content, cosine(query_vector, list(c.embedding)))
        for c, title in (await session.exec(base)).all()
        if c.embedding is not None
    ]
    scored.sort(key=lambda p: p.score, reverse=True)
    return scored[:top_k]


async def catalog_passages(session: AsyncSession, workspace_id: uuid.UUID) -> list[Passage]:
    """Active packages as passages, so answers about a package's price, inclusions or
    preparation can cite the catalogue itself."""
    packages = (
        await session.exec(
            select(Package).where(Package.workspace_id == workspace_id, Package.is_active)
        )
    ).all()
    out = []
    for p in packages:
        parts = [f"{p.name}: {p.currency} {p.price:.2f}"]
        if p.duration_minutes:
            parts.append(f"About {p.duration_minutes} minutes.")
        for label, value in (
            ("Includes", p.description),
            ("Preparation", p.preparation),
            ("Who it is for", p.eligibility),
        ):
            if value:
                parts.append(f"{label}: {value}")
        out.append(Passage(p.id, p.id, f"Package: {p.name}", " ".join(parts), 1.0))
    return out
