from __future__ import annotations

from pathlib import Path

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_profiles_admin_memories_and_call_lifecycle(
    api_client: AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import config as app_config

    monkeypatch.setattr(app_config, "PROJECT_ROOT", tmp_path)
    # 1. Health
    r = await api_client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    # 2. Profiles & 3 default children seeded (เบราว์เซอร์, เซิฟเวอร์, ไซเฟอร์)
    r_prof = await api_client.get("/api/v1/profiles")
    assert r_prof.status_code == 200
    roles = {p["role"] for p in r_prof.json()}
    assert roles == {"father", "mother"}

    r_mem_list = await api_client.get("/api/v1/members")
    assert r_mem_list.status_code == 200
    names = [m["display_name_th"] for m in r_mem_list.json()]
    assert names == ["เบราว์เซอร์", "เซิฟเวอร์", "ไซเฟอร์"]

    # 3. Admin PIN auth
    r_bad = await api_client.post("/api/v1/admin/verify-pin", json={"pin": "0000"})
    assert r_bad.status_code == 401
    r_ok = await api_client.post("/api/v1/admin/verify-pin", json={"pin": "2468"})
    assert r_ok.status_code == 200
    headers = {"X-Admin-Token": r_ok.json()["token"]}

    # 4. Engine preset toggle
    r_local = await api_client.post("/api/v1/engine/preset/local", headers=headers)
    assert r_local.status_code == 200
    assert r_local.json()["app_mode"] == "local"
    assert r_local.json()["llm_provider"] == "ollama"

    # Switch back to cloud
    r_cloud = await api_client.post("/api/v1/engine/preset/cloud", headers=headers)
    assert r_cloud.status_code == 200
    assert r_cloud.json()["app_mode"] == "cloud"

    # 4b. In-app API secrets status & update
    r_sec = await api_client.put(
        "/api/v1/engine/secrets",
        headers=headers,
        json={"openrouter_api_key": "sk-or-v1-test-1234567890"},
    )
    assert r_sec.status_code == 200
    items_map = {item["key"]: item for item in r_sec.json()["items"]}
    assert items_map["openrouter_api_key"]["configured"] is True
    assert items_map["openrouter_api_key"]["preview"].startswith("sk-or")

    # 5. Core memory CRUD
    r_mem = await api_client.post(
        "/api/v1/memories/core",
        headers=headers,
        json={
            "title": "อาหารโปรด",
            "content_th": "ข้าวปุ้นชอบกินข้าวไข่เจียวหมูสับฝีมือแม่",
            "memory_type": "biography",
            "parent_owner": "mother",
        },
    )
    assert r_mem.status_code == 200
    mem_id = r_mem.json()["id"]

    r_list = await api_client.get("/api/v1/memories/core?parent_owner=mother")
    assert r_list.status_code == 200
    assert any(m["id"] == mem_id for m in r_list.json())

    # 6. Call start (video & voice with specific child slug) & end
    r_call = await api_client.post(
        "/api/v1/calls/start",
        json={"parent_role": "mother", "member_slug": "cipher"},
    )
    assert r_call.status_code == 200
    assert r_call.json()["call_mode"] == "video"
    assert r_call.json()["caller_member"]["display_name_th"] == "ไซเฟอร์"
    session_id = r_call.json()["session_id"]

    r_voice = await api_client.post(
        "/api/v1/calls/start",
        json={"parent_role": "father", "call_mode": "voice", "member_slug": "server"},
    )
    assert r_voice.status_code == 200
    assert r_voice.json()["call_mode"] == "voice"
    assert r_voice.json()["caller_member"]["display_name_th"] == "เซิฟเวอร์"

    r_end = await api_client.post(f"/api/v1/calls/{session_id}/end")
    assert r_end.status_code == 200
    assert r_end.json()["consolidation_scheduled"] is True

    # 7. Call History & Detail endpoints
    r_hist = await api_client.get("/api/v1/calls?member_slug=cipher")
    assert r_hist.status_code == 200
    items = r_hist.json()
    assert len(items) == 1
    assert items[0]["caller_member_name"] == "ไซเฟอร์"
    assert items[0]["call_mode"] == "video"

    r_detail = await api_client.get(f"/api/v1/calls/{session_id}")
    assert r_detail.status_code == 200
    assert r_detail.json()["id"] == session_id
    assert isinstance(r_detail.json()["turns"], list)

    r_del = await api_client.delete(f"/api/v1/calls/{session_id}", headers=headers)
    assert r_del.status_code == 200
