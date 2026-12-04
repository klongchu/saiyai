from __future__ import annotations

import base64
import json
import mimetypes
import re
import shutil
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.provider_registry import provider_registry
from app.core.security import require_admin
from app.db.session import get_db
from app.models.domain import ParentProfile
from app.providers.avatar_cloud import SimliAvatarProvider
from app.providers.base import VoiceConfig
from app.schemas.api import (
    ParentProfileCreateRequest,
    ParentProfileResponse,
    ParentProfileUpdateRequest,
    ProfileMediaResetRequest,
    SimliFaceStatusResponse,
    SimliFaceSyncRequest,
    TestTtsRequest,
)
from app.utils.http_client import system_ssl_context

router = APIRouter(prefix="/profiles", tags=["Parent Profiles"])

_ROLE_PATTERN = re.compile(r"^[a-z0-9_-]{1,60}$")
_THAI_ROLE_HINTS: tuple[tuple[str, str], ...] = (
    ("อากง", "paternal_grandpa"),
    ("ปู่", "paternal_grandpa"),
    ("อาม่า", "paternal_grandma"),
    ("ย่า", "paternal_grandma"),
    ("ตา", "maternal_grandpa"),
    ("ยาย", "maternal_grandma"),
    ("ลุง", "uncle"),
    ("ป้า", "aunt"),
    ("น้า", "na"),
    ("อา", "ah"),
)


def _validate_role_param(role: str) -> str:
    clean = (role or "").strip().lower()
    if not _ROLE_PATTERN.fullmatch(clean):
        raise HTTPException(status_code=400, detail="รูปแบบรหัส role ไม่ถูกต้อง")
    return clean


def _normalize_role(raw: str | None, display_name_th: str) -> str:
    candidate = re.sub(r"[^a-z0-9_-]+", "_", (raw or "").strip().lower()).strip("_-")
    if candidate:
        return candidate[:60]
    name = (display_name_th or "").strip()
    for kw, mapped in _THAI_ROLE_HINTS:
        if kw in name:
            return mapped
    ascii_name = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    if ascii_name:
        return ascii_name[:60]
    return f"relative_{uuid.uuid4().hex[:6]}"


def _media_dir(role: str) -> Path:
    safe_role = _validate_role_param(role)
    base = settings.resolved_media_storage_dir / safe_role
    base.mkdir(parents=True, exist_ok=True)
    return base


def _profile_sort_key(row: ParentProfile) -> tuple[int, str]:
    if row.role == "mother":
        return (0, "")
    if row.role == "father":
        return (1, "")
    ts = row.created_at.isoformat() if row.created_at else ""
    return (2, ts)


@router.get("", response_model=list[ParentProfileResponse])
async def list_profiles(db: AsyncSession = Depends(get_db)) -> list[ParentProfileResponse]:
    rows = list((await db.scalars(select(ParentProfile))).all())
    rows.sort(key=_profile_sort_key)
    return [ParentProfileResponse.model_validate(r) for r in rows]


@router.post(
    "",
    response_model=ParentProfileResponse,
    status_code=201,
    dependencies=[Depends(require_admin)],
)
async def create_profile(
    body: ParentProfileCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> ParentProfileResponse:
    base_role = _normalize_role(body.role, body.display_name_th)
    role_slug = base_role
    suffix = 2
    while await db.scalar(select(ParentProfile).where(ParentProfile.role == role_slug)) is not None:
        role_slug = f"{base_role[:50]}_{suffix}"
        suffix += 1

    self_pronoun = (body.self_pronoun or body.nickname_th or body.display_name_th).strip()
    personality = body.personality_prompt.strip() or (
        f"คุณคือ{body.display_name_th} ({body.nickname_th or self_pronoun}) ที่ใจดี อบอุ่น รักและเอ็นดู"
        f"{body.child_pronoun or 'หลาน'}มาก พูดคุยภาษาไทยอย่างอ่อนโยนเป็นธรรมชาติ"
    )
    row = ParentProfile(
        role=role_slug,
        display_name_th=body.display_name_th.strip(),
        nickname_th=body.nickname_th.strip(),
        child_name=body.child_name.strip() or "เบราว์เซอร์, เซิฟเวอร์ และ ไซเฟอร์",
        self_pronoun=self_pronoun,
        child_pronoun=body.child_pronoun.strip() or "หลาน",
        personality_prompt=personality,
        catchphrases=body.catchphrases,
        greeting_th=body.greeting_th.strip() or "สวัสดีนะหลาน คิดถึงจังเลย วันนี้เป็นยังไงบ้าง",
        voice_clone_id_cloud=body.voice_clone_id_cloud.strip(),
        voice_ref_text_local=body.voice_ref_text_local.strip(),
        voice_speed=body.voice_speed,
        avatar_id_cloud=body.avatar_id_cloud.strip(),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return ParentProfileResponse.model_validate(row)


@router.get("/{role}", response_model=ParentProfileResponse)
async def get_profile(
    role: str,
    db: AsyncSession = Depends(get_db),
) -> ParentProfileResponse:
    clean_role = _validate_role_param(role)
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครองหรือญาติ")
    return ParentProfileResponse.model_validate(row)


@router.put(
    "/{role}",
    response_model=ParentProfileResponse,
    dependencies=[Depends(require_admin)],
)
async def update_profile(
    role: str,
    body: ParentProfileUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> ParentProfileResponse:
    clean_role = _validate_role_param(role)
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครองหรือญาติ")

    for k, v in body.model_dump(exclude_none=True).items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    return ParentProfileResponse.model_validate(row)


@router.delete("/{role}", dependencies=[Depends(require_admin)])
async def delete_profile(
    role: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    clean_role = _validate_role_param(role)
    if clean_role in ("father", "mother"):
        raise HTTPException(status_code=400, detail="ไม่สามารถลบโปรไฟล์หลักของคุณพ่อหรือคุณแม่ได้")
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ญาติที่ต้องการลบ")
    await db.delete(row)
    await db.commit()
    return {"status": "deleted", "role": clean_role}


@router.post("/{role}/upload-voice", dependencies=[Depends(require_admin)])
async def upload_voice_reference(
    role: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    clean_role = _validate_role_param(role)
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครองหรือญาติ")

    ext = Path(file.filename or "ref.wav").suffix or ".wav"
    dest = _media_dir(clean_role) / f"voice_ref{ext}"
    content = await file.read()
    dest.write_bytes(content)

    row.voice_ref_audio_local = str(dest)
    await db.commit()
    return {
        "status": "uploaded",
        "path": str(dest),
        "voice_ref_url": f"/media/{clean_role}/voice_ref{ext}",
        "size_bytes": len(content),
    }


@router.post("/{role}/upload-video", dependencies=[Depends(require_admin)])
async def upload_idle_video(
    role: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    clean_role = _validate_role_param(role)
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครองหรือญาติ")

    ext = Path(file.filename or "idle.mp4").suffix or ".mp4"
    dest = _media_dir(clean_role) / f"idle_loop{ext}"
    content = await file.read()
    dest.write_bytes(content)

    public_url = f"/media/{clean_role}/idle_loop{ext}"
    row.idle_video_url = public_url
    row.avatar_source_local = str(dest)
    await db.commit()
    return {"status": "uploaded", "idle_video_url": public_url, "size_bytes": len(content)}


@router.post("/{role}/upload-portrait", dependencies=[Depends(require_admin)])
async def upload_portrait(
    role: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    clean_role = _validate_role_param(role)
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครองหรือญาติ")

    ext = Path(file.filename or "portrait.jpg").suffix or ".jpg"
    dest = _media_dir(clean_role) / f"portrait{ext}"
    content = await file.read()
    dest.write_bytes(content)
    (_media_dir(clean_role) / "face_landmarks.json").unlink(missing_ok=True)

    public_url = f"/media/{clean_role}/portrait{ext}"
    row.portrait_url = public_url

    simli_face_id = ""
    simli_status = ""
    simli_message = ""
    simli_error = ""
    if settings.simli_api_key and (
        provider_registry.state.avatar_provider == "simli" or bool(row.avatar_id_cloud)
    ):
        try:
            simli = SimliAvatarProvider()
            gen = await simli.generate_face_from_image(
                content,
                filename=file.filename or f"portrait{ext}",
                face_name=f"saiyai_{clean_role}",
            )
            row.avatar_id_cloud = gen["face_id"]
            simli_face_id = gen["face_id"]
            simli_status = str(gen.get("status") or "pending")
            simli_message = str(gen.get("message") or "")
        except Exception as exc:
            simli_error = str(exc)

    await db.commit()
    res_payload: dict[str, object] = {
        "status": "uploaded",
        "portrait_url": public_url,
        "size_bytes": len(content),
    }
    if simli_face_id:
        res_payload["simli_face_id"] = simli_face_id
        res_payload["simli_status"] = simli_status
        res_payload["simli_message"] = simli_message
    if simli_error:
        res_payload["simli_error"] = simli_error
    return res_payload


@router.post(
    "/{role}/reset-media",
    response_model=ParentProfileResponse,
    dependencies=[Depends(require_admin)],
)
async def reset_profile_media(
    role: str,
    body: ProfileMediaResetRequest,
    db: AsyncSession = Depends(get_db),
) -> ParentProfileResponse:
    clean_role = _validate_role_param(role)
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครองหรือญาติ")

    role_dir = settings.resolved_media_storage_dir / clean_role
    if body.target == "voice":
        if role_dir.is_dir():
            for f in role_dir.glob("voice_ref*"):
                f.unlink(missing_ok=True)
        row.voice_ref_audio_local = ""
        row.voice_ref_text_local = ""
        row.voice_clone_id_cloud = ""
    else:
        if role_dir.is_dir():
            shutil.rmtree(role_dir, ignore_errors=True)
        row.voice_ref_audio_local = ""
        row.voice_ref_text_local = ""
        row.voice_clone_id_cloud = ""
        row.portrait_url = ""
        row.idle_video_url = ""
        row.avatar_source_local = ""
        row.avatar_id_cloud = ""

    await db.commit()
    await db.refresh(row)
    return ParentProfileResponse.model_validate(row)


@router.post("/{role}/test-tts", dependencies=[Depends(require_admin)])
async def test_tts_preview(
    role: str,
    body: TestTtsRequest,
    db: AsyncSession = Depends(get_db),
) -> Response:
    clean_role = _validate_role_param(role)
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครองหรือญาติ")

    voice_cfg = VoiceConfig(
        parent_role=clean_role,
        voice_clone_id_cloud=row.voice_clone_id_cloud,
        voice_ref_audio_local=row.voice_ref_audio_local,
        voice_ref_text_local=row.voice_ref_text_local,
        speed=row.voice_speed,
    )
    chunks: list[bytes] = []
    try:
        async for chunk in provider_registry.stream_tts_with_fallback(body.text, voice_cfg):
            chunks.append(chunk)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"TTS Provider ยังไม่พร้อมใช้งาน ({exc})",
        ) from exc

    return Response(content=b"".join(chunks), media_type="audio/pcm")


_DEFAULT_LANDMARKS: dict[str, float | bool] = {
    "detected": False,
    "fx": 0.34,
    "fy": 0.22,
    "fw": 0.32,
    "fh": 0.38,
}


def _sanitize_landmarks(raw: dict) -> dict[str, float | bool] | None:
    try:
        fx = max(0.0, min(0.9, float(raw["fx"])))
        fy = max(0.0, min(0.9, float(raw["fy"])))
        fw = max(0.08, min(0.95, float(raw["fw"])))
        fh = max(0.08, min(0.95, float(raw["fh"])))
    except (KeyError, TypeError, ValueError):
        return None
    return {
        "detected": bool(raw.get("detected", True)),
        "fx": round(fx, 4),
        "fy": round(fy, 4),
        "fw": round(fw, 4),
        "fh": round(fh, 4),
    }


async def _detect_face_landmarks_cloud(portrait_path: Path) -> dict[str, float | bool] | None:
    if not settings.openrouter_api_key:
        return None
    mime_type = mimetypes.guess_type(portrait_path.name)[0] or "image/jpeg"
    b64 = base64.b64encode(portrait_path.read_bytes()).decode("ascii")
    payload = {
        "model": settings.openrouter_model,
        "temperature": 0.0,
        "max_tokens": 150,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Locate the primary human face in the portrait image. "
                    "Return JSON only with keys detected (boolean), fx, fy, fw, fh "
                    "(normalized 0..1 coordinates for top-left corner and size of the face box "
                    "from forehead to chin and cheek to cheek)."
                ),
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "Return {\"detected\": true, \"fx\": ..., \"fy\": ..., \"fw\": ..., \"fh\": ...}.",
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                    },
                ],
            },
        ],
    }
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": settings.openrouter_site_url,
        "X-Title": settings.openrouter_app_name,
    }
    url = f"{settings.openrouter_base_url.rstrip('/')}/chat/completions"
    async with httpx.AsyncClient(timeout=12.0, verify=system_ssl_context()) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code == 400 and "response_format" in resp.text.lower():
            payload.pop("response_format", None)
            resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    content = str((data.get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()
    if not content:
        return None
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{[^{}]+\}", content)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
    return _sanitize_landmarks(parsed) if isinstance(parsed, dict) else None


@router.get("/{role}/face-landmarks")
async def get_face_landmarks(role: str) -> dict[str, float | bool]:
    clean_role = _validate_role_param(role)
    portrait_path = _find_local_portrait_file(clean_role)
    if portrait_path is None and provider_registry.state.app_mode == "cloud":
        return dict(_DEFAULT_LANDMARKS)

    cache_path = _media_dir(clean_role) / "face_landmarks.json"
    portrait_mtime = portrait_path.stat().st_mtime if portrait_path else None
    if portrait_path is not None and cache_path.is_file():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if (
                isinstance(cached, dict)
                and cached.get("source") == portrait_path.name
                and cached.get("mtime") == portrait_mtime
            ):
                sanitized = _sanitize_landmarks(cached)
                if sanitized is not None:
                    return sanitized
        except Exception:
            pass

    if provider_registry.state.app_mode != "cloud":
        avatar_url = f"{settings.local_avatar_url.rstrip('/')}/landmarks/{clean_role}"
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                resp = await client.get(avatar_url)
                if resp.status_code == 200:
                    payload = resp.json()
                    sanitized = _sanitize_landmarks(payload) if isinstance(payload, dict) else None
                    if sanitized is not None and (sanitized["detected"] or portrait_path is None):
                        if portrait_path is not None:
                            cache_path.write_text(
                                json.dumps(
                                    {
                                        **sanitized,
                                        "source": portrait_path.name,
                                        "mtime": portrait_mtime,
                                    }
                                ),
                                encoding="utf-8",
                            )
                        return sanitized
        except Exception:
            pass

    if portrait_path is not None:
        try:
            cloud_lm = await _detect_face_landmarks_cloud(portrait_path)
            if cloud_lm is not None:
                cache_path.write_text(
                    json.dumps(
                        {
                            **cloud_lm,
                            "source": portrait_path.name,
                            "mtime": portrait_mtime,
                        }
                    ),
                    encoding="utf-8",
                )
                return cloud_lm
        except Exception:
            pass

    return dict(_DEFAULT_LANDMARKS)


def _find_local_portrait_file(role: str) -> Path | None:
    role_dir = _media_dir(role)
    for name in ("portrait.jpg", "portrait.jpeg", "portrait.png", "portrait.webp"):
        candidate = role_dir / name
        if candidate.is_file():
            return candidate
    for candidate in sorted(role_dir.glob("portrait.*")):
        if candidate.is_file():
            return candidate
    return None


@router.get(
    "/{role}/simli-status",
    response_model=SimliFaceStatusResponse,
    dependencies=[Depends(require_admin)],
)
async def get_profile_simli_status(
    role: str,
    db: AsyncSession = Depends(get_db),
) -> SimliFaceStatusResponse:
    clean_role = _validate_role_param(role)
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครองหรือญาติ")

    has_portrait = _find_local_portrait_file(clean_role) is not None or bool(row.portrait_url)
    if not settings.simli_api_key:
        return SimliFaceStatusResponse(
            api_key_configured=False,
            has_portrait=has_portrait,
            face_id=row.avatar_id_cloud,
            status="unconfigured",
            ready=False,
            detail="ยังไม่ได้ตั้งค่า SIMLI_API_KEY",
        )

    provider = SimliAvatarProvider()
    try:
        account_faces = await provider.list_faces()
    except Exception:
        account_faces = []

    if not row.avatar_id_cloud:
        return SimliFaceStatusResponse(
            api_key_configured=True,
            has_portrait=has_portrait,
            face_id="",
            status="not_synced",
            ready=False,
            detail=(
                "กำลังใช้รูปถ่ายจริงขยับปากอัตโนมัติ (Living Portrait) "
                "— หากมีโควตา Simli Trinity-2 สามารถกดส่งรูปขึ้นสร้าง 3D WebRTC ได้"
                if has_portrait
                else "กรุณาอัปโหลดรูปหน้าตรงก่อน"
            ),
            account_faces=account_faces,
        )

    try:
        st = await provider.get_face_status(row.avatar_id_cloud)
    except Exception as exc:
        return SimliFaceStatusResponse(
            api_key_configured=True,
            has_portrait=has_portrait,
            face_id=row.avatar_id_cloud,
            status="error",
            ready=False,
            detail=f"ตรวจสอบสถานะ Simli ไม่สำเร็จ: {str(exc)[:140]}",
            account_faces=account_faces,
        )

    raw_status = str(st.get("status") or "unknown")
    ready = bool(st.get("ready"))
    if ready:
        detail = f"ใบหน้า Simli พร้อมใช้งาน WebRTC แล้ว (Face ID: {row.avatar_id_cloud})"
    elif raw_status in ("pending", "processing", "queued"):
        detail = (
            f"Simli กำลังประมวลผลโมเดลใบหน้า 3D ({raw_status}) "
            f"— ระหว่างรอระบบจะใช้รูปโปรไฟล์มีชีวิตอัตโนมัติ"
        )
    else:
        detail = str(st.get("detail") or raw_status)

    return SimliFaceStatusResponse(
        api_key_configured=True,
        has_portrait=has_portrait,
        face_id=row.avatar_id_cloud,
        status=raw_status,
        ready=ready,
        detail=detail,
        account_faces=account_faces,
    )


@router.post(
    "/{role}/simli-sync",
    response_model=SimliFaceStatusResponse,
    dependencies=[Depends(require_admin)],
)
async def sync_profile_to_simli(
    role: str,
    body: SimliFaceSyncRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> SimliFaceStatusResponse:
    clean_role = _validate_role_param(role)
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == clean_role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครองหรือญาติ")
    if not settings.simli_api_key:
        raise HTTPException(status_code=400, detail="ยังไม่ได้ตั้งค่า SIMLI_API_KEY")

    req = body or SimliFaceSyncRequest()
    provider = SimliAvatarProvider()

    if not row.avatar_id_cloud or req.force_regenerate:
        portrait_path = _find_local_portrait_file(clean_role)
        if portrait_path is None:
            raise HTTPException(
                status_code=400,
                detail="ยังไม่ได้อัปโหลดรูปภาพหน้าปกสำหรับสร้างใบหน้า Simli",
            )
        img_bytes = portrait_path.read_bytes()
        try:
            gen = await provider.generate_face_from_image(
                img_bytes,
                filename=portrait_path.name,
                face_name=f"saiyai_{clean_role}",
            )
        except Exception as exc:
            raise HTTPException(
                status_code=502,
                detail=f"ส่งรูปขึ้น Simli ไม่สำเร็จ: {exc}",
            ) from exc
        row.avatar_id_cloud = gen["face_id"]
        await db.commit()
        await db.refresh(row)

    try:
        st = await provider.get_face_status(row.avatar_id_cloud)
    except Exception:
        st = {"status": "pending", "ready": False, "detail": "อยู่ในคิวสร้างใบหน้า Simli"}

    try:
        account_faces = await provider.list_faces()
    except Exception:
        account_faces = []

    raw_status = str(st.get("status") or "pending")
    ready = bool(st.get("ready"))
    detail = (
        f"ใบหน้า Simli พร้อมใช้งาน WebRTC แล้ว (Face ID: {row.avatar_id_cloud})"
        if ready
        else f"ส่งรูปขึ้นสร้างใบหน้า Simli แล้ว (สถานะ: {raw_status}) — คิวสร้าง Trinity ใช้เวลาประมวลผลสักครู่ ระหว่างนี้สายใยใช้รูปโปรไฟล์มีชีวิตอัตโนมัติ"
    )
    return SimliFaceStatusResponse(
        api_key_configured=True,
        has_portrait=True,
        face_id=row.avatar_id_cloud,
        status=raw_status,
        ready=ready,
        detail=detail,
        account_faces=account_faces,
    )
