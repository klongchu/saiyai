from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient

from app.memory.obsidian_sync import ObsidianSyncManager, parse_obsidian_markdown
from app.memory.qdrant_store import QdrantMemoryStore
from app.providers.embeddings import LocalBgeM3EmbeddingProvider
from app.schemas.api import EpisodicMemoryItem


def test_parse_obsidian_markdown_frontmatter_wikilinks_and_tags() -> None:
    md = """---
title: ทริปหัวหิน
occurred_year: 2024
tags: [trip, family]
---

## วันแรกที่ชายหาด
ไปเดินเล่นกับ [[คุณพ่อ|ป๊า]] และ [[เจ้าถั่วเขียว]] #แม่
%% note ส่วนตัวไม่ควรเข้า RAG %%
"""
    chunks = parse_obsidian_markdown(md, "mother/huahin.md")
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.title == "ทริปหัวหิน — วันแรกที่ชายหาด"
    assert chunk.memory_type == "family_trip"
    assert chunk.parent_owner == "mother"
    assert chunk.occurred_year == "2024"
    assert "ป๊า" in chunk.content_th
    assert "[[" not in chunk.content_th
    assert "note ส่วนตัว" not in chunk.content_th


@pytest.mark.asyncio
async def test_obsidian_sync_idempotent_update_prune_and_export(
    tmp_path: Path, memory_qdrant: QdrantMemoryStore
) -> None:
    vault = tmp_path / "FamilyVault"
    (vault / ".obsidian").mkdir(parents=True)
    (vault / ".obsidian" / "workspace.md").write_text("ignore me", encoding="utf-8")

    note_a = vault / "father" / "advice.md"
    note_a.parent.mkdir(parents=True)
    note_a.write_text(
        "---\nmemory_type: life_lesson\n---\n\nพ่อสอนว่าอย่ายอมแพ้\n",
        encoding="utf-8",
    )

    manager = ObsidianSyncManager()
    manager.update_config(
        vault_path=str(vault),
        episodic_subfolder="Klongchu-Call-Journals",
        write_episodic_notes=True,
    )
    embedder = LocalBgeM3EmbeddingProvider()

    # 1. Initial sync
    res1 = await manager.sync_vault_to_qdrant(store=memory_qdrant, embedder=embedder)
    assert res1.files_scanned == 1
    assert res1.chunks_upserted == 1
    assert res1.chunks_unchanged == 0

    # 2. Re-sync unchanged -> 0 upserts
    res2 = await manager.sync_vault_to_qdrant(store=memory_qdrant, embedder=embedder)
    assert res2.chunks_upserted == 0
    assert res2.chunks_unchanged == 1

    # 3. Edit note -> 1 upsert
    note_a.write_text(
        "---\nmemory_type: life_lesson\n---\n\nพ่อสอนว่าค่อยๆ คิดทีละขั้น\n",
        encoding="utf-8",
    )
    res3 = await manager.sync_vault_to_qdrant(store=memory_qdrant, embedder=embedder)
    assert res3.chunks_upserted == 1

    # 4. Export episodic journal note & verify excluded from core scan
    ep_path = manager.export_episodic_note(
        EpisodicMemoryItem(
            id="ep12345678",
            session_id="sess-99",
            called_parent="mother",
            timestamp="2026-12-03T10:00:00+00:00",
            summary_th="ลูกเล่าว่าวันนี้วาดรูปส่งประกวด",
            child_mood="happy",
            follow_up_topic="ถามผลประกวดวาดรูป",
            is_resolved=False,
        ),
        transcript_lines=["ลูก: วันนี้หนูวาดรูปส่งประกวดด้วย", "พ่อแม่: เก่งมากเลยลูก"],
    )
    assert ep_path is not None and ep_path.exists()
    text = ep_path.read_text(encoding="utf-8")
    assert "called_parent: mother" in text
    assert "ถามผลประกวดวาดรูป" in text

    # 5. Delete note_a -> pruned from Qdrant, episodic journal not scanned as core
    note_a.unlink()
    res4 = await manager.sync_vault_to_qdrant(store=memory_qdrant, embedder=embedder)
    assert res4.files_scanned == 0
    assert res4.chunks_deleted == 1


@pytest.mark.asyncio
async def test_obsidian_rest_endpoints(
    api_client: AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.api import routes_obsidian

    isolated_manager = ObsidianSyncManager()
    monkeypatch.setattr(routes_obsidian, "obsidian_sync", isolated_manager)

    vault = tmp_path / "VaultAPI"
    vault.mkdir()
    (vault / "story.md").write_text(
        "---\ntitle: เรื่องเล่า\nparent_owner: mother\n---\n\nแม่ชอบเล่านิทานก่อนนอน",
        encoding="utf-8",
    )

    r_pin = await api_client.post("/api/v1/admin/verify-pin", json={"pin": "2468"})
    assert r_pin.status_code == 200
    headers = {"X-Admin-Token": r_pin.json()["token"]}

    r_cfg = await api_client.put(
        "/api/v1/obsidian/config",
        headers=headers,
        json={"vault_path": str(vault)},
    )
    assert r_cfg.status_code == 200
    assert r_cfg.json()["vault_exists"] is True
    assert r_cfg.json()["markdown_files_count"] == 1

    r_sync = await api_client.post("/api/v1/obsidian/sync", headers=headers)
    assert r_sync.status_code == 200
    assert r_sync.json()["chunks_upserted"] == 1

    r_status = await api_client.get("/api/v1/obsidian/status")
    assert r_status.status_code == 200
    assert r_status.json()["synced_chunks_count"] == 1
