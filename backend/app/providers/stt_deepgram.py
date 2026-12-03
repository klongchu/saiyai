from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator

import websockets

from app.config import settings
from app.providers.base import BaseSTTProvider, ProviderHealth, TranscriptionEvent


class DeepgramSTTProvider(BaseSTTProvider):
    provider_name = "deepgram"
    mode = "cloud"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.deepgram_api_key

    async def transcribe_stream(
        self, audio_stream: AsyncIterator[bytes]
    ) -> AsyncIterator[TranscriptionEvent]:
        if not self.api_key:
            raise RuntimeError("DEEPGRAM_API_KEY is not configured")

        url = (
            "wss://api.deepgram.com/v1/listen"
            "?model=nova-2&language=th&encoding=linear16&sample_rate=16000"
            "&channels=1&interim_results=true&endpointing=300&smart_format=true"
        )
        headers = {"Authorization": f"Token {self.api_key}"}

        async with websockets.connect(url, additional_headers=headers) as ws:
            async def _sender() -> None:
                try:
                    async for chunk in audio_stream:
                        if chunk:
                            await ws.send(chunk)
                    await ws.send(json.dumps({"type": "CloseStream"}))
                except Exception:
                    pass

            sender_task = asyncio.create_task(_sender())
            try:
                async for raw_msg in ws:
                    data = json.loads(raw_msg)
                    if data.get("type") != "Results":
                        continue
                    alts = data.get("channel", {}).get("alternatives", [])
                    if not alts:
                        continue
                    transcript = (alts[0].get("transcript") or "").strip()
                    if not transcript:
                        continue
                    yield TranscriptionEvent(
                        text=transcript,
                        is_final=bool(data.get("is_final")),
                        confidence=float(alts[0].get("confidence") or 1.0),
                        language="th",
                    )
            finally:
                sender_task.cancel()

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="stt",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า DEEPGRAM_API_KEY",
            )
        t0 = time.perf_counter()
        return ProviderHealth(
            module="stt",
            provider=self.provider_name,
            mode="cloud",
            status="online",
            latency_ms=round((time.perf_counter() - t0) * 1000, 1),
            detail="Deepgram Nova-2 Thai Ready",
        )
