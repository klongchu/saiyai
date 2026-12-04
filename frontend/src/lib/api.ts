const DEFAULT_BACKEND_PORT = process.env.NEXT_PUBLIC_BACKEND_PORT || "8010";

function isLoopbackUrl(url: string): boolean {
  return /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(url.trim()) ||
    /^wss?:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(url.trim());
}

export function getApiBaseUrl(): string {
  const configured = (process.env.NEXT_PUBLIC_API_URL || "").trim().replace(/\/+$/, "");
  if (configured && !isLoopbackUrl(configured)) {
    return configured;
  }
  if (typeof window === "undefined") {
    return `http://127.0.0.1:${DEFAULT_BACKEND_PORT}`;
  }
  const { protocol, hostname } = window.location;
  if (protocol === "tauri:" || hostname === "tauri.localhost") {
    return `http://127.0.0.1:${DEFAULT_BACKEND_PORT}`;
  }
  // Use same-origin relative path in web browsers so LAN access proxies through :3000 cleanly
  return "";
}

export function getWsBaseUrl(): string {
  const configured = (process.env.NEXT_PUBLIC_WS_URL || "").trim().replace(/\/+$/, "");
  if (configured && !isLoopbackUrl(configured)) {
    return configured;
  }
  if (typeof window === "undefined") {
    return `ws://127.0.0.1:${DEFAULT_BACKEND_PORT}`;
  }
  const { protocol, hostname, host } = window.location;
  if (protocol === "tauri:" || hostname === "tauri.localhost") {
    return `ws://127.0.0.1:${DEFAULT_BACKEND_PORT}`;
  }
  if (protocol === "https:") {
    return `wss://${host}`;
  }
  return `ws://${hostname}:${DEFAULT_BACKEND_PORT}`;
}

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || `http://localhost:${DEFAULT_BACKEND_PORT}`;

export const WS_URL =
  process.env.NEXT_PUBLIC_WS_URL || `ws://localhost:${DEFAULT_BACKEND_PORT}`;

export type ParentRole = string;
export type CallMode = "video" | "voice";

export interface ParentProfile {
  id: string;
  role: ParentRole;
  display_name_th: string;
  nickname_th: string;
  child_name: string;
  self_pronoun: string;
  child_pronoun: string;
  personality_prompt: string;
  catchphrases: string[];
  greeting_th: string;
  voice_clone_id_cloud: string;
  voice_ref_audio_local: string;
  voice_ref_text_local: string;
  voice_speed: number;
  idle_video_url: string;
  portrait_url: string;
  avatar_id_cloud: string;
  avatar_source_local: string;
  is_active: boolean;
}

export interface EngineConfig {
  app_mode: "cloud" | "local" | "custom";
  stt_provider: "openrouter" | "deepgram" | "faster_whisper";
  llm_provider: "openrouter" | "gemini" | "ollama";
  tts_provider: "openrouter" | "elevenlabs" | "f5_tts";
  avatar_provider: "simli" | "heygen" | "musetalk_local";
  embedding_provider: "openrouter" | "gemini" | "bge_m3_local";
  openrouter_model?: string;
  openrouter_stt_model?: string;
  openrouter_tts_model?: string;
  auto_fallback_to_local: boolean;
  cloud_timeout_seconds: number;
}

export interface ProviderHealth {
  module: string;
  provider: string;
  mode: "cloud" | "local";
  status: "online" | "degraded" | "offline" | "unconfigured";
  latency_ms: number | null;
  detail: string;
}

export interface GpuInfo {
  index: number;
  name: string;
  memory_used_mb: number;
  memory_total_mb: number;
  utilization_percent: number;
}

export interface EngineHealthResponse {
  config: EngineConfig;
  providers: ProviderHealth[];
  gpus: GpuInfo[];
  qdrant_mode: string;
}

export interface CoreMemoryItem {
  id: string;
  title: string;
  content_th: string;
  memory_type: string;
  parent_owner: string;
  target_member?: string;
  emotion_tone: string;
  occurred_year: string;
  created_at: string;
  source?: string;
  source_path?: string;
}

export interface FamilyMember {
  id: string;
  slug: string;
  display_name_th: string;
  nickname_th: string;
  relation_type: "child" | "grandchild";
  birth_order_label: string;
  call_name_override: string;
  father_self_pronoun_override: string;
  mother_self_pronoun_override: string;
  avatar_color: string;
  portrait_url: string;
  notes_th: string;
  is_active: boolean;
}

export interface ObsidianConfig {
  vault_path: string;
  core_subfolder: string;
  episodic_subfolder: string;
  write_episodic_notes: boolean;
}

export interface ObsidianStatus {
  configured: boolean;
  vault_exists: boolean;
  config: ObsidianConfig;
  markdown_files_count: number;
  synced_chunks_count: number;
  detail: string;
}

export interface ObsidianSyncResult {
  files_scanned: number;
  chunks_upserted: number;
  chunks_unchanged: number;
  chunks_deleted: number;
  duration_ms: number;
}

export interface EpisodicMemoryItem {
  id: string;
  session_id: string;
  called_parent: string;
  caller_member_slug?: string;
  caller_member_name?: string;
  timestamp: string;
  summary_th: string;
  child_mood: string;
  follow_up_topic: string;
  is_resolved: boolean;
}

export interface ConversationTurn {
  id: string;
  speaker: "child" | "parent" | string;
  text: string;
  timestamp: string;
  latency_ms: number;
  was_interrupted: boolean;
}

export interface CallSessionItem {
  id: string;
  parent_role: string;
  caller_member_slug: string;
  caller_member_name: string;
  call_mode: string;
  room_name: string;
  started_at: string;
  ended_at: string | null;
  duration_seconds: number;
  overall_child_mood: string;
  summary_th: string;
  follow_up_topic: string;
  memory_consolidated: boolean;
  turn_count: number;
}

export interface CallSessionDetail extends CallSessionItem {
  turns: ConversationTurn[];
}

export interface SimliFaceStatus {
  api_key_configured: boolean;
  has_portrait: boolean;
  face_id: string;
  status: string;
  ready: boolean;
  detail: string;
  account_faces: Array<Record<string, unknown>>;
}

export interface CallStartResponse {
  session_id: string;
  room_name: string;
  parent_role: ParentRole;
  call_mode: CallMode;
  parent_profile: ParentProfile;
  caller_member?: FamilyMember | null;
  livekit_url: string;
  livekit_token: string | null;
  ws_path: string;
  engine_config: EngineConfig;
  simli_session_token?: string | null;
  simli_face_id?: string;
  simli_status?: string;
  simli_detail?: string;
}

export interface SystemResetRequest {
  confirm_text: string;
  reset_call_history: boolean;
  reset_memories: boolean;
  reseed_sample_memories: boolean;
  reset_profiles_and_media: boolean;
  reset_engine_config: boolean;
  clear_api_keys: boolean;
}

export interface SystemResetResponse {
  status: string;
  reset_scopes: string[];
  detail: string;
}

export function resolveMediaUrl(path?: string | null): string {
  if (!path) return "";
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  const base = getApiBaseUrl();
  return `${base}${path.startsWith("/") ? "" : "/"}${path}`;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  adminToken?: string
): Promise<T> {
  const headers = new Headers(options.headers);
  if (adminToken) {
    headers.set("X-Admin-Token", adminToken);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${getApiBaseUrl()}/api/v1${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    const errText = await res.text();
    throw new Error(errText || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}
