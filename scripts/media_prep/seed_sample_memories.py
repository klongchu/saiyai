"""Seed sample family memories from data/sample_family_memories.md into Qdrant."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.provider_registry import provider_registry  # noqa: E402
from app.memory.qdrant_store import memory_store  # noqa: E402


async def main() -> None:
    md_path = ROOT / "data" / "sample_family_memories.md"
    text = md_path.read_text(encoding="utf-8")
    embedder = provider_registry.get_embedder()
    items = await memory_store.ingest_markdown_document(
        embedder=embedder,
        markdown_text=text,
    )
    print(f"Seeded {len(items)} core family memories into Qdrant ({memory_store.mode_label}).")


if __name__ == "__main__":
    asyncio.run(main())
