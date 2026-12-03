"""Initial Klongchu-SaiYai schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-03
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "parent_profiles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("role", sa.String(length=20), nullable=False, unique=True),
        sa.Column("display_name_th", sa.String(length=120), nullable=False),
        sa.Column("nickname_th", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("child_name", sa.String(length=80), nullable=False, server_default="ข้าวปุ้น"),
        sa.Column("self_pronoun", sa.String(length=40), nullable=False),
        sa.Column("child_pronoun", sa.String(length=40), nullable=False, server_default="ลูก"),
        sa.Column("personality_prompt", sa.Text(), nullable=False),
        sa.Column("catchphrases", JSONType, nullable=False),
        sa.Column("greeting_th", sa.Text(), nullable=False),
        sa.Column("voice_clone_id_cloud", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("voice_ref_audio_local", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("voice_ref_text_local", sa.Text(), nullable=False, server_default=""),
        sa.Column("voice_speed", sa.Float(), nullable=False, server_default="0.95"),
        sa.Column("idle_video_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("portrait_url", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("avatar_id_cloud", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("avatar_source_local", sa.String(length=500), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_parent_profiles_role", "parent_profiles", ["role"], unique=True)

    op.create_table(
        "system_runtime_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("app_mode", sa.String(length=20), nullable=False),
        sa.Column("stt_provider", sa.String(length=40), nullable=False),
        sa.Column("llm_provider", sa.String(length=40), nullable=False),
        sa.Column("tts_provider", sa.String(length=40), nullable=False),
        sa.Column("avatar_provider", sa.String(length=40), nullable=False),
        sa.Column("embedding_provider", sa.String(length=40), nullable=False),
        sa.Column("auto_fallback_to_local", sa.Boolean(), nullable=False),
        sa.Column("cloud_timeout_seconds", sa.Float(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "call_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "parent_profile_id",
            sa.String(length=36),
            sa.ForeignKey("parent_profiles.id"),
            nullable=False,
        ),
        sa.Column("parent_role", sa.String(length=20), nullable=False),
        sa.Column("room_name", sa.String(length=160), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("overall_child_mood", sa.String(length=60), nullable=False, server_default="neutral"),
        sa.Column("summary_th", sa.Text(), nullable=False, server_default=""),
        sa.Column("follow_up_topic", sa.Text(), nullable=False, server_default=""),
        sa.Column("memory_consolidated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("provider_snapshot", JSONType, nullable=False),
    )
    op.create_index("ix_call_sessions_parent_profile_id", "call_sessions", ["parent_profile_id"])
    op.create_index("ix_call_sessions_parent_role", "call_sessions", ["parent_role"])
    op.create_index("ix_call_sessions_room_name", "call_sessions", ["room_name"])

    op.create_table(
        "conversation_turns",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "session_id",
            sa.String(length=36),
            sa.ForeignKey("call_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("speaker", sa.String(length=20), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("was_interrupted", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_index("ix_conversation_turns_session_id", "conversation_turns", ["session_id"])


def downgrade() -> None:
    op.drop_table("conversation_turns")
    op.drop_table("call_sessions")
    op.drop_table("system_runtime_config")
    op.drop_table("parent_profiles")
