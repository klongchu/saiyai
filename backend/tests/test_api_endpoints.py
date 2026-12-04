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


@pytest.mark.asyncio
async def test_custom_relative_profile_and_nickname_editing(api_client) -> None:
    r_pin = await api_client.post("/api/v1/admin/verify-pin", json={"pin": "2468"})
    headers = {"X-Admin-Token": r_pin.json()["token"]}

    # 1. Edit ม๊า / ป๊า nicknames directly
    r_mom = await api_client.put(
        "/api/v1/profiles/mother",
        json={"nickname_th": "คุณแม่จ๋า", "self_pronoun": "หม่าม้า"},
        headers=headers,
    )
    assert r_mom.status_code == 200
    assert r_mom.json()["nickname_th"] == "คุณแม่จ๋า"
    assert r_mom.json()["self_pronoun"] == "หม่าม้า"

    r_dad = await api_client.put(
        "/api/v1/profiles/father",
        json={"nickname_th": "แด๊ดดี้", "self_pronoun": "แด๊ด"},
        headers=headers,
    )
    assert r_dad.status_code == 200
    assert r_dad.json()["nickname_th"] == "แด๊ดดี้"

    # 2. Add a custom relative (คุณยาย)
    r_rel = await api_client.post(
        "/api/v1/profiles",
        json={
            "display_name_th": "คุณยาย",
            "nickname_th": "ยาย",
            "self_pronoun": "ยาย",
            "child_pronoun": "หลาน",
            "greeting_th": "จ้าหลานรัก ยายรอคุยด้วยอยู่นะ",
        },
        headers=headers,
    )
    assert r_rel.status_code == 201
    rel_role = r_rel.json()["role"]
    assert rel_role == "maternal_grandma"
    assert r_rel.json()["display_name_th"] == "คุณยาย"

    # 3. Core memory & video call for custom relative work end-to-end
    r_mem = await api_client.post(
        "/api/v1/memories/core",
        json={
            "title": "ขนมไทยของยาย",
            "content_th": "คุณยายชอบทำขนมต้มให้หลานๆ กินวันอาทิตย์",
            "memory_type": "biography",
            "parent_owner": rel_role,
            "target_member": "all",
        },
        headers=headers,
    )
    assert r_mem.status_code == 200

    r_call = await api_client.post(
        "/api/v1/calls/start",
        json={"parent_role": rel_role, "call_mode": "voice", "member_slug": "cipher"},
    )
    assert r_call.status_code == 200
    assert r_call.json()["parent_profile"]["display_name_th"] == "คุณยาย"

    # 4. Core mother/father cannot be deleted, custom relative can be deleted
    r_del_mom = await api_client.delete("/api/v1/profiles/mother", headers=headers)
    assert r_del_mom.status_code == 400

    r_del_rel = await api_client.delete(f"/api/v1/profiles/{rel_role}", headers=headers)
    assert r_del_rel.status_code == 200
    assert r_del_rel.json()["role"] == rel_role


@pytest.mark.asyncio
async def test_profile_media_reset_and_system_reset(
    api_client: AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app import config as app_config

    monkeypatch.setattr(app_config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(app_config.settings, "media_storage_dir", str(tmp_path / "media"))

    r_ok = await api_client.post("/api/v1/admin/verify-pin", json={"pin": "2468"})
    assert r_ok.status_code == 200
    headers = {"X-Admin-Token": r_ok.json()["token"]}

    # 1. Upload voice for mother, then reset only voice media
    files = {"file": ("voice_ref.wav", b"RIFF\x24\x00\x00\x00WAVEfmt ", "audio/wav")}
    r_up = await api_client.post("/api/v1/profiles/mother/upload-voice", files=files, headers=headers)
    assert r_up.status_code == 200

    r_reset_voice = await api_client.post(
        "/api/v1/profiles/mother/reset-media",
        json={"target": "voice"},
        headers=headers,
    )
    assert r_reset_voice.status_code == 200
    assert r_reset_voice.json()["voice_ref_audio_local"] == ""
    assert not (tmp_path / "media" / "mother" / "voice_ref.wav").exists()

    # 2. Wrong confirmation text must be rejected
    r_bad_reset = await api_client.post(
        "/api/v1/engine/reset",
        json={"confirm_text": "nope"},
        headers=headers,
    )
    assert r_bad_reset.status_code == 400

    # 3. Create custom relative + memory + call session, then full reset with RESET
    r_rel = await api_client.post(
        "/api/v1/profiles",
        json={"display_name_th": "คุณปู่", "nickname_th": "ปู่"},
        headers=headers,
    )
    assert r_rel.status_code == 201
    r_call = await api_client.post(
        "/api/v1/calls/start",
        json={"parent_role": r_rel.json()["role"], "call_mode": "voice", "member_slug": "browser"},
    )
    assert r_call.status_code == 200

    r_reset = await api_client.post(
        "/api/v1/engine/reset",
        json={
            "confirm_text": "RESET",
            "reset_call_history": True,
            "reset_memories": True,
            "reseed_sample_memories": False,
            "reset_profiles_and_media": True,
            "reset_engine_config": True,
            "clear_api_keys": False,
        },
        headers=headers,
    )
    assert r_reset.status_code == 200
    scopes = set(r_reset.json()["reset_scopes"])
    assert {"call_history", "profiles_and_media", "engine_config", "memories_cleared"}.issubset(
        scopes
    )

    r_prof_after = await api_client.get("/api/v1/profiles")
    assert r_prof_after.status_code == 200
    assert {p["role"] for p in r_prof_after.json()} == {"father", "mother"}

    r_calls_after = await api_client.get("/api/v1/calls")
    assert r_calls_after.status_code == 200
    assert r_calls_after.json() == []


@pytest.mark.asyncio
async def test_simli_avatar_face_sync_and_session_token(
    api_client: AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx

    from app import config as app_config
    from app.core.provider_registry import provider_registry
    from app.providers.avatar_cloud import SimliAvatarProvider

    monkeypatch.setattr(app_config, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(app_config.settings, "media_storage_dir", str(tmp_path / "media"))
    monkeypatch.setattr(app_config.settings, "simli_api_key", "simli-test-key-123")
    provider_registry.update(avatar_provider="simli")

    captured_calls: list[tuple[str, str]] = []

    class _MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return False

        async def post(self, url: str, headers=None, params=None, files=None, json=None):
            captured_calls.append(("POST", url))
            req = httpx.Request("POST", url)
            assert headers and headers.get("x-simli-api-key") == "simli-test-key-123"
            if url.endswith("/faces/trinity"):
                assert files and "image" in files
                return httpx.Response(
                    200,
                    json={
                        "message": "queued",
                        "face_id": "face-simli-father-001",
                        "dispatch_after": 1700000000,
                        "warnings": [],
                    },
                    request=req,
                )
            if url.endswith("/compose/token"):
                assert json and json.get("faceId") == "face-simli-father-001"
                return httpx.Response(
                    200,
                    json={"session_token": "tok-simli-live-999", "warnings": []},
                    request=req,
                )
            return httpx.Response(404, json={"detail": "unknown"}, request=req)

        async def get(self, url: str, headers=None, params=None):
            captured_calls.append(("GET", url))
            req = httpx.Request("GET", url)
            if url.endswith("/faces"):
                return httpx.Response(
                    200,
                    json=[{"id": "face-simli-father-001", "name": "saiyai_father"}],
                    request=req,
                )
            if url.endswith("/faces/trinity/generation_status"):
                return httpx.Response(
                    200,
                    json={"status": "completed", "face_id": "face-simli-father-001"},
                    request=req,
                )
            return httpx.Response(404, json={"detail": "unknown"}, request=req)

    monkeypatch.setattr(httpx, "AsyncClient", _MockAsyncClient)

    r_ok = await api_client.post("/api/v1/admin/verify-pin", json={"pin": "2468"})
    assert r_ok.status_code == 200
    headers = {"X-Admin-Token": r_ok.json()["token"]}

    # Upload portrait manually to simulate pre-existing portrait without Simli ID
    father_media = tmp_path / "media" / "father"
    father_media.mkdir(parents=True, exist_ok=True)
    (father_media / "portrait.jpg").write_bytes(b"\xff\xd8\xff\xe0fake-jpeg-bytes")

    r_sync = await api_client.post(
        "/api/v1/profiles/father/simli-sync",
        json={"force_regenerate": True},
        headers=headers,
    )
    assert r_sync.status_code == 200
    body = r_sync.json()
    assert body["face_id"] == "face-simli-father-001"
    assert body["ready"] is True

    # Start video call -> receives simli_session_token
    r_call = await api_client.post(
        "/api/v1/calls/start",
        json={"parent_role": "father", "call_mode": "video", "member_slug": "browser"},
    )
    assert r_call.status_code == 200
    call_body = r_call.json()
    assert call_body["simli_face_id"] == "face-simli-father-001"
    assert call_body["simli_session_token"] == "tok-simli-live-999"
    assert call_body["simli_status"] == "ready"

    # Direct provider check
    simli = SimliAvatarProvider()
    health = await simli.health_check()
    assert health.status == "online"
    assert ("POST", "https://api.simli.ai/faces/trinity") in captured_calls
    assert ("POST", "https://api.simli.ai/compose/token") in captured_calls
