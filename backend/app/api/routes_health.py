from __future__ import annotations

from fastapi import APIRouter

from app.core.provider_registry import provider_registry
from app.memory.qdrant_store import memory_store

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "service": "klongchu-saiyai-backend",
        "app_mode": provider_registry.state.app_mode,
        "qdrant_mode": memory_store.mode_label,
    }
