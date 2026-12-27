from __future__ import annotations

import contextlib
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WorkspaceContext,
    get_workspace_context,
    record_audit_log,
    require_workspace_role,
)
from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationError
from app.db.session import get_db
from app.db.vector_store import (
    delete_vectors,
    get_index_dimension,
    upsert_vectors,
    workspace_namespace,
)
from app.models.data import Document, DocumentChunk, KnowledgeBase
from document_processing import chunk_pages, extract_document_pages, validate_file
from rag_evaluation import EmbeddingProvider, hybrid_retrieve, keyword_retrieve, semantic_retrieve

router = APIRouter(prefix="/workspaces/{workspace_id}/knowledge-bases", tags=["Knowledge Bases & Documents"])


class KBCreate(BaseModel):
    project_id: str
    name: str = Field(min_length=2, max_length=180)
    description: str | None = None
    embedding_model: str = "nomic-embed-text"
    chunk_size: int = Field(default=512, ge=64, le=4096)
    chunk_overlap: int = Field(default=64, ge=0, le=512)


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=1)
    mode: str = Field(default="hybrid", pattern="^(semantic|keyword|hybrid)$")
    top_k: int = Field(default=5, ge=1, le=25)


@router.get("")
async def list_knowledge_bases(
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    project_id: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    stmt = select(KnowledgeBase).where(KnowledgeBase.workspace_id == ctx.workspace_id)
    if project_id:
        stmt = stmt.where(KnowledgeBase.project_id == project_id)
    res = await db.execute(stmt.order_by(KnowledgeBase.created_at.desc()))
    return [
        {
            "id": kb.id,
            "workspace_id": kb.workspace_id,
            "project_id": kb.project_id,
            "name": kb.name,
            "description": kb.description,
            "embedding_model": kb.embedding_model,
            "chunk_size": kb.chunk_size,
            "chunk_overlap": kb.chunk_overlap,
            "qdrant_collection": kb.qdrant_collection,
            "created_at": kb.created_at,
        }
        for kb in res.scalars().all()
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    payload: KBCreate,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    kb_id = str(uuid.uuid4())
    namespace = workspace_namespace(ctx.workspace_id, kb_id)
    kb = KnowledgeBase(
        id=kb_id,
        workspace_id=ctx.workspace_id,
        project_id=payload.project_id,
        name=payload.name,
        description=payload.description,
        embedding_model=payload.embedding_model,
        chunk_size=payload.chunk_size,
        chunk_overlap=payload.chunk_overlap,
        qdrant_collection=namespace,
    )
    db.add(kb)
    await record_audit_log(
        db,
        action="kb.created",
        resource_type="knowledge_base",
        resource_id=kb.id,
        workspace_id=ctx.workspace_id,
        user_id=ctx.user.id,
    )
    await db.commit()
    await db.refresh(kb)
    return {
        "id": kb.id,
        "workspace_id": kb.workspace_id,
        "project_id": kb.project_id,
        "name": kb.name,
        "embedding_model": kb.embedding_model,
        "qdrant_collection": kb.qdrant_collection,
    }


@router.post("/{kb_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    kb_id: str,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    kb_res = await db.execute(
        select(KnowledgeBase).where(
            KnowledgeBase.id == kb_id, KnowledgeBase.workspace_id == ctx.workspace_id
        )
    )
    kb = kb_res.scalar_one_or_none()
    if kb is None:
        raise NotFoundError("KnowledgeBase", kb_id)

    settings = get_settings()
    raw = await file.read()
    filename = Path(file.filename or "document.txt").name
    try:
        sha256 = validate_file(filename, raw, max_size_mb=settings.MAX_UPLOAD_SIZE_MB)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc

    ws_upload_dir = settings.uploads_path / ctx.workspace_id
    ws_upload_dir.mkdir(parents=True, exist_ok=True)
    doc_id = str(uuid.uuid4())
    dest_path = ws_upload_dir / f"{doc_id}_{filename}"
    dest_path.write_bytes(raw)

    pages = extract_document_pages(filename, raw)
    chunks = chunk_pages(pages, chunk_size=kb.chunk_size, chunk_overlap=kb.chunk_overlap)

    doc = Document(
        id=doc_id,
        workspace_id=ctx.workspace_id,
        knowledge_base_id=kb.id,
        filename=filename,
        content_type=file.content_type or "application/octet-stream",
        file_size_bytes=len(raw),
        storage_path=str(dest_path),
        sha256=sha256,
        status="indexed",
        chunk_count=len(chunks),
    )
    db.add(doc)

    # Embed and push to Upstash Vector (matching index dimension if configured)
    target_dim = get_index_dimension() or 128
    emb = EmbeddingProvider(
        model_name=kb.embedding_model,
        ollama_base_url=settings.OLLAMA_BASE_URL,
        dim=target_dim,
    )
    vectors = await emb.embed_texts([c.content for c in chunks]) if chunks else []

    upstash_vectors: list[tuple[str, list[float], dict[str, Any]]] = []
    for chunk, vec in zip(chunks, vectors, strict=True):
        point_id = str(uuid.uuid4())
        db.add(
            DocumentChunk(
                workspace_id=ctx.workspace_id,
                document_id=doc.id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                page_number=chunk.page_number,
                token_count=chunk.token_count,
                qdrant_point_id=point_id,
                chunk_metadata={"filename": filename, "embedding_dim": len(vec)},
            )
        )
        upstash_vectors.append(
            (
                point_id,
                vec,
                {
                    "workspace_id": ctx.workspace_id,
                    "knowledge_base_id": kb.id,
                    "document_id": doc.id,
                    "filename": filename,
                    "page_number": chunk.page_number,
                    "content": chunk.content,
                },
            )
        )

    vector_synced = False
    if upstash_vectors:
        try:
            vector_synced = upsert_vectors(kb.qdrant_collection, upstash_vectors)
        except Exception:
            vector_synced = False

    await db.commit()
    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "chunk_count": len(chunks),
        "upstash_vector_synced": vector_synced,
        "status": doc.status,
    }


@router.get("/{kb_id}/documents")
async def list_documents(
    kb_id: str,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    res = await db.execute(
        select(Document)
        .where(Document.workspace_id == ctx.workspace_id, Document.knowledge_base_id == kb_id)
        .order_by(Document.created_at.desc())
    )
    return [
        {
            "id": d.id,
            "filename": d.filename,
            "file_size_bytes": d.file_size_bytes,
            "chunk_count": d.chunk_count,
            "status": d.status,
            "created_at": d.created_at,
        }
        for d in res.scalars().all()
    ]


@router.delete("/{kb_id}/documents/{doc_id}")
async def delete_document(
    kb_id: str,
    doc_id: str,
    ctx: Annotated[WorkspaceContext, Depends(require_workspace_role("owner", "admin", "member"))],
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    res = await db.execute(
        select(Document).where(
            Document.id == doc_id,
            Document.knowledge_base_id == kb_id,
            Document.workspace_id == ctx.workspace_id,
        )
    )
    doc = res.scalar_one_or_none()
    if doc is None:
        raise NotFoundError("Document", doc_id)
    chunk_ids_res = await db.execute(
        select(DocumentChunk.qdrant_point_id).where(DocumentChunk.document_id == doc_id)
    )
    point_ids = [pid for pid in chunk_ids_res.scalars().all() if pid]
    kb_res = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id))
    kb = kb_res.scalar_one_or_none()
    if kb and point_ids:
        with contextlib.suppress(Exception):
            delete_vectors(kb.qdrant_collection, point_ids)
    await db.delete(doc)
    await db.commit()
    return {"status": "deleted"}


@router.post("/{kb_id}/retrieve")
async def retrieve_from_kb(
    kb_id: str,
    payload: RetrieveRequest,
    ctx: Annotated[WorkspaceContext, Depends(get_workspace_context)],
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    kb_res = await db.execute(
        select(KnowledgeBase).where(
            KnowledgeBase.id == kb_id, KnowledgeBase.workspace_id == ctx.workspace_id
        )
    )
    kb = kb_res.scalar_one_or_none()
    if kb is None:
        raise NotFoundError("KnowledgeBase", kb_id)

    chunks_res = await db.execute(
        select(DocumentChunk, Document.filename)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.workspace_id == ctx.workspace_id,
            Document.knowledge_base_id == kb_id,
        )
    )
    rows = chunks_res.all()
    if not rows:
        return {"chunks": [], "mode": payload.mode}

    settings = get_settings()
    emb = EmbeddingProvider(model_name=kb.embedding_model, ollama_base_url=settings.OLLAMA_BASE_URL)
    q_vec = (await emb.embed_texts([payload.query]))[0]
    chunk_texts = [c.content for c, _ in rows]
    c_vecs = await emb.embed_texts(chunk_texts)

    candidates = [
        {
            "chunk_id": c.id,
            "content": c.content,
            "document_id": c.document_id,
            "page_number": c.page_number,
            "vector": vec,
            "metadata": {"filename": fname},
        }
        for (c, fname), vec in zip(rows, c_vecs, strict=True)
    ]

    if payload.mode == "semantic":
        hits = semantic_retrieve(q_vec, candidates, top_k=payload.top_k)
    elif payload.mode == "keyword":
        hits = keyword_retrieve(payload.query, candidates, top_k=payload.top_k)
    else:
        hits = hybrid_retrieve(payload.query, q_vec, candidates, top_k=payload.top_k)

    return {
        "mode": payload.mode,
        "chunks": [
            {
                "chunk_id": h.chunk_id,
                "content": h.content,
                "score": h.score,
                "document_id": h.document_id,
                "page_number": h.page_number,
                "metadata": h.metadata,
            }
            for h in hits
        ],
    }
