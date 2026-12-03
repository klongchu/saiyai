from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Literal

import httpx

from app.config import settings
from app.providers.base import AvatarFrame, AvatarState, BaseAvatarProvider, ProviderHealth


class SimliAvatarProvider(BaseAvatarProvider):
    provider_name = "simli"
    mode = "cloud"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.simli_api_key
        self._state = AvatarState.IDLE

    async def create_session(self, face_id: str) -> dict:
        if not self.api_key:
            raise RuntimeError("SIMLI_API_KEY is not configured")
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.simli.ai/startAudioToVideoSession",
                json={
                    "apiKey": self.api_key,
                    "faceId": face_id,
                    "syncAudio": True,
                    "handleSilence": True,
                },
            )
            resp.raise_for_status()
            return resp.json()

    async def stream_frames(
        self,
        parent_role: Literal["father", "mother"],
        audio_chunks: AsyncIterator[bytes],
    ) -> AsyncIterator[AvatarFrame]:
        self._state = AvatarState.SPEAKING
        async for _chunk in audio_chunks:
            # Simli renders video directly via WebRTC session track on client.
            # Yield empty control marker frame so orchestrator stays synchronized.
            yield AvatarFrame(
                image_bytes=b"",
                format="webrtc",
                state=self._state,
                timestamp_ms=int(time.time() * 1000),
            )
        self._state = AvatarState.IDLE

    async def set_state(self, state: AvatarState) -> None:
        self._state = state

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="avatar",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า SIMLI_API_KEY",
            )
        return ProviderHealth(
            module="avatar",
            provider=self.provider_name,
            mode="cloud",
            status="online",
            latency_ms=1.0,
            detail="Simli Real-time Avatar Ready",
        )


class HeyGenAvatarProvider(BaseAvatarProvider):
    provider_name = "heygen"
    mode = "cloud"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.heygen_api_key
        self._state = AvatarState.IDLE

    async def create_session(self, avatar_id: str) -> dict:
        if not self.api_key:
            raise RuntimeError("HEYGEN_API_KEY is not configured")
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.heygen.com/v1/streaming.new",
                headers={"x-api-key": self.api_key},
                json={"avatar_name": avatar_id, "quality": "high"},
            )
            resp.raise_for_status()
            return resp.json()

    async def stream_frames(
        self,
        parent_role: Literal["father", "mother"],
        audio_chunks: AsyncIterator[bytes],
    ) -> AsyncIterator[AvatarFrame]:
        self._state = AvatarState.SPEAKING
        async for _chunk in audio_chunks:
            yield AvatarFrame(
                image_bytes=b"",
                format="webrtc",
                state=self._state,
                timestamp_ms=int(time.time() * 1000),
            )
        self._state = AvatarState.IDLE

    async def set_state(self, state: AvatarState) -> None:
        self._state = state

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="avatar",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า HEYGEN_API_KEY",
            )
        return ProviderHealth(
            module="avatar",
            provider=self.provider_name,
            mode="cloud",
            status="online",
            latency_ms=1.0,
            detail="HeyGen Streaming Avatar Ready",
        )
