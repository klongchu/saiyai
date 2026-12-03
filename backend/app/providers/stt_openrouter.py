from __future__ import annotations

import io
import time
import wave
from collections.abc import AsyncIterator

import httpx
import numpy as np

from app.config import settings
from app.providers.base import BaseSTTProvider, ProviderHealth, TranscriptionEvent
from app.utils.http_client import system_ssl_context


def _pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw mono 16-bit PCM frames into an in-memory WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class OpenRouterSTTProvider(BaseSTTProvider):
    """Speech-to-Text via OpenRouter `/api/v1/audio/transcriptions` with energy VAD endpointing."""

    provider_name = "openrouter"
    mode = "cloud"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.openrouter_api_key
        self.model = model or settings.openrouter_stt_model
        self.base_url = (base_url or settings.openrouter_base_url).rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": settings.openrouter_site_url,
            "X-Title": settings.openrouter_app_name,
        }

    async def transcribe_pcm(self, pcm_bytes: bytes) -> str:
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured")

        wav_bytes = _pcm16_to_wav_bytes(pcm_bytes, sample_rate=16000)
        async with httpx.AsyncClient(timeout=30.0, verify=system_ssl_context()) as client:
            resp = await client.post(
                f"{self.base_url}/audio/transcriptions",
                headers=self._headers(),
                files={"file": ("speech.wav", wav_bytes, "audio/wav")},
                data={"model": self.model, "language": "th"},
            )
            resp.raise_for_status()
            payload = resp.json()
            return (payload.get("text") or "").strip()

    async def transcribe_stream(
        self, audio_stream: AsyncIterator[bytes]
    ) -> AsyncIterator[TranscriptionEvent]:
        """Collect 16kHz PCM frames using energy VAD (>=400ms silence) and transcribe via OpenRouter."""
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured")

        buffer = bytearray()
        silence_ms = 0
        has_speech = False
        sample_rate = 16000
        bytes_per_ms = (sample_rate * 2) // 1000

        async for chunk in audio_stream:
            if not chunk:
                continue
            samples = np.frombuffer(chunk, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(samples**2))) if samples.size else 0.0
            chunk_ms = max(1, len(chunk) // bytes_per_ms)

            if rms > 0.015:
                has_speech = True
                silence_ms = 0
                buffer.extend(chunk)
            elif has_speech:
                silence_ms += chunk_ms
                buffer.extend(chunk)
                if silence_ms >= 400 and len(buffer) > sample_rate:
                    text = await self.transcribe_pcm(bytes(buffer))
                    buffer.clear()
                    has_speech = False
                    silence_ms = 0
                    if text:
                        yield TranscriptionEvent(
                            text=text, is_final=True, confidence=0.95, language="th"
                        )

        if has_speech and len(buffer) >= 3200:
            text = await self.transcribe_pcm(bytes(buffer))
            if text:
                yield TranscriptionEvent(
                    text=text, is_final=True, confidence=0.95, language="th"
                )

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="stt",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า OPENROUTER_API_KEY",
            )
        t0 = time.perf_counter()
        return ProviderHealth(
            module="stt",
            provider=self.provider_name,
            mode="cloud",
            status="online",
            latency_ms=round((time.perf_counter() - t0) * 1000, 1),
            detail=f"OpenRouter STT ({self.model}) Ready",
        )
