from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    IsEmptyCondition,
    MatchAny,
    MatchValue,
    PayloadField,
    PointStruct,
    VectorParams,
)

from app.config import settings
from app.providers.base import BaseEmbeddingProvider
from app.providers.embeddings import EMBEDDING_DIM
from app.schemas.api import CoreMemoryItem, EpisodicMemoryItem

CORE_COLLECTION = "family_core_memories"
EPISODIC_COLLECTION = "child_episodic_memories"

_MD_META_RE = re.compile(r"<!--\s*metadata:\s*(.*?)\s*-->", re.DOTALL)


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class QdrantMemoryStore:
    """Manages two-tier family memory collections in Qdrant.

    Supports:
    - Embedded persistent local disk (`QDRANT_URL` empty -> `QDRANT_LOCAL_PATH`, zero Docker)
    - Remote / Docker Qdrant Server (`QDRANT_URL=http://localhost:6333`)
    - Pure in-memory (`in_memory=True`, used for unit tests)
    """

    def __init__(
        self,
        url: str | None = None,
        api_key: str | None = None,
        in_memory: bool | None = None,
        local_path: str | Path | None = None,
    ) -> None:
        self.in_memory = settings.qdrant_in_memory if in_memory is None else in_memory
        self.url = (settings.qdrant_url if url is None else url).strip()
        self.api_key = api_key if api_key is not None else settings.qdrant_api_key
        self.local_path = (
            Path(local_path) if local_path is not None else settings.resolved_qdrant_local_path
        )
        self._client: AsyncQdrantClient | None = None
        self.mode_label: str = (
            "memory"
            if self.in_memory
            else ("remote" if self.url else "local-embedded")
        )

    async def get_client(self) -> AsyncQdrantClient:
        if self._client is not None:
            return self._client

        if self.in_memory:
            self._client = AsyncQdrantClient(location=":memory:")
            self.mode_label = "memory"
            return self._client

        if not self.url:
            self.local_path.mkdir(parents=True, exist_ok=True)
            self._client = AsyncQdrantClient(path=str(self.local_path))
            self.mode_label = "local-embedded"
            return self._client

        client = AsyncQdrantClient(
            url=self.url,
            api_key=self.api_key or None,
            timeout=5.0,
            check_compatibility=False,
        )
        try:
            await client.get_collections()
            self._client = client
            self.mode_label = "qdrant"
        except Exception:
            await client.close()
            self.local_path.mkdir(parents=True, exist_ok=True)
            self._client = AsyncQdrantClient(path=str(self.local_path))
            self.mode_label = "local-embedded-fallback"
        return self._client

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    async def ensure_collections(self) -> None:
        client = await self.get_client()
        existing = {c.name for c in (await client.get_collections()).collections}
        for name in (CORE_COLLECTION, EPISODIC_COLLECTION):
            if name not in existing:
                await client.create_collection(
                    collection_name=name,
                    vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
                )

    async def reset_collection(self, collection_name: str) -> None:
        client = await self.get_client()
        existing = {c.name for c in (await client.get_collections()).collections}
        if collection_name in existing:
            await client.delete_collection(collection_name=collection_name)
        await client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=EMBEDDING_DIM, distance=Distance.COSINE),
        )

    async def upsert_core_memory(
        self,
        *,
        embedder: BaseEmbeddingProvider,
        content_th: str,
        memory_type: str = "biography",
        parent_owner: str = "shared",
        target_member: str = "all",
        emotion_tone: str = "warm",
        occurred_year: str = "",
        title: str = "",
        memory_id: str | None = None,
        source: str = "manual",
        source_path: str = "",
        content_hash: str = "",
    ) -> CoreMemoryItem:
        await self.ensure_collections()
        client = await self.get_client()
        point_id = memory_id or str(uuid.uuid4())
        created_at = _now_iso()
        text_for_embed = f"{title}\n{content_th}".strip()
        vector = await embedder.embed_text(text_for_embed, task_type="RETRIEVAL_DOCUMENT")

        payload = {
            "title": title,
            "content_th": content_th,
            "memory_type": memory_type,
            "parent_owner": parent_owner,
            "target_member": target_member or "all",
            "emotion_tone": emotion_tone,
            "occurred_year": occurred_year,
            "created_at": created_at,
            "source": source,
            "source_path": source_path,
            "content_hash": content_hash,
        }
        await client.upsert(
            collection_name=CORE_COLLECTION,
            points=[PointStruct(id=point_id, vector=vector, payload=payload)],
        )
        return CoreMemoryItem(
            id=point_id,
            title=title,
            content_th=content_th,
            memory_type=memory_type,
            parent_owner=parent_owner,
            target_member=target_member or "all",
            emotion_tone=emotion_tone,
            occurred_year=occurred_year,
            created_at=created_at,
            source=source,
            source_path=source_path,
        )

    async def search_core_memories(
        self,
        *,
        embedder: BaseEmbeddingProvider,
        query: str,
        parent_role: str,
        member_slug: str | None = None,
        limit: int = 4,
    ) -> list[CoreMemoryItem]:
        await self.ensure_collections()
        client = await self.get_client()
        vector = await embedder.embed_text(query, task_type="RETRIEVAL_QUERY")
        must_conditions: list = [
            FieldCondition(
                key="parent_owner",
                match=MatchAny(any=[parent_role, "shared"]),
            )
        ]
        if member_slug:
            must_conditions.append(
                Filter(
                    should=[
                        FieldCondition(
                            key="target_member",
                            match=MatchAny(any=[member_slug, "all"]),
                        ),
                        IsEmptyCondition(is_empty=PayloadField(key="target_member")),
                    ]
                )
            )
        query_filter = Filter(must=must_conditions)
        response = await client.query_points(
            collection_name=CORE_COLLECTION,
            query=vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
        items: list[CoreMemoryItem] = []
        for point in response.points:
            p = point.payload or {}
            items.append(
                CoreMemoryItem(
                    id=str(point.id),
                    title=str(p.get("title", "")),
                    content_th=str(p.get("content_th", "")),
                    memory_type=str(p.get("memory_type", "biography")),
                    parent_owner=str(p.get("parent_owner", "shared")),
                    target_member=str(p.get("target_member") or "all"),
                    emotion_tone=str(p.get("emotion_tone", "warm")),
                    occurred_year=str(p.get("occurred_year", "")),
                    created_at=str(p.get("created_at", "")),
                    source=str(p.get("source", "manual")),
                    source_path=str(p.get("source_path", "")),
                    score=float(point.score) if point.score is not None else None,
                )
            )
        return items

    async def list_obsidian_points(self) -> dict[str, str]:
        """Return {point_id: content_hash} for all core memories synced from Obsidian."""
        await self.ensure_collections()
        client = await self.get_client()
        points, _ = await client.scroll(
            collection_name=CORE_COLLECTION,
            scroll_filter=Filter(
                must=[FieldCondition(key="source", match=MatchValue(value="obsidian"))]
            ),
            limit=1000,
            with_payload=True,
        )
        return {
            str(pt.id): str((pt.payload or {}).get("content_hash", ""))
            for pt in points
        }

    async def list_core_memories(
        self,
        parent_owner: str | None = None,
        memory_type: str | None = None,
        target_member: str | None = None,
        limit: int = 100,
    ) -> list[CoreMemoryItem]:
        await self.ensure_collections()
        client = await self.get_client()
        conditions = []
        if parent_owner:
            conditions.append(
                FieldCondition(key="parent_owner", match=MatchValue(value=parent_owner))
            )
        if memory_type:
            conditions.append(
                FieldCondition(key="memory_type", match=MatchValue(value=memory_type))
            )
        if target_member:
            conditions.append(
                FieldCondition(key="target_member", match=MatchValue(value=target_member))
            )
        scroll_filter = Filter(must=conditions) if conditions else None
        points, _ = await client.scroll(
            collection_name=CORE_COLLECTION,
            scroll_filter=scroll_filter,
            limit=limit,
            with_payload=True,
        )
        items = []
        for point in points:
            p = point.payload or {}
            items.append(
                CoreMemoryItem(
                    id=str(point.id),
                    title=str(p.get("title", "")),
                    content_th=str(p.get("content_th", "")),
                    memory_type=str(p.get("memory_type", "biography")),
                    parent_owner=str(p.get("parent_owner", "shared")),
                    target_member=str(p.get("target_member") or "all"),
                    emotion_tone=str(p.get("emotion_tone", "warm")),
                    occurred_year=str(p.get("occurred_year", "")),
                    created_at=str(p.get("created_at", "")),
                    source=str(p.get("source", "manual")),
                    source_path=str(p.get("source_path", "")),
                )
            )
        items.sort(key=lambda x: x.created_at, reverse=True)
        return items

    async def delete_core_memory(self, memory_id: str) -> None:
        await self.ensure_collections()
        client = await self.get_client()
        await client.delete(collection_name=CORE_COLLECTION, points_selector=[memory_id])

    async def upsert_episodic_memory(
        self,
        *,
        embedder: BaseEmbeddingProvider,
        session_id: str,
        called_parent: str,
        summary_th: str,
        caller_member_slug: str = "",
        caller_member_name: str = "",
        child_mood: str = "neutral",
        follow_up_topic: str = "",
        is_resolved: bool = False,
        timestamp: str | None = None,
        memory_id: str | None = None,
    ) -> EpisodicMemoryItem:
        await self.ensure_collections()
        client = await self.get_client()
        point_id = memory_id or str(uuid.uuid4())
        ts = timestamp or _now_iso()
        vector = await embedder.embed_text(
            f"{caller_member_name} {summary_th}\n{follow_up_topic}".strip(),
            task_type="RETRIEVAL_DOCUMENT",
        )
        payload = {
            "session_id": session_id,
            "called_parent": called_parent,
            "caller_member_slug": caller_member_slug,
            "caller_member_name": caller_member_name,
            "timestamp": ts,
            "summary_th": summary_th,
            "child_mood": child_mood,
            "follow_up_topic": follow_up_topic,
            "is_resolved": is_resolved,
        }
        await client.upsert(
            collection_name=EPISODIC_COLLECTION,
            points=[PointStruct(id=point_id, vector=vector, payload=payload)],
        )
        return EpisodicMemoryItem(id=point_id, **payload)

    async def list_episodic_memories(
        self,
        called_parent: str | None = None,
        caller_member_slug: str | None = None,
        limit: int = 50,
    ) -> list[EpisodicMemoryItem]:
        await self.ensure_collections()
        client = await self.get_client()
        conditions = []
        if called_parent:
            conditions.append(
                FieldCondition(key="called_parent", match=MatchValue(value=called_parent))
            )
        if caller_member_slug:
            conditions.append(
                FieldCondition(
                    key="caller_member_slug", match=MatchValue(value=caller_member_slug)
                )
            )
        scroll_filter = Filter(must=conditions) if conditions else None
        points, _ = await client.scroll(
            collection_name=EPISODIC_COLLECTION,
            scroll_filter=scroll_filter,
            limit=limit,
            with_payload=True,
        )
        items = []
        for point in points:
            p = point.payload or {}
            items.append(
                EpisodicMemoryItem(
                    id=str(point.id),
                    session_id=str(p.get("session_id", "")),
                    called_parent=str(p.get("called_parent", "mother")),
                    caller_member_slug=str(p.get("caller_member_slug", "")),
                    caller_member_name=str(p.get("caller_member_name", "")),
                    timestamp=str(p.get("timestamp", "")),
                    summary_th=str(p.get("summary_th", "")),
                    child_mood=str(p.get("child_mood", "neutral")),
                    follow_up_topic=str(p.get("follow_up_topic", "")),
                    is_resolved=bool(p.get("is_resolved", False)),
                )
            )
        items.sort(key=lambda x: x.timestamp, reverse=True)
        return items

    async def search_episodic_memories(
        self,
        *,
        embedder: BaseEmbeddingProvider,
        query: str,
        caller_member_slug: str | None = None,
        limit: int = 2,
    ) -> list[EpisodicMemoryItem]:
        await self.ensure_collections()
        client = await self.get_client()
        vector = await embedder.embed_text(query, task_type="RETRIEVAL_QUERY")
        query_filter = (
            Filter(
                must=[
                    FieldCondition(
                        key="caller_member_slug",
                        match=MatchValue(value=caller_member_slug),
                    )
                ]
            )
            if caller_member_slug
            else None
        )
        response = await client.query_points(
            collection_name=EPISODIC_COLLECTION,
            query=vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
        items = []
        for point in response.points:
            p = point.payload or {}
            items.append(
                EpisodicMemoryItem(
                    id=str(point.id),
                    session_id=str(p.get("session_id", "")),
                    called_parent=str(p.get("called_parent", "mother")),
                    caller_member_slug=str(p.get("caller_member_slug", "")),
                    caller_member_name=str(p.get("caller_member_name", "")),
                    timestamp=str(p.get("timestamp", "")),
                    summary_th=str(p.get("summary_th", "")),
                    child_mood=str(p.get("child_mood", "neutral")),
                    follow_up_topic=str(p.get("follow_up_topic", "")),
                    is_resolved=bool(p.get("is_resolved", False)),
                    score=float(point.score) if point.score is not None else None,
                )
            )
        return items

    async def update_episodic_memory(self, memory_id: str, fields: dict) -> EpisodicMemoryItem | None:
        await self.ensure_collections()
        client = await self.get_client()
        clean_fields = {k: v for k, v in fields.items() if v is not None}
        if not clean_fields:
            return None
        await client.set_payload(
            collection_name=EPISODIC_COLLECTION,
            payload=clean_fields,
            points=[memory_id],
        )
        pts = await client.retrieve(
            collection_name=EPISODIC_COLLECTION, ids=[memory_id], with_payload=True
        )
        if not pts:
            return None
        p = pts[0].payload or {}
        return EpisodicMemoryItem(
            id=str(pts[0].id),
            session_id=str(p.get("session_id", "")),
            called_parent=str(p.get("called_parent", "mother")),
            caller_member_slug=str(p.get("caller_member_slug", "")),
            caller_member_name=str(p.get("caller_member_name", "")),
            timestamp=str(p.get("timestamp", "")),
            summary_th=str(p.get("summary_th", "")),
            child_mood=str(p.get("child_mood", "neutral")),
            follow_up_topic=str(p.get("follow_up_topic", "")),
            is_resolved=bool(p.get("is_resolved", False)),
        )

    async def delete_episodic_memory(self, memory_id: str) -> None:
        await self.ensure_collections()
        client = await self.get_client()
        await client.delete(collection_name=EPISODIC_COLLECTION, points_selector=[memory_id])

    async def ingest_markdown_document(
        self,
        *,
        embedder: BaseEmbeddingProvider,
        markdown_text: str,
        default_parent_owner: str = "shared",
        default_memory_type: str = "biography",
        default_target_member: str = "all",
    ) -> list[CoreMemoryItem]:
        """Parse markdown sections (## Heading + optional metadata comment) into Qdrant chunks."""
        sections = re.split(r"(?m)^##\s+", markdown_text.strip())
        created: list[CoreMemoryItem] = []

        for sec in sections:
            sec = sec.strip()
            if not sec or sec.startswith("# "):
                continue
            lines = sec.splitlines()
            title = lines[0].strip()
            body = "\n".join(lines[1:]).strip()
            if not body:
                continue

            meta = {
                "parent_owner": default_parent_owner,
                "memory_type": default_memory_type,
                "target_member": default_target_member,
                "emotion_tone": "warm",
                "occurred_year": "",
            }
            meta_match = _MD_META_RE.search(body)
            if meta_match:
                raw_kv = meta_match.group(1)
                for pair in raw_kv.split(","):
                    if "=" in pair:
                        k, v = pair.split("=", 1)
                        meta[k.strip()] = v.strip()
                body = _MD_META_RE.sub("", body).strip()

            if not body:
                continue

            item = await self.upsert_core_memory(
                embedder=embedder,
                title=title,
                content_th=body,
                parent_owner=meta["parent_owner"],
                memory_type=meta["memory_type"],
                target_member=meta["target_member"],
                emotion_tone=meta["emotion_tone"],
                occurred_year=meta["occurred_year"],
            )
            created.append(item)

        return created


memory_store = QdrantMemoryStore()
