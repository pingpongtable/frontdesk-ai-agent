"""Knowledge base: add text, files, images and web pages; re-index; test a question."""

import base64
import re
import urllib.parse
import uuid
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile, status
from sqlalchemy import func
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.agent.model_router import ModelCall
from app.agent.pipeline import ChatEngine, test_question
from app.deps import AccountDep, AdminDep, SessionDep, WorkspaceDep
from app.models import (
    Account,
    DocumentStatus,
    KbChunk,
    KbDocument,
    Message,
    MessageRole,
    Workspace,
)
from app.routers.common import iso, not_found
from app.routers.schemas import KbDocumentIn, KbTestIn, KbUrlIn
from app.services import extract, kb, usage
from app.services.storage import FileStorage, storage_for

router = APIRouter(prefix="/api/kb", tags=["knowledge base"])


def storage_of(request: Request) -> FileStorage:
    return storage_for(engine_of(request).settings.upload_dir)


def engine_of(request: Request) -> ChatEngine:
    engine: ChatEngine = request.app.state.chat_engine
    return engine


def doc_out(doc: KbDocument, chunks: int = 0) -> dict[str, Any]:
    return {
        "id": str(doc.id),
        "title": doc.title,
        "source_type": doc.source_type,
        "source_uri": doc.source_uri,
        "file_name": doc.file_name,
        "mime_type": doc.mime_type,
        "size_bytes": doc.size_bytes,
        "status": doc.status.value,
        "error": doc.error,
        "chunks": chunks,
        "characters": len(doc.content or ""),
        "created_at": iso(doc.created_at),
        "updated_at": iso(doc.updated_at),
    }


async def _ingest(
    request: Request, session: AsyncSession, ws: Workspace, doc: KbDocument, text: str
) -> dict[str, Any]:
    engine = engine_of(request)
    doc.content = text
    if not text.strip():
        doc.status, doc.error = DocumentStatus.failed, "No readable text found."
    else:
        tokens = await kb.ingest_text(
            session, engine.embedder, doc, text, engine.settings.kb_chunk_chars
        )
        if tokens:
            await usage.record(
                session,
                engine.settings,
                ws.id,
                "embedding",
                ModelCall(engine.embedder.model, tokens, 0, 0),
            )
    from app.services.booking import now

    doc.updated_at = now()
    await session.commit()
    chunks = (
        await session.exec(
            select(func.count()).select_from(KbChunk).where(KbChunk.document_id == doc.id)
        )
    ).one()
    return doc_out(doc, int(chunks))


@router.get("/documents")
async def list_documents(_: AccountDep, ws: WorkspaceDep, session: SessionDep) -> dict[str, Any]:
    docs = (
        await session.exec(
            select(KbDocument)
            .where(KbDocument.workspace_id == ws.id)
            .order_by(col(KbDocument.updated_at).desc())
        )
    ).all()
    counts = dict(
        (
            await session.exec(
                select(KbChunk.document_id, func.count()).group_by(col(KbChunk.document_id))
            )
        ).all()
    )
    by_type: dict[str, int] = {}
    for d in docs:
        by_type[d.source_type] = by_type.get(d.source_type, 0) + 1
    return {
        "counts": by_type,
        "items": [doc_out(d, int(counts.get(d.id, 0))) for d in docs],
    }


@router.get("/documents/{document_id}")
async def get_document(
    document_id: uuid.UUID, _: AccountDep, session: SessionDep
) -> dict[str, Any]:
    """Everything about one item: metadata, extracted text, chunks and index status, who
    added it, and the chats whose answers cited it."""
    doc = await session.get(KbDocument, document_id)
    if doc is None:
        raise not_found("Document")
    chunks = (
        await session.exec(
            select(KbChunk).where(KbChunk.document_id == doc.id).order_by(col(KbChunk.chunk_index))
        )
    ).all()
    uploader = (
        await session.get(Account, doc.uploaded_by_account_id)
        if doc.uploaded_by_account_id
        else None
    )
    # Recent answers that cited this document (sources are stored on each message).
    needle = str(doc.id)
    recent = (
        await session.exec(
            select(Message)
            .where(Message.role == MessageRole.assistant)
            .order_by(col(Message.created_at).desc())
            .limit(2000)
        )
    ).all()
    cited = [m for m in recent if any(s.get("document_id") == needle for s in (m.sources or []))][
        :50
    ]
    return {
        **doc_out(doc, len(chunks)),
        "content": doc.content,
        "downloadable": True,
        "has_original": bool(doc.storage_key),
        "uploaded_by": uploader.full_name if uploader else None,
        "chunks_detail": [
            {
                "index": c.chunk_index,
                "preview": c.content[:240],
                "characters": len(c.content),
                "tokens": c.token_count,
                "indexed": c.embedding is not None,
            }
            for c in chunks
        ],
        "cited_in": [
            {
                "conversation_id": str(m.conversation_id),
                "message_id": str(m.id),
                "answer": m.text[:160],
                "created_at": iso(m.created_at),
            }
            for m in cited
        ],
    }


@router.get("/documents/{document_id}/download")
async def download_document(
    document_id: uuid.UUID, request: Request, _: AccountDep, session: SessionDep
) -> Response:
    """The original upload, or the stored text for text entries and web pages."""
    doc = await session.get(KbDocument, document_id)
    if doc is None:
        raise not_found("Document")
    if doc.storage_key:
        try:
            data = await storage_of(request).get(doc.storage_key)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(
                status.HTTP_410_GONE, "The original file is no longer stored"
            ) from exc
        name = doc.file_name or doc.storage_key
        media = doc.mime_type or "application/octet-stream"
    else:
        data = (doc.content or "").encode()
        name = re.sub(r"[^\w.-]+", "-", doc.title).strip("-")[:80] + ".txt"
        media = "text/plain; charset=utf-8"
    quoted = urllib.parse.quote(name)
    return Response(
        data,
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}"},
    )


@router.post("/documents", status_code=status.HTTP_201_CREATED)
async def add_text(
    body: KbDocumentIn, request: Request, me: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, Any]:
    """Add a text entry and index it now."""
    doc = KbDocument(
        uploaded_by_account_id=me.id,
        workspace_id=ws.id,
        title=body.title,
        source_type=body.source_type,
        source_uri=body.source_uri,
    )
    session.add(doc)
    await session.flush()
    return await _ingest(request, session, ws, doc, body.content)


async def _describe_image(request: Request, data: bytes, mime: str) -> str:
    """Read an image with a vision model (live mode only)."""
    engine = engine_of(request)
    settings = engine.settings
    if settings.model_mode != "live" or settings.openrouter_api_key is None:
        return ""
    from openai import AsyncOpenAI

    client = AsyncOpenAI(
        base_url=settings.openrouter_base_url,
        api_key=settings.openrouter_api_key.get_secret_value(),
    )
    uri = f"data:{mime};base64,{base64.b64encode(data).decode()}"
    response = await client.chat.completions.create(
        model=settings.vision_model,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Transcribe all text in this image and describe what it shows "
                        "(maps, signs, tables) so a hospital assistant can answer questions "
                        "from it. Plain text only.",
                    },
                    {"type": "image_url", "image_url": {"url": uri}},
                ],
            }
        ],
    )
    return response.choices[0].message.content or ""


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload(
    request: Request,
    me: AdminDep,
    ws: WorkspaceDep,
    session: SessionDep,
    file: UploadFile = File(...),  # noqa: B008
    title: str | None = Form(None),
    description: str | None = Form(None),
) -> dict[str, Any]:
    """Upload a PDF, DOCX, TXT, MD, CSV or HTML file, or an image. Images are read by a
    vision model in live mode; otherwise (or as well) the description is indexed."""
    data = await file.read()
    name = file.filename or "upload"
    ext = extract.extension(name)
    if ext not in extract.SUPPORTED:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Use PDF, DOCX, TXT, MD, CSV, HTML or an image (PNG, JPG, WEBP).",
        )
    is_image = ext in extract.IMAGE_TYPES
    doc = KbDocument(
        workspace_id=ws.id,
        title=title or name,
        source_type="image" if is_image else "file",
        file_name=name,
        mime_type=file.content_type,
        size_bytes=len(data),
        uploaded_by_account_id=me.id,
    )
    session.add(doc)
    await session.flush()
    key = f"kb/{doc.id}{ext}"
    await storage_of(request).put(key, data)
    doc.storage_key = key
    doc.source_uri = f"upload://{key}"
    try:
        if is_image:
            seen = await _describe_image(request, data, file.content_type or "image/png")
            text = "\n\n".join(part for part in (description, seen) if part)
            if not text:
                raise extract.ExtractError(
                    "Add a description of the image (no vision model in offline mode)."
                )
        else:
            text = extract.extract_file(name, data)
    except extract.ExtractError as exc:
        doc.status, doc.error = DocumentStatus.failed, str(exc)
        await session.commit()
        return doc_out(doc)
    return await _ingest(request, session, ws, doc, text)


@router.post("/url", status_code=status.HTTP_201_CREATED)
async def add_url(
    body: KbUrlIn, request: Request, me: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, Any]:
    doc = KbDocument(
        uploaded_by_account_id=me.id,
        workspace_id=ws.id,
        title=body.title or body.url,
        source_type="url",
        source_uri=body.url,
    )
    session.add(doc)
    await session.flush()
    try:
        page_title, text = await extract.fetch_url(
            body.url, client=getattr(request.app.state, "http_client", None)
        )
    except extract.ExtractError as exc:
        doc.status, doc.error = DocumentStatus.failed, str(exc)
        await session.commit()
        return doc_out(doc)
    if not body.title and page_title:
        doc.title = page_title[:500]
    return await _ingest(request, session, ws, doc, text)


@router.post("/documents/{document_id}/reingest")
async def reingest(
    document_id: uuid.UUID, request: Request, _: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, Any]:
    """Index again: re-fetches URLs, re-embeds everything else from the stored text."""
    doc = await session.get(KbDocument, document_id)
    if doc is None:
        raise not_found("Document")
    text = doc.content or ""
    if doc.source_type == "url" and doc.source_uri:
        try:
            _title, text = await extract.fetch_url(
                doc.source_uri, client=getattr(request.app.state, "http_client", None)
            )
        except extract.ExtractError as exc:
            doc.status, doc.error = DocumentStatus.failed, str(exc)
            await session.commit()
            return doc_out(doc)
    return await _ingest(request, session, ws, doc, text)


@router.post("/reindex-all")
async def reindex_all(
    request: Request, _: AdminDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, int]:
    """Re-embed every document, e.g. after switching MODEL_MODE or the embedding model:
    vectors from different embedders can't be compared."""
    docs = (await session.exec(select(KbDocument).where(KbDocument.workspace_id == ws.id))).all()
    ready = failed = 0
    for doc in docs:
        result = await reingest(doc.id, request, _, ws, session)
        if result["status"] == "ready":
            ready += 1
        else:
            failed += 1
    return {"ready": ready, "failed": failed}


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: uuid.UUID, request: Request, _: AdminDep, session: SessionDep
) -> dict[str, bool]:
    doc = await session.get(KbDocument, document_id)
    if doc is None:
        raise not_found("Document")
    if doc.storage_key:
        await storage_of(request).delete(doc.storage_key)
    for chunk in (await session.exec(select(KbChunk).where(KbChunk.document_id == doc.id))).all():
        await session.delete(chunk)
    await session.delete(doc)
    await session.commit()
    return {"deleted": True}


@router.post("/test")
async def test(
    body: KbTestIn, request: Request, _: AccountDep, ws: WorkspaceDep, session: SessionDep
) -> dict[str, Any]:
    """Ask a question as a patient would and see the answer, its sources and the checks."""
    result = await test_question(engine_of(request), session, ws, body.question)
    await session.commit()
    return result
