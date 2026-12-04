from __future__ import annotations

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
from app.providers.base import VoiceConfig
from app.schemas.api import (
    ParentProfileCreateRequest,
    ParentProfileResponse,
    ParentProfileUpdateRequest,
    ProfileMediaResetRequest,
    TestTtsRequest,
)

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

    public_url = f"/media/{clean_role}/portrait{ext}"
    row.portrait_url = public_url
    await db.commit()
    return {
        "status": "uploaded",
        "portrait_url": public_url,
        "size_bytes": len(content),
    }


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


@router.get("/{role}/face-landmarks")
async def get_face_landmarks(role: str) -> dict[str, float | bool]:
    clean_role = _validate_role_param(role)
    avatar_url = f"{settings.local_avatar_url.rstrip('/')}/landmarks/{clean_role}"
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            resp = await client.get(avatar_url)
            if resp.status_code == 200:
                payload = resp.json()
                if isinstance(payload, dict) and {"fx", "fy", "fw", "fh"} <= payload.keys():
                    return payload
    except Exception:
        pass
    return dict(_DEFAULT_LANDMARKS)
