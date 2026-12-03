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
import { useVoiceActivity } from "@/hooks/useVoiceActivity";
import {
  apiFetch,
  CallMode,
  CallStartResponse,
  ParentRole,
  WS_URL,
} from "@/lib/api";

interface VideoCallRoomProps {
  role: ParentRole;
  initialMode?: CallMode;
  memberSlug?: string;
}

export function VideoCallRoom({
  role,
  initialMode,
  memberSlug,
}: VideoCallRoomProps) {
  const router = useRouter();
  const [resolvedInit] = useState<{ mode: CallMode; member: string }>(() => {
    if (typeof window !== "undefined") {
      const sp = new URLSearchParams(window.location.search);
      return {
        mode: initialMode || (sp.get("mode") === "voice" ? "voice" : "video"),
        member: memberSlug || sp.get("member") || "",
      };
    }
    return { mode: initialMode || "video", member: memberSlug || "" };
  });

  const [phase, setPhase] = useState<"connecting" | "active" | "ended">("connecting");
  const [callData, setCallData] = useState<CallStartResponse | null>(null);
  const [callMode, setCallMode] = useState<CallMode>(resolvedInit.mode);
  const [callState, setCallState] = useState<CallState>("LISTENING");
  const [elapsedSec, setElapsedSec] = useState<number>(0);
  const [subtitle, setSubtitle] = useState<string>("");
  const [showSubtitles, setShowSubtitles] = useState<boolean>(true);
  const [micEnabled, setMicEnabled] = useState<boolean>(true);
  const [camEnabled, setCamEnabled] = useState<boolean>(resolvedInit.mode === "video");
  const [showTextBox, setShowTextBox] = useState<boolean>(false);
  const [draftText, setDraftText] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [endSummary, setEndSummary] = useState<string>("");

  const wsRef = useRef<WebSocket | null>(null);
  const selfVideoRef = useRef<HTMLVideoElement | null>(null);
  const selfStreamRef = useRef<MediaStream | null>(null);

  const sendUtterance = useCallback((text: string) => {
    const clean = text.trim();
    if (!clean || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(JSON.stringify({ type: "child_utterance", text: clean }));
  }, []);

  const sendBargeIn = useCallback((durationMs: number) => {
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(
      JSON.stringify({ type: "barge_in", speech_duration_ms: durationMs })
    );
  }, []);

  const { micLevel, interimTranscript, enqueuePcm24k, flushAudio } = useVoiceActivity({
    enabled: phase === "active" && micEnabled,
    isParentSpeaking: callState === "SPEAKING",
    onFinalUtterance: sendUtterance,
    onBargeIn: sendBargeIn,
  });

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
    let active = true;
    let ws: WebSocket | null = null;

    const init = async () => {
      try {
        const res = await apiFetch<CallStartResponse>("/calls/start", {
          method: "POST",
          body: JSON.stringify({
            parent_role: role,
            call_mode: resolvedInit.mode,
            member_slug: resolvedInit.member,
          }),
        });
        if (!active) return;
        setCallData(res);
        setCallMode(res.call_mode || resolvedInit.mode);

        ws = new WebSocket(`${WS_URL}${res.ws_path}`);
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
              setCallState(payload.state as CallState);
            } else if (payload.type === "call_mode" && payload.call_mode) {
              setCallMode(payload.call_mode as CallMode);
            } else if (payload.type === "subtitle") {
              setSubtitle(payload.text || "");
            } else if (payload.type === "audio_chunk" && payload.data_b64) {
              enqueuePcm24k(payload.data_b64);
            } else if (payload.type === "control" && payload.action === "flush_audio") {
              flushAudio();
            } else if (payload.type === "parent_turn_complete" && payload.text) {
              setSubtitle(payload.text);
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
      flushAudio();
      if (ws) ws.close();
    };
  }, [role, resolvedInit.mode, resolvedInit.member, enqueuePcm24k, flushAudio]);

  const toggleCallMode = () => {
    const nextMode: CallMode = callMode === "video" ? "voice" : "video";
    setCallMode(nextMode);
    setCamEnabled(nextMode === "video");
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "set_call_mode", call_mode: nextMode }));
    }
  };

  const formattedTime = `${String(Math.floor(elapsedSec / 60)).padStart(2, "0")}:${String(
    elapsedSec % 60
  ).padStart(2, "0")}`;

  const handleHangUp = async () => {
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
    callData?.parent_profile.display_name_th || (role === "father" ? "คุณพ่อ" : "คุณแม่");

  if (phase === "connecting") {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[var(--bg-cream)] px-6 text-center">
        <InfinityThread size="lg" animated />
        <h1 className="mt-8 font-display text-3xl font-bold text-[var(--ink-charcoal)]">
          กำลังต่อสายถึง{displayName}...
        </h1>
        <p className="mt-2 text-base text-[var(--ink-umber)]">
          สายใยกำลังเตรียมห้องสนทนาที่อบอุ่นให้ลูก
        </p>
        {errorMsg && (
          <div className="mt-6 rounded-2xl border border-[#c2573e]/30 bg-[#fdf1ed] px-5 py-3 text-sm text-[var(--accent-terracotta)]">
            {errorMsg}
            <div className="mt-2">
              <button
                onClick={() => router.push("/")}
                className="underline hover:no-underline"
              >
                กลับหน้าหลัก
              </button>
            </div>
          </div>
        )}
      </div>
    );
  }

  if (phase === "ended") {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-[var(--bg-cream)] px-6 text-center">
        <InfinityThread size="md" animated={false} />
        <h2 className="mt-6 font-display text-3xl font-bold text-[var(--ink-charcoal)]">
          วางสายเรียบร้อยแล้วนะลูก
        </h2>
        <p className="mt-2 max-w-md text-base text-[var(--ink-umber)]">
          สายใยกำลังบันทึกความทรงจำการคุยวันนี้ไว้ให้{displayName}จำได้ในครั้งหน้า...
        </p>
        {endSummary && (
          <p className="mt-4 rounded-2xl bg-[var(--bg-linen)] px-4 py-2 text-sm text-[var(--ink-charcoal)]">
            {endSummary}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="relative flex h-screen w-screen flex-col overflow-hidden bg-[#1a1410] text-[#faf6f0]">
      {/* Top Status Bar */}
      <div className="pointer-events-none absolute top-4 left-4 right-4 z-20 flex items-start justify-between">
        <div className="pointer-events-auto flex items-center gap-3 rounded-2xl bg-[#241c16]/75 px-4 py-2.5 backdrop-blur-md">
          <span
            className={`h-2.5 w-2.5 rounded-full ${
              callState === "SPEAKING"
                ? "bg-[#65a87a]"
                : callState === "THINKING"
                  ? "animate-pulse bg-[#e2a452]"
                  : "bg-[#d99b4e]"
            }`}
          />
          <div>
            <div className="flex items-center gap-2">
              <p className="font-display text-base font-semibold leading-tight">{displayName}</p>
              {callData?.caller_member && (
                <span className="rounded-full bg-[#4b382a] px-2 py-0.5 text-[11px] text-[#f4d7ad]">
                  สายของ {callData.caller_member.display_name_th}
                </span>
              )}
              <span className="rounded-full bg-[#3a2c22] px-2 py-0.5 text-[11px] text-[#e4c496]">
                {formattedTime}
              </span>
            </div>
            <p className="text-xs text-[#d6c6b3]">
              {callState === "LISTENING" && "กำลังฟังลูกพูด..."}
              {callState === "THINKING" && "กำลังคิดคำตอบ..."}
              {callState === "SPEAKING" && "กำลังคุยกับลูก"}
              {callState === "INTERRUPTED" && "กำลังสลับมารับฟังลูก"}
            </p>
          </div>
        </div>

        {/* Child PiP Self Camera (shown in video mode only) */}
        {callMode === "video" && (
          <div className="pointer-events-auto relative h-28 w-24 overflow-hidden rounded-2xl border border-[#e4d9c9]/30 bg-[#2b221b] shadow-lg sm:h-36 sm:w-28">
            {camEnabled ? (
              <video
                ref={selfVideoRef}
                autoPlay
                muted
                playsInline
                className="h-full w-full -scale-x-100 object-cover"
              />
            ) : (
              <div className="flex h-full w-full items-center justify-center text-xs text-[#cbbba8]">
                ปิดกล้อง
              </div>
            )}
          </div>
        )}
      </div>

      {/* Main Seamless Avatar Stage */}
      <div className="relative flex-1 p-2 sm:p-4">
        <SeamlessAvatarPlayer
          displayNameTh={displayName}
          nicknameTh={callData?.parent_profile.nickname_th || ""}
          selfPronoun={callData?.parent_profile.self_pronoun || (role === "father" ? "พ่อ" : "แม่")}
          idleVideoUrl={callData?.parent_profile.idle_video_url || ""}
          portraitUrl={callData?.parent_profile.portrait_url || ""}
          callState={callState}
          callMode={callMode}
        />

        {/* Thai Subtitles Overlay */}
        <AnimatePresence>
          {showSubtitles && (subtitle || interimTranscript) && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 10 }}
              className="pointer-events-none absolute bottom-24 left-1/2 z-20 w-[90%] max-w-2xl -translate-x-1/2 rounded-2xl bg-[#1a130e]/80 px-5 py-3 text-center backdrop-blur-md"
            >
              {interimTranscript ? (
                <p className="text-sm text-[#e8c38e]">ลูก: {interimTranscript}</p>
              ) : (
                <p className="text-base leading-relaxed text-[#faf6f0] sm:text-lg">{subtitle}</p>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Optional Quick Text Input Drawer (useful when testing without microphone) */}
      {showTextBox && (
        <form
          onSubmit={handleTextSubmit}
          className="z-30 mx-auto mb-2 flex w-[92%] max-w-xl items-center gap-2 rounded-2xl border border-[#e4d9c9]/25 bg-[#292019]/95 px-3 py-2 backdrop-blur-md"
        >
          <input
            type="text"
            value={draftText}
            onChange={(e) => setDraftText(e.target.value)}
            placeholder={`พิมพ์ข้อความคุยกับ${displayName}ได้เลย...`}
            className="flex-1 bg-transparent px-2 py-1.5 text-sm text-[#faf6f0] placeholder:text-[#a89885] focus:outline-none"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--accent-amber)] px-4 py-2 text-sm font-medium text-[#fffdf9] hover:bg-[var(--accent-honey)]"
          >
            <Send className="h-4 w-4" />
            <span>ส่ง</span>
          </button>
        </form>
      )}

      {/* Bottom FaceTime-style Warm Controls */}
      <div className="z-20 flex items-center justify-center gap-3 pb-6 pt-2 sm:gap-5">
        <button
          type="button"
          onClick={() => setMicEnabled((v) => !v)}
          title={micEnabled ? "ปิดไมค์" : "เปิดไมค์"}
          className={`relative flex h-14 w-14 items-center justify-center rounded-full transition-colors ${
            micEnabled
              ? "bg-[#352a22] text-[#faf6f0] hover:bg-[#46382d]"
              : "bg-[#f4e9dc] text-[#241e19]"
          }`}
        >
          {micEnabled ? <Mic className="h-6 w-6" /> : <MicOff className="h-6 w-6" />}
          {micEnabled && micLevel > 0.12 && (
            <span
              className="pointer-events-none absolute inset-0 rounded-full border-2 border-[#e4a653]"
              style={{ transform: `scale(${1 + micLevel * 0.28})`, opacity: 0.75 }}
            />
          )}
        </button>

        <button
          type="button"
          onClick={toggleCallMode}
          title={callMode === "video" ? "สลับเป็นโทรด้วยเสียงเท่านั้น" : "เปิดวิดีโอคอล"}
          className={`flex h-14 items-center gap-2 rounded-full px-4 text-xs font-medium transition-colors ${
            callMode === "video"
              ? "bg-[#352a22] text-[#faf6f0] hover:bg-[#46382d]"
              : "bg-[var(--accent-amber)] text-[#fffdf9]"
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
          className={`flex h-14 w-14 items-center justify-center rounded-full transition-colors ${
            showSubtitles
              ? "bg-[var(--accent-amber)] text-[#fffdf9]"
              : "bg-[#352a22] text-[#d6c6b3]"
          }`}
        >
          <Captions className="h-6 w-6" />
        </button>

        <button
          type="button"
          onClick={() => setShowTextBox((v) => !v)}
          title="พิมพ์ข้อความ"
          className={`flex h-14 w-14 items-center justify-center rounded-full transition-colors ${
            showTextBox
              ? "bg-[var(--accent-amber)] text-[#fffdf9]"
              : "bg-[#352a22] text-[#d6c6b3]"
          }`}
        >
          <MessageSquare className="h-6 w-6" />
        </button>

        <button
          type="button"
          onClick={handleHangUp}
          title="วางสาย"
          className="flex h-14 w-20 items-center justify-center rounded-full bg-[var(--accent-terracotta)] text-[#fffdf9] shadow-lg transition-transform hover:scale-105 hover:bg-[#ad4630]"
        >
          <PhoneOff className="h-6 w-6" />
        </button>
      </div>
    </div>
  );
}
