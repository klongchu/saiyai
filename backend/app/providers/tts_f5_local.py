from __future__ import annotations

import time
from collections.abc import AsyncIterator

import httpx

from app.config import settings
from app.providers.base import BaseTTSProvider, ProviderHealth, VoiceConfig


class F5LocalTTSProvider(BaseTTSProvider):
    provider_name = "f5_tts"
    mode = "local"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.f5_tts_base_url).rstrip("/")

    async def synthesize_stream(
        self,
        text_sentence: str,
        voice_config: VoiceConfig,
    ) -> AsyncIterator[bytes]:
        payload = {
            "text": text_sentence,
            "parent_role": voice_config.parent_role,
            "ref_audio_path": voice_config.voice_ref_audio_local,
            "ref_text": voice_config.voice_ref_text_local,
            "speed": voice_config.speed,
            "sample_rate": voice_config.sample_rate,
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            async with client.stream("POST", f"{self.base_url}/tts/stream", json=payload) as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes(chunk_size=4096):
                    if chunk:
                        yield chunk

    async def health_check(self) -> ProviderHealth:
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/health")
                resp.raise_for_status()
                return ProviderHealth(
                    module="tts",
                    provider=self.provider_name,
                    mode="local",
                    status="online",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                    detail="F5-TTS-Thai Local Server Online",
                )
        except Exception as exc:
            return ProviderHealth(
                module="tts",
                provider=self.provider_name,
                mode="local",
                status="offline",
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                detail=f"เชื่อมต่อ F5-TTS Local ไม่ได้: {str(exc)[:100]}",
            )
