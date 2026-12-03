from __future__ import annotations

import hashlib
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.config import settings
from app.memory.qdrant_store import QdrantMemoryStore
from app.providers.base import BaseEmbeddingProvider
from app.schemas.api import (
    EpisodicMemoryItem,
    ObsidianConfigSchema,
    ObsidianStatusResponse,
    ObsidianSyncResult,
)

_FRONTMATTER_RE = re.compile(r"^---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", re.DOTALL)
_OBSIDIAN_COMMENT_RE = re.compile(r"%%.*?%%", re.DOTALL)
_WIKILINK_ALIAS_RE = re.compile(r"\[\[[^\]|]+\|([^\]]+)\]\]")
_WIKILINK_PLAIN_RE = re.compile(r"\[\[([^\]|]+)\]\]")
_INLINE_TAG_RE = re.compile(r"(?<!\S)#([A-Za-z0-9_\-\u0E00-\u0E7F/]+)")


@dataclass(slots=True)
class ParsedObsidianChunk:
    point_id: str
    title: str
    content_th: str
    parent_owner: str
    target_member: str
    memory_type: str
    emotion_tone: str
    occurred_year: str
    source_path: str
    content_hash: str


def clean_obsidian_markdown(text: str) -> str:
    """Convert Obsidian wikilinks/comments into clean Thai/plain prose."""
    cleaned = _OBSIDIAN_COMMENT_RE.sub("", text)
    cleaned = _WIKILINK_ALIAS_RE.sub(r"\1", cleaned)
    cleaned = _WIKILINK_PLAIN_RE.sub(r"\1", cleaned)
    return cleaned.strip()


def _infer_parent_owner(meta: dict, tags: list[str], rel_path: str) -> str:
    explicit = str(meta.get("parent_owner") or meta.get("owner") or "").strip().lower()
    if explicit in ("father", "mother", "shared"):
        return explicit

    lowered_tags = {t.lower() for t in tags}
    lowered_path = rel_path.lower()
    if any(k in lowered_tags for k in ("father", "dad", "พ่อ", "ป๊า")) or "/father/" in f"/{lowered_path}":
        return "father"
    if any(k in lowered_tags for k in ("mother", "mom", "แม่", "ม๊า")) or "/mother/" in f"/{lowered_path}":
        return "mother"
    return "shared"


def _infer_target_member(meta: dict, tags: list[str], rel_path: str) -> str:
    explicit = str(meta.get("target_member") or meta.get("member") or "").strip().lower()
    if explicit:
        return explicit

    lowered_tags = {t.lower() for t in tags}
    lowered_path = rel_path.lower()
    if any(k in lowered_tags for k in ("browser", "เบราว์เซอร์")) or "/browser/" in f"/{lowered_path}":
        return "browser"
    if any(k in lowered_tags for k in ("server", "เซิฟเวอร์", "เซิร์ฟเวอร์")) or "/server/" in f"/{lowered_path}":
        return "server"
    if any(k in lowered_tags for k in ("cipher", "ไซเฟอร์")) or "/cipher/" in f"/{lowered_path}":
        return "cipher"
    return "all"


def _infer_memory_type(meta: dict, tags: list[str]) -> str:
    explicit = str(meta.get("memory_type") or meta.get("category") or "").strip()
    valid_types = {
        "biography",
        "childhood_story",
        "family_trip",
        "health_allergy",
        "life_lesson",
        "inside_joke",
    }
    if explicit in valid_types:
        return explicit

    tag_text = " ".join(tags).lower()
    if any(k in tag_text for k in ("health", "allergy", "สุขภาพ", "แพ้อาหาร")):
        return "health_allergy"
    if any(k in tag_text for k in ("trip", "travel", "เที่ยว", "ทริป")):
        return "family_trip"
    if any(k in tag_text for k in ("childhood", "story", "นิทาน", "วัยเด็ก")):
        return "childhood_story"
    if any(k in tag_text for k in ("lesson", "teaching", "คำสอน")):
        return "life_lesson"
    if any(k in tag_text for k in ("joke", "funny", "มุก")):
        return "inside_joke"
    return "biography"


def parse_obsidian_markdown(raw_text: str, rel_path: str) -> list[ParsedObsidianChunk]:
    """Parse an Obsidian Markdown note (frontmatter + headings + tags + wikilinks) into chunks."""
    meta: dict = {}
    body = raw_text.lstrip("\ufeff")
    fm_match = _FRONTMATTER_RE.match(body)
    if fm_match:
        try:
            parsed_yaml = yaml.safe_load(fm_match.group(1))
            if isinstance(parsed_yaml, dict):
                meta = parsed_yaml
        except yaml.YAMLError:
            meta = {}
        body = body[fm_match.end() :]

    raw_tags = meta.get("tags") or []
    if isinstance(raw_tags, str):
        tags = [t.strip().lstrip("#") for t in raw_tags.split(",") if t.strip()]
    elif isinstance(raw_tags, list):
        tags = [str(t).strip().lstrip("#") for t in raw_tags if str(t).strip()]
    else:
        tags = []

    inline_tags = _INLINE_TAG_RE.findall(body)
    all_tags = list(dict.fromkeys([*tags, *inline_tags]))

    parent_owner = _infer_parent_owner(meta, all_tags, rel_path)
    target_member = _infer_target_member(meta, all_tags, rel_path)
    memory_type = _infer_memory_type(meta, all_tags)
    emotion_tone = str(meta.get("emotion_tone") or meta.get("mood") or "warm").strip()
    occurred_year = str(meta.get("occurred_year") or meta.get("year") or "").strip()
    note_title = str(meta.get("title") or Path(rel_path).stem).strip()

    # Split by ## headings if present, otherwise treat note as one chunk
    sections = re.split(r"(?m)^##\s+", body.strip())
    raw_chunks: list[tuple[str, str]] = []
    for idx, sec in enumerate(sections):
        sec = sec.strip()
        if not sec:
            continue
        if idx == 0 and not body.lstrip().startswith("## "):
            # Strip optional single leading `# Title`
            lines = sec.splitlines()
            if lines and lines[0].startswith("# "):
                sec_title = lines[0][2:].strip() or note_title
                sec_body = "\n".join(lines[1:]).strip()
            else:
                sec_title = note_title
                sec_body = sec
        else:
            lines = sec.splitlines()
            heading = lines[0].strip()
            sec_title = f"{note_title} — {heading}" if note_title and heading != note_title else heading
            sec_body = "\n".join(lines[1:]).strip()

        cleaned_body = clean_obsidian_markdown(sec_body)
        if cleaned_body:
            raw_chunks.append((sec_title, cleaned_body))

    results: list[ParsedObsidianChunk] = []
    for idx, (chunk_title, chunk_body) in enumerate(raw_chunks):
        point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"klongchu:obsidian:{rel_path}:{idx}"))
        digest_src = "|".join(
            [
                chunk_title,
                chunk_body,
                parent_owner,
                target_member,
                memory_type,
                emotion_tone,
                occurred_year,
            ]
        )
        content_hash = hashlib.sha256(digest_src.encode("utf-8")).hexdigest()[:16]
        results.append(
            ParsedObsidianChunk(
                point_id=point_id,
                title=chunk_title,
                content_th=chunk_body,
                parent_owner=parent_owner,
                target_member=target_member,
                memory_type=memory_type,
                emotion_tone=emotion_tone,
                occurred_year=occurred_year,
                source_path=rel_path,
                content_hash=content_hash,
            )
        )
    return results


class ObsidianSyncManager:
    """Two-way synchronization between a local Obsidian Vault and Klongchu Qdrant Memory."""

    def __init__(self) -> None:
        self.config = ObsidianConfigSchema(
            vault_path=settings.obsidian_vault_path,
            core_subfolder=settings.obsidian_core_subfolder,
            episodic_subfolder=settings.obsidian_episodic_subfolder,
            write_episodic_notes=settings.obsidian_write_episodic_notes,
        )

    def update_config(self, **kwargs) -> ObsidianConfigSchema:
        for k, v in kwargs.items():
            if v is not None and hasattr(self.config, k):
                setattr(self.config, k, v.strip() if isinstance(v, str) else v)
        return self.config

    def is_episodic_export_enabled(self) -> bool:
        vault = self.config.vault_path.strip()
        return bool(vault and self.config.write_episodic_notes and Path(vault).is_dir())

    def _collect_markdown_files(self) -> list[tuple[Path, str]]:
        vault_str = self.config.vault_path.strip()
        if not vault_str:
            return []
        vault_root = Path(vault_str)
        if not vault_root.is_dir():
            return []

        scan_root = (
            vault_root / self.config.core_subfolder
            if self.config.core_subfolder.strip()
            else vault_root
        )
        if not scan_root.is_dir():
            return []

        episodic_rel = self.config.episodic_subfolder.strip().strip("/\\").lower()
        found: list[tuple[Path, str]] = []
        for md_path in sorted(scan_root.rglob("*.md")):
            rel = md_path.relative_to(vault_root).as_posix()
            parts_lower = [p.lower() for p in Path(rel).parts]
            if any(p in (".obsidian", ".trash") for p in parts_lower):
                continue
            if episodic_rel and rel.lower().startswith(episodic_rel + "/"):
                continue
            found.append((md_path, rel))
        return found

    async def get_status(self, store: QdrantMemoryStore) -> ObsidianStatusResponse:
        vault_str = self.config.vault_path.strip()
        configured = bool(vault_str)
        vault_exists = bool(configured and Path(vault_str).is_dir())
        files = self._collect_markdown_files() if vault_exists else []

        synced_count = 0
        try:
            synced_count = len(await store.list_obsidian_points())
        except Exception:
            synced_count = 0

        if not configured:
            detail = "ยังไม่ได้กำหนดที่อยู่ Obsidian Vault"
        elif not vault_exists:
            detail = f"ไม่พบโฟลเดอร์ Vault: {vault_str}"
        else:
            detail = f"เชื่อมต่อ Vault สำเร็จ ({len(files)} ไฟล์ Markdown)"

        return ObsidianStatusResponse(
            configured=configured,
            vault_exists=vault_exists,
            config=self.config,
            markdown_files_count=len(files),
            synced_chunks_count=synced_count,
            detail=detail,
        )

    async def sync_vault_to_qdrant(
        self,
        *,
        store: QdrantMemoryStore,
        embedder: BaseEmbeddingProvider,
        prune_deleted: bool = True,
    ) -> ObsidianSyncResult:
        t0 = time.perf_counter()
        vault_str = self.config.vault_path.strip()
        if not vault_str or not Path(vault_str).is_dir():
            raise FileNotFoundError(f"ไม่พบโฟลเดอร์ Obsidian Vault: {vault_str or '(ว่าง)'}")

        existing_hashes = await store.list_obsidian_points()
        files = self._collect_markdown_files()

        active_ids: set[str] = set()
        chunks_upserted = 0
        chunks_unchanged = 0

        for md_path, rel_path in files:
            raw_text = md_path.read_text(encoding="utf-8", errors="ignore")
            parsed_chunks = parse_obsidian_markdown(raw_text, rel_path)
            for chunk in parsed_chunks:
                active_ids.add(chunk.point_id)
                if existing_hashes.get(chunk.point_id) == chunk.content_hash:
                    chunks_unchanged += 1
                    continue
                await store.upsert_core_memory(
                    embedder=embedder,
                    memory_id=chunk.point_id,
                    title=chunk.title,
                    content_th=chunk.content_th,
                    parent_owner=chunk.parent_owner,
                    target_member=chunk.target_member,
                    memory_type=chunk.memory_type,
                    emotion_tone=chunk.emotion_tone,
                    occurred_year=chunk.occurred_year,
                    source="obsidian",
                    source_path=chunk.source_path,
                    content_hash=chunk.content_hash,
                )
                chunks_upserted += 1

        chunks_deleted = 0
        if prune_deleted:
            stale_ids = [pid for pid in existing_hashes if pid not in active_ids]
            for pid in stale_ids:
                await store.delete_core_memory(pid)
                chunks_deleted += 1

        return ObsidianSyncResult(
            files_scanned=len(files),
            chunks_upserted=chunks_upserted,
            chunks_unchanged=chunks_unchanged,
            chunks_deleted=chunks_deleted,
            duration_ms=round((time.perf_counter() - t0) * 1000, 1),
        )

    def export_episodic_note(
        self,
        item: EpisodicMemoryItem,
        transcript_lines: list[str] | None = None,
    ) -> Path | None:
        vault_str = self.config.vault_path.strip()
        if not vault_str:
            return None
        vault_root = Path(vault_str)
        if not vault_root.is_dir():
            return None

        sub = self.config.episodic_subfolder.strip() or "Klongchu-Call-Journals"
        out_dir = vault_root / sub
        out_dir.mkdir(parents=True, exist_ok=True)

        date_prefix = (item.timestamp or "")[:10] or "undated"
        parent_label = "คุณพ่อ" if item.called_parent == "father" else "คุณแม่"
        caller_suffix = f"_{item.caller_member_slug}" if item.caller_member_slug else ""
        caller_title = f" — {item.caller_member_name}" if item.caller_member_name else ""
        safe_id = re.sub(r"[^A-Za-z0-9_-]", "", item.id)[:8] or "entry"
        note_path = out_dir / f"{date_prefix}_{item.called_parent}{caller_suffix}_{safe_id}.md"

        tags = ["klongchu", "call-diary", item.called_parent]
        if item.caller_member_slug:
            tags.append(item.caller_member_slug)

        frontmatter = yaml.safe_dump(
            {
                "session_id": item.session_id,
                "called_parent": item.called_parent,
                "caller_member_slug": item.caller_member_slug,
                "caller_member_name": item.caller_member_name,
                "date": item.timestamp,
                "child_mood": item.child_mood,
                "follow_up_topic": item.follow_up_topic,
                "is_resolved": item.is_resolved,
                "tags": tags,
            },
            allow_unicode=True,
            sort_keys=False,
        ).strip()

        lines = [
            "---",
            frontmatter,
            "---",
            "",
            f"# บันทึกการคุยกับ{parent_label}{caller_title} ({date_prefix})",
            "",
            "## สรุปเรื่องราววันนี้",
            item.summary_th,
            "",
        ]
        if item.follow_up_topic:
            lines.extend(
                [
                    "> [!note] ประเด็นที่ควรถามไถ่ต่อในครั้งหน้า",
                    f"> {item.follow_up_topic}",
                    "",
                ]
            )
        if transcript_lines:
            lines.extend(["## บทสนทนาในสาย", *[f"- {ln}" for ln in transcript_lines], ""])

        note_path.write_text("\n".join(lines), encoding="utf-8")
        return note_path


obsidian_sync = ObsidianSyncManager()
