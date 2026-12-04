from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import select

from app.core.provider_registry import ProviderRegistry, RuntimeEngineState
from app.memory.qdrant_store import QdrantMemoryStore
from app.models.domain import CallSession, ConversationTurn, ParentProfile
from app.providers.base import BaseLLMProvider, BaseTTSProvider, ProviderHealth, VoiceConfig
from app.realtime.call_orchestrator import CallOrchestrator, CallState


class _MockStreamingLLM(BaseLLMProvider):
    provider_name = "mock_llm"
    mode = "local"

    async def generate_stream(self, messages, system_prompt, temperature=0.75) -> AsyncIterator[str]:
        for tok in ["สวัสดีจ้ะลูก ", "วันนี้กินข้าว", "หรือยังคะ ", "แม่เป็นห่วงนะ"]:
            await asyncio.sleep(0.05)
            yield tok

    async def generate_json(self, prompt: str, system_prompt: str = "") -> str:
        return "{}"

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth("llm", "mock", "local", "online")


class _MockSlowTTS(BaseTTSProvider):
    provider_name = "mock_tts"
    mode = "local"

    async def synthesize_stream(
        self, text_sentence: str, voice_config: VoiceConfig
    ) -> AsyncIterator[bytes]:
        for _ in range(5):
            await asyncio.sleep(0.08)
            yield b"\x00\x01" * 160

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth("tts", "mock", "local", "online")


@pytest.mark.asyncio
async def test_orchestrator_streams_and_supports_barge_in(
    test_db_factory, memory_qdrant: QdrantMemoryStore
) -> None:
    registry = ProviderRegistry(RuntimeEngineState(embedding_provider="bge_m3_local"))
    registry._llm_map["openrouter"] = _MockStreamingLLM  # type: ignore[assignment]
    registry._llm_map["gemini"] = _MockStreamingLLM  # type: ignore[assignment]
    registry._tts_map["openrouter"] = _MockSlowTTS  # type: ignore[assignment]
    registry._tts_map["elevenlabs"] = _MockSlowTTS  # type: ignore[assignment]

    async with test_db_factory() as db:
        mother = await db.scalar(select(ParentProfile).where(ParentProfile.role == "mother"))
        assert mother is not None
        db.add(
            CallSession(
                id="orch-sess-1",
                parent_profile_id=mother.id,
                parent_role="mother",
                room_name="room-1",
            )
        )
        await db.commit()

    events: list[dict] = []

    async def _emit(ev: dict) -> None:
        events.append(ev)

    orch = CallOrchestrator(
        session_id="orch-sess-1",
        parent_profile=mother,
        registry=registry,
        memory_store=memory_qdrant,
        session_factory=test_db_factory,
        emit_event=_emit,
    )

    # Normal turn completes cleanly
    await orch.submit_child_utterance("แม่จ๋า")
    assert any(e.get("type") == "audio_chunk" for e in events)
    assert any(e.get("type") == "parent_turn_complete" for e in events)
    assert orch.state == CallState.LISTENING

    # Voice-only mode omits avatar SPEAKING rendering and supports live mode toggle
    events.clear()
    await orch.set_call_mode("voice")
    await orch.submit_child_utterance("แม่จ๋า คุยแบบเสียงนะ")
    audio_events = [e for e in events if e.get("type") == "audio_chunk"]
    assert audio_events
    assert all(e.get("avatar_state") == "AUDIO_ONLY" for e in audio_events)

    await orch.set_call_mode("video")
    assert any(e.get("type") == "call_mode" and e.get("call_mode") == "video" for e in events)

    # Barge-in interrupts active speaking
    events.clear()
    task = asyncio.create_task(orch.submit_child_utterance("เล่าเรื่องยาวๆ หน่อย"))
    await asyncio.sleep(0.18)
    interrupted = await orch.handle_barge_in(speech_duration_ms=420)
    assert interrupted is True
    assert orch.state == CallState.LISTENING
    assert any(e.get("action") == "flush_audio" for e in events)
    if not task.done():
        task.cancel()

    async with test_db_factory() as db:
        turns = (
            await db.scalars(
                select(ConversationTurn).where(ConversationTurn.session_id == "orch-sess-1")
            )
        ).all()
        assert len(turns) >= 2
        assert any(t.speaker == "child" and "แม่จ๋า" in t.text for t in turns)
        assert any(t.speaker == "parent" and t.was_interrupted for t in turns)


@pytest.mark.asyncio
async def test_orchestrator_cancel_and_close_stops_inner_turn(
    test_db_factory, memory_qdrant: QdrantMemoryStore
) -> None:
    registry = ProviderRegistry(RuntimeEngineState(embedding_provider="bge_m3_local"))
    registry._llm_map["openrouter"] = _MockStreamingLLM  # type: ignore[assignment]
    registry._llm_map["gemini"] = _MockStreamingLLM  # type: ignore[assignment]
    registry._tts_map["openrouter"] = _MockSlowTTS  # type: ignore[assignment]
    registry._tts_map["elevenlabs"] = _MockSlowTTS  # type: ignore[assignment]

    async with test_db_factory() as db:
        mother = await db.scalar(select(ParentProfile).where(ParentProfile.role == "mother"))
        assert mother is not None
        db.add(
            CallSession(
                id="orch-sess-cancel",
                parent_profile_id=mother.id,
                parent_role="mother",
                room_name="room-cancel",
            )
        )
        await db.commit()

    events: list[dict] = []

    async def _emit(ev: dict) -> None:
        events.append(ev)

    orch = CallOrchestrator(
        session_id="orch-sess-cancel",
        parent_profile=mother,
        registry=registry,
        memory_store=memory_qdrant,
        session_factory=test_db_factory,
        emit_event=_emit,
    )

    outer_task = asyncio.create_task(orch.submit_child_utterance("เล่าเรื่องยาวๆ ให้ฟังหน่อย"))
    await asyncio.sleep(0.15)
    outer_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await outer_task
    assert orch._active_task is not None
    assert orch._active_task.done()

    # Closing while a turn is active cancels cleanly without raising
    outer_task_2 = asyncio.create_task(orch.submit_child_utterance("อีกเรื่องนะแม่"))
    await asyncio.sleep(0.15)
    await orch.close()
    try:
        await outer_task_2
    except asyncio.CancelledError:
        pass
    assert orch._active_task is not None
    assert orch._active_task.done()
