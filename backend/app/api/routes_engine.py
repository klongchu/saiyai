from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import sys
import time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import PROJECT_ROOT, settings
from app.core.provider_registry import provider_registry
from app.core.security import issue_admin_token, require_admin
from app.db.session import ensure_seed_data, get_db
from app.memory.qdrant_store import CORE_COLLECTION, EPISODIC_COLLECTION, memory_store
from app.models.domain import (
    CallSession,
    ConversationTurn,
    FamilyMember,
    ParentProfile,
    SystemRuntimeConfig,
)
from app.providers.tts_f5_local import F5LocalTTSProvider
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
    SystemResetRequest,
    SystemResetResponse,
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
    env_updates: dict[str, str] = {}
    if body.openrouter_model is not None:
        settings.openrouter_model = state.openrouter_model
        env_updates["OPENROUTER_MODEL"] = state.openrouter_model
    if body.openrouter_stt_model is not None:
        settings.openrouter_stt_model = state.openrouter_stt_model
        env_updates["OPENROUTER_STT_MODEL"] = state.openrouter_stt_model
    if body.openrouter_tts_model is not None:
        settings.openrouter_tts_model = state.openrouter_tts_model
        env_updates["OPENROUTER_TTS_MODEL"] = state.openrouter_tts_model
    if env_updates:
        _persist_env_updates(env_updates)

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


@router.post("/engine/f5-tts/start", dependencies=[Depends(require_admin)])
async def start_local_f5_tts_service() -> dict:
    """Start the local GPU F5-TTS-Thai microservice on port 8001 if not already online."""
    provider = F5LocalTTSProvider()
    current = await provider.health_check()
    if current.status == "online":
        return {
            "status": "already_running",
            "online": True,
            "detail": current.detail or "F5-TTS-Thai Local GPU กำลังทำงานอยู่แล้ว",
        }

    service_dir = PROJECT_ROOT / "local_models" / "f5_tts_service"
    venv_python = (
        service_dir / ".venv" / "Scripts" / "python.exe"
        if os.name == "nt"
        else service_dir / ".venv" / "bin" / "python"
    )
    if not venv_python.is_file():
        setup_hint = (
            "bash scripts/setup_f5_tts_mac.sh"
            if sys.platform == "darwin"
            else "scripts/setup_f5_tts.ps1"
        )
        raise HTTPException(
            status_code=400,
            detail=f"ยังไม่ได้ติดตั้งสภาพแวดล้อม F5-TTS-Thai กรุณารัน {setup_hint}",
        )

    log_path = PROJECT_ROOT / "data" / "f5_tts_service.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTORCH_ENABLE_MPS_FALLBACK"] = "1"
    env["TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD"] = "1"
    env["HF_HUB_DISABLE_XET"] = "1"

    popen_kwargs: dict = {
        "cwd": str(service_dir),
        "env": env,
        "stdin": subprocess.DEVNULL,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
    else:
        popen_kwargs["start_new_session"] = True

    with open(log_path, "ab") as log_file:
        popen_kwargs["stdout"] = log_file
        popen_kwargs["stderr"] = subprocess.STDOUT
        subprocess.Popen(
            [
                str(venv_python),
                "-m",
                "uvicorn",
                "main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8001",
            ],
            **popen_kwargs,
        )

    for _ in range(24):
        await asyncio.sleep(0.5)
        check = await provider.health_check()
        if check.status == "online":
            return {
                "status": "started",
                "online": True,
                "detail": check.detail,
            }
        if check.status == "degraded":
            return {
                "status": "degraded",
                "online": False,
                "detail": check.detail,
            }

    return {
        "status": "starting",
        "online": False,
        "detail": f"กำลังเริ่มต้น F5-TTS-Thai (ตรวจสอบ log ได้ที่ {log_path})",
    }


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


@router.post(
    "/engine/reset",
    response_model=SystemResetResponse,
    dependencies=[Depends(require_admin)],
)
async def reset_system(
    body: SystemResetRequest,
    db: AsyncSession = Depends(get_db),
) -> SystemResetResponse:
    if body.confirm_text.strip().upper() != "RESET":
        raise HTTPException(
            status_code=400,
            detail="กรุณาพิมพ์คำว่า RESET เพื่อยืนยันการรีเซ็ตระบบ",
        )

    if not (
        body.reset_call_history
        or body.reset_memories
        or body.reset_profiles_and_media
        or body.reset_engine_config
        or body.clear_api_keys
    ):
        raise HTTPException(
            status_code=400,
            detail="กรุณาเลือกหัวข้อที่ต้องการรีเซ็ตอย่างน้อย 1 รายการ",
        )

    reset_scopes: list[str] = []

    if body.reset_call_history or body.reset_profiles_and_media:
        await db.execute(delete(ConversationTurn))
        await db.execute(delete(CallSession))
        await memory_store.reset_collection(EPISODIC_COLLECTION)
        reset_scopes.append("call_history")

    if body.reset_profiles_and_media:
        await db.execute(delete(ParentProfile))
        await db.execute(delete(FamilyMember))
        media_root = settings.resolved_media_storage_dir
        for entry in media_root.iterdir():
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
        await ensure_seed_data(db)
        reset_scopes.append("profiles_and_media")

    if body.reset_engine_config:
        state = provider_registry.update(
            app_mode="cloud",
            stt_provider="openrouter",
            llm_provider="openrouter",
            tts_provider="openrouter",
            avatar_provider="simli",
            embedding_provider="openrouter",
            openrouter_model="google/gemini-2.5-flash-lite",
            openrouter_stt_model="mistralai/voxtral-mini-transcribe-3-0",
            openrouter_tts_model="google/gemini-2.5-flash-tts",
            auto_fallback_to_local=True,
            cloud_timeout_seconds=2.5,
        )
        settings.openrouter_model = state.openrouter_model
        settings.openrouter_stt_model = state.openrouter_stt_model
        settings.openrouter_tts_model = state.openrouter_tts_model
        _persist_env_updates(
            {
                "OPENROUTER_MODEL": state.openrouter_model,
                "OPENROUTER_STT_MODEL": state.openrouter_stt_model,
                "OPENROUTER_TTS_MODEL": state.openrouter_tts_model,
            }
        )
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
        reset_scopes.append("engine_config")

    if body.clear_api_keys:
        cleared_env: dict[str, str] = {}
        for attr, env_name in _SECRET_FIELDS:
            setattr(settings, attr, "")
            cleared_env[env_name] = ""
        _persist_env_updates(cleared_env)
        reset_scopes.append("api_keys")

    if body.reset_memories:
        await memory_store.reset_collection(CORE_COLLECTION)
        sample_md = settings.sample_memories_path
        if body.reseed_sample_memories and sample_md.exists():
            await memory_store.ingest_markdown_document(
                embedder=provider_registry.get_embedder(),
                markdown_text=sample_md.read_text(encoding="utf-8"),
            )
            reset_scopes.append("memories_reseeded")
        else:
            reset_scopes.append("memories_cleared")

    await db.commit()
    return SystemResetResponse(
        reset_scopes=reset_scopes,
        detail="รีเซ็ตข้อมูลตามรายการที่เลือกเรียบร้อยแล้ว",
    )
