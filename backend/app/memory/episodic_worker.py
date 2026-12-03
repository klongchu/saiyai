from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.provider_registry import ProviderRegistry
from app.memory.obsidian_sync import obsidian_sync
from app.memory.qdrant_store import QdrantMemoryStore
from app.models.domain import CallSession, ConversationTurn

logger = logging.getLogger(__name__)


def _fallback_extract_summary(transcript_lines: list[str]) -> dict:
    child_lines = [line for line in transcript_lines if line.startswith("ลูก:")]
    last_child = child_lines[-1].removeprefix("ลูก:").strip() if child_lines else ""
    summary = (
        f"ลูกได้โทรมาคุยและเล่าเรื่อง: {last_child[:160]}"
        if last_child
        else "ลูกโทรมาทักทายพูดคุยสั้นๆ"
    )
    mood = "happy" if any(w in last_child for w in ("ดีใจ", "สนุก", "เก่ง", "ชอบ", "ยิ้ม")) else (
        "stressed" if any(w in last_child for w in ("เหนื่อย", "เครียด", "กังวล", "กลัว", "ร้องไห้", "ปวด")) else "calm"
    )
    follow_up = ""
    if any(w in last_child for w in ("สอบ", "การบ้าน", "เรียน", "โรงเรียน")):
        follow_up = "ถามไถ่ความคืบหน้าเรื่องเรียนหรือการสอบที่ลูกเล่าไว้"
    elif any(w in last_child for w in ("ปวด", "ป่วย", "ไม่สบาย", "ไข้")):
        follow_up = "ถามไถ่อาการสุขภาพของลูกว่าหายดีขึ้นหรือยัง"
    return {
        "summary_th": summary,
        "child_mood": mood,
        "follow_up_topic": follow_up,
        "resolved_memory_ids": [],
    }


async def consolidate_call_session(
    *,
    session_id: str,
    session_factory: async_sessionmaker[AsyncSession],
    store: QdrantMemoryStore,
    registry: ProviderRegistry,
) -> dict:
    """Summarize completed call transcript, extract follow-up topics, and persist to Qdrant + DB."""
    async with session_factory() as db:
        call_session = await db.get(CallSession, session_id)
        if call_session is None:
            return {"status": "not_found"}

        turns = (
            await db.scalars(
                select(ConversationTurn)
                .where(ConversationTurn.session_id == session_id)
                .order_by(ConversationTurn.timestamp)
            )
        ).all()

        if not turns:
            call_session.summary_th = "สายสนทนาสั้นๆ ยังไม่มีบทสนทนา"
            call_session.memory_consolidated = True
            call_session.ended_at = call_session.ended_at or datetime.now(UTC)
            await db.commit()
            return {"status": "empty"}

        transcript_lines = [
            f"{'ลูก' if t.speaker == 'child' else 'พ่อแม่'}: {t.text}" for t in turns
        ]
        transcript_text = "\n".join(transcript_lines)
        snap = call_session.provider_snapshot or {}
        caller_slug = str(snap.get("caller_member_slug") or "")
        caller_name = str(snap.get("caller_member_name") or "")

        open_episodics = await store.list_episodic_memories(
            caller_member_slug=caller_slug or None,
            limit=5,
        )
        unresolved = [
            {"id": m.id, "follow_up_topic": m.follow_up_topic, "summary_th": m.summary_th}
            for m in open_episodics
            if m.follow_up_topic and not m.is_resolved
        ]

        prompt = f"""วิเคราะห์บทสนทนา Video Call ระหว่างลูกกับพ่อแม่ต่อไปนี้ แล้วตอบเป็น JSON เท่านั้น:
{{
  "summary_th": "สรุปเหตุการณ์สำคัญที่ลูกเล่าให้ฟังในวันนี้เป็นภาษาไทย 1-2 ประโยค",
  "child_mood": "happy | calm | stressed | tired | sad | excited",
  "follow_up_topic": "หัวข้อที่พ่อแม่ควรถามไถ่ต่อในครั้งหน้า (เว้นว่างถ้าไม่มี)",
  "resolved_memory_ids": ["รายการ id จากหัวข้อค้างเก่าที่คุยคลี่คลายแล้วในสายนี้"]
}}

หัวข้อค้างเก่าจากสายก่อนๆ:
{json.dumps(unresolved, ensure_ascii=False)}

บทสนทนาในสายนี้:
{transcript_text}
"""
        extracted: dict
        try:
            llm = registry.get_llm()
            raw_json = await llm.generate_json(
                prompt=prompt,
                system_prompt="คุณเป็นผู้ช่วยสกัดความทรงจำครอบครัว ตอบกลับเป็น JSON ที่ถูกต้องเท่านั้น",
            )
            extracted = json.loads(raw_json)
        except Exception as exc:
            logger.info("Episodic consolidation LLM unavailable (%s), using rule-based summary.", exc)
            extracted = _fallback_extract_summary(transcript_lines)

        summary_th = str(extracted.get("summary_th") or "ลูกโทรมาพูดคุยกับครอบครัว")
        child_mood = str(extracted.get("child_mood") or "calm")
        follow_up_topic = str(extracted.get("follow_up_topic") or "")
        resolved_ids = extracted.get("resolved_memory_ids") or []

        for rid in resolved_ids:
            try:
                await store.update_episodic_memory(str(rid), {"is_resolved": True})
            except Exception:
                pass

        embedder = registry.get_embedder()
        ep_item = await store.upsert_episodic_memory(
            embedder=embedder,
            session_id=session_id,
            called_parent=call_session.parent_role,
            caller_member_slug=caller_slug,
            caller_member_name=caller_name,
            summary_th=summary_th,
            child_mood=child_mood,
            follow_up_topic=follow_up_topic,
            is_resolved=False,
        )

        if obsidian_sync.is_episodic_export_enabled():
            try:
                obsidian_sync.export_episodic_note(ep_item, transcript_lines=transcript_lines)
            except Exception as exc:
                logger.warning("Failed to export episodic note to Obsidian: %s", exc)

        call_session.summary_th = summary_th
        call_session.overall_child_mood = child_mood
        call_session.follow_up_topic = follow_up_topic
        call_session.memory_consolidated = True
        if call_session.ended_at is None:
            call_session.ended_at = datetime.now(UTC)
        await db.commit()

        return {
            "status": "consolidated",
            "summary_th": summary_th,
            "child_mood": child_mood,
            "follow_up_topic": follow_up_topic,
        }
