from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.core.provider_registry import provider_registry
from app.core.security import require_admin
from app.db.session import AsyncSessionLocal, get_db
from app.memory.episodic_worker import consolidate_call_session
from app.memory.qdrant_store import memory_store
from app.models.domain import CallSession, ConversationTurn, FamilyMember, ParentProfile
from app.providers.avatar_cloud import SimliAvatarProvider
from app.realtime.call_orchestrator import CallOrchestrator, CallState
from app.realtime.livekit_bridge import create_livekit_token
from app.schemas.api import (
    CallEndResponse,
    CallSessionDetailResponse,
    CallSessionResponse,
    CallStartRequest,
    CallStartResponse,
    ConversationTurnResponse,
    FamilyMemberResponse,
    ParentProfileResponse,
)

router = APIRouter(tags=["Video Calls"])
logger = logging.getLogger(__name__)


async def _transcribe_pcm16_audio(pcm_bytes: bytes) -> str:
    stt = provider_registry.get_stt()
    if hasattr(stt, "transcribe_pcm"):
        return (await stt.transcribe_pcm(pcm_bytes)).strip()
    if hasattr(stt, "_transcribe_pcm"):
        return (await asyncio.to_thread(stt._transcribe_pcm, pcm_bytes)).strip()

    async def _single_chunk():
        yield pcm_bytes

    parts: list[str] = []
    async for ev in stt.transcribe_stream(_single_chunk()):
        if ev.text:
            parts.append(ev.text.strip())
    return " ".join(parts).strip()


async def _try_mint_simli_session(
    profile: ParentProfile,
    call_mode: str,
) -> tuple[str | None, str, str]:
    if call_mode != "video" or provider_registry.state.avatar_provider != "simli":
        return None, "", ""
    if not settings.simli_api_key:
        return None, "unconfigured", "ยังไม่ได้ตั้งค่า SIMLI_API_KEY"
    if not profile.avatar_id_cloud:
        return None, "not_synced", "ยังไม่ได้ผูก Simli Face ID กับโปรไฟล์นี้"

    simli = SimliAvatarProvider()
    try:
        st = await simli.get_face_status(profile.avatar_id_cloud)
        raw_status = str(st.get("status") or "").lower()
        if raw_status in ("pending", "processing", "queued"):
            return (
                None,
                raw_status,
                f"Simli กำลังประมวลผลโมเดลใบหน้า 3D ({raw_status}) — ใช้รูปโปรไฟล์มีชีวิตแทนชั่วคราว",
            )
        sess = await simli.create_session(profile.avatar_id_cloud)
        return sess["session_token"], "ready", "เชื่อมต่อ Simli WebRTC พร้อมใช้งาน"
    except Exception as exc:
        logger.warning("Simli session unavailable (%s); falling back to LivingPortrait.", exc)
        return (
            None,
            "fallback",
            f"ใช้รูปโปรไฟล์มีชีวิตแทนชั่วคราว ({str(exc)[:90]})",
        )


@router.post("/calls/start", response_model=CallStartResponse)
async def start_call(
    body: CallStartRequest,
    db: AsyncSession = Depends(get_db),
) -> CallStartResponse:
    profile = await db.scalar(
        select(ParentProfile).where(ParentProfile.role == body.parent_role)
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="ไม่พบข้อมูลสมาชิกครอบครัวที่เลือก")

    caller_member: FamilyMember | None = None
    if body.member_slug:
        caller_member = await db.scalar(
            select(FamilyMember).where(FamilyMember.slug == body.member_slug)
        )
    if caller_member is None:
        caller_member = await db.scalar(
            select(FamilyMember)
            .where(FamilyMember.is_active.is_(True))
            .order_by(FamilyMember.created_at)
        )

    session_id = str(uuid.uuid4())
    room_name = f"saiyai-{body.parent_role}-{session_id[:8]}"
    snapshot = provider_registry.state.to_schema().model_dump()
    snapshot["call_mode"] = body.call_mode
    if caller_member is not None:
        snapshot["caller_member_id"] = caller_member.id
        snapshot["caller_member_slug"] = caller_member.slug
        snapshot["caller_member_name"] = caller_member.display_name_th

    call_session = CallSession(
        id=session_id,
        parent_profile_id=profile.id,
        parent_role=body.parent_role,
        room_name=room_name,
        provider_snapshot=snapshot,
    )
    db.add(call_session)
    await db.commit()

    lk_token = create_livekit_token(
        room_name=room_name,
        participant_identity=(caller_member.slug if caller_member else body.child_identity),
        participant_name=(caller_member.display_name_th if caller_member else profile.child_name or "ลูก"),
    )

    simli_token, simli_status, simli_detail = await _try_mint_simli_session(
        profile, body.call_mode
    )

    return CallStartResponse(
        session_id=session_id,
        room_name=room_name,
        parent_role=body.parent_role,
        call_mode=body.call_mode,
        parent_profile=ParentProfileResponse.model_validate(profile),
        caller_member=(
            FamilyMemberResponse.model_validate(caller_member) if caller_member else None
        ),
        livekit_url=settings.livekit_url,
        livekit_token=lk_token,
        ws_path=f"/ws/call/{session_id}",
        engine_config=provider_registry.state.to_schema(),
        simli_session_token=simli_token,
        simli_face_id=profile.avatar_id_cloud or "",
        simli_status=simli_status,
        simli_detail=simli_detail,
    )


@router.post("/calls/{session_id}/simli-session")
async def create_call_simli_session(
    session_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    call_session = await db.get(CallSession, session_id)
    if call_session is None:
        raise HTTPException(status_code=404, detail="ไม่พบประวัติสายสนทนา")
    profile = await db.get(ParentProfile, call_session.parent_profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="ไม่พบข้อมูลโปรไฟล์")

    simli_token, simli_status, simli_detail = await _try_mint_simli_session(
        profile, "video"
    )
    return {
        "simli_session_token": simli_token,
        "simli_face_id": profile.avatar_id_cloud or "",
        "simli_status": simli_status,
        "simli_detail": simli_detail,
    }


@router.post("/calls/{session_id}/end", response_model=CallEndResponse)
async def end_call(
    session_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> CallEndResponse:
    call_session = await db.get(CallSession, session_id)
    if call_session is None:
        raise HTTPException(status_code=404, detail="ไม่พบประวัติสายสนทนา")

    now = datetime.now(UTC)
    started = call_session.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    duration = max(0, int((now - started).total_seconds()))
    call_session.ended_at = now
    call_session.duration_seconds = duration
    await db.commit()

    background_tasks.add_task(
        consolidate_call_session,
        session_id=session_id,
        session_factory=AsyncSessionLocal,
        store=memory_store,
        registry=provider_registry,
    )

    return CallEndResponse(
        session_id=session_id,
        duration_seconds=duration,
        consolidation_scheduled=True,
        summary_th=call_session.summary_th,
    )


def _to_call_response(row: CallSession) -> CallSessionResponse:
    snap = row.provider_snapshot or {}
    return CallSessionResponse(
        id=row.id,
        parent_role=row.parent_role,
        caller_member_slug=str(snap.get("caller_member_slug") or ""),
        caller_member_name=str(snap.get("caller_member_name") or ""),
        call_mode=str(snap.get("call_mode") or "video"),
        room_name=row.room_name,
        started_at=row.started_at,
        ended_at=row.ended_at,
        duration_seconds=row.duration_seconds,
        overall_child_mood=row.overall_child_mood,
        summary_th=row.summary_th,
        follow_up_topic=row.follow_up_topic,
        memory_consolidated=row.memory_consolidated,
        turn_count=len(row.turns) if row.turns is not None else 0,
    )


@router.get("/calls", response_model=list[CallSessionResponse])
async def list_calls(
    member_slug: str | None = None,
    parent_role: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[CallSessionResponse]:
    stmt = (
        select(CallSession)
        .options(selectinload(CallSession.turns))
        .order_by(CallSession.started_at.desc())
        .limit(100)
    )
    if parent_role:
        stmt = stmt.where(CallSession.parent_role == parent_role)
    rows = (await db.scalars(stmt)).all()
    if member_slug:
        rows = [
            r
            for r in rows
            if (r.provider_snapshot or {}).get("caller_member_slug") == member_slug
        ]
    return [_to_call_response(r) for r in rows]


@router.get("/calls/{session_id}", response_model=CallSessionDetailResponse)
async def get_call_detail(
    session_id: str,
    db: AsyncSession = Depends(get_db),
) -> CallSessionDetailResponse:
    row = await db.scalar(
        select(CallSession)
        .options(selectinload(CallSession.turns))
        .where(CallSession.id == session_id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบประวัติการสนทนา")
    base = _to_call_response(row)
    return CallSessionDetailResponse(
        **base.model_dump(),
        turns=[ConversationTurnResponse.model_validate(t) for t in row.turns],
    )


@router.delete("/calls/{session_id}", dependencies=[Depends(require_admin)])
async def delete_call_history(
    session_id: str,
    db: AsyncSession = Depends(get_db),
) -> dict:
    row = await db.get(CallSession, session_id)
    if row is None:
        raise HTTPException(status_code=404, detail="ไม่พบประวัติการสนทนา")
    await db.delete(row)
    await db.commit()
    return {"deleted": session_id}


async def websocket_call_handler(websocket: WebSocket, session_id: str) -> None:
    """Real-time bidirectional WebSocket for Video Call orchestration, subtitles, audio, and barge-in."""
    await websocket.accept()

    async with AsyncSessionLocal() as db:
        call_session = await db.get(CallSession, session_id)
        if call_session is None:
            await websocket.send_json({"type": "error", "detail": "ไม่พบ session_id"})
            await websocket.close(code=4404)
            return
        profile = await db.get(ParentProfile, call_session.parent_profile_id)
        if profile is None:
            await websocket.close(code=4404)
            return
        snap = call_session.provider_snapshot or {}
        caller_member_id = snap.get("caller_member_id")
        caller_member = (
            await db.get(FamilyMember, caller_member_id) if caller_member_id else None
        )
        all_members = (
            await db.scalars(
                select(FamilyMember)
                .where(FamilyMember.is_active.is_(True))
                .order_by(FamilyMember.created_at)
            )
        ).all()
        all_member_names = [m.display_name_th for m in all_members]

    ws_closed = False
    orchestrator: CallOrchestrator | None = None

    async def _emit(payload: dict) -> None:
        nonlocal ws_closed
        if ws_closed:
            return
        try:
            await websocket.send_json(payload)
        except (WebSocketDisconnect, RuntimeError):
            ws_closed = True
            if orchestrator is not None:
                orchestrator.request_cancel()

    initial_call_mode = snap.get("call_mode", "video")
    if initial_call_mode not in ("video", "voice"):
        initial_call_mode = "video"

    orchestrator = CallOrchestrator(
        session_id=session_id,
        parent_profile=profile,
        registry=provider_registry,
        memory_store=memory_store,
        session_factory=AsyncSessionLocal,
        emit_event=_emit,
        caller_member=caller_member,
        all_member_names=all_member_names,
        call_mode=initial_call_mode,
    )

    await orchestrator.set_call_mode(initial_call_mode)
    await orchestrator.set_state(CallState.LISTENING)
    # Persist opening greeting turn and speak it aloud via TTS
    greeting = profile.greeting_th
    if caller_member:
        caller_label = caller_member.call_name_override or caller_member.display_name_th
        greeting = f"ว่าไง{caller_label} {profile.greeting_th}"
    async with AsyncSessionLocal() as db:
        db.add(
            ConversationTurn(
                session_id=session_id,
                speaker="parent",
                text=greeting,
            )
        )
        await db.commit()

    active_turn_task: asyncio.Task | None = asyncio.create_task(
        orchestrator.speak_greeting(greeting)
    )

    async def _cancel_active_turn() -> None:
        nonlocal active_turn_task
        if active_turn_task is not None:
            if not active_turn_task.done():
                active_turn_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await active_turn_task
            active_turn_task = None

    try:
        while True:
            msg = await websocket.receive()
            if msg["type"] == "websocket.disconnect":
                break

            raw_text = msg.get("text")
            if raw_text is not None:
                data = json.loads(raw_text)
                msg_type = data.get("type")

                if msg_type == "child_utterance":
                    text = (data.get("text") or "").strip()
                    if text:
                        if active_turn_task and not active_turn_task.done():
                            await orchestrator.handle_barge_in(400)
                        await _cancel_active_turn()
                        active_turn_task = asyncio.create_task(
                            orchestrator.submit_child_utterance(text)
                        )
                elif msg_type == "child_audio":
                    pcm_b64 = data.get("pcm16_b64") or ""
                    if pcm_b64:
                        try:
                            pcm_bytes = base64.b64decode(pcm_b64)
                            if len(pcm_bytes) >= 3200:
                                text = await _transcribe_pcm16_audio(pcm_bytes)
                                if text:
                                    await _emit({"type": "child_transcript", "text": text})
                                    if active_turn_task and not active_turn_task.done():
                                        await orchestrator.handle_barge_in(400)
                                    await _cancel_active_turn()
                                    active_turn_task = asyncio.create_task(
                                        orchestrator.submit_child_utterance(text)
                                    )
                        except Exception as exc:
                            logger.warning("STT transcription failed for child_audio: %s", exc)
                elif msg_type == "barge_in":
                    duration_ms = int(data.get("speech_duration_ms", 400))
                    await orchestrator.handle_barge_in(duration_ms)
                elif msg_type == "set_call_mode":
                    next_mode = data.get("call_mode")
                    if next_mode in ("video", "voice"):
                        await orchestrator.set_call_mode(next_mode)
                elif msg_type == "ping":
                    await _emit({"type": "pong"})

    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        ws_closed = True
        await orchestrator.close()
        await _cancel_active_turn()
        # Ensure call end & episodic summary run even if browser tab closed unexpectedly
        async with AsyncSessionLocal() as db:
            sess = await db.get(CallSession, session_id)
            if sess is not None and sess.ended_at is None:
                now = datetime.now(UTC)
                started = sess.started_at
                if started.tzinfo is None:
                    started = started.replace(tzinfo=UTC)
                sess.ended_at = now
                sess.duration_seconds = max(0, int((now - started).total_seconds()))
                await db.commit()
                asyncio.create_task(
                    consolidate_call_session(
                        session_id=session_id,
                        session_factory=AsyncSessionLocal,
                        store=memory_store,
                        registry=provider_registry,
                    )
                )
