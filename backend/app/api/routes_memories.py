from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.core.provider_registry import provider_registry
from app.core.security import require_admin
from app.memory.qdrant_store import memory_store
from app.schemas.api import (
    CoreMemoryCreateRequest,
    CoreMemoryItem,
    EpisodicMemoryItem,
    EpisodicMemoryUpdateRequest,
)

router = APIRouter(prefix="/memories", tags=["Family Memories (RAG)"])


@router.get("/core", response_model=list[CoreMemoryItem])
async def list_core_memories(
    parent_owner: str | None = None,
    memory_type: str | None = None,
    target_member: str | None = None,
) -> list[CoreMemoryItem]:
    return await memory_store.list_core_memories(
        parent_owner=parent_owner,
        memory_type=memory_type,
        target_member=target_member,
    )


@router.post(
    "/core",
    response_model=CoreMemoryItem,
    dependencies=[Depends(require_admin)],
)
async def create_core_memory(body: CoreMemoryCreateRequest) -> CoreMemoryItem:
    embedder = provider_registry.get_embedder()
    return await memory_store.upsert_core_memory(
        embedder=embedder,
        title=body.title,
        content_th=body.content_th,
        memory_type=body.memory_type,
        parent_owner=body.parent_owner,
        target_member=body.target_member,
        emotion_tone=body.emotion_tone,
        occurred_year=body.occurred_year,
    )


@router.post("/core/upload", dependencies=[Depends(require_admin)])
async def upload_core_memories_file(
    file: UploadFile = File(...),
    default_parent_owner: str = Form("shared"),
    default_memory_type: str = Form("biography"),
    default_target_member: str = Form("all"),
) -> dict:
    raw = await file.read()
    text = raw.decode("utf-8", errors="ignore")
    embedder = provider_registry.get_embedder()
    items = await memory_store.ingest_markdown_document(
        embedder=embedder,
        markdown_text=text,
        default_parent_owner=default_parent_owner,
        default_memory_type=default_memory_type,
        default_target_member=default_target_member,
    )
    return {"imported_count": len(items), "items": [i.model_dump() for i in items]}


@router.delete("/core/{memory_id}", dependencies=[Depends(require_admin)])
async def delete_core_memory(memory_id: str) -> dict:
    await memory_store.delete_core_memory(memory_id)
    return {"deleted": memory_id}


@router.get("/episodic", response_model=list[EpisodicMemoryItem])
async def list_episodic_memories(
    called_parent: str | None = None,
    caller_member_slug: str | None = None,
) -> list[EpisodicMemoryItem]:
    return await memory_store.list_episodic_memories(
        called_parent=called_parent,
        caller_member_slug=caller_member_slug,
    )


@router.patch(
    "/episodic/{memory_id}",
    response_model=EpisodicMemoryItem,
    dependencies=[Depends(require_admin)],
)
async def update_episodic_memory(
    memory_id: str,
    body: EpisodicMemoryUpdateRequest,
) -> EpisodicMemoryItem:
    updated = await memory_store.update_episodic_memory(
        memory_id, body.model_dump(exclude_none=True)
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="ไม่พบความจำระยะยาวรายการนี้")
    return updated


@router.delete("/episodic/{memory_id}", dependencies=[Depends(require_admin)])
async def delete_episodic_memory(memory_id: str) -> dict:
    await memory_store.delete_episodic_memory(memory_id)
    return {"deleted": memory_id}
