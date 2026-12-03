from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from app.core.provider_registry import ProviderRegistry, RuntimeEngineState
from app.providers.base import BaseLLMProvider, ProviderHealth
from app.providers.embeddings import OpenRouterEmbeddingProvider
from app.providers.llm_openrouter import OpenRouterLLMProvider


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
