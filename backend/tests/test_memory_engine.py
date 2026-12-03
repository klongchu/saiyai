from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.provider_registry import ProviderRegistry, RuntimeEngineState
from app.memory.episodic_worker import consolidate_call_session
from app.memory.memory_retriever import build_conversation_context
from app.memory.qdrant_store import QdrantMemoryStore
from app.models.domain import CallSession, ConversationTurn, FamilyMember, ParentProfile
from app.providers.embeddings import LocalBgeM3EmbeddingProvider


@pytest.mark.asyncio
async def test_core_markdown_ingest_and_hybrid_retrieval(
    test_db_factory, memory_qdrant: QdrantMemoryStore
) -> None:
    embedder = LocalBgeM3EmbeddingProvider()
    sample_md = Path(__file__).resolve().parents[2] / "data" / "sample_family_memories.md"
    created = await memory_qdrant.ingest_markdown_document(
        embedder=embedder,
        markdown_text=sample_md.read_text(encoding="utf-8"),
    )
    assert len(created) >= 5

    await memory_qdrant.upsert_episodic_memory(
        embedder=embedder,
        session_id="sess-prev-1",
        called_parent="mother",
        summary_th="เมื่อวานข้าวปุ้นบอกว่าเตรียมสอบวิชาคณิตศาสตร์",
        child_mood="stressed",
        follow_up_topic="ถามผลสอบวิชาคณิตศาสตร์",
        is_resolved=False,
    )

    async with test_db_factory() as db:
        mother = await db.scalar(select(ParentProfile).where(ParentProfile.role == "mother"))
        assert mother is not None

    ctx = await build_conversation_context(
        user_utterance="แม่จ๋า วันนี้กินกุ้งได้ไหม แล้วเชียงใหม่เป็นยังไงบ้าง",
        parent_profile=mother,
        store=memory_qdrant,
        embedder=embedder,
    )
    assert len(ctx.core_memories) >= 1
    assert len(ctx.episodic_memories) >= 1
    assert "ถามผลสอบวิชาคณิตศาสตร์" in ctx.system_prompt
    assert "คุณแม่" in ctx.system_prompt
    assert ctx.retrieval_ms < 2000


@pytest.mark.asyncio
async def test_post_call_episodic_consolidation_fallback(
    test_db_factory, memory_qdrant: QdrantMemoryStore
) -> None:
    registry = ProviderRegistry(RuntimeEngineState(embedding_provider="bge_m3_local"))
    async with test_db_factory() as db:
        mother = await db.scalar(select(ParentProfile).where(ParentProfile.role == "mother"))
        assert mother is not None
        sess = CallSession(
            id="call-consol-1",
            parent_profile_id=mother.id,
            parent_role="mother",
            room_name="saiyai-mother-test",
        )
        db.add(sess)
        db.add(
            ConversationTurn(
                session_id="call-consol-1",
                speaker="child",
                text="วันนี้หนูสอบวิชาเลขได้คะแนนดีมากเลย ดีใจจัง",
            )
        )
        await db.commit()

    res = await consolidate_call_session(
        session_id="call-consol-1",
        session_factory=test_db_factory,
        store=memory_qdrant,
        registry=registry,
    )
    assert res["status"] == "consolidated"
    episodics = await memory_qdrant.list_episodic_memories(called_parent="mother")
    assert len(episodics) == 1
    assert "สอบ" in episodics[0].summary_th


@pytest.mark.asyncio
async def test_embedded_local_qdrant_persists_across_reopen(tmp_path: Path) -> None:
    qdrant_dir = tmp_path / "qdrant_disk"
    embedder = LocalBgeM3EmbeddingProvider()

    store1 = QdrantMemoryStore(url="", in_memory=False, local_path=qdrant_dir)
    await store1.upsert_core_memory(
        embedder=embedder,
        title="ความจำบนดิสก์",
        content_th="ทดสอบบันทึกถาวรลง SQLite และ Qdrant บนเครื่องโดยไม่ต้องใช้ Docker",
        parent_owner="shared",
    )
    assert store1.mode_label == "local-embedded"
    await store1.close()

    store2 = QdrantMemoryStore(url="", in_memory=False, local_path=qdrant_dir)
    items = await store2.list_core_memories()
    assert len(items) == 1
    assert items[0].title == "ความจำบนดิสก์"
    await store2.close()


@pytest.mark.asyncio
async def test_per_member_rag_isolation_and_grandchild_pronoun(
    test_db_factory, memory_qdrant: QdrantMemoryStore
) -> None:
    embedder = LocalBgeM3EmbeddingProvider()
    await memory_qdrant.upsert_core_memory(
        embedder=embedder,
        title="ความลับของเบราว์เซอร์",
        content_th="เบราว์เซอร์ชอบปั่นจักรยานตอนเช้า",
        parent_owner="shared",
        target_member="browser",
    )
    await memory_qdrant.upsert_core_memory(
        embedder=embedder,
        title="ความลับของไซเฟอร์",
        content_th="ไซเฟอร์ชอบต่อเลโก้หุ่นยนต์",
        parent_owner="shared",
        target_member="cipher",
    )

    async with test_db_factory() as db:
        father = await db.scalar(select(ParentProfile).where(ParentProfile.role == "father"))
        browser = await db.scalar(select(FamilyMember).where(FamilyMember.slug == "browser"))
        assert father is not None and browser is not None

    ctx_browser = await build_conversation_context(
        user_utterance="เล่าเรื่องกิจกรรมที่ชอบหน่อย",
        parent_profile=father,
        store=memory_qdrant,
        embedder=embedder,
        caller_member=browser,
    )
    titles = {m.title for m in ctx_browser.core_memories}
    assert "ความลับของเบราว์เซอร์" in titles
    assert "ความลับของไซเฟอร์" not in titles
    assert "เบราว์เซอร์" in ctx_browser.system_prompt

    # Grandchild overrides self_pronoun to คุณตา
    grandchild = FamilyMember(
        slug="milin",
        display_name_th="น้องมิลิน",
        relation_type="grandchild",
        father_self_pronoun_override="คุณตา",
        mother_self_pronoun_override="คุณยาย",
    )
    ctx_gc = await build_conversation_context(
        user_utterance="สวัสดีค่ะ",
        parent_profile=father,
        store=memory_qdrant,
        embedder=embedder,
        caller_member=grandchild,
    )
    assert 'สรรพนามแทนตัวเอง: "คุณตา"' in ctx_gc.system_prompt
    assert "น้องมิลิน" in ctx_gc.system_prompt
