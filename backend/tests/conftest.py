from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.provider_registry import ProviderRegistry, RuntimeEngineState
from app.db.session import ensure_seed_data, get_db
from app.main import app
from app.memory.qdrant_store import QdrantMemoryStore
from app.models.domain import Base


@pytest.fixture
async def test_db_factory() -> AsyncGenerator[async_sessionmaker[AsyncSession], None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as db:
        await ensure_seed_data(db)
    yield factory
    await engine.dispose()


@pytest.fixture
def memory_qdrant() -> QdrantMemoryStore:
    return QdrantMemoryStore(in_memory=True)


@pytest.fixture
def test_registry() -> ProviderRegistry:
    return ProviderRegistry(RuntimeEngineState())


@pytest.fixture
async def api_client(
    test_db_factory: async_sessionmaker[AsyncSession],
    memory_qdrant: QdrantMemoryStore,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncGenerator[AsyncClient, None]:
    from app.api import routes_calls, routes_engine, routes_health, routes_memories, routes_obsidian

    monkeypatch.setattr(routes_memories, "memory_store", memory_qdrant)
    monkeypatch.setattr(routes_obsidian, "memory_store", memory_qdrant)
    monkeypatch.setattr(routes_engine, "memory_store", memory_qdrant)
    monkeypatch.setattr(routes_health, "memory_store", memory_qdrant)
    monkeypatch.setattr(routes_calls, "memory_store", memory_qdrant)
    monkeypatch.setattr(routes_calls, "AsyncSessionLocal", test_db_factory)

    async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with test_db_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()
