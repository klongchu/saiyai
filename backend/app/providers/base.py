from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal


class AvatarState(StrEnum):
    IDLE = "IDLE"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"


@dataclass(slots=True)
class TranscriptionEvent:
    text: str
    is_final: bool = True
    confidence: float = 1.0
    language: str = "th"


@dataclass(slots=True)
class VoiceConfig:
    parent_role: Literal["father", "mother"] = "mother"
    voice_clone_id_cloud: str = ""
    voice_ref_audio_local: str = ""
    voice_ref_text_local: str = ""
    speed: float = 0.95
    sample_rate: int = 24000


@dataclass(slots=True)
class AvatarFrame:
    image_bytes: bytes
    format: str = "jpeg"
    state: AvatarState = AvatarState.IDLE
    timestamp_ms: int = 0


@dataclass(slots=True)
class ProviderHealth:
    module: str
    provider: str
    mode: Literal["cloud", "local"]
    status: Literal["online", "degraded", "offline", "unconfigured"]
    latency_ms: float | None = None
    detail: str = ""


class BaseSTTProvider(ABC):
    provider_name: str = "base_stt"
    mode: Literal["cloud", "local"] = "cloud"

    @abstractmethod
    async def transcribe_stream(
        self, audio_stream: AsyncIterator[bytes]
    ) -> AsyncIterator[TranscriptionEvent]:
        """Accept PCM 16kHz audio chunks and yield incremental/final Thai transcripts."""
        raise NotImplementedError
        if False:  # pragma: no cover
            yield TranscriptionEvent(text="")

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        raise NotImplementedError


class BaseLLMProvider(ABC):
    provider_name: str = "base_llm"
    mode: Literal["cloud", "local"] = "cloud"

    @abstractmethod
    async def generate_stream(
        self,
        messages: list[dict[str, str]],
        system_prompt: str,
        temperature: float = 0.75,
    ) -> AsyncIterator[str]:
        """Yield incremental Thai text tokens."""
        raise NotImplementedError
        if False:  # pragma: no cover
            yield ""

    @abstractmethod
    async def generate_json(
        self,
        prompt: str,
        system_prompt: str = "",
    ) -> str:
        """Return a JSON string response for structured extraction tasks."""
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        raise NotImplementedError


class BaseTTSProvider(ABC):
    provider_name: str = "base_tts"
    mode: Literal["cloud", "local"] = "cloud"

    @abstractmethod
    async def synthesize_stream(
        self,
        text_sentence: str,
        voice_config: VoiceConfig,
    ) -> AsyncIterator[bytes]:
        """Synthesize a Thai sentence and yield raw PCM 24kHz mono 16-bit audio chunks."""
        raise NotImplementedError
        if False:  # pragma: no cover
            yield b""

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        raise NotImplementedError


class BaseAvatarProvider(ABC):
    provider_name: str = "base_avatar"
    mode: Literal["cloud", "local"] = "cloud"

    @abstractmethod
    async def stream_frames(
        self,
        parent_role: Literal["father", "mother"],
        audio_chunks: AsyncIterator[bytes],
    ) -> AsyncIterator[AvatarFrame]:
        """Consume PCM audio chunks and yield synchronized video frames (IDLE / SPEAKING)."""
        raise NotImplementedError
        if False:  # pragma: no cover
            yield AvatarFrame(image_bytes=b"")

    @abstractmethod
    async def set_state(self, state: AvatarState) -> None:
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        raise NotImplementedError


class BaseEmbeddingProvider(ABC):
    provider_name: str = "base_embedding"
    mode: Literal["cloud", "local"] = "cloud"
    dimension: int = 1024

    @abstractmethod
    async def embed_text(self, text: str, task_type: str = "RETRIEVAL_DOCUMENT") -> list[float]:
        raise NotImplementedError

    @abstractmethod
    async def embed_batch(
        self, texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT"
    ) -> list[list[float]]:
        raise NotImplementedError

    @abstractmethod
    async def health_check(self) -> ProviderHealth:
        raise NotImplementedError


@dataclass(slots=True)
class FallbackNotice:
    module: str
    from_provider: str
    to_provider: str
    reason: str
    extra: dict = field(default_factory=dict)
