from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import require_admin
from app.db.session import get_db
from app.models.domain import FamilyMember
from app.schemas.api import (
    FamilyMemberCreateRequest,
    FamilyMemberResponse,
    FamilyMemberUpdateRequest,
)

router = APIRouter(prefix="/members", tags=["Family Members (Children & Grandchildren)"])


def _make_slug(raw_slug: str | None, display_name: str) -> str:
    candidate = (raw_slug or display_name).strip().lower()
    ascii_only = re.sub(r"[^a-z0-9_-]+", "-", candidate).strip("-")
    return ascii_only or f"member-{str(uuid.uuid4())[:6]}"


@router.get("", response_model=list[FamilyMemberResponse])
async def list_members(db: AsyncSession = Depends(get_db)) -> list[FamilyMemberResponse]:
    rows = (
        await db.scalars(
            select(FamilyMember).where(FamilyMember.is_active.is_(True)).order_by(FamilyMember.created_at)
        )
    ).all()
    return [FamilyMemberResponse.model_validate(r) for r in rows]


@router.post(
    "",
    response_model=FamilyMemberResponse,
    dependencies=[Depends(require_admin)],
)
async def create_member(
    body: FamilyMemberCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> FamilyMemberResponse:
    slug = _make_slug(body.slug, body.display_name_th)
    existing = await db.scalar(select(FamilyMember).where(FamilyMember.slug == slug))
    if existing is not None:
        slug = f"{slug}-{str(uuid.uuid4())[:4]}"

    member = FamilyMember(
        slug=slug,
        display_name_th=body.display_name_th.strip(),
        nickname_th=(body.nickname_th or body.display_name_th).strip(),
        relation_type=body.relation_type,
        birth_order_label=body.birth_order_label.strip(),
        call_name_override=body.call_name_override.strip(),
        father_self_pronoun_override=body.father_self_pronoun_override.strip(),
        mother_self_pronoun_override=body.mother_self_pronoun_override.strip(),
        avatar_color=body.avatar_color,
        notes_th=body.notes_th.strip(),
    )
    db.add(member)
    await db.commit()
    await db.refresh(member)
    return FamilyMemberResponse.model_validate(member)


@router.put(
    "/{slug}",
    response_model=FamilyMemberResponse,
    dependencies=[Depends(require_admin)],
)
async def update_member(
    slug: str,
    body: FamilyMemberUpdateRequest,
    db: AsyncSession = Depends(get_db),
) -> FamilyMemberResponse:
    member = await db.scalar(select(FamilyMember).where(FamilyMember.slug == slug))
    if member is None:
        raise HTTPException(status_code=404, detail="ไม่พบข้อมูลสมาชิกในครอบครัว")

    for k, v in body.model_dump(exclude_none=True).items():
        setattr(member, k, v)
    await db.commit()
    await db.refresh(member)
    return FamilyMemberResponse.model_validate(member)


@router.delete("/{slug}", dependencies=[Depends(require_admin)])
async def delete_member(
    slug: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    member = await db.scalar(select(FamilyMember).where(FamilyMember.slug == slug))
    if member is None:
        raise HTTPException(status_code=404, detail="ไม่พบข้อมูลสมาชิกในครอบครัว")
    await db.delete(member)
    await db.commit()
    return {"deleted": slug}
