from __future__ import annotations

import time
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.provider_registry import provider_registry
from app.core.security import issue_admin_token, require_admin
from app.db.session import get_db
from app.memory.qdrant_store import memory_store
from app.models.domain import SystemRuntimeConfig
from app.schemas.api import (
    EngineConfigSchema,
    EngineConfigUpdateRequest,
    EngineHealthResponse,
    EngineSecretsStatusResponse,
    EngineSecretsUpdateRequest,
    PinVerifyRequest,
    PinVerifyResponse,
    ProviderHealthSchema,
    SecretStatusItem,
)

router = APIRouter(tags=["Engine & Admin"])


@router.post("/admin/verify-pin", response_model=PinVerifyResponse)
async def verify_pin(body: PinVerifyRequest) -> PinVerifyResponse:
    token = issue_admin_token(body.pin)
    return PinVerifyResponse(token=token)


@router.get("/engine/config", response_model=EngineConfigSchema)
async def get_engine_config(db: AsyncSession = Depends(get_db)) -> EngineConfigSchema:
    row = await db.get(SystemRuntimeConfig, 1)
    if row is not None:
        provider_registry.sync_from_db_row(row)
    return provider_registry.state.to_schema()


@router.put("/engine/config", response_model=EngineConfigSchema, dependencies=[Depends(require_admin)])
async def update_engine_config(
    body: EngineConfigUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> EngineConfigSchema:
    state = provider_registry.update(**body.model_dump(exclude_none=True))
    row = await db.get(SystemRuntimeConfig, 1)
    if row is None:
        row = SystemRuntimeConfig(id=1)
        db.add(row)
    row.app_mode = state.app_mode
    row.stt_provider = state.stt_provider
    row.llm_provider = state.llm_provider
    row.tts_provider = state.tts_provider
    row.avatar_provider = state.avatar_provider
    row.embedding_provider = state.embedding_provider
    row.auto_fallback_to_local = state.auto_fallback_to_local
    row.cloud_timeout_seconds = state.cloud_timeout_seconds
    await db.commit()
    return state.to_schema()


@router.post(
    "/engine/preset/{mode}",
    response_model=EngineConfigSchema,
    dependencies=[Depends(require_admin)],
)
async def apply_preset(
    mode: Literal["cloud", "local", "custom"],
    db: AsyncSession = Depends(get_db),
) -> EngineConfigSchema:
    state = provider_registry.apply_mode_preset(mode)
    row = await db.get(SystemRuntimeConfig, 1)
    if row is None:
        row = SystemRuntimeConfig(id=1)
        db.add(row)
    row.app_mode = state.app_mode
    row.stt_provider = state.stt_provider
    row.llm_provider = state.llm_provider
    row.tts_provider = state.tts_provider
    row.avatar_provider = state.avatar_provider
    row.embedding_provider = state.embedding_provider
    await db.commit()
    return state.to_schema()


@router.get("/engine/health", response_model=EngineHealthResponse)
async def engine_health() -> EngineHealthResponse:
    await memory_store.get_client()
    health_items = await provider_registry.check_all_health()
    gpus = provider_registry.query_gpus()
    return EngineHealthResponse(
        config=provider_registry.state.to_schema(),
        providers=[
            ProviderHealthSchema(
                module=h.module,
                provider=h.provider,
                mode=h.mode,
                status=h.status,
                latency_ms=h.latency_ms,
                detail=h.detail,
            )
            for h in health_items
        ],
        gpus=gpus,
        qdrant_mode=memory_store.mode_label,
    )


@router.post("/engine/benchmark", dependencies=[Depends(require_admin)])
async def benchmark_latency() -> dict:
    """Measure real RAG embedding/query latency and active provider check times."""
    t_embed0 = time.perf_counter()
    embedder = provider_registry.get_embedder()
    await embedder.embed_text("ทดสอบความหน่วงระบบความจำครอบครัวภาษาไทย")
    embed_ms = round((time.perf_counter() - t_embed0) * 1000, 1)

    t_qdrant0 = time.perf_counter()
    await memory_store.search_core_memories(
        embedder=embedder, query="ครอบครัว", parent_role="mother", limit=2
    )
    rag_ms = round((time.perf_counter() - t_qdrant0) * 1000, 1)

    health = await provider_registry.check_all_health()
    return {
        "embed_ms": embed_ms,
        "rag_query_ms": rag_ms,
        "providers": [
            {"module": h.module, "provider": h.provider, "status": h.status, "latency_ms": h.latency_ms}
            for h in health
        ],
    }


_SECRET_FIELDS = (
    ("openrouter_api_key", "OPENROUTER_API_KEY"),
    ("deepgram_api_key", "DEEPGRAM_API_KEY"),
    ("elevenlabs_api_key", "ELEVENLABS_API_KEY"),
    ("simli_api_key", "SIMLI_API_KEY"),
    ("gemini_api_key", "GEMINI_API_KEY"),
)


def _mask_secret(value: str) -> str:
    val = (value or "").strip()
    if not val:
        return ""
    if len(val) <= 8:
        return "****"
    return f"{val[:5]}***{val[-4:]}"


def _persist_env_updates(updates: dict[str, str]) -> None:
    env_path = settings.env_file_path
    env_path.parent.mkdir(parents=True, exist_ok=True)
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    remaining = dict(updates)
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            new_lines.append(line)
            continue
        k, _ = stripped.split("=", 1)
        key = k.strip()
        if key in remaining:
            new_lines.append(f"{key}={remaining.pop(key)}")
        else:
            new_lines.append(line)
    for key, val in remaining.items():
        new_lines.append(f"{key}={val}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


@router.get(
    "/engine/secrets-status",
    response_model=EngineSecretsStatusResponse,
    dependencies=[Depends(require_admin)],
)
async def get_secrets_status() -> EngineSecretsStatusResponse:
    items = []
    for attr, _env_name in _SECRET_FIELDS:
        val = str(getattr(settings, attr, "") or "")
        items.append(
            SecretStatusItem(
                key=attr,
                configured=bool(val.strip()),
                preview=_mask_secret(val),
            )
        )
    return EngineSecretsStatusResponse(items=items)


@router.put(
    "/engine/secrets",
    response_model=EngineSecretsStatusResponse,
    dependencies=[Depends(require_admin)],
)
async def update_secrets(body: EngineSecretsUpdateRequest) -> EngineSecretsStatusResponse:
    env_updates: dict[str, str] = {}
    payload = body.model_dump(exclude_none=True)
    for attr, env_name in _SECRET_FIELDS:
        if attr in payload:
            clean_val = str(payload[attr]).strip()
            setattr(settings, attr, clean_val)
            env_updates[env_name] = clean_val
    if env_updates:
        _persist_env_updates(env_updates)
    return await get_secrets_status()
