from __future__ import annotations

import asyncio
import base64
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.provider_registry import ProviderRegistry
from app.memory.memory_retriever import build_conversation_context
from app.memory.qdrant_store import QdrantMemoryStore
from app.models.domain import ConversationTurn, FamilyMember, ParentProfile
from app.providers.base import AvatarState, VoiceConfig
from app.utils.thai_text_cleaner import ThaiSentenceChunker, clean_thai_for_tts

logger = logging.getLogger(__name__)


class CallState(StrEnum):
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"
    INTERRUPTED = "INTERRUPTED"


@dataclass
class CallOrchestrator:
    """Real-time Sentence-Level Streaming & Barge-in Pipeline for an active Video Call."""

    session_id: str
    parent_profile: ParentProfile
    registry: ProviderRegistry
    memory_store: QdrantMemoryStore
    session_factory: async_sessionmaker[AsyncSession]
    emit_event: Callable[[dict], Awaitable[None]]

    caller_member: FamilyMember | None = None
    all_member_names: list[str] = field(default_factory=list)
    call_mode: Literal["video", "voice"] = "video"
    state: CallState = CallState.LISTENING
    history: list[dict[str, str]] = field(default_factory=list)
    _active_task: asyncio.Task | None = None
    _cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    _current_parent_turn_id: str | None = None

    def request_cancel(self) -> None:
        self._cancel_event.set()

    async def close(self) -> None:
        self._cancel_event.set()
        if self._active_task and not self._active_task.done():
            self._active_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._active_task

    def _schedule_emit(self, payload: dict) -> None:
        if self._cancel_event.is_set():
            return

        async def _safe_emit() -> None:
            with contextlib.suppress(Exception):
                await self.emit_event(payload)

        asyncio.create_task(_safe_emit())

    async def set_state(self, new_state: CallState) -> None:
        self.state = new_state
        await self.emit_event({"type": "state", "state": new_state.value})

    async def set_call_mode(self, mode: Literal["video", "voice"]) -> None:
        self.call_mode = mode
        await self.emit_event({"type": "call_mode", "call_mode": mode})

    async def speak_greeting(self, greeting_text: str) -> None:
        """Speak the personalized opening greeting aloud when the call connects."""
        text = clean_thai_for_tts(greeting_text)
        if not text or self._cancel_event.is_set():
            return
        voice_cfg = VoiceConfig(
            parent_role=self.parent_profile.role,
            voice_clone_id_cloud=self.parent_profile.voice_clone_id_cloud,
            voice_ref_audio_local=self.parent_profile.voice_ref_audio_local,
            voice_ref_text_local=self.parent_profile.voice_ref_text_local,
            speed=self.parent_profile.voice_speed,
        )
        if self._cancel_event.is_set():
            return
        await self.set_state(CallState.SPEAKING)
        if self._cancel_event.is_set():
            return
        await self.emit_event({"type": "subtitle", "speaker": "parent", "text": text})
        try:
            async for pcm_chunk in self.registry.stream_tts_with_fallback(text, voice_cfg):
                if self._cancel_event.is_set():
                    break
                await self.emit_event(
                    {
                        "type": "audio_chunk",
                        "format": "pcm_24000",
                        "data_b64": base64.b64encode(pcm_chunk).decode("ascii"),
                        "avatar_state": (
                            "AUDIO_ONLY"
                            if self.call_mode == "voice"
                            else AvatarState.SPEAKING.value
                        ),
                    }
                )
        except Exception as exc:
            logger.warning("Greeting TTS unavailable (%s); using client fallback.", exc)
        if not self._cancel_event.is_set():
            self.history.append({"role": "assistant", "content": text})
            await self.emit_event(
                {
                    "type": "parent_turn_complete",
                    "text": text,
                    "latency_ms": 0,
                }
            )
            await self.set_state(CallState.LISTENING)

    async def handle_barge_in(self, speech_duration_ms: int = 400) -> bool:
        """Interrupt active LLM/TTS/Avatar generation when child speaks >= 350ms."""
        if speech_duration_ms < 350:
            return False
        if self.state not in (CallState.SPEAKING, CallState.THINKING):
            return False

        self._cancel_event.set()
        await self.set_state(CallState.INTERRUPTED)

        if self._active_task and not self._active_task.done():
            self._active_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._active_task

        if self._current_parent_turn_id:
            async with self.session_factory() as db:
                turn = await db.get(ConversationTurn, self._current_parent_turn_id)
                if turn is not None:
                    turn.was_interrupted = True
                    await db.commit()
            self._current_parent_turn_id = None

        await self.emit_event({"type": "control", "action": "flush_audio"})
        await self.set_state(CallState.LISTENING)
        return True

    async def submit_child_utterance(self, text: str) -> None:
        clean_input = (text or "").strip()
        if not clean_input:
            return

        if self._active_task and not self._active_task.done():
            await self.handle_barge_in(400)

        self._cancel_event = asyncio.Event()
        self._active_task = asyncio.create_task(self._run_turn(clean_input))
        try:
            await self._active_task
        except asyncio.CancelledError:
            self._cancel_event.set()
            if self._active_task and not self._active_task.done():
                self._active_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await self._active_task
            raise

    async def _run_turn(self, child_text: str) -> None:
        t_start = time.perf_counter()
        await self.set_state(CallState.THINKING)

        # Persist child turn
        async with self.session_factory() as db:
            db.add(
                ConversationTurn(
                    session_id=self.session_id,
                    speaker="child",
                    text=child_text,
                )
            )
            await db.commit()

        self.history.append({"role": "user", "content": child_text})

        # 1. Parallel 2-Tier RAG context build (<80ms)
        embedder = self.registry.get_embedder()
        ctx = await build_conversation_context(
            user_utterance=child_text,
            parent_profile=self.parent_profile,
            store=self.memory_store,
            embedder=embedder,
            caller_member=self.caller_member,
            all_member_names=self.all_member_names,
        )
        await self.emit_event(
            {
                "type": "rag_context",
                "retrieval_ms": ctx.retrieval_ms,
                "core_count": len(ctx.core_memories),
                "episodic_count": len(ctx.episodic_memories),
            }
        )

        # 2. Sentence-Level Parallel Streaming: LLM -> ThaiSentenceChunker -> Queue -> TTS + Avatar
        sentence_queue: asyncio.Queue[str | None] = asyncio.Queue()
        chunker = ThaiSentenceChunker(min_chars=15, max_chars=85)
        full_reply_parts: list[str] = []
        first_audio_ms: int | None = None

        voice_cfg = VoiceConfig(
            parent_role=self.parent_profile.role,  # type: ignore[arg-type]
            voice_clone_id_cloud=self.parent_profile.voice_clone_id_cloud,
            voice_ref_audio_local=self.parent_profile.voice_ref_audio_local,
            voice_ref_text_local=self.parent_profile.voice_ref_text_local,
            speed=self.parent_profile.voice_speed,
        )

        async def _llm_producer() -> None:
            got_tokens = False
            try:
                async for token in self.registry.stream_llm_with_fallback(
                    messages=self.history[-12:],
                    system_prompt=ctx.system_prompt,
                    on_fallback=lambda notice: self._schedule_emit(
                        {
                            "type": "provider_fallback",
                            "module": notice.module,
                            "from": notice.from_provider,
                            "to": notice.to_provider,
                            "reason": notice.reason,
                        }
                    ),
                ):
                    if self._cancel_event.is_set():
                        break
                    got_tokens = True
                    full_reply_parts.append(token)
                    for sentence in chunker.push(token):
                        await sentence_queue.put(sentence)
            except Exception as exc:
                logger.warning("LLM stream unavailable (%s); using warm persona fallback.", exc)

            if not got_tokens and not self._cancel_event.is_set():
                fallback_reply = self._build_offline_persona_reply(child_text, ctx.core_memories)
                full_reply_parts.append(fallback_reply)
                for sentence in chunker.push(fallback_reply):
                    await sentence_queue.put(sentence)

            if not self._cancel_event.is_set():
                for tail in chunker.flush():
                    await sentence_queue.put(tail)
            await sentence_queue.put(None)

        async def _tts_and_avatar_consumer() -> None:
            nonlocal first_audio_ms
            while True:
                if self._cancel_event.is_set():
                    break
                sentence = await sentence_queue.get()
                if sentence is None:
                    break

                if self._cancel_event.is_set():
                    break

                if self.state != CallState.SPEAKING:
                    await self.set_state(CallState.SPEAKING)

                if self._cancel_event.is_set():
                    break
                await self.emit_event({"type": "subtitle", "speaker": "parent", "text": sentence})

                # Stream TTS PCM 24kHz chunks; gracefully degrade to text-only if TTS keys/servers aren't set
                try:
                    async for pcm_chunk in self.registry.stream_tts_with_fallback(
                        sentence,
                        voice_cfg,
                        on_fallback=lambda notice: self._schedule_emit(
                            {
                                "type": "provider_fallback",
                                "module": notice.module,
                                "from": notice.from_provider,
                                "to": notice.to_provider,
                                "reason": notice.reason,
                            }
                        ),
                    ):
                        if self._cancel_event.is_set():
                            break
                        if first_audio_ms is None:
                            first_audio_ms = int((time.perf_counter() - t_start) * 1000)
                        await self.emit_event(
                            {
                                "type": "audio_chunk",
                                "format": "pcm_24000",
                                "data_b64": base64.b64encode(pcm_chunk).decode("ascii"),
                                "avatar_state": (
                                    "AUDIO_ONLY"
                                    if self.call_mode == "voice"
                                    else AvatarState.SPEAKING.value
                                ),
                            }
                        )
                except Exception as exc:
                    logger.warning("TTS unavailable for sentence (%s); streaming subtitle only.", exc)
                    if first_audio_ms is None:
                        first_audio_ms = int((time.perf_counter() - t_start) * 1000)
                    # Brief simulated speaking window so UI lip/speaking indicator feels natural
                    await asyncio.sleep(min(2.2, max(0.7, len(sentence) * 0.045)))

        producer_task = asyncio.create_task(_llm_producer())
        consumer_task = asyncio.create_task(_tts_and_avatar_consumer())

        try:
            await asyncio.gather(producer_task, consumer_task)
        except asyncio.CancelledError:
            producer_task.cancel()
            consumer_task.cancel()
            await asyncio.gather(producer_task, consumer_task, return_exceptions=True)
            partial_text = clean_thai_for_tts("".join(full_reply_parts))
            if partial_text:
                async with self.session_factory() as db:
                    db.add(
                        ConversationTurn(
                            session_id=self.session_id,
                            speaker="parent",
                            text=partial_text,
                            latency_ms=first_audio_ms or int((time.perf_counter() - t_start) * 1000),
                            was_interrupted=True,
                        )
                    )
                    await db.commit()
            raise
        except Exception:
            producer_task.cancel()
            consumer_task.cancel()
            await asyncio.gather(producer_task, consumer_task, return_exceptions=True)
            raise

        partial_or_full = clean_thai_for_tts("".join(full_reply_parts))
        if self._cancel_event.is_set():
            if partial_or_full:
                async with self.session_factory() as db:
                    db.add(
                        ConversationTurn(
                            session_id=self.session_id,
                            speaker="parent",
                            text=partial_or_full,
                            latency_ms=first_audio_ms or int((time.perf_counter() - t_start) * 1000),
                            was_interrupted=True,
                        )
                    )
                    await db.commit()
            return

        full_text = partial_or_full
        if full_text:
            self.history.append({"role": "assistant", "content": full_text})
            latency = first_audio_ms or int((time.perf_counter() - t_start) * 1000)
            async with self.session_factory() as db:
                turn = ConversationTurn(
                    session_id=self.session_id,
                    speaker="parent",
                    text=full_text,
                    latency_ms=latency,
                )
                db.add(turn)
                await db.commit()
                self._current_parent_turn_id = turn.id

            if not self._cancel_event.is_set():
                await self.emit_event(
                    {
                        "type": "parent_turn_complete",
                        "text": full_text,
                        "latency_ms": latency,
                    }
                )

        if not self._cancel_event.is_set():
            await self.set_state(CallState.LISTENING)

    def _build_offline_persona_reply(self, child_text: str, core_memories: list) -> str:
        """Warm persona response used when neither Cloud API keys nor Local Ollama are active yet."""
        self_p = self.parent_profile.self_pronoun
        if self.caller_member:
            if self.parent_profile.role == "father" and self.caller_member.father_self_pronoun_override:
                self_p = self.caller_member.father_self_pronoun_override
            elif self.parent_profile.role == "mother" and self.caller_member.mother_self_pronoun_override:
                self_p = self.caller_member.mother_self_pronoun_override
        child_p = (
            self.caller_member.call_name_override or self.caller_member.display_name_th
            if self.caller_member
            else self.parent_profile.child_pronoun
        )
        if core_memories:
            snippet = core_memories[0].content_th[:80].rstrip()
            return (
                f"{self_p}ได้ยินแล้วนะ{child_p} เรื่องที่{child_p}เล่าทำให้นึกถึงตอนนั้นเลยนะ "
                f"ไหนเล่าให้{self_p}ฟังต่ออีกหน่อยซิจ๊ะ ({snippet})"
            )
        return (
            f"{self_p}ฟังอยู่ตลอดเลยนะ{child_p} วันนี้เป็นยังไงบ้าง "
            f"อย่าลืมดูแลตัวเองแล้วพักผ่อนเยอะๆ นะ{child_p}"
        )
