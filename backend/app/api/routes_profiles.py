from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.provider_registry import provider_registry
from app.core.security import require_admin
from app.db.session import get_db
from app.models.domain import ParentProfile
from app.providers.base import VoiceConfig
from app.schemas.api import ParentProfileResponse, ParentProfileUpdateRequest, TestTtsRequest

router = APIRouter(prefix="/profiles", tags=["Parent Profiles"])


def _media_dir(role: str) -> Path:
    base = Path(settings.media_storage_dir) / role
    base.mkdir(parents=True, exist_ok=True)
    return base


@router.get("", response_model=list[ParentProfileResponse])
async def list_profiles(db: AsyncSession = Depends(get_db)) -> list[ParentProfileResponse]:
    rows = (await db.scalars(select(ParentProfile).order_by(ParentProfile.role))).all()
    return [ParentProfileResponse.model_validate(r) for r in rows]


@router.get("/{role}", response_model=ParentProfileResponse)
async def get_profile(
    role: Literal["father", "mother"],
    db: AsyncSession = Depends(get_db),
) -> ParentProfileResponse:
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครอง")
    return ParentProfileResponse.model_validate(row)


@router.put(
    "/{role}",
    response_model=ParentProfileResponse,
    dependencies=[Depends(require_admin)],
)
async def update_profile(
    role: Literal["father", "mother"],
    body: ParentProfileUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> ParentProfileResponse:
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครอง")

    for k, v in body.model_dump(exclude_none=True).items():
        setattr(row, k, v)
    await db.commit()
    await db.refresh(row)
    return ParentProfileResponse.model_validate(row)


@router.post("/{role}/upload-voice", dependencies=[Depends(require_admin)])
async def upload_voice_reference(
    role: Literal["father", "mother"],
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครอง")

    ext = Path(file.filename or "ref.wav").suffix or ".wav"
    dest = _media_dir(role) / f"voice_ref{ext}"
    content = await file.read()
    dest.write_bytes(content)

    row.voice_ref_audio_local = str(dest)
    await db.commit()
    return {"status": "uploaded", "path": str(dest), "size_bytes": len(content)}


@router.post("/{role}/upload-video", dependencies=[Depends(require_admin)])
async def upload_idle_video(
    role: Literal["father", "mother"],
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครอง")

    ext = Path(file.filename or "idle.mp4").suffix or ".mp4"
    dest = _media_dir(role) / f"idle_loop{ext}"
    content = await file.read()
    dest.write_bytes(content)

    public_url = f"/media/{role}/idle_loop{ext}"
    row.idle_video_url = public_url
    row.avatar_source_local = str(dest)
    await db.commit()
    return {"status": "uploaded", "idle_video_url": public_url, "size_bytes": len(content)}


@router.post("/{role}/upload-portrait", dependencies=[Depends(require_admin)])
async def upload_portrait(
    role: Literal["father", "mother"],
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครอง")

    ext = Path(file.filename or "portrait.jpg").suffix or ".jpg"
    dest = _media_dir(role) / f"portrait{ext}"
    content = await file.read()
    dest.write_bytes(content)

    public_url = f"/media/{role}/portrait{ext}"
    row.portrait_url = public_url
    await db.commit()
    return {"status": "uploaded", "portrait_url": public_url, "size_bytes": len(content)}


@router.post("/{role}/test-tts", dependencies=[Depends(require_admin)])
async def test_tts_preview(
    role: Literal["father", "mother"],
    body: TestTtsRequest,
    db: AsyncSession = Depends(get_db),
) -> Response:
    row = await db.scalar(select(ParentProfile).where(ParentProfile.role == role))
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบโปรไฟล์ผู้ปกครอง")

    voice_cfg = VoiceConfig(
        parent_role=role,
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
