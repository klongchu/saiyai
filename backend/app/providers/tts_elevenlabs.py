from __future__ import annotations

import base64
import json
import time
from collections.abc import AsyncIterator

import websockets

from app.config import settings
from app.providers.base import BaseTTSProvider, ProviderHealth, VoiceConfig


class ElevenLabsTTSProvider(BaseTTSProvider):
    provider_name = "elevenlabs"
    mode = "cloud"

    def __init__(self, api_key: str | None = None, model_id: str | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.elevenlabs_api_key
        self.model_id = model_id or settings.elevenlabs_model

    async def synthesize_stream(
        self,
        text_sentence: str,
        voice_config: VoiceConfig,
    ) -> AsyncIterator[bytes]:
        if not self.api_key:
            raise RuntimeError("ELEVENLABS_API_KEY is not configured")
        voice_id = voice_config.voice_clone_id_cloud.strip()
        if not voice_id:
            raise RuntimeError("Parent profile has no voice_clone_id_cloud configured")

        uri = (
            f"wss://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream-input"
            f"?model_id={self.model_id}&output_format=pcm_24000"
        )
        async with websockets.connect(uri) as ws:
            await ws.send(
                json.dumps(
                    {
                        "text": " ",
                        "voice_settings": {
                            "stability": 0.55,
                            "similarity_boost": 0.85,
                            "speed": voice_config.speed,
                        },
                        "xi_api_key": self.api_key,
                    }
                )
            )
            await ws.send(json.dumps({"text": text_sentence + " ", "try_trigger_generation": True}))
            await ws.send(json.dumps({"text": ""}))

            async for raw_msg in ws:
                payload = json.loads(raw_msg)
                audio_b64 = payload.get("audio")
                if audio_b64:
                    yield base64.b64decode(audio_b64)
                if payload.get("isFinal"):
                    break

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="tts",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า ELEVENLABS_API_KEY",
            )
        t0 = time.perf_counter()
        return ProviderHealth(
            module="tts",
            provider=self.provider_name,
            mode="cloud",
            status="online",
            latency_ms=round((time.perf_counter() - t0) * 1000, 1),
            detail=f"ElevenLabs ({self.model_id}) Ready",
        )
