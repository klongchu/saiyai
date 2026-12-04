from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx

from app.config import PROJECT_ROOT, settings
from app.providers.base import BaseTTSProvider, ProviderHealth, VoiceConfig


class F5LocalTTSProvider(BaseTTSProvider):
    provider_name = "f5_tts"
    mode = "local"

    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or settings.f5_tts_base_url).rstrip("/")

    def _resolve_ref_audio_path(self, ref: str) -> str:
        raw = (ref or "").strip()
        if not raw:
            return ""
        direct = Path(raw)
        if direct.is_file():
            return str(direct.resolve())
        media_rel = raw.removeprefix("/media/").lstrip("/\\")
        candidates = [
            settings.resolved_media_storage_dir / media_rel,
            PROJECT_ROOT / "backend" / "data" / "media" / media_rel,
            PROJECT_ROOT / raw.lstrip("/\\"),
        ]
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate.resolve())
        return raw

    async def synthesize_stream(
        self,
        text_sentence: str,
        voice_config: VoiceConfig,
    ) -> AsyncIterator[bytes]:
        resolved_ref_path = self._resolve_ref_audio_path(voice_config.voice_ref_audio_local)
        payload = {
            "text": text_sentence,
            "parent_role": voice_config.parent_role,
            "ref_audio_path": resolved_ref_path,
            "ref_text": voice_config.voice_ref_text_local,
            "speed": voice_config.speed,
            "sample_rate": voice_config.sample_rate,
        }
        timeout = httpx.Timeout(connect=5.0, read=120.0, write=15.0, pool=10.0)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("POST", f"{self.base_url}/tts/stream", json=payload) as resp:
                    if resp.status_code >= 400:
                        err_body = (await resp.aread()).decode("utf-8", errors="ignore")
                        detail = err_body
                        try:
                            parsed = json.loads(err_body)
                            if isinstance(parsed, dict) and parsed.get("detail"):
                                detail = str(parsed["detail"])
                        except Exception:
                            pass
                        raise RuntimeError(detail or f"F5-TTS-Thai HTTP {resp.status_code}")
                    async for chunk in resp.aiter_bytes(chunk_size=4096):
                        if chunk:
                            yield chunk
        except httpx.ConnectError as exc:
            raise RuntimeError(
                "เชื่อมต่อ F5-TTS-Thai (พอร์ต 8001) ไม่ได้ กรุณาตรวจสอบว่าเซิร์ฟเวอร์ทำงานอยู่"
            ) from exc
        except httpx.TimeoutException as exc:
            raise RuntimeError(
                "F5-TTS-Thai ใช้เวลาสังเคราะห์เสียงนานเกินกำหนด (Timeout) — "
                "อาจมีคิวเสียงก่อนหน้ากำลังประมวลผลอยู่ กรุณาลองใหม่อีกครั้ง"
            ) from exc

    async def health_check(self) -> ProviderHealth:
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                resp = await client.get(f"{self.base_url}/health")
                resp.raise_for_status()
                data = resp.json() if resp.content else {}
                latency_ms = round((time.perf_counter() - t0) * 1000, 1)
                if isinstance(data, dict) and data.get("status") == "degraded":
                    return ProviderHealth(
                        module="tts",
                        provider=self.provider_name,
                        mode="local",
                        status="degraded",
                        latency_ms=latency_ms,
                        detail=str(data.get("detail") or "F5-TTS-Thai ยังไม่พร้อมใช้งาน"),
                    )
                device = data.get("device", "") if isinstance(data, dict) else ""
                model_label = data.get("model", "F5-TTS-Thai") if isinstance(data, dict) else "F5-TTS-Thai"
                suffix = f" ({device})" if device else ""
                return ProviderHealth(
                    module="tts",
                    provider=self.provider_name,
                    mode="local",
                    status="online",
                    latency_ms=latency_ms,
                    detail=f"{model_label}{suffix} Online",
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
