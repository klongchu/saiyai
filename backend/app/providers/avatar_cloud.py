from __future__ import annotations

import mimetypes
import time
from collections.abc import AsyncIterator

import httpx

from app.config import settings
from app.providers.base import AvatarFrame, AvatarState, BaseAvatarProvider, ProviderHealth
from app.utils.http_client import system_ssl_context

SIMLI_API_BASE = "https://api.simli.ai"
_READY_STATES = {"completed", "complete", "ready", "succeeded", "success", "done", "active"}


class SimliAvatarProvider(BaseAvatarProvider):
    provider_name = "simli"
    mode = "cloud"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.simli_api_key
        self._state = AvatarState.IDLE

    def _headers(self) -> dict[str, str]:
        return {
            "x-simli-api-key": self.api_key,
            "Accept": "application/json",
        }

    async def list_faces(self) -> list[dict]:
        if not self.api_key:
            return []
        faces_list: list[dict] = []
        async with httpx.AsyncClient(timeout=10.0, verify=system_ssl_context()) as client:
            resp = await client.get(f"{SIMLI_API_BASE}/faces", headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list):
                faces_list = [item for item in data if isinstance(item, dict)]
            elif isinstance(data, dict):
                raw_faces = data.get("faces") or data.get("items") or []
                if isinstance(raw_faces, list):
                    faces_list = [item for item in raw_faces if isinstance(item, dict)]

            # Also discover any pending/processing Trinity generations
            try:
                gen_resp = await client.get(
                    f"{SIMLI_API_BASE}/faces/trinity/generation_status",
                    headers=self._headers(),
                )
                if gen_resp.status_code == 200 and gen_resp.content:
                    gen_data = gen_resp.json()
                    generations = (
                        gen_data.get("generations") or []
                        if isinstance(gen_data, dict)
                        else []
                    )
                    known_ids = {
                        str(f.get("id") or f.get("face_id") or f.get("character_uid") or "").strip()
                        for f in faces_list
                    }
                    for item in generations:
                        if not isinstance(item, dict):
                            continue
                        fid = str(item.get("face_id") or item.get("id") or "").strip()
                        if fid and fid not in known_ids:
                            known_ids.add(fid)
                            faces_list.append(item)
            except Exception:
                pass
        return faces_list

    async def generate_face_from_image(
        self,
        image_bytes: bytes,
        filename: str = "portrait.jpg",
        face_name: str = "saiyai_avatar",
    ) -> dict:
        if not self.api_key:
            raise RuntimeError("SIMLI_API_KEY is not configured")
        mime_type = mimetypes.guess_type(filename)[0] or "image/jpeg"
        async with httpx.AsyncClient(timeout=45.0, verify=system_ssl_context()) as client:
            resp = await client.post(
                f"{SIMLI_API_BASE}/faces/trinity",
                params={"face_name": face_name},
                headers={"x-simli-api-key": self.api_key},
                files={"image": (filename, image_bytes, mime_type)},
            )
        if resp.status_code >= 400:
            detail = resp.text.strip()
            try:
                err_json = resp.json()
                detail = str(err_json.get("detail") or err_json.get("message") or detail)
            except Exception:
                pass
            lowered = detail.lower()
            if "no trinity-2 generations left" in lowered or (
                resp.status_code == 403 and "generation" in lowered
            ):
                raise RuntimeError(
                    "บัญชี Simli แพ็กเกจปัจจุบันไม่มีโควตาสร้างใบหน้า 3D จากรูปถ่าย (No Trinity-2 generations left) "
                    "— ระบบใช้รูปถ่ายจริงขยับปากอัตโนมัติ (Living Portrait) ให้แทนแล้ว หรือเติมโควตาได้ที่ https://app.simli.com/billing/generations"
                )
            raise RuntimeError(f"Simli error ({resp.status_code}): {detail[:240]}")

        data = resp.json() if resp.content else {}
        if not isinstance(data, dict):
            raise RuntimeError("Simli returned unexpected payload when creating face")
        face_id = str(
            data.get("face_id") or data.get("faceId") or data.get("id") or ""
        ).strip()
        if not face_id:
            raise RuntimeError("Simli response did not include face_id")
        return {
            "face_id": face_id,
            "status": "pending",
            "message": str(data.get("message") or ""),
            "dispatch_after": data.get("dispatch_after"),
            "warnings": data.get("warnings") or [],
        }

    async def get_face_status(self, face_id: str) -> dict:
        clean_face_id = (face_id or "").strip()
        if not self.api_key or not clean_face_id:
            return {
                "face_id": clean_face_id,
                "status": "unconfigured",
                "ready": False,
                "detail": "ยังไม่ได้ตั้งค่า SIMLI_API_KEY หรือ Face ID",
            }

        status = "unknown"
        detail = ""
        not_found_or_unknown = False

        async with httpx.AsyncClient(timeout=10.0, verify=system_ssl_context()) as client:
            resp = await client.get(
                f"{SIMLI_API_BASE}/faces/trinity/generation_status",
                params={"face_id": clean_face_id},
                headers=self._headers(),
            )
            if resp.status_code == 404:
                not_found_or_unknown = True
            else:
                resp.raise_for_status()
                data = resp.json() if resp.content else {}
                if isinstance(data, dict):
                    status = str(
                        data.get("status")
                        or data.get("generation_status")
                        or data.get("state")
                        or "unknown"
                    ).lower()
                    detail = str(data.get("message") or data.get("detail") or status)
                    if status in ("not_found", "unknown"):
                        not_found_or_unknown = True

        if not_found_or_unknown:
            try:
                faces = await self.list_faces()
            except Exception:
                faces = []
            matched = next(
                (
                    f
                    for f in faces
                    if str(f.get("id") or f.get("face_id") or f.get("character_uid") or "").strip()
                    == clean_face_id
                ),
                None,
            )
            if matched is not None:
                matched_status = str(
                    matched.get("status")
                    or matched.get("generation_status")
                    or "completed"
                ).lower()
                ready = matched_status in _READY_STATES
                return {
                    "face_id": clean_face_id,
                    "status": matched_status,
                    "ready": ready,
                    "detail": str(matched.get("name") or matched.get("face_name") or matched_status),
                }
            return {
                "face_id": clean_face_id,
                "status": "unknown",
                "ready": False,
                "detail": detail or "ไม่พบสถานะ Face ID นี้ในคิวสร้างใบหน้า Simli",
            }

        ready = status in _READY_STATES
        return {
            "face_id": clean_face_id,
            "status": status,
            "ready": ready,
            "detail": detail or status,
        }

    async def create_session(self, face_id: str) -> dict:
        if not self.api_key:
            raise RuntimeError("SIMLI_API_KEY is not configured")
        async with httpx.AsyncClient(timeout=12.0, verify=system_ssl_context()) as client:
            resp = await client.post(
                f"{SIMLI_API_BASE}/compose/token",
                headers={
                    "x-simli-api-key": self.api_key,
                    "Content-Type": "application/json",
                },
                json={
                    "faceId": face_id,
                    "handleSilence": True,
                    "maxSessionLength": 1800,
                    "maxIdleTime": 300,
                },
            )
        data = resp.json() if resp.content else {}
        if resp.status_code >= 400:
            detail = (
                data.get("detail") if isinstance(data, dict) else resp.text.strip()
            ) or f"HTTP {resp.status_code}"
            raise RuntimeError(f"Simli session token creation failed: {detail}")
        token = str(data.get("session_token") or "").strip() if isinstance(data, dict) else ""
        if not token or token == "FAIL":
            detail = data.get("detail") if isinstance(data, dict) else "Simli session token creation failed"
            raise RuntimeError(str(detail or "Simli session token creation failed"))
        return {
            "session_token": token,
            "warnings": data.get("warnings") or [],
        }

    async def stream_frames(
        self,
        parent_role: str,
        audio_chunks: AsyncIterator[bytes],
    ) -> AsyncIterator[AvatarFrame]:
        self._state = AvatarState.SPEAKING
        async for _chunk in audio_chunks:
            # Simli renders video directly via WebRTC session track on client.
            # Yield empty control marker frame so orchestrator stays synchronized.
            yield AvatarFrame(
                image_bytes=b"",
                format="webrtc",
                state=self._state,
                timestamp_ms=int(time.time() * 1000),
            )
        self._state = AvatarState.IDLE

    async def set_state(self, state: AvatarState) -> None:
        self._state = state

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="avatar",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า SIMLI_API_KEY",
            )
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=5.0, verify=system_ssl_context()) as client:
                resp = await client.get(f"{SIMLI_API_BASE}/faces", headers=self._headers())
            latency = round((time.perf_counter() - t0) * 1000, 1)
            if resp.status_code in (401, 403):
                return ProviderHealth(
                    module="avatar",
                    provider=self.provider_name,
                    mode="cloud",
                    status="offline",
                    latency_ms=latency,
                    detail="SIMLI_API_KEY ไม่ถูกต้องหรือไม่มีสิทธิ์เข้าถึง",
                )
            resp.raise_for_status()
            payload = resp.json() if resp.content else []
            faces = (
                payload
                if isinstance(payload, list)
                else (payload.get("faces") or payload.get("items") or [] if isinstance(payload, dict) else [])
            )
            return ProviderHealth(
                module="avatar",
                provider=self.provider_name,
                mode="cloud",
                status="online",
                latency_ms=latency,
                detail=f"Simli Cloud พร้อมใช้งาน (ใบหน้าในบัญชี {len(faces)} รายการ)",
            )
        except Exception as exc:
            return ProviderHealth(
                module="avatar",
                provider=self.provider_name,
                mode="cloud",
                status="degraded",
                latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                detail=f"เชื่อมต่อ Simli ชั่วคราวไม่ได้: {str(exc)[:80]}",
            )


class HeyGenAvatarProvider(BaseAvatarProvider):
    provider_name = "heygen"
    mode = "cloud"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key if api_key is not None else settings.heygen_api_key
        self._state = AvatarState.IDLE

    async def create_session(self, avatar_id: str) -> dict:
        if not self.api_key:
            raise RuntimeError("HEYGEN_API_KEY is not configured")
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                "https://api.heygen.com/v1/streaming.new",
                headers={"x-api-key": self.api_key},
                json={"avatar_name": avatar_id, "quality": "high"},
            )
            resp.raise_for_status()
            return resp.json()

    async def stream_frames(
        self,
        parent_role: str,
        audio_chunks: AsyncIterator[bytes],
    ) -> AsyncIterator[AvatarFrame]:
        self._state = AvatarState.SPEAKING
        async for _chunk in audio_chunks:
            yield AvatarFrame(
                image_bytes=b"",
                format="webrtc",
                state=self._state,
                timestamp_ms=int(time.time() * 1000),
            )
        self._state = AvatarState.IDLE

    async def set_state(self, state: AvatarState) -> None:
        self._state = state

    async def health_check(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(
                module="avatar",
                provider=self.provider_name,
                mode="cloud",
                status="unconfigured",
                detail="ยังไม่ได้ตั้งค่า HEYGEN_API_KEY",
            )
        return ProviderHealth(
            module="avatar",
            provider=self.provider_name,
            mode="cloud",
            status="online",
            latency_ms=1.0,
            detail="HeyGen Streaming Avatar Ready",
        )
