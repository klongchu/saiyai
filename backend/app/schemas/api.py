from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class EngineConfigSchema(BaseModel):
    app_mode: Literal["cloud", "local", "custom"]
    stt_provider: Literal["openrouter", "deepgram", "faster_whisper"]
    llm_provider: Literal["openrouter", "gemini", "ollama"]
    tts_provider: Literal["openrouter", "elevenlabs", "f5_tts"]
    avatar_provider: Literal["simli", "heygen", "musetalk_local"]
    embedding_provider: Literal["openrouter", "gemini", "bge_m3_local"]
    openrouter_model: str = "google/gemini-2.5-flash-lite"
    openrouter_stt_model: str = "mistralai/voxtral-mini-transcribe-3-0"
    openrouter_tts_model: str = "google/gemini-2.5-flash-tts"
    auto_fallback_to_local: bool = True
    cloud_timeout_seconds: float = Field(default=2.5, ge=0.5, le=15.0)


class EngineConfigUpdateRequest(BaseModel):
    app_mode: Literal["cloud", "local", "custom"] | None = None
    stt_provider: Literal["openrouter", "deepgram", "faster_whisper"] | None = None
    llm_provider: Literal["openrouter", "gemini", "ollama"] | None = None
    tts_provider: Literal["openrouter", "elevenlabs", "f5_tts"] | None = None
    avatar_provider: Literal["simli", "heygen", "musetalk_local"] | None = None
    embedding_provider: Literal["openrouter", "gemini", "bge_m3_local"] | None = None
    openrouter_model: str | None = None
    openrouter_stt_model: str | None = None
    openrouter_tts_model: str | None = None
    auto_fallback_to_local: bool | None = None
    cloud_timeout_seconds: float | None = Field(default=None, ge=0.5, le=15.0)


class GpuInfoSchema(BaseModel):
    index: int
    name: str
    memory_used_mb: int
    memory_total_mb: int
    utilization_percent: int


class ProviderHealthSchema(BaseModel):
    module: str
    provider: str
    mode: Literal["cloud", "local"]
    status: Literal["online", "degraded", "offline", "unconfigured"]
    latency_ms: float | None = None
    detail: str = ""


class EngineHealthResponse(BaseModel):
    config: EngineConfigSchema
    providers: list[ProviderHealthSchema]
    gpus: list[GpuInfoSchema]
    qdrant_mode: str


class SecretStatusItem(BaseModel):
    key: str
    configured: bool
    preview: str = ""


class EngineSecretsStatusResponse(BaseModel):
    items: list[SecretStatusItem]


class EngineSecretsUpdateRequest(BaseModel):
    openrouter_api_key: str | None = None
    deepgram_api_key: str | None = None
    elevenlabs_api_key: str | None = None
    simli_api_key: str | None = None
    gemini_api_key: str | None = None


class PinVerifyRequest(BaseModel):
    pin: str


class PinVerifyResponse(BaseModel):
    token: str
    expires_in_seconds: int = 43200


class ParentProfileResponse(BaseModel):
    id: str
    role: str
    display_name_th: str
    nickname_th: str
    child_name: str
    self_pronoun: str
    child_pronoun: str
    personality_prompt: str
    catchphrases: list[str]
    greeting_th: str
    voice_clone_id_cloud: str
    voice_ref_audio_local: str
    voice_ref_text_local: str
    voice_speed: float
    idle_video_url: str
    portrait_url: str
    avatar_id_cloud: str
    avatar_source_local: str
    is_active: bool

    model_config = {"from_attributes": True}


class ParentProfileCreateRequest(BaseModel):
    role: str | None = None
    display_name_th: str = Field(min_length=1, max_length=120)
    nickname_th: str = ""
    child_name: str = "เบราว์เซอร์, เซิฟเวอร์ และ ไซเฟอร์"
    self_pronoun: str = ""
    child_pronoun: str = "หลาน"
    personality_prompt: str = ""
    catchphrases: list[str] = Field(default_factory=list)
    greeting_th: str = "สวัสดีนะหลาน คิดถึงจังเลย วันนี้เป็นยังไงบ้าง"
    voice_clone_id_cloud: str = ""
    voice_ref_text_local: str = ""
    voice_speed: float = Field(default=0.95, ge=0.7, le=1.3)
    avatar_id_cloud: str = ""


class ParentProfileUpdateRequest(BaseModel):
    display_name_th: str | None = None
    nickname_th: str | None = None
    child_name: str | None = None
    self_pronoun: str | None = None
    child_pronoun: str | None = None
    personality_prompt: str | None = None
    catchphrases: list[str] | None = None
    greeting_th: str | None = None
    voice_clone_id_cloud: str | None = None
    voice_ref_audio_local: str | None = None
    voice_ref_text_local: str | None = None
    voice_speed: float | None = Field(default=None, ge=0.7, le=1.3)
    idle_video_url: str | None = None
    portrait_url: str | None = None
    avatar_id_cloud: str | None = None
    avatar_source_local: str | None = None
    is_active: bool | None = None


class TestTtsRequest(BaseModel):
    text: str = "สวัสดีจ้ะลูก วันนี้เป็นยังไงบ้าง พ่อกับแม่คิดถึงนะ"


class CoreMemoryCreateRequest(BaseModel):
    title: str = ""
    content_th: str = Field(min_length=3)
    memory_type: Literal[
        "biography",
        "childhood_story",
        "family_trip",
        "health_allergy",
        "life_lesson",
        "inside_joke",
    ] = "biography"
    parent_owner: str = "shared"
    target_member: str = "all"
    emotion_tone: str = "warm"
    occurred_year: str = ""


class CoreMemoryItem(BaseModel):
    id: str
    title: str = ""
    content_th: str
    memory_type: str
    parent_owner: str
    target_member: str = "all"
    emotion_tone: str = "warm"
    occurred_year: str = ""
    created_at: str = ""
    source: str = "manual"
    source_path: str = ""
    score: float | None = None


class ObsidianConfigSchema(BaseModel):
    vault_path: str = ""
    core_subfolder: str = ""
    episodic_subfolder: str = "Klongchu-Call-Journals"
    write_episodic_notes: bool = True


class ObsidianConfigUpdateRequest(BaseModel):
    vault_path: str | None = None
    core_subfolder: str | None = None
    episodic_subfolder: str | None = None
    write_episodic_notes: bool | None = None


class ObsidianStatusResponse(BaseModel):
    configured: bool
    vault_exists: bool
    config: ObsidianConfigSchema
    markdown_files_count: int = 0
    synced_chunks_count: int = 0
    detail: str = ""


class ObsidianSyncResult(BaseModel):
    files_scanned: int
    chunks_upserted: int
    chunks_unchanged: int
    chunks_deleted: int
    duration_ms: float


class EpisodicMemoryItem(BaseModel):
    id: str
    session_id: str
    called_parent: str
    caller_member_slug: str = ""
    caller_member_name: str = ""
    timestamp: str
    summary_th: str
    child_mood: str
    follow_up_topic: str
    is_resolved: bool = False
    score: float | None = None


class FamilyMemberResponse(BaseModel):
    id: str
    slug: str
    display_name_th: str
    nickname_th: str
    relation_type: Literal["child", "grandchild"]
    birth_order_label: str
    call_name_override: str
    father_self_pronoun_override: str
    mother_self_pronoun_override: str
    avatar_color: str
    portrait_url: str
    notes_th: str
    is_active: bool

    model_config = {"from_attributes": True}


class FamilyMemberCreateRequest(BaseModel):
    slug: str | None = None
    display_name_th: str = Field(min_length=1, max_length=120)
    nickname_th: str = ""
    relation_type: Literal["child", "grandchild"] = "child"
    birth_order_label: str = ""
    call_name_override: str = ""
    father_self_pronoun_override: str = ""
    mother_self_pronoun_override: str = ""
    avatar_color: str = "#C78637"
    notes_th: str = ""


class FamilyMemberUpdateRequest(BaseModel):
    display_name_th: str | None = None
    nickname_th: str | None = None
    relation_type: Literal["child", "grandchild"] | None = None
    birth_order_label: str | None = None
    call_name_override: str | None = None
    father_self_pronoun_override: str | None = None
    mother_self_pronoun_override: str | None = None
    avatar_color: str | None = None
    notes_th: str | None = None
    is_active: bool | None = None


class EpisodicMemoryUpdateRequest(BaseModel):
    summary_th: str | None = None
    child_mood: str | None = None
    follow_up_topic: str | None = None
    is_resolved: bool | None = None


class CallStartRequest(BaseModel):
    parent_role: str
    call_mode: Literal["video", "voice"] = "video"
    member_slug: str = ""
    child_identity: str = "child_user"


class CallStartResponse(BaseModel):
    session_id: str
    room_name: str
    parent_role: str
    call_mode: Literal["video", "voice"] = "video"
    parent_profile: ParentProfileResponse
    caller_member: FamilyMemberResponse | None = None
    livekit_url: str
    livekit_token: str | None = None
    ws_path: str
    engine_config: EngineConfigSchema
    simli_session_token: str | None = None
    simli_face_id: str = ""
    simli_status: str = ""
    simli_detail: str = ""


class SimliFaceSyncRequest(BaseModel):
    force_regenerate: bool = False


class SimliFaceStatusResponse(BaseModel):
    api_key_configured: bool
    has_portrait: bool
    face_id: str = ""
    status: str = "unconfigured"
    ready: bool = False
    detail: str = ""
    account_faces: list[dict] = Field(default_factory=list)


class CallEndResponse(BaseModel):
    session_id: str
    duration_seconds: int
    consolidation_scheduled: bool
    summary_th: str = ""


class ConversationTurnResponse(BaseModel):
    id: str
    speaker: str
    text: str
    timestamp: datetime
    latency_ms: int
    was_interrupted: bool

    model_config = {"from_attributes": True}


class CallSessionResponse(BaseModel):
    id: str
    parent_role: str
    caller_member_slug: str = ""
    caller_member_name: str = ""
    call_mode: str = "video"
    room_name: str
    started_at: datetime
    ended_at: datetime | None = None
    duration_seconds: int
    overall_child_mood: str
    summary_th: str
    follow_up_topic: str
    memory_consolidated: bool
    turn_count: int = 0

    model_config = {"from_attributes": True}


class CallSessionDetailResponse(CallSessionResponse):
    turns: list[ConversationTurnResponse] = []


class SystemResetRequest(BaseModel):
    confirm_text: str
    reset_call_history: bool = True
    reset_memories: bool = True
    reseed_sample_memories: bool = True
    reset_profiles_and_media: bool = True
    reset_engine_config: bool = True
    clear_api_keys: bool = False


class SystemResetResponse(BaseModel):
    status: str = "reset_completed"
    reset_scopes: list[str]
    detail: str


class ProfileMediaResetRequest(BaseModel):
    target: Literal["voice", "all"] = "all"
