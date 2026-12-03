from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Literal

import httpx
import websockets

from app.config import settings
from app.providers.base import AvatarFrame, AvatarState, BaseAvatarProvider, ProviderHealth


class MuseTalkLocalAvatarProvider(BaseAvatarProvider):
    provider_name = "musetalk_local"
    mode = "local"

    def __init__(self, http_url: str | None = None, ws_url: str | None = None) -> None:
        self.http_url = (http_url or settings.local_avatar_url).rstrip("/")
        self.ws_url = (ws_url or settings.local_avatar_ws_url).rstrip("/")
        self._state = AvatarState.IDLE

    async def stream_frames(
        self,
        parent_role: Literal["father", "mother"],
        audio_chunks: AsyncIterator[bytes],
    ) -> AsyncIterator[AvatarFrame]:
        uri = f"{self.ws_url}/ws/avatar/{parent_role}"
        self._state = AvatarState.SPEAKING

        async with websockets.connect(uri, max_size=4 * 1024 * 1024) as ws:
            async def _sender() -> None:
                try:
                    async for chunk in audio_chunks:
                        if chunk:
                            await ws.send(chunk)
                    await ws.send(json.dumps({"action": "end_utterance"}))
                except Exception:
                    pass

            sender = asyncio.create_task(_sender())
            try:
                async for msg in ws:
                    if isinstance(msg, bytes):
                        yield AvatarFrame(
                            image_bytes=msg,
                            format="jpeg",
                            state=self._state,
                            timestamp_ms=int(time.time() * 1000),
                        )
                    else:
                        meta = json.loads(msg)
                        if meta.get("event") == "utterance_done":
                            break
            finally:
                sender.cancel()
                self._state = AvatarState.IDLE

    async def set_state(self, state: AvatarState) -> None:
        self._state = state

    async def health_check(self) -> ProviderHealth:
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.http_url}/health")
                resp.raise_for_status()
                info = resp.json()
                return ProviderHealth(
                    module="avatar",
                    provider=self.provider_name,
                    mode="local",
                    status="online",
                    latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                    detail=f"MuseTalk Local Online ({info.get('mode', 'ready')})",
                )
        except Exception as exc:
            return ProviderHealth(
                module="avatar",
                provider=self.provider_name,
                mode="local",
                status="offline",
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                detail=f"เชื่อมต่อ MuseTalk Local ไม่ได้: {str(exc)[:100]}",
            )
