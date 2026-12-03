from __future__ import annotations

import base64
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx

from app.config import PROJECT_ROOT, settings
from app.providers.base import BaseTTSProvider, ProviderHealth, VoiceConfig

_AUDIO_MIME_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
}


class OpenRouterTTSProvider(BaseTTSProvider):
    """Stateless Voice Cloning & Speech Streaming via OpenRouter `/api/v1/audio/speech`."""

    provider_name = "openrouter"
    mode = "cloud"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.openrouter_api_key
        self.model = model or settings.openrouter_tts_model
        self.base_url = (base_url or settings.openrouter_base_url).rstrip("/")

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": settings.openrouter_site_url,
            "X-Title": settings.openrouter_app_name,
            "Content-Type": "application/json",
        }

    def _resolve_ref_audio_path(self, ref: str) -> Path | None:
        direct = Path(ref)
        if direct.is_file():
            return direct
        media_rel = ref.removeprefix("/media/").lstrip("/\\")
        candidates = [
            settings.resolved_media_storage_dir / media_rel,
            PROJECT_ROOT / ref.lstrip("/\\"),
        ]
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        return None

    def _build_input_references(self, voice_config: VoiceConfig) -> list[dict]:
        ref = (voice_config.voice_ref_audio_local or "").strip()
        if not ref:
            return []

        references: list[dict] = []
        if ref.startswith(("http://", "https://")):
            references.append({"type": "input_audio", "input_audio": {"url": ref}})
        else:
            path = self._resolve_ref_audio_path(ref)
            if path is None:
                return []
            mime = _AUDIO_MIME_TYPES.get(path.suffix.lower(), "audio/wav")
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            references.append(
                {
                    "type": "input_audio",
                    "input_audio": {"data": f"data:{mime};base64,{encoded}"},
                }
            )

        transcript = (voice_config.voice_ref_text_local or "").strip()
        if references and transcript:
            references.append({"type": "text", "text": transcript})
        return references

    def build_payload(self, text_sentence: str, voice_config: VoiceConfig) -> dict:
        payload: dict = {
            "model": self.model,
            "input": text_sentence,
            "response_format": "pcm",
            "output_delivery": "stream",
        }
        voice_id = (voice_config.voice_clone_id_cloud or "").strip()
        if voice_id:
            payload["voice"] = voice_id

        input_refs = self._build_input_references(voice_config)
        if input_refs:
            payload["input_references"] = input_refs

        if self.model.startswith("openai/"):
            payload["speed"] = voice_config.speed
        return payload

    async def synthesize_stream(
        self,
        text_sentence: str,
        voice_config: VoiceConfig,
    ) -> AsyncIterator[bytes]:
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured")

        payload = self.build_payload(text_sentence, voice_config)
        async with httpx.AsyncClient(timeout=45.0) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/audio/speech",
                headers=self._headers(),
                json=payload,
            ) as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes(chunk_size=4096):
                    if chunk:
                        yield chunk

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="tts",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า OPENROUTER_API_KEY",
            )
        t0 = time.perf_counter()
        return ProviderHealth(
            module="tts",
            provider=self.provider_name,
            mode="cloud",
            status="online",
            latency_ms=round((time.perf_counter() - t0) * 1000, 1),
            detail=f"OpenRouter Voice Cloning TTS ({self.model}) Ready",
        )
