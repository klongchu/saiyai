from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# Ensure local Docker / loopback services bypass system HTTP(S)_PROXY
_existing_no_proxy = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
_loopbacks = ["localhost", "127.0.0.1", "::1"]
_merged_no_proxy = ",".join(
    dict.fromkeys([*(x.strip() for x in _existing_no_proxy.split(",") if x.strip()), *_loopbacks])
)
os.environ["NO_PROXY"] = _merged_no_proxy
os.environ["no_proxy"] = _merged_no_proxy

def _detect_project_root() -> Path:
    env_root = os.environ.get("KLONGCHU_ROOT", "").strip()
    if env_root:
        p = Path(env_root)
        p.mkdir(parents=True, exist_ok=True)
        return p
    candidate = Path(__file__).resolve().parents[2]
    if (candidate / "backend").is_dir():
        return candidate
    return Path(__file__).resolve().parents[1]


def _detect_bundle_root() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass)
    return _detect_project_root()


PROJECT_ROOT = _detect_project_root()
BUNDLE_ROOT = _detect_bundle_root()
ROOT_ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_ENV_FILE) if ROOT_ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "สายใย (SaiYai) by Klongchu"
    api_prefix: str = "/api/v1"
    app_debug: bool = False

    # Hybrid Runtime Modes
    app_mode: Literal["cloud", "local", "custom"] = "cloud"
    stt_provider: Literal["openrouter", "deepgram", "faster_whisper"] = "openrouter"
    llm_provider: Literal["openrouter", "gemini", "ollama"] = "openrouter"
    tts_provider: Literal["openrouter", "elevenlabs", "f5_tts"] = "openrouter"
    avatar_provider: Literal["simli", "heygen", "musetalk_local"] = "simli"
    embedding_provider: Literal["openrouter", "gemini", "bge_m3_local"] = "openrouter"

    # Resilience
    auto_fallback_to_local: bool = True
    cloud_timeout_seconds: float = 2.5

    # Admin Security
    admin_pin: str = "2468"
    admin_secret_key: str = "klongchu-saiyai-local-dev-secret-change-me"

    # Databases (Zero-setup SQLite + Embedded Local Qdrant by default)
    database_url: str = (
        f"sqlite+aiosqlite:///{(PROJECT_ROOT / 'data' / 'klongchu_saiyai.db').as_posix()}"
    )
    qdrant_url: str = ""
    qdrant_local_path: str = "./data/qdrant_local"
    qdrant_api_key: str = ""
    qdrant_in_memory: bool = False

    # LiveKit
    livekit_url: str = "ws://localhost:7880"
    livekit_api_key: str = "devkey"
    livekit_api_secret: str = "klongchu_livekit_secret_key_change_in_prod"

    # Cloud Providers
    deepgram_api_key: str = ""
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    openrouter_api_key: str = ""
    openrouter_model: str = "google/gemini-2.5-flash-lite"
    openrouter_stt_model: str = "mistralai/voxtral-mini-transcribe-3-0"
    openrouter_tts_model: str = "google/gemini-2.5-flash-tts"
    openrouter_embedding_model: str = "baai/bge-m3"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_site_url: str = "http://localhost:3000"
    openrouter_app_name: str = "SaiYai-by-Klongchu"
    elevenlabs_api_key: str = ""
    elevenlabs_model: str = "eleven_flash_v2_5"
    simli_api_key: str = ""
    heygen_api_key: str = ""

    # Local Services
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "scb10x/typhoon2.1-gemma3-12b"
    whisper_model: str = "large-v3-turbo"
    whisper_device: str = "auto"
    f5_tts_base_url: str = "http://localhost:8001"
    local_avatar_url: str = "http://localhost:8002"
    local_avatar_ws_url: str = "ws://localhost:8002"
    local_embedding_model: str = "BAAI/bge-m3"

    # Media & CORS
    media_storage_dir: str = str(Path(__file__).resolve().parents[2] / "data" / "media")
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Obsidian Vault Sync
    obsidian_vault_path: str = ""
    obsidian_core_subfolder: str = ""
    obsidian_episodic_subfolder: str = "Klongchu-Call-Journals"
    obsidian_write_episodic_notes: bool = True

    @property
    def resolved_database_url(self) -> str:
        prefix = "sqlite+aiosqlite:///./"
        if self.database_url.startswith(prefix):
            rel = self.database_url.removeprefix(prefix)
            return f"sqlite+aiosqlite:///{(PROJECT_ROOT / rel).as_posix()}"
        return self.database_url

    @property
    def resolved_qdrant_local_path(self) -> Path:
        p = Path(self.qdrant_local_path)
        return p if p.is_absolute() else (PROJECT_ROOT / p)

    @property
    def resolved_media_storage_dir(self) -> Path:
        p = Path(self.media_storage_dir)
        resolved = (p if p.is_absolute() else (PROJECT_ROOT / p)).resolve()
        resolved.mkdir(parents=True, exist_ok=True)
        return resolved

    @property
    def env_file_path(self) -> Path:
        return PROJECT_ROOT / ".env"

    @property
    def sample_memories_path(self) -> Path:
        for base in (PROJECT_ROOT, BUNDLE_ROOT):
            candidate = base / "data" / "sample_family_memories.md"
            if candidate.exists():
                return candidate
        return PROJECT_ROOT / "data" / "sample_family_memories.md"


settings = Settings()
