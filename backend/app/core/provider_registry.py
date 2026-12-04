from __future__ import annotations

import asyncio
import subprocess
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Literal

from app.config import settings
from app.providers.avatar_cloud import HeyGenAvatarProvider, SimliAvatarProvider
from app.providers.avatar_local import MuseTalkLocalAvatarProvider
from app.providers.base import (
    BaseAvatarProvider,
    BaseEmbeddingProvider,
    BaseLLMProvider,
    BaseSTTProvider,
    BaseTTSProvider,
    FallbackNotice,
    ProviderHealth,
)
from app.providers.embeddings import (
    GeminiEmbeddingProvider,
    LocalBgeM3EmbeddingProvider,
    OpenRouterEmbeddingProvider,
)
from app.providers.llm_gemini import GeminiLLMProvider
from app.providers.llm_ollama import OllamaLLMProvider
from app.providers.llm_openrouter import OpenRouterLLMProvider
from app.providers.stt_deepgram import DeepgramSTTProvider
from app.providers.stt_openrouter import OpenRouterSTTProvider
from app.providers.stt_whisper_local import FasterWhisperSTTProvider
from app.providers.tts_elevenlabs import ElevenLabsTTSProvider
from app.providers.tts_f5_local import F5LocalTTSProvider
from app.providers.tts_openrouter import OpenRouterTTSProvider
from app.schemas.api import EngineConfigSchema, GpuInfoSchema


@dataclass
class RuntimeEngineState:
    app_mode: Literal["cloud", "local", "custom"] = settings.app_mode
    stt_provider: Literal["openrouter", "deepgram", "faster_whisper"] = settings.stt_provider
    llm_provider: Literal["openrouter", "gemini", "ollama"] = settings.llm_provider
    tts_provider: Literal["openrouter", "elevenlabs", "f5_tts"] = settings.tts_provider
    avatar_provider: Literal["simli", "heygen", "musetalk_local"] = settings.avatar_provider
    embedding_provider: Literal["openrouter", "gemini", "bge_m3_local"] = settings.embedding_provider
    openrouter_model: str = settings.openrouter_model
    openrouter_stt_model: str = settings.openrouter_stt_model
    openrouter_tts_model: str = settings.openrouter_tts_model
    auto_fallback_to_local: bool = settings.auto_fallback_to_local
    cloud_timeout_seconds: float = settings.cloud_timeout_seconds

    def to_schema(self) -> EngineConfigSchema:
        return EngineConfigSchema(
            app_mode=self.app_mode,
            stt_provider=self.stt_provider,
            llm_provider=self.llm_provider,
            tts_provider=self.tts_provider,
            avatar_provider=self.avatar_provider,
            embedding_provider=self.embedding_provider,
            openrouter_model=self.openrouter_model,
            openrouter_stt_model=self.openrouter_stt_model,
            openrouter_tts_model=self.openrouter_tts_model,
            auto_fallback_to_local=self.auto_fallback_to_local,
            cloud_timeout_seconds=self.cloud_timeout_seconds,
        )


CLOUD_PRESET = {
    "app_mode": "cloud",
    "stt_provider": "openrouter",
    "llm_provider": "openrouter",
    "tts_provider": "openrouter",
    "avatar_provider": "simli",
    "embedding_provider": "openrouter",
}

LOCAL_PRESET = {
    "app_mode": "local",
    "stt_provider": "faster_whisper",
    "llm_provider": "ollama",
    "tts_provider": "f5_tts",
    "avatar_provider": "musetalk_local",
    "embedding_provider": "bge_m3_local",
}


class ProviderRegistry:
    """Dynamic Factory + Auto-Fallback Registry for Cloud and Local AI providers."""

    def __init__(self, initial_state: RuntimeEngineState | None = None) -> None:
        self.state = initial_state or RuntimeEngineState()
        self._stt_map: dict[str, Callable[[], BaseSTTProvider]] = {
            "openrouter": lambda: OpenRouterSTTProvider(model=self.state.openrouter_stt_model),
            "deepgram": DeepgramSTTProvider,
            "faster_whisper": FasterWhisperSTTProvider,
        }
        self._llm_map: dict[str, Callable[[], BaseLLMProvider]] = {
            "gemini": GeminiLLMProvider,
            "openrouter": lambda: OpenRouterLLMProvider(model=self.state.openrouter_model),
            "ollama": OllamaLLMProvider,
        }
        self._tts_map: dict[str, Callable[[], BaseTTSProvider]] = {
            "openrouter": lambda: OpenRouterTTSProvider(model=self.state.openrouter_tts_model),
            "elevenlabs": ElevenLabsTTSProvider,
            "f5_tts": F5LocalTTSProvider,
        }
        self._avatar_map: dict[str, Callable[[], BaseAvatarProvider]] = {
            "simli": SimliAvatarProvider,
            "heygen": HeyGenAvatarProvider,
            "musetalk_local": MuseTalkLocalAvatarProvider,
        }
        self._embed_map: dict[str, Callable[[], BaseEmbeddingProvider]] = {
            "openrouter": OpenRouterEmbeddingProvider,
            "gemini": GeminiEmbeddingProvider,
            "bge_m3_local": LocalBgeM3EmbeddingProvider,
        }

    def sync_from_db_row(self, row) -> None:
        self.state.app_mode = row.app_mode
        self.state.stt_provider = row.stt_provider
        self.state.llm_provider = row.llm_provider
        self.state.tts_provider = row.tts_provider
        self.state.avatar_provider = row.avatar_provider
        self.state.embedding_provider = row.embedding_provider
        self.state.auto_fallback_to_local = row.auto_fallback_to_local
        self.state.cloud_timeout_seconds = row.cloud_timeout_seconds

    def apply_mode_preset(self, mode: Literal["cloud", "local", "custom"]) -> RuntimeEngineState:
        if mode == "cloud":
            for k, v in CLOUD_PRESET.items():
                setattr(self.state, k, v)
        elif mode == "local":
            for k, v in LOCAL_PRESET.items():
                setattr(self.state, k, v)
        else:
            self.state.app_mode = "custom"
        return self.state

    def update(self, **kwargs) -> RuntimeEngineState:
        for key, value in kwargs.items():
            if value is not None and hasattr(self.state, key):
                setattr(self.state, key, value)
        # Re-evaluate app_mode if providers were individually changed without explicit preset
        if kwargs.get("app_mode") is None:
            is_all_cloud = all(
                getattr(self.state, k) == v for k, v in CLOUD_PRESET.items() if k != "app_mode"
            )
            is_all_local = all(
                getattr(self.state, k) == v for k, v in LOCAL_PRESET.items() if k != "app_mode"
            )
            if is_all_cloud:
                self.state.app_mode = "cloud"
            elif is_all_local:
                self.state.app_mode = "local"
            else:
                self.state.app_mode = "custom"
        return self.state

    def get_stt(self, provider_override: str | None = None) -> BaseSTTProvider:
        key = provider_override or self.state.stt_provider
        return self._stt_map[key]()

    def get_llm(self, provider_override: str | None = None) -> BaseLLMProvider:
        key = provider_override or self.state.llm_provider
        return self._llm_map[key]()

    def get_tts(self, provider_override: str | None = None) -> BaseTTSProvider:
        key = provider_override or self.state.tts_provider
        return self._tts_map[key]()

    def get_avatar(self, provider_override: str | None = None) -> BaseAvatarProvider:
        key = provider_override or self.state.avatar_provider
        return self._avatar_map[key]()

    def get_embedder(self, provider_override: str | None = None) -> BaseEmbeddingProvider:
        key = provider_override or self.state.embedding_provider
        return self._embed_map[key]()

    async def stream_llm_with_fallback(
        self,
        messages: list[dict[str, str]],
        system_prompt: str,
        on_fallback: Callable[[FallbackNotice], None] | None = None,
    ) -> AsyncIterator[str]:
        """Stream tokens from configured LLM; auto-fallback to Ollama if Cloud fails or times out."""
        primary = self.get_llm()
        if primary.mode == "local" or not self.state.auto_fallback_to_local:
            async for tok in primary.generate_stream(messages, system_prompt):
                yield tok
            return

        stream = primary.generate_stream(messages, system_prompt)
        yielded_any = False
        try:
            first_token = await asyncio.wait_for(
                anext(stream), timeout=self.state.cloud_timeout_seconds
            )
            yielded_any = True
            yield first_token
            async for tok in stream:
                yield tok
        except (TimeoutError, Exception) as primary_exc:
            if yielded_any:
                return
            fallback = self.get_llm("ollama")
            fallback_yielded = False
            try:
                async for tok in fallback.generate_stream(messages, system_prompt):
                    if not fallback_yielded:
                        fallback_yielded = True
                        if on_fallback:
                            on_fallback(
                                FallbackNotice(
                                    module="llm",
                                    from_provider=primary.provider_name,
                                    to_provider=fallback.provider_name,
                                    reason=str(primary_exc) or "cloud_timeout",
                                )
                            )
                    yield tok
                return
            except Exception:
                if fallback_yielded:
                    return
                if isinstance(primary_exc, TimeoutError):
                    async for tok in primary.generate_stream(messages, system_prompt):
                        yield tok
                    return
                raise primary_exc from None

    async def stream_tts_with_fallback(
        self,
        text_sentence: str,
        voice_config,
        on_fallback: Callable[[FallbackNotice], None] | None = None,
    ) -> AsyncIterator[bytes]:
        """Stream PCM audio from configured TTS; auto-fallback to F5-TTS if Cloud fails or times out."""
        primary = self.get_tts()
        if primary.mode == "local" or not self.state.auto_fallback_to_local:
            async for chunk in primary.synthesize_stream(text_sentence, voice_config):
                yield chunk
            return

        has_voice_ref = bool((getattr(voice_config, "voice_ref_audio_local", "") or "").strip())
        tts_timeout = (
            max(self.state.cloud_timeout_seconds, 15.0)
            if has_voice_ref
            else max(self.state.cloud_timeout_seconds, 8.0)
        )

        stream = primary.synthesize_stream(text_sentence, voice_config)
        yielded_any = False
        try:
            first_chunk = await asyncio.wait_for(anext(stream), timeout=tts_timeout)
            yielded_any = True
            yield first_chunk
            async for chunk in stream:
                yield chunk
        except (TimeoutError, Exception) as primary_exc:
            if yielded_any:
                return
            fallback = self.get_tts("f5_tts")
            fallback_yielded = False
            try:
                async for chunk in fallback.synthesize_stream(text_sentence, voice_config):
                    if not fallback_yielded:
                        fallback_yielded = True
                        if on_fallback:
                            on_fallback(
                                FallbackNotice(
                                    module="tts",
                                    from_provider=primary.provider_name,
                                    to_provider=fallback.provider_name,
                                    reason=str(primary_exc) or "cloud_timeout",
                                )
                            )
                    yield chunk
            except Exception:
                if fallback_yielded:
                    return
                raise primary_exc from None

    async def check_all_health(self) -> list[ProviderHealth]:
        providers = [
            self.get_stt(),
            self.get_llm(),
            self.get_tts(),
            self.get_avatar(),
            self.get_embedder(),
        ]
        results = await asyncio.gather(
            *(p.health_check() for p in providers), return_exceptions=True
        )
        health_list: list[ProviderHealth] = []
        for provider, res in zip(providers, results, strict=True):
            if isinstance(res, Exception):
                health_list.append(
                    ProviderHealth(
                        module=provider.__class__.__name__,
                        provider=provider.provider_name,
                        mode=provider.mode,
                        status="offline",
                        detail=str(res)[:120],
                    )
                )
            else:
                health_list.append(res)
        return health_list

    @staticmethod
    def query_gpus() -> list[GpuInfoSchema]:
        """Inspect NVIDIA GPUs via nvidia-smi without requiring PyTorch."""
        try:
            output = subprocess.check_output(
                [
                    "nvidia-smi",
                    "--query-gpu=index,name,memory.used,memory.total,utilization.gpu",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=2.0,
            )
        except Exception:
            return []

        gpus: list[GpuInfoSchema] = []
        for line in output.strip().splitlines():
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 5:
                continue
            try:
                gpus.append(
                    GpuInfoSchema(
                        index=int(parts[0]),
                        name=parts[1],
                        memory_used_mb=int(float(parts[2])),
                        memory_total_mb=int(float(parts[3])),
                        utilization_percent=int(float(parts[4])),
                    )
                )
            except ValueError:
                continue
        return gpus


provider_registry = ProviderRegistry()
