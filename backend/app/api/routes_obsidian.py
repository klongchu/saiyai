from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from app.core.provider_registry import provider_registry
from app.core.security import require_admin
from app.memory.obsidian_sync import obsidian_sync
from app.memory.qdrant_store import memory_store
from app.schemas.api import (
    ObsidianConfigUpdateRequest,
    ObsidianStatusResponse,
    ObsidianSyncResult,
)

router = APIRouter(prefix="/obsidian", tags=["Obsidian Vault"])


@router.get("/status", response_model=ObsidianStatusResponse)
async def get_obsidian_status() -> ObsidianStatusResponse:
    return await obsidian_sync.get_status(memory_store)


@router.put(
    "/config",
    response_model=ObsidianStatusResponse,
    dependencies=[Depends(require_admin)],
)
async def update_obsidian_config(body: ObsidianConfigUpdateRequest) -> ObsidianStatusResponse:
    obsidian_sync.update_config(**body.model_dump(exclude_none=True))
    return await obsidian_sync.get_status(memory_store)


@router.post(
    "/sync",
    response_model=ObsidianSyncResult,
    dependencies=[Depends(require_admin)],
)
async def sync_obsidian_to_qdrant(prune_deleted: bool = True) -> ObsidianSyncResult:
    embedder = provider_registry.get_embedder()
    try:
        return await obsidian_sync.sync_vault_to_qdrant(
            store=memory_store,
            embedder=embedder,
            prune_deleted=prune_deleted,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/export-episodic", dependencies=[Depends(require_admin)])
async def export_episodic_notes_to_obsidian() -> dict:
    vault_str = obsidian_sync.config.vault_path.strip()
    if not vault_str or not Path(vault_str).is_dir():
        raise HTTPException(
            status_code=400,
            detail=f"ไม่พบโฟลเดอร์ Obsidian Vault: {vault_str or '(ว่าง)'}",
        )

    items = await memory_store.list_episodic_memories(limit=200)
    exported = 0
    for item in items:
        path = obsidian_sync.export_episodic_note(item)
        if path is not None:
            exported += 1

    return {
        "exported_count": exported,
        "folder": str(
            Path(vault_str)
            / (obsidian_sync.config.episodic_subfolder.strip() or "Klongchu-Call-Journals")
        ),
    }
