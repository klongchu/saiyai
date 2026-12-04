"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { motion, AnimatePresence } from "framer-motion";
import {
  Captions,
  Mic,
  MicOff,
  PhoneOff,
  Send,
  Video,
  VideoOff,
  MessageSquare,
} from "lucide-react";
import { InfinityThread } from "@/components/brand/InfinityThread";
import { CallState, SeamlessAvatarPlayer } from "@/components/call/SeamlessAvatarPlayer";
import { useSimliAvatar } from "@/hooks/useSimliAvatar";
import { useVoiceActivity } from "@/hooks/useVoiceActivity";
import {
  apiFetch,
  CallMode,
  CallStartResponse,
  getWsBaseUrl,
  ParentRole,
} from "@/lib/api";

interface VideoCallRoomProps {
  role?: ParentRole;
  initialMode?: CallMode;
  memberSlug?: string;
}

export function VideoCallRoom({
  role,
  initialMode,
  memberSlug,
}: VideoCallRoomProps) {
  const router = useRouter();
  const [resolvedInit, setResolvedInit] = useState<{
    role: ParentRole;
    mode: CallMode;
    member: string;
  } | null>(null);
  const activeRole = resolvedInit?.role || role || "";

  const [phase, setPhase] = useState<"connecting" | "active" | "ended">("connecting");
  const [callData, setCallData] = useState<CallStartResponse | null>(null);
  const [callMode, setCallMode] = useState<CallMode>(initialMode || "video");
  const [callState, setCallState] = useState<CallState>("LISTENING");
  const [elapsedSec, setElapsedSec] = useState<number>(0);
  const [subtitle, setSubtitle] = useState<string>("");
  const [showSubtitles, setShowSubtitles] = useState<boolean>(true);
  const [micEnabled, setMicEnabled] = useState<boolean>(true);
  const [camEnabled, setCamEnabled] = useState<boolean>((initialMode || "video") === "video");

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const resolvedMode: CallMode =
      initialMode || (sp.get("mode") === "voice" ? "voice" : "video");
    setResolvedInit({
      role: role || sp.get("role") || "mother",
      mode: resolvedMode,
      member: memberSlug || sp.get("member") || "",
    });
    setCallMode(resolvedMode);
    setCamEnabled(resolvedMode === "video");

    if (
      !window.isSecureContext &&
      window.location.hostname !== "localhost" &&
      window.location.hostname !== "127.0.0.1"
    ) {
      setHttpsRedirectUrl(
        `https://${window.location.hostname}:3443${window.location.pathname}${window.location.search}`
      );
    }
  }, [role, initialMode, memberSlug]);
  const [showTextBox, setShowTextBox] = useState<boolean>(false);
  const [draftText, setDraftText] = useState<string>("");
  const [httpsRedirectUrl, setHttpsRedirectUrl] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [endSummary, setEndSummary] = useState<string>("");
  const [simliToken, setSimliToken] = useState<string | null>(null);
  const [simliStatusDetail, setSimliStatusDetail] = useState<string>("");

  const wsRef = useRef<WebSocket | null>(null);
  const selfVideoRef = useRef<HTMLVideoElement | null>(null);
  const selfStreamRef = useRef<MediaStream | null>(null);
  const gotAudioInTurnRef = useRef<boolean>(false);
  const feedPcm24kRef = useRef<(base64Data: string) => boolean>(() => false);
  const clearSimliAudioRef = useRef<() => void>(() => {});

  const sendUtterance = useCallback((text: string) => {
    const clean = text.trim();
    if (!clean || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    setSubtitle(`ลูก: ${clean}`);
    wsRef.current.send(JSON.stringify({ type: "child_utterance", text: clean }));
  }, []);

  const sendAudioUtterance = useCallback((pcm16Base64: string) => {
    if (!pcm16Base64 || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    setSubtitle("กำลังฟังและถอดเสียง...");
    wsRef.current.send(JSON.stringify({ type: "child_audio", pcm16_b64: pcm16Base64 }));
  }, []);

  const sendBargeIn = useCallback((durationMs: number) => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(
      JSON.stringify({ type: "barge_in", speech_duration_ms: durationMs })
    );
  }, []);

  const {
    micLevel,
    parentAudioLevel,
    micPermission,
    interimTranscript,
    enqueuePcm24k,
    flushAudio,
    speakFallbackTh,
  } = useVoiceActivity({
    enabled: phase === "active" && micEnabled,
    isParentSpeaking: callState === "SPEAKING",
    onFinalUtterance: sendUtterance,
    onAudioUtterance: sendAudioUtterance,
    onBargeIn: sendBargeIn,
  });

  const simliEnabled =
    callMode === "video" &&
    callData?.engine_config.avatar_provider === "simli" &&
    Boolean(simliToken);

  const { simliVideoRef, simliAudioRef, simliReady, feedPcm24k, clearSimliAudio } =
    useSimliAvatar({
      enabled: simliEnabled,
      sessionToken: simliToken,
      onFallbackPcm24k: enqueuePcm24k,
    });
  feedPcm24kRef.current = feedPcm24k;
  clearSimliAudioRef.current = clearSimliAudio;

  // Live call timer
  useEffect(() => {
    if (phase !== "active") return;
    const timer = setInterval(() => setElapsedSec((s) => s + 1), 1000);
    return () => clearInterval(timer);
  }, [phase]);

  // Self-camera preview PiP (only in video mode)
  useEffect(() => {
    if (phase !== "active" || callMode !== "video" || !camEnabled) {
      if (selfStreamRef.current) {
        selfStreamRef.current.getTracks().forEach((t) => t.stop());
        selfStreamRef.current = null;
      }
      return;
    }

    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      setCamEnabled(false);
      return;
    }

    let cancelled = false;
    navigator.mediaDevices
      .getUserMedia({ video: { width: 480, height: 360, facingMode: "user" } })
      .then((stream) => {
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        selfStreamRef.current = stream;
        if (selfVideoRef.current) {
          selfVideoRef.current.srcObject = stream;
          void selfVideoRef.current.play().catch(() => undefined);
        }
      })
      .catch(() => {
        setCamEnabled(false);
      });

    return () => {
      cancelled = true;
      if (selfStreamRef.current) {
        selfStreamRef.current.getTracks().forEach((t) => t.stop());
        selfStreamRef.current = null;
      }
    };
  }, [phase, callMode, camEnabled]);

  // Start call session & open WebSocket
  useEffect(() => {
    if (!resolvedInit) return;
    let active = true;
    let ws: WebSocket | null = null;

    const init = async () => {
      try {
        const res = await apiFetch<CallStartResponse>("/calls/start", {
          method: "POST",
          body: JSON.stringify({
            parent_role: resolvedInit.role,
            call_mode: resolvedInit.mode,
            member_slug: resolvedInit.member,
          }),
        });
        if (!active) return;
        setCallData(res);
        setCallMode(res.call_mode || resolvedInit.mode);
        setSimliToken(res.simli_session_token || null);
        setSimliStatusDetail(res.simli_detail || "");

        ws = new WebSocket(`${getWsBaseUrl()}${res.ws_path}`);
        wsRef.current = ws;

        ws.onopen = () => {
          if (!active) return;
          setTimeout(() => {
            if (active) setPhase("active");
          }, 800);
        };

        ws.onmessage = (event) => {
          try {
            const payload = JSON.parse(event.data);
            if (payload.type === "state") {
              if (payload.state === "THINKING") {
                gotAudioInTurnRef.current = false;
              }
              setCallState(payload.state as CallState);
            } else if (payload.type === "call_mode" && payload.call_mode) {
              setCallMode(payload.call_mode as CallMode);
            } else if (payload.type === "child_transcript" && payload.text) {
              setSubtitle(`ลูก: ${payload.text}`);
            } else if (payload.type === "subtitle") {
              setSubtitle(payload.text || "");
            } else if (payload.type === "audio_chunk" && payload.data_b64) {
              gotAudioInTurnRef.current = true;
              if (!feedPcm24kRef.current(payload.data_b64)) {
                enqueuePcm24k(payload.data_b64);
              }
            } else if (payload.type === "control" && payload.action === "flush_audio") {
              clearSimliAudioRef.current();
              flushAudio();
            } else if (payload.type === "parent_turn_complete" && payload.text) {
              setSubtitle(payload.text);
              if (!gotAudioInTurnRef.current) {
                speakFallbackTh(payload.text);
              }
              gotAudioInTurnRef.current = false;
            }
          } catch {
            // ignore malformed frame
          }
        };

        ws.onerror = () => {
          if (active) {
            setErrorMsg("การเชื่อมต่อสายสนทนาขัดข้อง กรุณาตรวจสอบ Backend");
          }
        };
      } catch {
        if (active) {
          setErrorMsg("ไม่สามารถเชื่อมต่อเซิร์ฟเวอร์สายใยได้ในขณะนี้");
        }
      }
    };

    void init();

    return () => {
      active = false;
      clearSimliAudioRef.current();
      flushAudio();
      if (ws) ws.close();
    };
  }, [resolvedInit, enqueuePcm24k, flushAudio, speakFallbackTh]);

  const toggleCallMode = () => {
    const nextMode: CallMode = callMode === "video" ? "voice" : "video";
    setCallMode(nextMode);
    setCamEnabled(nextMode === "video");
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "set_call_mode", call_mode: nextMode }));
    }
    if (
      nextMode === "video" &&
      callData &&
      callData.engine_config.avatar_provider === "simli" &&
      !simliToken
    ) {
      void apiFetch<{
        simli_session_token?: string | null;
        simli_detail?: string;
      }>(`/calls/${callData.session_id}/simli-session`, { method: "POST" })
        .then((res) => {
          setSimliToken(res.simli_session_token || null);
          setSimliStatusDetail(res.simli_detail || "");
        })
        .catch(() => undefined);
    }
  };

  const formattedTime = `${String(Math.floor(elapsedSec / 60)).padStart(2, "0")}:${String(
    elapsedSec % 60
  ).padStart(2, "0")}`;

  const handleHangUp = async () => {
    clearSimliAudioRef.current();
    flushAudio();
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    if (callData) {
      try {
        const res = await apiFetch<{ summary_th: string }>(`/calls/${callData.session_id}/end`, {
          method: "POST",
        });
        setEndSummary(res.summary_th || "");
      } catch {
        // proceed to summary view
      }
    }
    setPhase("ended");
    setTimeout(() => router.push("/"), 2200);
  };

  const handleTextSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!draftText.trim()) return;
    sendUtterance(draftText);
    setDraftText("");
  };

  const displayName =
    callData?.parent_profile.display_name_th ||
    (activeRole === "father" ? "คุณพ่อ" : activeRole === "mother" ? "คุณแม่" : "คนในครอบครัว");

  if (phase === "connecting") {
    return (
      <div className="bg-heirloom-canvas flex min-h-[100dvh] flex-col items-center justify-center px-6 text-center">
        <div className="glass-warm relative flex max-w-md flex-col items-center rounded-[2rem] px-8 py-10">
          <div className="relative flex items-center justify-center">
            <span className="animate-ripple-slow pointer-events-none absolute h-28 w-28 rounded-full border border-[#c6832d]/35" />
            <InfinityThread size="lg" animated />
          </div>
          <h1 className="mt-8 font-display text-3xl font-bold tracking-tight text-[var(--ink-charcoal)]">
            กำลังต่อสายถึง{displayName}...
          </h1>
          <p className="mt-2.5 text-base text-[var(--ink-umber)]">
            สายใยกำลังเตรียมห้องสนทนาที่อบอุ่นให้ลูก
          </p>
          {errorMsg && (
            <div className="mt-6 w-full rounded-2xl border border-[#c24f38]/30 bg-[#fdf1ed] px-5 py-3.5 text-sm text-[var(--accent-terracotta)]">
              <p>{errorMsg}</p>
              <div className="mt-2.5">
                <button
                  onClick={() => router.push("/")}
                  className="font-semibold underline hover:no-underline"
                >
                  กลับหน้าหลัก
                </button>
              </div>
            </div>
          )}
          {httpsRedirectUrl && (
            <div className="mt-4 w-full rounded-2xl border border-[var(--accent-amber)]/40 bg-[#fdf5e8] px-4 py-3 text-xs text-[var(--ink-charcoal)]">
              <p>เปิดจากเครื่องอื่นผ่าน HTTP เบราว์เซอร์จะบล็อกกล้องและไมค์อัตโนมัติ</p>
              <a
                href={httpsRedirectUrl}
                className="btn-gold mt-2.5 inline-flex items-center justify-center rounded-xl px-4 py-2 text-xs font-semibold"
              >
                สลับเป็น HTTPS เพื่อเปิดกล้องและไมค์
              </a>
            </div>
          )}
        </div>
      </div>
    );
  }

  if (phase === "ended") {
    return (
      <div className="bg-heirloom-canvas flex min-h-[100dvh] flex-col items-center justify-center px-6 text-center">
        <div className="glass-warm flex max-w-md flex-col items-center rounded-[2rem] px-8 py-10">
          <InfinityThread size="md" animated={false} />
          <h2 className="mt-6 font-display text-3xl font-bold tracking-tight text-[var(--ink-charcoal)]">
            วางสายเรียบร้อยแล้วนะลูก
          </h2>
          <p className="mt-2.5 text-base leading-relaxed text-[var(--ink-umber)]">
            สายใยกำลังบันทึกความทรงจำการคุยวันนี้ไว้ให้{displayName}จำได้ในครั้งหน้า...
          </p>
          {endSummary && (
            <p className="mt-4 w-full rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-linen)]/80 px-4 py-2.5 text-sm text-[var(--ink-charcoal)]">
              {endSummary}
            </p>
          )}
        </div>
      </div>
    );
  }

  return (
    <div
      className="relative flex h-[100dvh] w-screen flex-col overflow-hidden text-[#faf6f0]"
      style={{
        background:
          "radial-gradient(circle at 50% 25%, #2d2118 0%, #17110d 72%, #110c09 100%)",
      }}
    >
      {/* Top Candlelit HUD */}
      <div className="pointer-events-none absolute top-4 left-4 right-4 z-20 flex items-start justify-between gap-3 sm:top-5 sm:left-6 sm:right-6">
        <div className="glass-dark pointer-events-auto flex items-center gap-3.5 rounded-2xl px-4 py-2.5">
          <span
            className={`status-pulse h-2.5 w-2.5 rounded-full ${
              callState === "SPEAKING"
                ? "bg-[#65a87a] text-[#65a87a]"
                : callState === "THINKING"
                  ? "animate-pulse bg-[#e2a452] text-[#e2a452]"
                  : "bg-[#d99b4e] text-[#d99b4e]"
            }`}
          />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <p className="font-display text-base font-semibold leading-tight tracking-tight text-[#fffaf2]">
                {displayName}
              </p>
              {callData?.caller_member && (
                <span className="rounded-full border border-[#e2aa57]/25 bg-[#4b382a]/85 px-2.5 py-0.5 text-[11px] font-medium text-[#f4d7ad]">
                  สายของ {callData.caller_member.display_name_th}
                </span>
              )}
              <span className="tabular-nums rounded-full border border-[#e4d9c9]/15 bg-[#291e16]/80 px-2.5 py-0.5 text-[11px] font-medium text-[#e4c496]">
                {formattedTime}
              </span>
            </div>
            <p className="mt-0.5 text-xs text-[#d6c6b3]">
              {callState === "LISTENING" && "กำลังฟังลูกพูด..."}
              {callState === "THINKING" && "กำลังคิดคำตอบ..."}
              {callState === "SPEAKING" && "กำลังคุยกับลูก"}
              {callState === "INTERRUPTED" && "กำลังสลับมารับฟังลูก"}
            </p>
          </div>
        </div>

        {/* Child PiP Self Camera (shown in video mode only) */}
        {callMode === "video" && (
          <div className="pointer-events-auto relative h-28 w-24 overflow-hidden rounded-2xl border border-[#e8c690]/35 bg-[#241b15] shadow-[0_18px_36px_-10px_rgba(0,0,0,0.7)] ring-1 ring-white/10 sm:h-36 sm:w-28">
            {camEnabled ? (
              <video
                ref={selfVideoRef}
                autoPlay
                muted
                playsInline
                className="h-full w-full -scale-x-100 object-cover"
              />
            ) : (
              <button
                type="button"
                onClick={() => setCamEnabled(true)}
                className="flex h-full w-full flex-col items-center justify-center px-2 text-center text-[11px] text-[#e8c690] hover:bg-white/5"
              >
                <span>ปิดกล้อง</span>
                <span className="mt-0.5 text-[10px] text-[#cbbba8]">(แตะเพื่อเปิด)</span>
              </button>
            )}
          </div>
        )}
      </div>

      {httpsRedirectUrl && (
        <div className="glass-dark absolute top-22 left-1/2 z-30 flex w-[92%] max-w-lg -translate-x-1/2 flex-wrap items-center justify-between gap-2.5 rounded-2xl border border-[#e2aa57]/35 px-4 py-2.5 text-xs text-[#fffaf2]">
          <span>เปิดผ่าน HTTP บนเครื่องอื่น: กล้อง/ไมค์ถูกบล็อกโดยเบราว์เซอร์</span>
          <a
            href={httpsRedirectUrl}
            className="btn-gold rounded-xl px-3.5 py-1.5 text-xs font-semibold"
          >
            สลับเป็น HTTPS
          </a>
        </div>
      )}

      {!httpsRedirectUrl && micEnabled && micPermission === "denied" && (
        <div className="glass-dark absolute top-22 left-1/2 z-30 w-[92%] max-w-lg -translate-x-1/2 rounded-2xl border border-[#e2aa57]/35 px-4 py-2.5 text-center text-xs text-[#f4d7ad]">
          เบราว์เซอร์ยังไม่อนุญาตใช้ไมโครโฟน — กดไอคอนรูปกุญแจ/ตั้งค่าข้างแถบ URL เพื่อกดอนุญาตไมโครโฟนและกล้อง (หรือกดไอคอนแชทด้านล่างเพื่อพิมพ์คุย)
        </div>
      )}

      {/* Main Seamless Avatar Stage */}
      <div className="relative flex-1 p-2.5 sm:p-5">
        <SeamlessAvatarPlayer
          role={callData?.parent_profile.role || activeRole || "mother"}
          displayNameTh={displayName}
          nicknameTh={callData?.parent_profile.nickname_th || ""}
          selfPronoun={
            callData?.parent_profile.self_pronoun ||
            (activeRole === "father" ? "พ่อ" : activeRole === "mother" ? "แม่" : "")
          }
          idleVideoUrl={callData?.parent_profile.idle_video_url || ""}
          portraitUrl={callData?.parent_profile.portrait_url || ""}
          callState={callState}
          callMode={callMode}
          speechLevel={parentAudioLevel}
          simliVideoRef={simliVideoRef}
          simliAudioRef={simliAudioRef}
          simliReady={simliReady}
          simliStatusText={
            callMode === "video" &&
            callData?.engine_config.avatar_provider === "simli" &&
            !simliReady &&
            (callData?.simli_status === "pending" ||
              callData?.simli_status === "processing" ||
              callData?.simli_status === "queued")
              ? simliStatusDetail
              : ""
          }
        />

        {/* Thai Subtitles Overlay */}
        <AnimatePresence>
          {showSubtitles && (subtitle || interimTranscript) && (
            <motion.div
              initial={{ opacity: 0, y: 12, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.98 }}
              transition={{ duration: 0.2 }}
              className="glass-dark pointer-events-none absolute bottom-24 left-1/2 z-20 w-[92%] max-w-2xl -translate-x-1/2 rounded-2xl px-6 py-3.5 text-center"
            >
              {interimTranscript ? (
                <p className="text-sm font-medium text-[#e8c38e] sm:text-base">
                  ลูก: {interimTranscript}
                </p>
              ) : (
                <p className="text-base font-medium leading-relaxed text-[#fffaf2] sm:text-xl">
                  {subtitle}
                </p>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Optional Quick Text Input Drawer (useful when testing without microphone) */}
      {showTextBox && (
        <form
          onSubmit={handleTextSubmit}
          className="glass-dark z-30 mx-auto mb-3 flex w-[92%] max-w-xl items-center gap-2 rounded-2xl px-3.5 py-2"
        >
          <input
            type="text"
            value={draftText}
            onChange={(e) => setDraftText(e.target.value)}
            placeholder={`พิมพ์ข้อความคุยกับ${displayName}ได้เลย...`}
            className="flex-1 bg-transparent px-2 py-1.5 text-sm text-[#faf6f0] placeholder:text-[#a89885] focus:outline-none sm:text-base"
          />
          <button
            type="submit"
            className="btn-gold inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-sm font-semibold"
          >
            <Send className="h-4 w-4" />
            <span>ส่ง</span>
          </button>
        </form>
      )}

      {/* Floating Glass Control Dock */}
      <div className="z-20 flex justify-center pb-5 pt-1 sm:pb-7">
        <div className="glass-dark flex items-center gap-2.5 rounded-full px-3.5 py-2.5 sm:gap-3.5 sm:px-5">
          <button
            type="button"
            onClick={() => setMicEnabled((v) => !v)}
            title={micEnabled ? "ปิดไมค์" : "เปิดไมค์"}
            className={`relative flex h-12 w-12 items-center justify-center rounded-full transition-all hover:scale-105 active:scale-95 sm:h-13 sm:w-13 ${
              micEnabled && micPermission !== "denied"
                ? "bg-[#3b2e24] text-[#faf6f0] hover:bg-[#4e3d30]"
                : "bg-[#f4e9dc] text-[#241e19]"
            }`}
          >
            {micEnabled && micPermission !== "denied" ? (
              <Mic className="h-5 w-5" />
            ) : (
              <MicOff className="h-5 w-5" />
            )}
            {micEnabled && micLevel > 0.12 && (
              <span
                className="pointer-events-none absolute inset-0 rounded-full border-2 border-[#e4a653]"
                style={{ transform: `scale(${1 + micLevel * 0.28})`, opacity: 0.8 }}
              />
            )}
          </button>

          <button
            type="button"
            onClick={toggleCallMode}
            title={callMode === "video" ? "สลับเป็นโทรด้วยเสียงเท่านั้น" : "เปิดวิดีโอคอล"}
            className={`flex h-12 items-center gap-2 rounded-full px-4 text-xs font-semibold transition-all hover:scale-[1.03] active:scale-95 sm:h-13 ${
              callMode === "video"
                ? "bg-[#3b2e24] text-[#faf6f0] hover:bg-[#4e3d30]"
                : "btn-gold"
            }`}
          >
            {callMode === "video" ? (
              <>
                <Video className="h-5 w-5" />
                <span className="hidden sm:inline">วิดีโอ</span>
              </>
            ) : (
              <>
                <VideoOff className="h-5 w-5" />
                <span className="hidden sm:inline">เสียงเท่านั้น</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={() => setShowSubtitles((v) => !v)}
            title="คำบรรยายภาษาไทย"
            className={`flex h-12 w-12 items-center justify-center rounded-full transition-all hover:scale-105 active:scale-95 sm:h-13 sm:w-13 ${
              showSubtitles
                ? "btn-gold"
                : "bg-[#3b2e24] text-[#d6c6b3] hover:bg-[#4e3d30]"
            }`}
          >
            <Captions className="h-5 w-5" />
          </button>

          <button
            type="button"
            onClick={() => setShowTextBox((v) => !v)}
            title="พิมพ์ข้อความ"
            className={`flex h-12 w-12 items-center justify-center rounded-full transition-all hover:scale-105 active:scale-95 sm:h-13 sm:w-13 ${
              showTextBox
                ? "btn-gold"
                : "bg-[#3b2e24] text-[#d6c6b3] hover:bg-[#4e3d30]"
            }`}
          >
            <MessageSquare className="h-5 w-5" />
          </button>

          <span className="mx-0.5 h-7 w-px bg-[#e4d9c9]/15" />

          <button
            type="button"
            onClick={handleHangUp}
            title="วางสาย"
            className="flex h-12 items-center gap-2 rounded-full bg-gradient-to-br from-[#d35a41] to-[#ab3b24] px-5 text-sm font-semibold text-[#fffdf9] shadow-[0_10px_24px_-6px_rgba(194,79,56,0.65)] transition-all hover:scale-105 hover:brightness-110 active:scale-95 sm:h-13 sm:px-6"
          >
            <PhoneOff className="h-5 w-5" />
            <span className="hidden sm:inline">วางสาย</span>
          </button>
        </div>
      </div>
    </div>
  );
}
