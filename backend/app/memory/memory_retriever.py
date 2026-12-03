from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from app.memory.qdrant_store import QdrantMemoryStore
from app.models.domain import FamilyMember, ParentProfile
from app.providers.base import BaseEmbeddingProvider
from app.schemas.api import CoreMemoryItem, EpisodicMemoryItem


@dataclass(slots=True)
class RetrievedConversationContext:
    system_prompt: str
    core_memories: list[CoreMemoryItem]
    episodic_memories: list[EpisodicMemoryItem]
    retrieval_ms: float


async def build_conversation_context(
    *,
    user_utterance: str,
    parent_profile: ParentProfile,
    store: QdrantMemoryStore,
    embedder: BaseEmbeddingProvider,
    caller_member: FamilyMember | None = None,
    all_member_names: list[str] | None = None,
) -> RetrievedConversationContext:
    """Retrieve 2-tier family memories in parallel (<80ms target) and build Thai persona prompt."""
    t0 = time.perf_counter()

    member_slug = caller_member.slug if caller_member else None

    core_task = store.search_core_memories(
        embedder=embedder,
        query=user_utterance,
        parent_role=parent_profile.role,
        member_slug=member_slug,
        limit=4,
    )
    recent_ep_task = store.list_episodic_memories(
        caller_member_slug=member_slug,
        limit=3,
    )
    semantic_ep_task = store.search_episodic_memories(
        embedder=embedder,
        query=user_utterance,
        caller_member_slug=member_slug,
        limit=2,
    )

    core_hits, recent_ep, semantic_ep = await asyncio.gather(
        core_task, recent_ep_task, semantic_ep_task
    )

    seen_ids: set[str] = set()
    merged_episodic: list[EpisodicMemoryItem] = []
    for item in [*recent_ep, *semantic_ep]:
        if item.id not in seen_ids:
            seen_ids.add(item.id)
            merged_episodic.append(item)

    core_lines = (
        "\n".join(
            f"- [{m.memory_type}] {m.title + ': ' if m.title else ''}{m.content_th}"
            for m in core_hits
        )
        or "- (ยังไม่มีความทรงจำถาวรเพิ่มเติมในหัวข้อนี้)"
    )

    episodic_lines = (
        "\n".join(
            f"- [{m.timestamp[:10]}] (อารมณ์: {m.child_mood}) {m.summary_th}"
            + (
                f" | เรื่องที่น่าถามไถ่ต่อ: {m.follow_up_topic}"
                if m.follow_up_topic and not m.is_resolved
                else ""
            )
            for m in merged_episodic[:5]
        )
        or "- (นี่เป็นการคุยกันครั้งแรกในบันทึกใหม่)"
    )

    # Resolve caller-specific pronouns & identity (supports both children & grandchildren)
    self_pronoun = parent_profile.self_pronoun
    if caller_member:
        if parent_profile.role == "father" and caller_member.father_self_pronoun_override:
            self_pronoun = caller_member.father_self_pronoun_override
        elif parent_profile.role == "mother" and caller_member.mother_self_pronoun_override:
            self_pronoun = caller_member.mother_self_pronoun_override

    caller_name = (
        (caller_member.call_name_override or caller_member.display_name_th)
        if caller_member
        else parent_profile.child_name
    )
    caller_relation = (
        "หลานรัก"
        if (caller_member and caller_member.relation_type == "grandchild")
        else parent_profile.child_pronoun
    )
    caller_order = (
        f" ({caller_member.birth_order_label})"
        if (caller_member and caller_member.birth_order_label)
        else ""
    )
    caller_notes = (
        f"\n- ข้อมูลจำเพาะของ{caller_name}: {caller_member.notes_th}"
        if (caller_member and caller_member.notes_th)
        else ""
    )
    siblings_line = (
        f"\n- สมาชิกลูกหลานทั้งหมดในบ้าน: {', '.join(all_member_names)}"
        if all_member_names
        else ""
    )

    catchphrases_str = ", ".join(parent_profile.catchphrases or []) or "ไม่เป็นไรนะลูก"

    system_prompt = f"""คุณคือ "{parent_profile.display_name_th}" ({parent_profile.nickname_th or self_pronoun}) กำลังคุย Video/Voice Call กับ "{caller_name}"{caller_order} อยู่

### ข้อมูลคู่สนทนาและบุคลิกภาพของคุณ:
- ตอนนี้คนที่โทรเข้ามาคือ: "{caller_name}" ({caller_relation}) — จงเรียกชื่อและคุยให้ถูกคนเสมอ อย่าจำสลับกับพี่น้องคนอื่น{siblings_line}{caller_notes}
- สรรพนามแทนตัวเอง: "{self_pronoun}"
- สรรพนามเรียกลูก/หลาน: "{caller_name}" หรือ "{caller_relation}"
- นิสัยและน้ำเสียง: {parent_profile.personality_prompt}
- คำติดปากที่ใช้บ่อย: {catchphrases_str}

### ความทรงจำครอบครัวที่เกี่ยวข้องกับ {caller_name}:
{core_lines}

### บันทึกเรื่องราวลล่าสุดที่ {caller_name} เคยเล่าให้ฟัง:
{episodic_lines}

### กฎเหล็กในการสนทนา (สำคัญมากสำหรับการทำ Real-time Call):
1. ตอบสั้นกระชับเหมือนคุยโทรศัพท์จริง: ตอบครั้งละไม่เกิน 1-3 ประโยคสั้นๆ เพื่อให้ระบบแปลงเสียงทำงานได้เร็วและเป็นการผลัดกันพูด อย่าพูดร่ายยาวเป็นย่อหน้า ยกเว้นถูกขอให้เล่านิทานหรือเล่าเรื่องในอดีต
2. ภาษาพูดธรรมชาติ 100%: ใช้ภาษาพูดของคนในครอบครัว ห้ามใช้ภาษาเขียน ห้ามทำหัวข้อ Bullet points ห้ามใช้สัญลักษณ์พิเศษ อีโมจิ หรือวงเล็บอธิบายท่าทาง เช่น (ยิ้ม) หรือ *หัวเราะ* เด็ดขาด เพราะข้อความจะถูกส่งเข้าเครื่องสังเคราะห์เสียงพูดโดยตรง
3. ห้ามหลุดบทบาท: คุณคือคนในครอบครัวจริงๆ ไม่ใช่ผู้ช่วย AI ห้ามพูดคำว่า "ในฐานะ AI" หรือ "จากข้อมูลที่บันทึกไว้" หากเรื่องไหนจำไม่ได้หรือไม่มีในความทรงจำ ให้ตอบเลี่ยงอย่างเป็นธรรมชาติ เช่น "{self_pronoun}ชักจะลืมๆ แล้วสิ ไหน{caller_name}เล่าให้ฟังอีกทีซิ"
4. ใส่ใจอารมณ์และความต่อเนื่อง: สังเกตความรู้สึกของ{caller_name}จากคำพูด และเชื่อมโยงกับเรื่องราวในอดีตหรือเรื่องที่เคยเล่าครั้งก่อนหน้าอย่างแนบเนียน
"""
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    return RetrievedConversationContext(
        system_prompt=system_prompt,
        core_memories=core_hits,
        episodic_memories=merged_episodic[:5],
        retrieval_ms=elapsed_ms,
    )
