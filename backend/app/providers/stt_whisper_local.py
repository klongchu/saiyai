from __future__ import annotations

import asyncio
import importlib.util
import time
from collections.abc import AsyncIterator

import httpx
import numpy as np

from app.config import settings
from app.providers.base import BaseSTTProvider, ProviderHealth, TranscriptionEvent


class FasterWhisperSTTProvider(BaseSTTProvider):
    provider_name = "faster_whisper"
    mode = "local"

    def __init__(self, model_name: str | None = None, device: str | None = None) -> None:
        self.model_name = model_name or settings.whisper_model
        self.device = device or settings.whisper_device
        self._model = None

    def _ensure_model(self):
        if self._model is not None:
            return self._model
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "faster-whisper is not installed. Install optional extra `.[local-gpu]`."
            ) from exc

        target_device = "cpu" if self.device == "auto" else self.device
        compute_type = "float16" if target_device == "cuda" else "int8"
        try:
            self._model = WhisperModel(
                self.model_name, device=target_device, compute_type=compute_type
            )
        except Exception:
            self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
        return self._model

    async def transcribe_pcm(self, pcm_bytes: bytes) -> str:
        if len(pcm_bytes) < 1600:
            return ""
        if importlib.util.find_spec("faster_whisper") is not None:
            return await asyncio.to_thread(self._transcribe_pcm, pcm_bytes)
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{settings.f5_tts_base_url.rstrip('/')}/stt/transcribe",
                content=pcm_bytes,
                headers={"Content-Type": "audio/pcm"},
            )
            resp.raise_for_status()
            return str(resp.json().get("text") or "").strip()

    async def transcribe_stream(
        self, audio_stream: AsyncIterator[bytes]
    ) -> AsyncIterator[TranscriptionEvent]:
        """Collects PCM 16kHz audio frames with energy/Silero VAD endpointing (>=400ms silence)."""
        buffer = bytearray()
        silence_ms = 0
        has_speech = False
        sample_rate = 16000
        bytes_per_ms = (sample_rate * 2) // 1000  # int16 mono = 32 bytes/ms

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
                if silence_ms >= 400 and len(buffer) > sample_rate:  # >0.5s audio
                    text = await self.transcribe_pcm(bytes(buffer))
                    buffer.clear()
                    has_speech = False
                    silence_ms = 0
                    if text:
                        yield TranscriptionEvent(text=text, is_final=True, confidence=0.92)

        if has_speech and len(buffer) >= 3200:
            text = await self.transcribe_pcm(bytes(buffer))
            if text:
                yield TranscriptionEvent(text=text, is_final=True, confidence=0.9)

    def _transcribe_pcm(self, pcm_bytes: bytes) -> str:
        model = self._ensure_model()
        audio = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        segments, _ = model.transcribe(
            audio,
            language="th",
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 400},
        )
        return " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()

    async def health_check(self) -> ProviderHealth:
        t0 = time.perf_counter()
        if importlib.util.find_spec("faster_whisper") is not None:
            latency = round((time.perf_counter() - t0) * 1000, 1)
            return ProviderHealth(
                module="stt",
                provider=self.provider_name,
                mode="local",
                status="online",
                latency_ms=latency,
                detail=f"Faster-Whisper ({self.model_name}) พร้อมใช้งาน",
            )

        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                resp = await client.get(f"{settings.f5_tts_base_url.rstrip('/')}/stt/health")
                resp.raise_for_status()
                info = resp.json() if resp.content else {}
                latency = round((time.perf_counter() - t0) * 1000, 1)
                if isinstance(info, dict) and info.get("status") == "ok":
                    model_lbl = str(info.get("model") or self.model_name)
                    device_lbl = str(info.get("device") or "")
                    suffix = f" ({device_lbl})" if device_lbl else ""
                    return ProviderHealth(
                        module="stt",
                        provider=self.provider_name,
                        mode="local",
                        status="online",
                        latency_ms=latency,
                        detail=f"{model_lbl}{suffix} Online",
                    )
                return ProviderHealth(
                    module="stt",
                    provider=self.provider_name,
                    mode="local",
                    status="degraded",
                    latency_ms=latency,
                    detail=str(
                        info.get("detail")
                        if isinstance(info, dict)
                        else "Local Faster-Whisper ยังไม่พร้อมใช้งาน"
                    ),
                )
        except Exception:
            latency = round((time.perf_counter() - t0) * 1000, 1)
            return ProviderHealth(
                module="stt",
                provider=self.provider_name,
                mode="local",
                status="degraded",
                latency_ms=latency,
                detail="ติดตั้ง faster-whisper เพิ่มเติมเมื่อต้องการรัน Local STT (หรือเปิดบริการพอร์ต 8001)",
            )
