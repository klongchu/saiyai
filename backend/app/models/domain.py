from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

JSONType = JSON().with_variant(JSONB, "postgresql")


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class ParentProfile(Base):
    __tablename__ = "parent_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    role: Mapped[str] = mapped_column(String(60), unique=True, index=True)  # "father" | "mother" | custom relatives
    display_name_th: Mapped[str] = mapped_column(String(120))
    nickname_th: Mapped[str] = mapped_column(String(80), default="")
    child_name: Mapped[str] = mapped_column(String(80), default="ข้าวปุ้น")
    self_pronoun: Mapped[str] = mapped_column(String(40))
    child_pronoun: Mapped[str] = mapped_column(String(40), default="ลูก")
    personality_prompt: Mapped[str] = mapped_column(Text)
    catchphrases: Mapped[list[str]] = mapped_column(JSONType, default=list)
    greeting_th: Mapped[str] = mapped_column(Text, default="สวัสดีจ้ะลูก คิดถึงจังเลย")

    voice_clone_id_cloud: Mapped[str] = mapped_column(String(160), default="")
    voice_ref_audio_local: Mapped[str] = mapped_column(String(500), default="")
    voice_ref_text_local: Mapped[str] = mapped_column(Text, default="")
    voice_speed: Mapped[float] = mapped_column(Float, default=0.95)

    idle_video_url: Mapped[str] = mapped_column(String(500), default="")
    portrait_url: Mapped[str] = mapped_column(String(500), default="")
    avatar_id_cloud: Mapped[str] = mapped_column(String(160), default="")
    avatar_source_local: Mapped[str] = mapped_column(String(500), default="")

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class FamilyMember(Base):
    __tablename__ = "family_members"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    slug: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    display_name_th: Mapped[str] = mapped_column(String(120))
    nickname_th: Mapped[str] = mapped_column(String(80), default="")
    relation_type: Mapped[str] = mapped_column(String(20), default="child")  # "child" | "grandchild"
    birth_order_label: Mapped[str] = mapped_column(String(60), default="")
    call_name_override: Mapped[str] = mapped_column(String(80), default="")
    father_self_pronoun_override: Mapped[str] = mapped_column(String(40), default="")
    mother_self_pronoun_override: Mapped[str] = mapped_column(String(40), default="")
    avatar_color: Mapped[str] = mapped_column(String(20), default="#C78637")
    portrait_url: Mapped[str] = mapped_column(String(500), default="")
    notes_th: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class SystemRuntimeConfig(Base):
    __tablename__ = "system_runtime_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    app_mode: Mapped[str] = mapped_column(String(20), default="cloud")
    stt_provider: Mapped[str] = mapped_column(String(40), default="openrouter")
    llm_provider: Mapped[str] = mapped_column(String(40), default="openrouter")
    tts_provider: Mapped[str] = mapped_column(String(40), default="openrouter")
    avatar_provider: Mapped[str] = mapped_column(String(40), default="simli")
    embedding_provider: Mapped[str] = mapped_column(String(40), default="openrouter")
    auto_fallback_to_local: Mapped[bool] = mapped_column(Boolean, default=True)
    cloud_timeout_seconds: Mapped[float] = mapped_column(Float, default=2.5)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class CallSession(Base):
    __tablename__ = "call_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    parent_profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("parent_profiles.id"), index=True
    )
    parent_role: Mapped[str] = mapped_column(String(60), index=True)
    room_name: Mapped[str] = mapped_column(String(160), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    overall_child_mood: Mapped[str] = mapped_column(String(60), default="neutral")
    summary_th: Mapped[str] = mapped_column(Text, default="")
    follow_up_topic: Mapped[str] = mapped_column(Text, default="")
    memory_consolidated: Mapped[bool] = mapped_column(Boolean, default=False)
    provider_snapshot: Mapped[dict] = mapped_column(JSONType, default=dict)

    turns: Mapped[list[ConversationTurn]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="ConversationTurn.timestamp",
    )


class ConversationTurn(Base):
    __tablename__ = "conversation_turns"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("call_sessions.id", ondelete="CASCADE"), index=True
    )
    speaker: Mapped[str] = mapped_column(String(20))  # "child" | "parent"
    text: Mapped[str] = mapped_column(Text)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    was_interrupted: Mapped[bool] = mapped_column(Boolean, default=False)

    session: Mapped[CallSession] = relationship(back_populates="turns")
