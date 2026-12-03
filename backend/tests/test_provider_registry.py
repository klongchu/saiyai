from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from app.core.provider_registry import ProviderRegistry, RuntimeEngineState
from app.providers.base import BaseLLMProvider, BaseTTSProvider, ProviderHealth, VoiceConfig
from app.providers.embeddings import OpenRouterEmbeddingProvider
from app.providers.llm_openrouter import OpenRouterLLMProvider
from app.providers.stt_openrouter import OpenRouterSTTProvider
from app.providers.tts_openrouter import OpenRouterTTSProvider


class _SlowCloudLLM(BaseLLMProvider):
    provider_name = "gemini"
    mode = "cloud"

    async def generate_stream(self, messages, system_prompt, temperature=0.75) -> AsyncIterator[str]:
        await asyncio.sleep(1.5)
        yield "ไม่ทันแล้ว"

    async def generate_json(self, prompt: str, system_prompt: str = "") -> str:
        return "{}"

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth("llm", "gemini", "cloud", "degraded")


class _FastLocalLLM(BaseLLMProvider):
    provider_name = "ollama"
    mode = "local"

    async def generate_stream(self, messages, system_prompt, temperature=0.75) -> AsyncIterator[str]:
        yield "แม่มาตอบแทนแล้วจ้ะ"

    async def generate_json(self, prompt: str, system_prompt: str = "") -> str:
        return "{}"

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth("llm", "ollama", "local", "online")


def test_preset_switching_and_custom_detection() -> None:
    registry = ProviderRegistry(RuntimeEngineState())
    registry.apply_mode_preset("local")
    assert registry.state.app_mode == "local"
    assert registry.state.stt_provider == "faster_whisper"
    assert registry.state.llm_provider == "ollama"
    assert registry.state.tts_provider == "f5_tts"
    assert registry.state.avatar_provider == "musetalk_local"

    registry.update(tts_provider="elevenlabs")
    assert registry.state.app_mode == "custom"

    registry.apply_mode_preset("cloud")
    assert registry.state.app_mode == "cloud"
    assert registry.state.llm_provider == "openrouter"
    assert registry.state.embedding_provider == "openrouter"

    registry.update(llm_provider="gemini")
    assert registry.state.app_mode == "custom"


@pytest.mark.asyncio
async def test_cloud_timeout_auto_fallback_to_local() -> None:
    registry = ProviderRegistry(
        RuntimeEngineState(
            app_mode="cloud",
            llm_provider="gemini",
            auto_fallback_to_local=True,
            cloud_timeout_seconds=0.1,
        )
    )
    registry._llm_map["gemini"] = _SlowCloudLLM  # type: ignore[assignment]
    registry._llm_map["ollama"] = _FastLocalLLM  # type: ignore[assignment]

    notices = []
    tokens = []
    async for tok in registry.stream_llm_with_fallback(
        [{"role": "user", "content": "สวัสดี"}],
        "system",
        on_fallback=notices.append,
    ):
        tokens.append(tok)

    assert "".join(tokens) == "แม่มาตอบแทนแล้วจ้ะ"
    assert len(notices) == 1
    assert notices[0].from_provider == "gemini"
    assert notices[0].to_provider == "ollama"


def test_openrouter_provider_selection_and_model_override() -> None:
    registry = ProviderRegistry(RuntimeEngineState())
    assert registry.state.llm_provider == "openrouter"
    assert registry.state.embedding_provider == "openrouter"

    registry.update(llm_provider="openrouter", openrouter_model="openai/gpt-4o-mini")
    assert registry.state.app_mode == "cloud"
    llm = registry.get_llm()
    assert isinstance(llm, OpenRouterLLMProvider)
    assert llm.model == "openai/gpt-4o-mini"

    embedder = registry.get_embedder()
    assert isinstance(embedder, OpenRouterEmbeddingProvider)


@pytest.mark.asyncio
async def test_openrouter_embedding_fallback_and_dimension() -> None:
    embedder = OpenRouterEmbeddingProvider(api_key="")
    vec = await embedder.embed_text("ความทรงจำครอบครัว")
    assert len(vec) == 1024


@pytest.mark.asyncio
async def test_openrouter_sse_streaming_and_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeResponse:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def raise_for_status(self) -> None:
            return None

        async def aiter_lines(self):
            yield 'data: {"choices":[{"delta":{"content":"สวัสดี"}}]}'
            yield 'data: {"choices":[{"delta":{"content":"จ้ะลูก"}}]}'
            yield "data: [DONE]"

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def stream(self, *args, **kwargs):
            return _FakeResponse()

    monkeypatch.setattr("app.providers.llm_openrouter.httpx.AsyncClient", _FakeClient)
    provider = OpenRouterLLMProvider(api_key="sk-or-test", model="google/gemini-2.5-flash")
    chunks = [
        tok
        async for tok in provider.generate_stream(
            [{"role": "user", "content": "แม่จ๋า"}],
            system_prompt="คุณคือคุณแม่",
        )
    ]
    assert "".join(chunks) == "สวัสดีจ้ะลูก"

    # Also verify timeout fallback from openrouter -> ollama
    registry = ProviderRegistry(
        RuntimeEngineState(
            app_mode="custom",
            llm_provider="openrouter",
            auto_fallback_to_local=True,
            cloud_timeout_seconds=0.1,
        )
    )
    registry._llm_map["openrouter"] = _SlowCloudLLM  # type: ignore[assignment]
    registry._llm_map["ollama"] = _FastLocalLLM  # type: ignore[assignment]
    tokens = [
        tok
        async for tok in registry.stream_llm_with_fallback(
            [{"role": "user", "content": "สวัสดี"}],
            "system",
        )
    ]
    assert "".join(tokens) == "แม่มาตอบแทนแล้วจ้ะ"


def test_openrouter_stt_and_tts_selection_and_model_override() -> None:
    registry = ProviderRegistry(RuntimeEngineState())
    registry.apply_mode_preset("cloud")
    assert registry.state.stt_provider == "openrouter"
    assert registry.state.tts_provider == "openrouter"

    registry.update(
        openrouter_stt_model="x-ai/grok-stt-2.0",
        openrouter_tts_model="mistralai/voxtral-mini-tts-2603",
    )
    stt = registry.get_stt()
    tts = registry.get_tts()
    assert isinstance(stt, OpenRouterSTTProvider)
    assert stt.model == "x-ai/grok-stt-2.0"
    assert isinstance(tts, OpenRouterTTSProvider)
    assert tts.model == "mistralai/voxtral-mini-tts-2603"


@pytest.mark.asyncio
async def test_openrouter_stt_transcription_request(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict = {}

    class _FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return {"text": "สวัสดีครับแม่"}

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            captured["url"] = url
            captured["files"] = kwargs.get("files")
            captured["data"] = kwargs.get("data")
            return _FakeResp()

    monkeypatch.setattr("app.providers.stt_openrouter.httpx.AsyncClient", _FakeClient)
    provider = OpenRouterSTTProvider(api_key="sk-or-test", model="openai/whisper-large-v3")
    text = await provider.transcribe_pcm(b"\x00\x01" * 1600)
    assert text == "สวัสดีครับแม่"
    assert captured["url"].endswith("/audio/transcriptions")
    assert captured["data"]["model"] == "openai/whisper-large-v3"
    assert captured["files"]["file"][0] == "speech.wav"
    assert captured["files"]["file"][1].startswith(b"RIFF")


@pytest.mark.asyncio
async def test_openrouter_tts_stateless_voice_cloning_payload_and_stream(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ref_wav = tmp_path / "mom_ref.wav"
    ref_wav.write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")

    captured: dict = {}

    class _FakeStreamResp:
        status_code = 200

        def raise_for_status(self) -> None:
            return None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def aiter_bytes(self, chunk_size: int = 4096):
            yield b"\x01\x02\x03\x04"
            yield b"\x05\x06\x07\x08"

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def stream(self, method, url, **kwargs):
            captured["method"] = method
            captured["url"] = url
            captured["json"] = kwargs.get("json")
            return _FakeStreamResp()

    monkeypatch.setattr("app.providers.tts_openrouter.httpx.AsyncClient", _FakeClient)
    provider = OpenRouterTTSProvider(api_key="sk-or-test", model="fish-audio/s2.1-pro")
    vc = VoiceConfig(
        parent_role="mother",
        voice_ref_audio_local=str(ref_wav),
        voice_ref_text_local="แม่คิดถึงลูกนะจ๊ะ",
    )
    chunks = [c async for c in provider.synthesize_stream("กินข้าวหรือยังลูก", vc)]

    assert b"".join(chunks) == b"\x01\x02\x03\x04\x05\x06\x07\x08"
    assert captured["url"].endswith("/audio/speech")
    refs = captured["json"]["input_references"]
    assert refs[0]["type"] == "input_audio"
    assert refs[0]["input_audio"]["data"].startswith("data:audio/wav;base64,")
    assert refs[1] == {"type": "text", "text": "แม่คิดถึงลูกนะจ๊ะ"}
    assert "speed" not in captured["json"]


@pytest.mark.asyncio
async def test_openrouter_tts_zdr_error_message(monkeypatch: pytest.MonkeyPatch) -> None:
    class _FakeZdrResp:
        status_code = 404

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def aread(self) -> bytes:
            return (
                b'{"error":{"message":"ZDR violation (account settings): 1 endpoint excluded"}}'
            )

        def raise_for_status(self) -> None:
            raise AssertionError("should raise clear Thai ZDR RuntimeError instead")

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def stream(self, method, url, **kwargs):
            return _FakeZdrResp()

    monkeypatch.setattr("app.providers.tts_openrouter.httpx.AsyncClient", _FakeClient)
    provider = OpenRouterTTSProvider(api_key="sk-or-test", model="fish-audio/s2.1-pro")
    vc = VoiceConfig(parent_role="mother")
    with pytest.raises(RuntimeError) as exc_info:
        async for _ in provider.synthesize_stream("สวัสดีจ้ะ", vc):
            pass
    msg = str(exc_info.value)
    assert "Zero Data Retention (ZDR)" in msg
    assert "https://openrouter.ai/settings/privacy" in msg


@pytest.mark.asyncio
async def test_tts_fallback_preserves_primary_error_when_local_offline() -> None:
    class _PrimaryZdrFailTTS(BaseTTSProvider):
        provider_name = "openrouter"
        mode = "cloud"

        async def synthesize_stream(self, text_sentence: str, voice_config: VoiceConfig) -> AsyncIterator[bytes]:
            raise RuntimeError("Primary ZDR error preserved")
            yield b""

        async def health_check(self) -> ProviderHealth:
            return ProviderHealth("tts", "openrouter", "cloud", "online")

    class _OfflineLocalF5(BaseTTSProvider):
        provider_name = "f5_tts"
        mode = "local"

        async def synthesize_stream(self, text_sentence: str, voice_config: VoiceConfig) -> AsyncIterator[bytes]:
            raise ConnectionRefusedError("port 8001 offline")
            yield b""

        async def health_check(self) -> ProviderHealth:
            return ProviderHealth("tts", "f5_tts", "local", "offline")

    registry = ProviderRegistry(
        RuntimeEngineState(
            app_mode="cloud",
            tts_provider="openrouter",
            auto_fallback_to_local=True,
            cloud_timeout_seconds=2.5,
        )
    )
    registry._tts_map["openrouter"] = _PrimaryZdrFailTTS  # type: ignore[assignment]
    registry._tts_map["f5_tts"] = _OfflineLocalF5  # type: ignore[assignment]

    with pytest.raises(RuntimeError, match="Primary ZDR error preserved"):
        async for _ in registry.stream_tts_with_fallback("ทดสอบ", VoiceConfig(parent_role="mother")):
            pass
