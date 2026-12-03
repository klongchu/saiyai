from __future__ import annotations

from fastapi import APIRouter

from app.api import (
    routes_calls,
    routes_engine,
    routes_health,
    routes_members,
    routes_memories,
    routes_obsidian,
    routes_profiles,
)

api_router = APIRouter()
api_router.include_router(routes_health.router)
api_router.include_router(routes_engine.router)
api_router.include_router(routes_profiles.router)
api_router.include_router(routes_members.router)
api_router.include_router(routes_memories.router)
api_router.include_router(routes_obsidian.router)
api_router.include_router(routes_calls.router)
