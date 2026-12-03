"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Cloud,
  Cpu,
  Gauge,
  HardDrive,
  KeyRound,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
} from "lucide-react";
import { AdminShell } from "@/components/admin/AdminShell";
import {
  apiFetch,
  EngineConfig,
  EngineHealthResponse,
  SystemResetRequest,
  SystemResetResponse,
} from "@/lib/api";

interface SecretStatusItem {
  key: string;
  configured: boolean;
  preview: string;
}

const SECRET_LABELS: Record<string, { label: string; placeholder: string }> = {
  openrouter_api_key: { label: "OpenRouter API Key (หลัก — LLM + STT + โคลนเสียง TTS + RAG)", placeholder: "sk-or-v1-..." },
  deepgram_api_key: { label: "Deepgram API Key (STT ภาษาไทย)", placeholder: "dg_..." },
  elevenlabs_api_key: { label: "ElevenLabs API Key (โคลนเสียง)", placeholder: "sk_..." },
  simli_api_key: { label: "Simli API Key (วิดีโอใบหน้า)", placeholder: "simli_..." },
  gemini_api_key: { label: "Gemini API Key (ทางเลือก)", placeholder: "AIza..." },
};

function EngineSwitchboardContent({ token }: { token: string }) {
  const [health, setHealth] = useState<EngineHealthResponse | null>(null);
  const [openRouterModel, setOpenRouterModel] = useState("google/gemini-2.5-flash-lite");
  const [openRouterSttModel, setOpenRouterSttModel] = useState("mistralai/voxtral-mini-transcribe-3-0");
  const [openRouterTtsModel, setOpenRouterTtsModel] = useState("google/gemini-2.5-flash-tts");
  const [secretsStatus, setSecretsStatus] = useState<SecretStatusItem[]>([]);
  const [secretDrafts, setSecretDrafts] = useState<Record<string, string>>({});
  const [benchmark, setBenchmark] = useState<{
    embed_ms: number;
    rag_query_ms: number;
  } | null>(null);
  const [busy, setBusy] = useState(false);
  const [startingF5, setStartingF5] = useState(false);
  const [resetOpts, setResetOpts] = useState<Omit<SystemResetRequest, "confirm_text">>({
    reset_call_history: true,
    reset_memories: true,
    reseed_sample_memories: true,
    reset_profiles_and_media: true,
    reset_engine_config: true,
    clear_api_keys: false,
  });
  const [resetConfirmText, setResetConfirmText] = useState("");
  const [resettingSystem, setResettingSystem] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");

  const loadHealth = useCallback(async () => {
    try {
      const [res, sec] = await Promise.all([
        apiFetch<EngineHealthResponse>("/engine/health"),
        apiFetch<{ items: SecretStatusItem[] }>("/engine/secrets-status", {}, token).catch(
          () => ({ items: [] })
        ),
      ]);
      setHealth(res);
      setSecretsStatus(sec.items || []);
      if (res.config.openrouter_model) {
        setOpenRouterModel(res.config.openrouter_model);
      }
      if (res.config.openrouter_stt_model) {
        setOpenRouterSttModel(res.config.openrouter_stt_model);
      }
      if (res.config.openrouter_tts_model) {
        setOpenRouterTtsModel(res.config.openrouter_tts_model);
      }
    } catch {
      setStatusMsg("ไม่สามารถโหลดสถานะ Engine ได้");
    }
  }, [token]);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth]);

  const applyPreset = async (mode: "cloud" | "local") => {
    setBusy(true);
    setStatusMsg("");
    try {
      await apiFetch<EngineConfig>(`/engine/preset/${mode}`, { method: "POST" }, token);
      await loadHealth();
      setStatusMsg(
        mode === "cloud"
          ? "สลับเป็น Cloud Studio Mode เรียบร้อย"
          : "สลับเป็น 100% Private Local Mode เรียบร้อย"
      );
    } catch (e) {
      setStatusMsg(`สลับโหมดไม่สำเร็จ: ${String(e)}`);
    } finally {
      setBusy(false);
    }
  };

  const updateProvider = async (patch: Partial<EngineConfig>) => {
    setBusy(true);
    setStatusMsg("");
    try {
      await apiFetch<EngineConfig>(
        "/engine/config",
        {
          method: "PUT",
          body: JSON.stringify(patch),
        },
        token
      );
      await loadHealth();
      setStatusMsg("อัปเดต Provider แบบ Runtime แล้ว (ไม่ต้องรีสตาร์ทเซิร์ฟเวอร์)");
    } catch (e) {
      setStatusMsg(`อัปเดตไม่สำเร็จ: ${String(e)}`);
    } finally {
      setBusy(false);
    }
  };

  const runBenchmark = async () => {
    setBusy(true);
    try {
      const res = await apiFetch<{ embed_ms: number; rag_query_ms: number }>(
        "/engine/benchmark",
        { method: "POST" },
        token
      );
      setBenchmark(res);
      await loadHealth();
    } finally {
      setBusy(false);
    }
  };

  const saveSecrets = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: Record<string, string> = {};
    for (const [k, v] of Object.entries(secretDrafts)) {
      if (v.trim()) payload[k] = v.trim();
    }
    if (Object.keys(payload).length === 0) return;
    setBusy(true);
    setStatusMsg("");
    try {
      const res = await apiFetch<{ items: SecretStatusItem[] }>(
        "/engine/secrets",
        { method: "PUT", body: JSON.stringify(payload) },
        token
      );
      setSecretsStatus(res.items);
      setSecretDrafts({});
      await loadHealth();
      setStatusMsg("บันทึก API Keys ลงในแอปเรียบร้อยแล้ว พร้อมใช้งานทันที");
    } catch (err) {
      setStatusMsg(`บันทึก API Keys ไม่สำเร็จ: ${String(err)}`);
    } finally {
      setBusy(false);
    }
  };

  const handleStartF5Tts = async () => {
    setStartingF5(true);
    setStatusMsg("");
    try {
      const res = await apiFetch<{ status: string; online: boolean; detail: string }>(
        "/engine/f5-tts/start",
        { method: "POST" },
        token
      );
      await loadHealth();
      setStatusMsg(res.detail);
    } catch (e) {
      setStatusMsg(`เปิดเซิร์ฟเวอร์ F5-TTS-Thai ไม่สำเร็จ: ${String(e)}`);
    } finally {
      setStartingF5(false);
    }
  };

  const handleSystemReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (resetConfirmText.trim().toUpperCase() !== "RESET" || resettingSystem) return;
    setResettingSystem(true);
    setStatusMsg("");
    try {
      const res = await apiFetch<SystemResetResponse>(
        "/engine/reset",
        {
          method: "POST",
          body: JSON.stringify({
            ...resetOpts,
            confirm_text: resetConfirmText.trim(),
          }),
        },
        token
      );
      setResetConfirmText("");
      setBenchmark(null);
      await loadHealth();
      setStatusMsg(`${res.detail} (${res.reset_scopes.join(", ")})`);
    } catch (err) {
      let detail = err instanceof Error ? err.message : String(err);
      try {
        const parsed = JSON.parse(detail) as { detail?: string };
        if (parsed?.detail) detail = parsed.detail;
      } catch {
        // Keep raw error string
      }
      setStatusMsg(`รีเซ็ตระบบไม่สำเร็จ: ${detail}`);
    } finally {
      setResettingSystem(false);
    }
  };

  const cfg = health?.config;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-3xl font-bold">Hybrid Engine Switchboard</h1>
          <p className="mt-1 text-sm text-[var(--ink-umber)]">
            สลับระหว่าง Cloud API และ Local GPU แบบเรียลไทม์ พร้อมตรวจสอบ VRAM และความหน่วง
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadHealth}
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-xl border border-[var(--border-warm)] bg-[var(--bg-card)] px-4 py-2 text-sm font-medium hover:border-[var(--accent-amber)]"
          >
            <RefreshCw className="h-4 w-4" />
            รีเฟรชสถานะ
          </button>
          <button
            type="button"
            onClick={runBenchmark}
            disabled={busy}
            className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent-amber)] px-4 py-2 text-sm font-medium text-[#fffdf9] hover:bg-[var(--accent-honey)]"
          >
            <Gauge className="h-4 w-4" />
            ทดสอบความหน่วงจริง
          </button>
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-2xl border border-[var(--accent-amber)]/40 bg-[#fdf5e8] px-4 py-3 text-sm text-[var(--accent-honey)]">
          {statusMsg}
        </div>
      )}

      {/* Preset Mode Selector */}
      <section className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <button
          type="button"
          onClick={() => applyPreset("cloud")}
          disabled={busy}
          className={`rounded-3xl border p-6 text-left transition-all ${
            cfg?.app_mode === "cloud"
              ? "border-[var(--accent-amber)] bg-[#fdf6ea] shadow-sm"
              : "border-[var(--border-warm)] bg-[var(--bg-card)] hover:border-[var(--accent-amber)]"
          }`}
        >
          <div className="flex items-center justify-between">
            <Cloud className="h-6 w-6 text-[var(--accent-amber)]" />
            {cfg?.app_mode === "cloud" && (
              <span className="rounded-full bg-[var(--accent-amber)] px-2.5 py-0.5 text-xs font-medium text-white">
                กำลังใช้งาน
              </span>
            )}
          </div>
          <h2 className="mt-4 font-display text-xl font-bold">Cloud Studio Mode</h2>
          <p className="mt-1 text-sm text-[var(--ink-umber)]">
            OpenRouter (STT + LLM + โคลนเสียง TTS + Embedding) + Simli — ใช้คีย์ OpenRouter ตัวเดียวได้เกือบครบ
          </p>
        </button>

        <button
          type="button"
          onClick={() => applyPreset("local")}
          disabled={busy}
          className={`rounded-3xl border p-6 text-left transition-all ${
            cfg?.app_mode === "local"
              ? "border-[var(--accent-sage)] bg-[#eff6f1] shadow-sm"
              : "border-[var(--border-warm)] bg-[var(--bg-card)] hover:border-[var(--accent-sage)]"
          }`}
        >
          <div className="flex items-center justify-between">
            <ShieldCheck className="h-6 w-6 text-[var(--accent-sage)]" />
            {cfg?.app_mode === "local" && (
              <span className="rounded-full bg-[var(--accent-sage)] px-2.5 py-0.5 text-xs font-medium text-white">
                กำลังใช้งาน
              </span>
            )}
          </div>
          <h2 className="mt-4 font-display text-xl font-bold">100% Private Local Mode</h2>
          <p className="mt-1 text-sm text-[var(--ink-umber)]">
            Faster-Whisper + Ollama + F5-TTS-Thai + MuseTalk ข้อมูลทั้งหมดอยู่ในเครื่อง 100%
          </p>
        </button>

        <div
          className={`rounded-3xl border p-6 ${
            cfg?.app_mode === "custom"
              ? "border-[var(--accent-honey)] bg-[#f9efe1]"
              : "border-[var(--border-warm)] bg-[var(--bg-card)]"
          }`}
        >
          <div className="flex items-center justify-between">
            <Cpu className="h-6 w-6 text-[var(--accent-honey)]" />
            {cfg?.app_mode === "custom" && (
              <span className="rounded-full bg-[var(--accent-honey)] px-2.5 py-0.5 text-xs font-medium text-white">
                Custom Hybrid
              </span>
            )}
          </div>
          <h2 className="mt-4 font-display text-xl font-bold">Custom Hybrid</h2>
          <p className="mt-1 text-sm text-[var(--ink-umber)]">
            เลือกผสม Cloud และ Local แยกรายโมดูลได้อิสระจากตารางด้านล่าง
          </p>
          {cfg && (
            <label className="mt-4 flex items-center gap-2 text-xs font-medium text-[var(--ink-charcoal)]">
              <input
                type="checkbox"
                checked={cfg.auto_fallback_to_local}
                onChange={(e) =>
                  updateProvider({ auto_fallback_to_local: e.target.checked })
                }
                className="h-4 w-4 accent-[var(--accent-amber)]"
              />
              Auto-Fallback ไป Local อัตโนมัติหาก Cloud เกิน {cfg.cloud_timeout_seconds}s
            </label>
          )}
        </div>
      </section>

      {/* Per-module Selectors + Health Table */}
      {cfg && (
        <section className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6">
          <h3 className="font-display text-xl font-bold">ตั้งค่าและสถานะรายโมดูล</h3>
          <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-4">
              <label className="text-xs font-semibold uppercase text-[var(--ink-umber)]">
                1. หูฟัง (STT)
              </label>
              <select
                value={cfg.stt_provider}
                onChange={(e) =>
                  updateProvider({
                    stt_provider: e.target.value as EngineConfig["stt_provider"],
                  })
                }
                className="mt-2 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              >
                <option value="openrouter">OpenRouter STT (Whisper / Grok / Nemotron — ใช้คีย์เดียว)</option>
                <option value="deepgram">Deepgram Nova-2 (Cloud)</option>
                <option value="faster_whisper">Faster-Whisper + Silero VAD (Local)</option>
              </select>

              {cfg.stt_provider === "openrouter" && (
                <div className="mt-3 space-y-2 border-t border-[var(--border-warm)] pt-3">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={openRouterSttModel}
                      onChange={(e) => setOpenRouterSttModel(e.target.value)}
                      placeholder="เช่น mistralai/voxtral-mini-transcribe-3-0"
                      className="flex-1 rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      disabled={busy || !openRouterSttModel.trim()}
                      onClick={() => updateProvider({ openrouter_stt_model: openRouterSttModel.trim() })}
                      className="rounded-xl bg-[var(--accent-amber)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-honey)] disabled:opacity-50"
                    >
                      ใช้โมเดลนี้
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      "mistralai/voxtral-mini-transcribe-3-0",
                      "mistralai/voxtral-small-transcribe-3-0",
                      "nvidia/nemotron-3.5-transcribe",
                    ].map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        onClick={() => {
                          setOpenRouterSttModel(preset);
                          void updateProvider({ openrouter_stt_model: preset });
                        }}
                        className="rounded-full border border-[var(--border-warm)] bg-white px-2.5 py-0.5 text-[11px] text-[var(--ink-umber)] hover:border-[var(--accent-amber)]"
                      >
                        {preset}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-4">
              <label className="text-xs font-semibold uppercase text-[var(--ink-umber)]">
                2. สมองคิดคำตอบ (LLM)
              </label>
              <select
                value={cfg.llm_provider}
                onChange={(e) =>
                  updateProvider({
                    llm_provider: e.target.value as EngineConfig["llm_provider"],
                  })
                }
                className="mt-2 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              >
                <option value="gemini">Gemini 2.5 Flash (Cloud Direct)</option>
                <option value="openrouter">OpenRouter (Cloud Multi-Model)</option>
                <option value="ollama">Ollama / Typhoon 2 (Local GPU)</option>
              </select>

              {cfg.llm_provider === "openrouter" && (
                <div className="mt-3 space-y-2 border-t border-[var(--border-warm)] pt-3">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={openRouterModel}
                      onChange={(e) => setOpenRouterModel(e.target.value)}
                      placeholder="เช่น google/gemini-2.5-flash-lite"
                      className="flex-1 rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      disabled={busy || !openRouterModel.trim()}
                      onClick={() => updateProvider({ openrouter_model: openRouterModel.trim() })}
                      className="rounded-xl bg-[var(--accent-amber)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-honey)] disabled:opacity-50"
                    >
                      ใช้โมเดลนี้
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      "google/gemini-2.5-flash-lite",
                      "google/gemini-3-flash-preview",
                      "openai/gpt-4.1-mini",
                      "openai/gpt-4o-mini",
                    ].map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        onClick={() => {
                          setOpenRouterModel(preset);
                          void updateProvider({ openrouter_model: preset });
                        }}
                        className="rounded-full border border-[var(--border-warm)] bg-white px-2.5 py-0.5 text-[11px] text-[var(--ink-umber)] hover:border-[var(--accent-amber)]"
                      >
                        {preset}
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-4">
              <label className="text-xs font-semibold uppercase text-[var(--ink-umber)]">
                3. เสียงพูดพ่อแม่ (Voice Cloning TTS)
              </label>
              <select
                value={cfg.tts_provider}
                onChange={(e) =>
                  updateProvider({
                    tts_provider: e.target.value as EngineConfig["tts_provider"],
                  })
                }
                className="mt-2 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              >
                <option value="openrouter">OpenRouter Voice Cloning TTS (Fish Audio / Voxtral — ใช้คีย์เดียว)</option>
                <option value="elevenlabs">ElevenLabs Flash v2.5 (Cloud)</option>
                <option value="f5_tts">F5-TTS-Thai Server (Local GPU)</option>
              </select>

              {cfg.tts_provider === "openrouter" && (
                <div className="mt-3 space-y-2 border-t border-[var(--border-warm)] pt-3">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={openRouterTtsModel}
                      onChange={(e) => setOpenRouterTtsModel(e.target.value)}
                      placeholder="เช่น google/gemini-2.5-flash-tts"
                      className="flex-1 rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      disabled={busy || !openRouterTtsModel.trim()}
                      onClick={() => updateProvider({ openrouter_tts_model: openRouterTtsModel.trim() })}
                      className="rounded-xl bg-[var(--accent-amber)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-honey)] disabled:opacity-50"
                    >
                      ใช้โมเดลนี้
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      { id: "fish-audio/s2.1-pro", label: "fish-audio/s2.1-pro (โคลนเสียงอัด Cloud)" },
                      { id: "google/gemini-2.5-flash-tts", label: "google/gemini-2.5-flash-tts (เสียงสำเร็จรูป ZDR)" },
                      { id: "google/gemini-2.5-pro-tts", label: "google/gemini-2.5-pro-tts (เสียงสำเร็จรูป ZDR)" },
                      { id: "elevenlabs/eleven-flash-v2.5", label: "elevenlabs/eleven-flash-v2.5" },
                    ].map((preset) => (
                      <button
                        key={preset.id}
                        type="button"
                        onClick={() => {
                          setOpenRouterTtsModel(preset.id);
                          void updateProvider({ openrouter_tts_model: preset.id });
                        }}
                        className="rounded-full border border-[var(--border-warm)] bg-white px-2.5 py-0.5 text-[11px] text-[var(--ink-umber)] hover:border-[var(--accent-amber)]"
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>
                  <p className="text-[11px] text-[var(--ink-umber)]">
                    ทางเลือก 1 (fish-audio/s2.1-pro): โคลนเสียงอัดผ่าน OpenRouter (ต้องเปิด Non-ZDR) | ทางเลือก 2: เลือก F5-TTS-Thai ด้านบนเพื่อโคลนเสียงในการ์ดจอเครื่องตัวเองฟรี 100%
                  </p>
                </div>
              )}

              {cfg.tts_provider === "f5_tts" && (
                <div className="mt-3 space-y-2 border-t border-[var(--border-warm)] pt-3">
                  {(() => {
                    const ttsHealth = health?.providers.find((p) => p.module === "tts");
                    return (
                      <>
                        <p className="text-xs text-[var(--ink-umber)]">
                          สถานะ F5-TTS-Thai: {ttsHealth?.detail || "กำลังตรวจสอบ..."}
                        </p>
                        {ttsHealth?.status !== "online" && (
                          <button
                            type="button"
                            disabled={busy || startingF5}
                            onClick={() => void handleStartF5Tts()}
                            className="rounded-xl bg-[var(--accent-sage)] px-3 py-1.5 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50"
                          >
                            {startingF5 ? "กำลังเปิด F5-TTS-Thai..." : "เปิดเซิร์ฟเวอร์ F5-TTS-Thai (Local GPU)"}
                          </button>
                        )}
                      </>
                    );
                  })()}
                </div>
              )}
            </div>

            <div className="rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-4">
              <label className="text-xs font-semibold uppercase text-[var(--ink-umber)]">
                4. ใบหน้าวิดีโอ (Real-time Avatar)
              </label>
              <select
                value={cfg.avatar_provider}
                onChange={(e) =>
                  updateProvider({
                    avatar_provider: e.target.value as EngineConfig["avatar_provider"],
                  })
                }
                className="mt-2 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              >
                <option value="simli">Simli WebRTC Avatar (Cloud)</option>
                <option value="heygen">HeyGen Streaming Avatar (Cloud)</option>
                <option value="musetalk_local">MuseTalk + Idle Looper (Local GPU)</option>
              </select>
            </div>

            <div className="rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-4 md:col-span-2">
              <label className="text-xs font-semibold uppercase text-[var(--ink-umber)]">
                5. ความจำเวกเตอร์ (Embedding สำหรับ RAG &amp; Obsidian)
              </label>
              <select
                value={cfg.embedding_provider}
                onChange={(e) =>
                  updateProvider({
                    embedding_provider: e.target.value as EngineConfig["embedding_provider"],
                  })
                }
                className="mt-2 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-2 text-sm"
              >
                <option value="openrouter">OpenRouter Embedding (baai/bge-m3 — ค่าเริ่มต้น)</option>
                <option value="gemini">Gemini Embedding (Cloud Direct)</option>
                <option value="bge_m3_local">Local BAAI/bge-m3 (Ollama / SentenceTransformers)</option>
              </select>
            </div>
          </div>

          {/* Health Status List */}
          <div className="mt-6 space-y-2">
            {health?.providers.map((p) => (
              <div
                key={`${p.module}-${p.provider}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[var(--border-warm)] px-4 py-3 text-sm"
              >
                <div className="flex items-center gap-3">
                  <span
                    className={`h-2.5 w-2.5 rounded-full ${
                      p.status === "online"
                        ? "bg-[var(--accent-sage)]"
                        : p.status === "degraded" || p.status === "unconfigured"
                          ? "bg-[var(--accent-amber)]"
                          : "bg-[var(--accent-terracotta)]"
                    }`}
                  />
                  <span className="font-semibold uppercase text-[var(--ink-umber)]">
                    {p.module}
                  </span>
                  <span className="font-medium text-[var(--ink-charcoal)]">{p.provider}</span>
                  <span className="rounded-full bg-[var(--bg-linen)] px-2 py-0.5 text-xs">
                    {p.mode}
                  </span>
                </div>
                <div className="flex items-center gap-3 text-xs text-[var(--ink-umber)]">
                  <span>{p.detail}</span>
                  {p.latency_ms !== null && (
                    <span className="font-semibold text-[var(--ink-charcoal)]">
                      {p.latency_ms} ms
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* In-App API Keys Settings (for Desktop / Non-technical users) */}
      <form
        onSubmit={saveSecrets}
        className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <KeyRound className="h-5 w-5 text-[var(--accent-amber)]" />
            <h3 className="font-display text-xl font-bold">
              ตั้งค่า API Keys (บันทึกในแอปโดยตรง ไม่ต้องแก้ไฟล์ .env)
            </h3>
          </div>
          <button
            type="submit"
            disabled={busy}
            className="rounded-xl bg-[var(--accent-amber)] px-4 py-2 text-xs font-semibold text-white hover:bg-[var(--accent-honey)] disabled:opacity-50"
          >
            บันทึก API Keys
          </button>
        </div>
        <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
          {secretsStatus.map((item) => {
            const meta = SECRET_LABELS[item.key] || { label: item.key, placeholder: "..." };
            return (
              <div
                key={item.key}
                className="rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-3.5"
              >
                <div className="flex items-center justify-between text-xs">
                  <label className="font-semibold text-[var(--ink-charcoal)]">{meta.label}</label>
                  <span
                    className={
                      item.configured ? "text-[var(--accent-sage)]" : "text-[var(--ink-umber)]"
                    }
                  >
                    {item.configured ? `ตั้งค่าแล้ว (${item.preview})` : "ยังไม่ตั้งค่า"}
                  </span>
                </div>
                <input
                  type="password"
                  value={secretDrafts[item.key] || ""}
                  onChange={(e) =>
                    setSecretDrafts((prev) => ({ ...prev, [item.key]: e.target.value }))
                  }
                  placeholder={meta.placeholder}
                  className="mt-2 w-full rounded-xl border border-[var(--border-warm)] bg-white px-3 py-1.5 text-xs"
                />
              </div>
            );
          })}
        </div>
      </form>

      {/* GPU VRAM & Benchmark Readouts */}
      <section className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6">
          <div className="flex items-center gap-2">
            <HardDrive className="h-5 w-5 text-[var(--accent-amber)]" />
            <h3 className="font-display text-lg font-bold">GPU VRAM Monitor (Local)</h3>
          </div>
          <div className="mt-4 space-y-3">
            {health?.gpus.length ? (
              health.gpus.map((gpu) => {
                const pct = Math.round((gpu.memory_used_mb / gpu.memory_total_mb) * 100);
                return (
                  <div key={gpu.index} className="space-y-1.5">
                    <div className="flex justify-between text-xs font-medium">
                      <span>
                        GPU {gpu.index}: {gpu.name}
                      </span>
                      <span>
                        {gpu.memory_used_mb} / {gpu.memory_total_mb} MB ({pct}%)
                      </span>
                    </div>
                    <div className="h-2.5 w-full overflow-hidden rounded-full bg-[var(--bg-linen)]">
                      <div
                        className="h-full rounded-full bg-[var(--accent-amber)]"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })
            ) : (
              <p className="text-sm text-[var(--ink-umber)]">ไม่พบข้อมูล NVIDIA GPU</p>
            )}
          </div>
        </div>

        <div className="rounded-3xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-6">
          <div className="flex items-center gap-2">
            <Activity className="h-5 w-5 text-[var(--accent-sage)]" />
            <h3 className="font-display text-lg font-bold">RAG & Qdrant Telemetry</h3>
          </div>
          <div className="mt-4 space-y-2 text-sm">
            <p>
              โหมด Vector DB:{" "}
              <span className="font-semibold text-[var(--accent-honey)]">
                {health?.qdrant_mode || "-"}
              </span>
            </p>
            {benchmark ? (
              <div className="mt-3 grid grid-cols-2 gap-3">
                <div className="rounded-2xl bg-[var(--bg-linen)] p-3">
                  <p className="text-xs text-[var(--ink-umber)]">Embedding Latency</p>
                  <p className="mt-1 text-xl font-bold">{benchmark.embed_ms} ms</p>
                </div>
                <div className="rounded-2xl bg-[var(--bg-linen)] p-3">
                  <p className="text-xs text-[var(--ink-umber)]">Qdrant Retrieval</p>
                  <p className="mt-1 text-xl font-bold">{benchmark.rag_query_ms} ms</p>
                </div>
              </div>
            ) : (
              <p className="text-xs text-[var(--ink-umber)]">
                กดปุ่ม “ทดสอบความหน่วงจริง” ด้านบนเพื่อวัดเวลาดึงข้อมูลความจำครอบครัว
              </p>
            )}
          </div>
        </div>
      </section>

      {/* System Reset & Factory Reset */}
      <form
        onSubmit={handleSystemReset}
        className="rounded-3xl border border-[#c24f38]/30 bg-[var(--bg-card)] p-6"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="h-5 w-5 text-[var(--accent-terracotta)]" />
            <div>
              <h3 className="font-display text-xl font-bold text-[var(--ink-charcoal)]">
                ระบบรีเซ็ตข้อมูล &amp; คืนค่าเริ่มต้น (System Reset)
              </h3>
              <p className="text-xs text-[var(--ink-umber)]">
                เลือกล้างเฉพาะข้อมูลทดสอบ หรือคืนค่าโรงงานทั้งหมด (ข้อมูลที่เลือกจะถูกลบถาวร)
              </p>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() =>
                setResetOpts({
                  reset_call_history: true,
                  reset_memories: true,
                  reseed_sample_memories: true,
                  reset_profiles_and_media: true,
                  reset_engine_config: true,
                  clear_api_keys: false,
                })
              }
              className="rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-1.5 text-xs font-medium text-[var(--ink-charcoal)] hover:border-[var(--accent-amber)]"
            >
              เลือกค่าแนะนำ (ล้างข้อมูลทดสอบ เก็บ API Keys)
            </button>
            <button
              type="button"
              onClick={() =>
                setResetOpts({
                  reset_call_history: true,
                  reset_memories: true,
                  reseed_sample_memories: true,
                  reset_profiles_and_media: true,
                  reset_engine_config: true,
                  clear_api_keys: true,
                })
              }
              className="rounded-xl border border-[#c24f38]/30 bg-[#fdf1ed] px-3 py-1.5 text-xs font-medium text-[var(--accent-terracotta)] hover:bg-[#fae2dc]"
            >
              เลือกทั้งหมด (Factory Reset)
            </button>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-2.5 md:grid-cols-2">
          <label className="flex cursor-pointer items-start gap-2.5 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-3 text-xs">
            <input
              type="checkbox"
              checked={resetOpts.reset_call_history || resetOpts.reset_profiles_and_media}
              disabled={resetOpts.reset_profiles_and_media}
              onChange={(e) =>
                setResetOpts((prev) => ({ ...prev, reset_call_history: e.target.checked }))
              }
              className="mt-0.5 h-4 w-4 accent-[var(--accent-terracotta)]"
            />
            <span>
              <strong className="block text-[var(--ink-charcoal)]">
                ล้างประวัติการโทร บทสนทนา และความจำหลังวางสาย
              </strong>
              ลบรายการ Call History และ Episodic Memories ใน Qdrant
            </span>
          </label>

          <div className="rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-3 text-xs">
            <label className="flex cursor-pointer items-start gap-2.5">
              <input
                type="checkbox"
                checked={resetOpts.reset_memories}
                onChange={(e) =>
                  setResetOpts((prev) => ({ ...prev, reset_memories: e.target.checked }))
                }
                className="mt-0.5 h-4 w-4 accent-[var(--accent-terracotta)]"
              />
              <span>
                <strong className="block text-[var(--ink-charcoal)]">
                  ล้างคลังความจำหลักของครอบครัว (Core Memories)
                </strong>
                รีเซ็ตความทรงจำทั้งหมดใน Qdrant
              </span>
            </label>
            {resetOpts.reset_memories && (
              <label className="mt-2 ml-6 flex cursor-pointer items-center gap-2 text-[11px] text-[var(--ink-umber)]">
                <input
                  type="checkbox"
                  checked={resetOpts.reseed_sample_memories}
                  onChange={(e) =>
                    setResetOpts((prev) => ({
                      ...prev,
                      reseed_sample_memories: e.target.checked,
                    }))
                  }
                  className="h-3.5 w-3.5 accent-[var(--accent-amber)]"
                />
                <span>เติมความทรงจำตัวอย่างเริ่มต้นกลับเข้าไปหลังล้าง</span>
              </label>
            )}
          </div>

          <label className="flex cursor-pointer items-start gap-2.5 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-3 text-xs">
            <input
              type="checkbox"
              checked={resetOpts.reset_profiles_and_media}
              onChange={(e) =>
                setResetOpts((prev) => ({
                  ...prev,
                  reset_profiles_and_media: e.target.checked,
                  reset_call_history: e.target.checked ? true : prev.reset_call_history,
                }))
              }
              className="mt-0.5 h-4 w-4 accent-[var(--accent-terracotta)]"
            />
            <span>
              <strong className="block text-[var(--ink-charcoal)]">
                คืนค่าโปรไฟล์พ่อแม่/ญาติ/ลูกหลาน &amp; ลบสื่อที่อัปโหลด
              </strong>
              กลับเป็นพ่อแม่ + ลูก 3 คนเริ่มต้น และลบไฟล์เสียงอัด/รูป/วิดีโอทั้งหมด
            </span>
          </label>

          <label className="flex cursor-pointer items-start gap-2.5 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-3 text-xs">
            <input
              type="checkbox"
              checked={resetOpts.reset_engine_config}
              onChange={(e) =>
                setResetOpts((prev) => ({ ...prev, reset_engine_config: e.target.checked }))
              }
              className="mt-0.5 h-4 w-4 accent-[var(--accent-terracotta)]"
            />
            <span>
              <strong className="block text-[var(--ink-charcoal)]">
                คืนค่าโหมด AI Engine และชื่อโมเดลเริ่มต้น
              </strong>
              สลับกลับเป็น Cloud Preset (`gemini-2.5-flash-lite` + `gemini-2.5-flash-tts`)
            </span>
          </label>

          <label className="flex cursor-pointer items-start gap-2.5 rounded-2xl border border-[#c24f38]/25 bg-[#fdf1ed] p-3 text-xs md:col-span-2">
            <input
              type="checkbox"
              checked={resetOpts.clear_api_keys}
              onChange={(e) =>
                setResetOpts((prev) => ({ ...prev, clear_api_keys: e.target.checked }))
              }
              className="mt-0.5 h-4 w-4 accent-[var(--accent-terracotta)]"
            />
            <span>
              <strong className="block text-[var(--accent-terracotta)]">
                ล้าง API Keys ทั้งหมดออกจากระบบและไฟล์ .env
              </strong>
              (ระวัง: ต้องกรอก OpenRouter / Simli / Deepgram Key ใหม่อีกครั้งหลังรีเซ็ต)
            </span>
          </label>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <input
            type="text"
            value={resetConfirmText}
            onChange={(e) => setResetConfirmText(e.target.value)}
            placeholder="พิมพ์ RESET เพื่อยืนยัน"
            className="w-full rounded-xl border border-[#c24f38]/30 bg-white px-3.5 py-2 text-sm sm:w-64 focus:border-[var(--accent-terracotta)] focus:outline-none"
          />
          <button
            type="submit"
            disabled={
              resettingSystem ||
              busy ||
              resetConfirmText.trim().toUpperCase() !== "RESET"
            }
            className="inline-flex items-center gap-2 rounded-xl bg-[var(--accent-terracotta)] px-5 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-45"
          >
            <RotateCcw className="h-4 w-4" />
            {resettingSystem ? "กำลังรีเซ็ตระบบ..." : "ยืนยันการรีเซ็ตระบบ"}
          </button>
        </div>
      </form>
    </div>
  );
}

export default function AdminEnginePage() {
  return <AdminShell>{(token) => <EngineSwitchboardContent token={token} />}</AdminShell>;
}
