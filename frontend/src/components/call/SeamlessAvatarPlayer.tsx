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
        className={`relative flex h-full w-full flex-col items-center justify-center overflow-hidden rounded-3xl bg-gradient-to-b from-[#2f241c] via-[#241b15] to-[#1a140f] px-6 text-center transition-shadow duration-500 ${
          isSpeaking
            ? "ring-2 ring-[#65a87a]/70 shadow-[0_0_55px_-12px_rgba(101,168,122,0.45)]"
            : isListening
              ? "ring-2 ring-[#d99b4e]/60 shadow-[0_0_55px_-12px_rgba(217,155,78,0.4)]"
              : "ring-1 ring-[#e4d9c9]/25"
        }`}
      >
        {/* Top Mode Pill */}
        <div className="mb-8 inline-flex items-center gap-2 rounded-full border border-[#e4d9c9]/20 bg-[#3a2c22]/80 px-4 py-1.5 text-xs text-[#ebd9c1]">
          <PhoneCall className="h-3.5 w-3.5 text-[#e4a653]" />
          <span>โหมดคุยด้วยเสียง (ไม่เปิดวิดีโอ)</span>
        </div>

        {/* Concentric Voice Ripple + Avatar Portrait */}
        <div className="relative flex items-center justify-center">
          <span
            className={`pointer-events-none absolute h-52 w-52 rounded-full border border-[#e4a653]/25 transition-transform duration-700 ${
              isSpeaking ? "scale-110 animate-ping" : "scale-100"
            }`}
          />
          <span
            className={`pointer-events-none absolute h-44 w-44 rounded-full border border-[#e4a653]/40 transition-transform duration-500 ${
              isSpeaking ? "scale-105" : "scale-95"
            }`}
          />
          {resolvedPortrait ? (
            <img
              src={resolvedPortrait}
              alt={displayNameTh}
              className="relative h-36 w-36 rounded-full border-2 border-[#d79a4a] object-cover shadow-xl"
            />
          ) : (
            <div className="relative flex h-36 w-36 items-center justify-center rounded-full border-2 border-[#d79a4a] bg-[#3a2c22] font-display text-5xl font-bold text-[#f4d7ad] shadow-xl">
              {nicknameTh || selfPronoun}
            </div>
          )}
        </div>

        <h2 className="mt-7 font-display text-3xl font-bold text-[#faf6f0]">{displayNameTh}</h2>
        <p className="mt-2 text-sm text-[#d9c9b4]">
          {isSpeaking
            ? "กำลังพูดคุยกับลูก..."
            : callState === "THINKING"
              ? "กำลังนึกถึงเรื่องที่ลูกเล่า..."
              : "กำลังตั้งใจฟังลูกอยู่นะ"}
        </p>

        {isSpeaking && (
          <div className="mt-6 flex items-center gap-1.5 rounded-full bg-[#352920]/85 px-4 py-2">
            {[0, 1, 2, 3, 4].map((bar) => (
              <span
                key={bar}
                className="inline-block w-1.5 animate-pulse rounded-full bg-[#e4a653]"
                style={{
                  height: `${12 + ((bar * 7) % 16)}px`,
                  animationDelay: `${bar * 100}ms`,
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
      className={`relative h-full w-full overflow-hidden rounded-3xl bg-[#201914] transition-shadow duration-500 ${
        isListening
          ? "ring-2 ring-[#d99b4e]/60 shadow-[0_0_50px_-10px_rgba(200,138,59,0.45)]"
          : isSpeaking
            ? "ring-2 ring-[#4c7a5a]/70 shadow-[0_0_50px_-10px_rgba(76,122,90,0.4)]"
            : "ring-1 ring-[#e4d9c9]/25"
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
          <div className="flex h-full w-full flex-col items-center justify-center bg-gradient-to-b from-[#33271e] via-[#271e17] to-[#1b1510] text-center">
            <div
              className={`flex h-36 w-36 items-center justify-center rounded-full border-2 border-[#d79a4a]/70 bg-[#3a2c22] font-display text-5xl font-bold text-[#f4d7ad] shadow-lg transition-transform duration-300 ${
                isSpeaking ? "scale-105" : "animate-breathe"
              }`}
            >
              {nicknameTh || selfPronoun}
            </div>
            <p className="mt-5 font-display text-2xl font-semibold text-[#faf6f0]">
              {displayNameTh}
            </p>
            <p className="mt-1 text-sm text-[#d9c9b4]">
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
        <div className="pointer-events-none absolute bottom-24 left-1/2 flex -translate-x-1/2 items-center gap-1.5 rounded-full bg-[#231b15]/75 px-4 py-2 backdrop-blur-sm">
          {[0, 1, 2, 3, 4].map((bar) => (
            <span
              key={bar}
              className="inline-block w-1.5 animate-pulse rounded-full bg-[#e4a653]"
              style={{
                height: `${12 + ((bar * 7) % 14)}px`,
                animationDelay: `${bar * 110}ms`,
              }}
            />
          ))}
          <span className="ml-2 text-xs text-[#f6e8d5]">{displayNameTh}กำลังพูด</span>
        </div>
      )}
    </div>
  );
}
