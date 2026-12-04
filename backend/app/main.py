from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.api.router import api_router
from app.api.routes_calls import websocket_call_handler
from app.config import settings
from app.core.provider_registry import provider_registry
from app.db.session import AsyncSessionLocal, init_db_and_seed
from app.memory.qdrant_store import memory_store
from app.models.domain import SystemRuntimeConfig


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _ = settings.resolved_media_storage_dir
    await init_db_and_seed()
    async with AsyncSessionLocal() as db:
        cfg = await db.scalar(select(SystemRuntimeConfig).where(SystemRuntimeConfig.id == 1))
        if cfg is not None:
            provider_registry.sync_from_db_row(cfg)
    await memory_store.ensure_collections()
    existing_memories = await memory_store.list_core_memories(limit=1)
    sample_md = settings.sample_memories_path
    if not existing_memories and sample_md.exists():
        await memory_store.ingest_markdown_document(
            embedder=provider_registry.get_embedder(),
            markdown_text=sample_md.read_text(encoding="utf-8"),
        )
    yield
    await memory_store.close()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=(
        r"^https?://(localhost|127\.0\.0\.1|tauri\.localhost|"
        r"10\.\d+\.\d+\.\d+|172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+|"
        r"192\.168\.\d+\.\d+|\[::1\]|[a-zA-Z0-9-]+\.local)(:\d+)?$"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

media_path = settings.resolved_media_storage_dir
app.mount("/media", StaticFiles(directory=str(media_path)), name="media")

app.include_router(api_router, prefix=settings.api_prefix)


@app.websocket("/ws/call/{session_id}")
async def ws_call(websocket: WebSocket, session_id: str) -> None:
    await websocket_call_handler(websocket, session_id)
