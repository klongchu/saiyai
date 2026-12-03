"use client";

import { PhoneCall } from "lucide-react";
import { CallMode, resolveMediaUrl } from "@/lib/api";

export type CallState = "LISTENING" | "THINKING" | "SPEAKING" | "INTERRUPTED";

interface SeamlessAvatarPlayerProps {
  displayNameTh: string;
  nicknameTh: string;
  selfPronoun: string;
  idleVideoUrl: string;
  portraitUrl: string;
  callState: CallState;
  callMode?: CallMode;
  speakingFrameUrl?: string | null;
}

/**
 * Dual-layer Avatar Player:
 * - In "video" mode: keeps Idle layer mounted permanently underneath and cross-fades Speaking layer
 *   via CSS opacity so there is zero black-frame flash between IDLE and SPEAKING.
 * - In "voice" mode: skips video mounting completely and renders a cozy voice-call audio stage.
 */
export function SeamlessAvatarPlayer({
  displayNameTh,
  nicknameTh,
  selfPronoun,
  idleVideoUrl,
  portraitUrl,
  callState,
  callMode = "video",
  speakingFrameUrl,
}: SeamlessAvatarPlayerProps) {
  const resolvedVideo = resolveMediaUrl(idleVideoUrl);
  const resolvedPortrait = resolveMediaUrl(portraitUrl);
  const isSpeaking = callState === "SPEAKING";
  const isListening = callState === "LISTENING";

  if (callMode === "voice") {
    return (
      <div
        className={`relative flex h-full w-full flex-col items-center justify-center overflow-hidden rounded-[2rem] px-6 text-center transition-shadow duration-500 ${
          isSpeaking
            ? "ring-2 ring-[#65a87a]/75 shadow-[0_0_70px_-10px_rgba(101,168,122,0.5)]"
            : isListening
              ? "ring-2 ring-[#e2aa57]/60 shadow-[0_0_70px_-10px_rgba(226,170,87,0.42)]"
              : "ring-1 ring-[#e4d9c9]/20"
        }`}
        style={{
          background:
            "radial-gradient(circle at 50% 42%, #3a2a1f 0%, #241a13 55%, #16100c 100%)",
        }}
      >
        {/* Top Mode Pill */}
        <div className="glass-dark mb-9 inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-medium text-[#ebd9c1]">
          <PhoneCall className="h-3.5 w-3.5 text-[#e4a653]" />
          <span>โหมดคุยด้วยเสียง (ไม่เปิดวิดีโอ)</span>
        </div>

        {/* Concentric Voice Ripple + Avatar Portrait Medallion */}
        <div className="relative flex items-center justify-center">
          <span
            className={`pointer-events-none absolute h-56 w-56 rounded-full border border-[#e4a653]/20 transition-all duration-700 ${
              isSpeaking ? "animate-ripple-slow scale-110" : "scale-100"
            }`}
          />
          <span
            className={`pointer-events-none absolute h-46 w-46 rounded-full border border-[#e4a653]/40 transition-transform duration-500 ${
              isSpeaking ? "scale-105" : "scale-95"
            }`}
          />
          {resolvedPortrait ? (
            <img
              src={resolvedPortrait}
              alt={displayNameTh}
              className="relative h-36 w-36 rounded-full border-2 border-[#e2aa57] object-cover shadow-[0_18px_40px_-8px_rgba(0,0,0,0.75)] ring-4 ring-[#e2aa57]/15 sm:h-40 sm:w-40"
            />
          ) : (
            <div className="relative flex h-36 w-36 items-center justify-center rounded-full border-2 border-[#e2aa57] bg-gradient-to-b from-[#443326] to-[#2c2017] font-display text-5xl font-bold text-[#f7ddb7] shadow-[0_18px_40px_-8px_rgba(0,0,0,0.75)] ring-4 ring-[#e2aa57]/15 sm:h-40 sm:w-40">
              {nicknameTh || selfPronoun}
            </div>
          )}
        </div>

        <h2 className="mt-8 font-display text-3xl font-bold tracking-tight text-[#fffaf2] sm:text-4xl">
          {displayNameTh}
        </h2>
        <p className="mt-2 text-sm text-[#d9c9b4] sm:text-base">
          {isSpeaking
            ? "กำลังพูดคุยกับลูก..."
            : callState === "THINKING"
              ? "กำลังนึกถึงเรื่องที่ลูกเล่า..."
              : "กำลังตั้งใจฟังลูกอยู่นะ"}
        </p>

        {isSpeaking && (
          <div className="glass-dark mt-7 flex h-10 items-center gap-1.5 rounded-full px-5 py-2">
            {[0, 1, 2, 3, 4, 5, 6].map((bar) => (
              <span
                key={bar}
                className="animate-voice-bar inline-block w-1.5 rounded-full bg-gradient-to-t from-[#c6832d] to-[#f4cf93]"
                style={{
                  height: `${12 + ((bar * 5) % 14)}px`,
                  animationDelay: `${bar * 95}ms`,
                }}
              />
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <div
      className={`relative h-full w-full overflow-hidden rounded-[2rem] bg-[#1e1712] transition-shadow duration-500 ${
        isListening
          ? "ring-2 ring-[#e2aa57]/60 shadow-[0_0_60px_-10px_rgba(226,170,87,0.45)]"
          : isSpeaking
            ? "ring-2 ring-[#5ea073]/75 shadow-[0_0_60px_-10px_rgba(76,122,90,0.45)]"
            : "ring-1 ring-[#e4d9c9]/20"
      }`}
    >
      {/* Layer 1: Always-mounted Idle Loop (Video or Warm Breathing Portrait) */}
      <div className="absolute inset-0 h-full w-full">
        {resolvedVideo ? (
          <video
            src={resolvedVideo}
            autoPlay
            loop
            muted
            playsInline
            className="h-full w-full object-cover"
          />
        ) : resolvedPortrait ? (
          <img
            src={resolvedPortrait}
            alt={displayNameTh}
            className="animate-breathe h-full w-full object-cover"
          />
        ) : (
          <div
            className="flex h-full w-full flex-col items-center justify-center text-center"
            style={{
              background:
                "radial-gradient(circle at 50% 42%, #3a2a1f 0%, #241a13 58%, #16100c 100%)",
            }}
          >
            <div className="relative flex items-center justify-center">
              <span
                className={`pointer-events-none absolute h-48 w-48 rounded-full border border-[#e2aa57]/25 ${
                  isSpeaking ? "animate-ripple-slow" : ""
                }`}
              />
              <div
                className={`flex h-36 w-36 items-center justify-center rounded-full border-2 border-[#e2aa57]/80 bg-gradient-to-b from-[#443326] to-[#2c2017] font-display text-5xl font-bold text-[#f7ddb7] shadow-[0_18px_40px_-8px_rgba(0,0,0,0.7)] ring-4 ring-[#e2aa57]/15 transition-transform duration-300 sm:h-40 sm:w-40 ${
                  isSpeaking ? "scale-105" : "animate-breathe"
                }`}
              >
                {nicknameTh || selfPronoun}
              </div>
            </div>
            <p className="mt-6 font-display text-3xl font-bold text-[#fffaf2]">
              {displayNameTh}
            </p>
            <p className="mt-1.5 text-sm text-[#d9c9b4] sm:text-base">
              {isSpeaking
                ? "กำลังพูดคุยกับลูก..."
                : callState === "THINKING"
                  ? "กำลังนึกถึงเรื่องที่ลูกเล่า..."
                  : "กำลังตั้งใจฟังลูกอยู่นะ"}
            </p>
          </div>
        )}
      </div>

      {/* Layer 2: Speaking Stream Overlay (Cross-fades with opacity only — zero flash) */}
      <div
        className={`pointer-events-none absolute inset-0 h-full w-full transition-opacity duration-200 ${
          isSpeaking && speakingFrameUrl ? "opacity-100" : "opacity-0"
        }`}
      >
        {speakingFrameUrl && (
          <img
            src={speakingFrameUrl}
            alt={`${displayNameTh} speaking`}
            className="h-full w-full object-cover"
          />
        )}
      </div>

      {/* Subtle warm vignette */}
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            "linear-gradient(to top, rgba(24,18,14,0.72) 0%, transparent 32%, rgba(24,18,14,0.28) 100%)",
        }}
      />

      {/* Speaking Voice Pulse Bar (shown cleanly when no external video stream is attached) */}
      {isSpeaking && !speakingFrameUrl && (
        <div className="glass-dark pointer-events-none absolute bottom-24 left-1/2 flex h-10 -translate-x-1/2 items-center gap-1.5 rounded-full px-4 py-2">
          {[0, 1, 2, 3, 4, 5, 6].map((bar) => (
            <span
              key={bar}
              className="animate-voice-bar inline-block w-1.5 rounded-full bg-gradient-to-t from-[#c6832d] to-[#f4cf93]"
              style={{
                height: `${11 + ((bar * 5) % 13)}px`,
                animationDelay: `${bar * 100}ms`,
              }}
            />
          ))}
          <span className="ml-2 text-xs font-medium text-[#f6e8d5]">{displayNameTh}กำลังพูด</span>
        </div>
      )}
    </div>
  );
}
