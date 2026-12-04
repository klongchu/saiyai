"use client";

import { useEffect, useRef, useState } from "react";
import { apiFetch, resolveMediaUrl } from "@/lib/api";

export interface FaceLandmarks {
  detected: boolean;
  fx: number;
  fy: number;
  fw: number;
  fh: number;
}

const DEFAULT_LANDMARKS: FaceLandmarks = {
  detected: false,
  fx: 0.34,
  fy: 0.22,
  fw: 0.32,
  fh: 0.38,
};

const landmarksMemoryCache = new Map<string, FaceLandmarks>();

interface LivingPortraitProps {
  role: string;
  displayNameTh: string;
  nicknameTh?: string;
  selfPronoun?: string;
  portraitUrl?: string | null;
  callState?: "LISTENING" | "THINKING" | "SPEAKING" | "INTERRUPTED";
  speechLevel?: number;
  variant: "card" | "medallion" | "stage";
  className?: string;
}

function IllustratedLivingAvatar({
  role,
  displayNameTh,
  nicknameTh,
  selfPronoun,
  callState = "LISTENING",
  speechLevel = 0,
  variant,
}: Omit<LivingPortraitProps, "portraitUrl" | "className">) {
  const [phase, setPhase] = useState(0);
  const [blink, setBlink] = useState(0);
  const smoothSpeechRef = useRef(0);
  const [mouthOpen, setMouthOpen] = useState(0);
  const speechRef = useRef(speechLevel);
  const callStateRef = useRef(callState);
  speechRef.current = speechLevel;
  callStateRef.current = callState;

  useEffect(() => {
    let raf = 0;
    const start = performance.now();
    let nextBlinkAt = start + 2600;

    const loop = (now: number) => {
      const elapsed = (now - start) / 1000;
      setPhase(elapsed);

      if (now >= nextBlinkAt && now <= nextBlinkAt + 180) {
        const p = (now - nextBlinkAt) / 180;
        setBlink(Math.sin(p * Math.PI));
      } else {
        setBlink(0);
        if (now > nextBlinkAt + 180) {
          nextBlinkAt = now + 3200 + ((Math.sin(elapsed * 7.3) + 1) * 900);
        }
      }

      let targetSpeech = speechRef.current;
      if (callStateRef.current === "SPEAKING" && targetSpeech < 0.04) {
        targetSpeech = 0.22 + 0.25 * Math.abs(Math.sin(elapsed * 9.5));
      }
      smoothSpeechRef.current += (targetSpeech - smoothSpeechRef.current) * 0.26;
      setMouthOpen(smoothSpeechRef.current);

      raf = requestAnimationFrame(loop);
    };

    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);

  const breatheY = Math.sin(phase * 1.45) * 2.2;
  const swayDeg = Math.sin(phase * 0.65) * 1.6 + Math.sin(phase * 1.1) * 0.6;
  const eyeScaleY = Math.max(0.08, 1 - blink * 0.92);
  const mouthHeight = 2 + mouthOpen * 9.5;
  const isMotherSide =
    role === "mother" || role.includes("grandma") || role === "aunt" || role === "na";
  const badgeText = selfPronoun || nicknameTh || displayNameTh.slice(0, 2);

  return (
    <div
      className={`relative flex h-full w-full items-center justify-center overflow-hidden select-none ${
        variant === "card"
          ? "bg-gradient-to-b from-[#f5ead9] via-[#ebd7bc] to-[#dcc19b]"
          : "bg-[radial-gradient(circle_at_50%_38%,#473425_0%,#291d14_65%,#19110b_100%)]"
      }`}
    >
      {/* Subtle breathing aura */}
      <div
        className="pointer-events-none absolute inset-0 transition-opacity duration-300"
        style={{
          opacity: 0.45 + mouthOpen * 0.5,
          background:
            variant === "card"
              ? "radial-gradient(circle at 50% 42%, rgba(217,155,78,0.28), transparent 68%)"
              : "radial-gradient(circle at 50% 42%, rgba(226,170,87,0.34), transparent 65%)",
        }}
      />

      <div
        className="relative flex flex-col items-center justify-center"
        style={{
          transform: `translate3d(0, ${breatheY.toFixed(2)}px, 0) rotate(${swayDeg.toFixed(2)}deg)`,
          width: variant === "stage" ? "210px" : variant === "medallion" ? "155px" : "124px",
          height: variant === "stage" ? "210px" : variant === "medallion" ? "155px" : "124px",
        }}
      >
        <svg viewBox="0 0 160 160" className="h-full w-full drop-shadow-md">
          <defs>
            <radialGradient id={`skin-${role}`} cx="50%" cy="42%" r="55%">
              <stop offset="0%" stopColor="#fde3c8" />
              <stop offset="100%" stopColor="#ebc096" />
            </radialGradient>
            <linearGradient id={`hair-${role}`} x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#4f3b2e" />
              <stop offset="100%" stopColor="#2e2119" />
            </linearGradient>
            <linearGradient id={`cloth-${role}`} x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stopColor={isMotherSide ? "#c9854c" : "#5e7562"} />
              <stop offset="100%" stopColor={isMotherSide ? "#9c5b2e" : "#3f5243"} />
            </linearGradient>
          </defs>

          {/* Shoulders / clothing */}
          <path
            d="M32 152 C34 118, 52 108, 80 108 C108 108, 126 118, 128 152 Z"
            fill={`url(#cloth-${role})`}
          />
          <path
            d="M64 109 Q80 120 96 109"
            fill="none"
            stroke="#f5e6cf"
            strokeWidth="2.5"
            strokeLinecap="round"
            opacity="0.7"
          />

          {/* Hair back */}
          {isMotherSide ? (
            <ellipse cx="80" cy="64" rx="41" ry="44" fill={`url(#hair-${role})`} />
          ) : (
            <path
              d="M42 64 C42 30, 118 30, 118 64 L115 74 L45 74 Z"
              fill={`url(#hair-${role})`}
            />
          )}

          {/* Neck & Head */}
          <rect x="69" y="92" width="22" height="22" rx="9" fill="#e6b68a" />
          <ellipse cx="80" cy="68" rx="34" ry="38" fill={`url(#skin-${role})`} />

          {/* Hair bangs */}
          {isMotherSide ? (
            <path
              d="M45 62 C47 33, 113 33, 115 62 C104 46, 86 43, 80 49 C74 43, 56 46, 45 62 Z"
              fill={`url(#hair-${role})`}
            />
          ) : (
            <path
              d="M46 58 C49 32, 111 32, 114 58 C102 44, 62 44, 46 58 Z"
              fill={`url(#hair-${role})`}
            />
          )}

          {/* Soft cheeks */}
          <ellipse cx="59" cy="76" rx="6" ry="3.4" fill="#df826d" opacity="0.32" />
          <ellipse cx="101" cy="76" rx="6" ry="3.4" fill="#df826d" opacity="0.32" />

          {/* Eyebrows */}
          <path
            d="M55 57 Q63 54 70 57"
            fill="none"
            stroke="#3a2a20"
            strokeWidth="2.3"
            strokeLinecap="round"
          />
          <path
            d="M90 57 Q97 54 105 57"
            fill="none"
            stroke="#3a2a20"
            strokeWidth="2.3"
            strokeLinecap="round"
          />

          {/* Blinking Eyes */}
          <g transform={`translate(63, 66) scale(1, ${eyeScaleY.toFixed(3)})`}>
            <ellipse cx="0" cy="0" rx="4.2" ry="4.4" fill="#2b1e16" />
            <circle cx="-1.2" cy="-1.3" r="1.3" fill="#fffaf2" />
          </g>
          <g transform={`translate(97, 66) scale(1, ${eyeScaleY.toFixed(3)})`}>
            <ellipse cx="0" cy="0" rx="4.2" ry="4.4" fill="#2b1e16" />
            <circle cx="-1.2" cy="-1.3" r="1.3" fill="#fffaf2" />
          </g>

          {/* Gentle nose */}
          <path
            d="M80 68 Q82 75 78.5 78"
            fill="none"
            stroke="#c79169"
            strokeWidth="2"
            strokeLinecap="round"
          />

          {/* Speech-reactive Mouth */}
          {mouthOpen > 0.08 ? (
            <g>
              <ellipse
                cx="80"
                cy={87 + mouthOpen * 1.4}
                rx={7.5 + mouthOpen * 2}
                ry={mouthHeight * 0.55}
                fill="#7a2c26"
              />
              <path
                d={`M72 86 Q80 ${88 + mouthOpen * 1.6} 88 86`}
                fill="none"
                stroke="#b8574c"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            </g>
          ) : (
            <path
              d="M71 86 Q80 92 89 86"
              fill="none"
              stroke="#9a4b3f"
              strokeWidth="2.4"
              strokeLinecap="round"
            />
          )}
        </svg>

        {variant === "stage" && (
          <p className="mt-2 font-display text-2xl font-bold tracking-wide text-[#fff7e8]">
            {displayNameTh}
          </p>
        )}
        {variant !== "stage" && badgeText && (
          <span
            className={`mt-0.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold tracking-wide ${
              variant === "card"
                ? "bg-[#fff8ec]/85 text-[#5e442b] shadow-xs"
                : "bg-[#291e16]/85 text-[#f4d7ad]"
            }`}
          >
            {badgeText}
          </span>
        )}
      </div>
    </div>
  );
}

export function LivingPortrait({
  role,
  displayNameTh,
  nicknameTh,
  selfPronoun,
  portraitUrl,
  callState = "LISTENING",
  speechLevel = 0,
  variant,
  className = "",
}: LivingPortraitProps) {
  const resolvedUrl = portraitUrl ? resolveMediaUrl(portraitUrl) : "";
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const landmarksRef = useRef<FaceLandmarks>(DEFAULT_LANDMARKS);
  const speechRef = useRef(speechLevel);
  const callStateRef = useRef(callState);
  speechRef.current = speechLevel;
  callStateRef.current = callState;

  const [imgReady, setImgReady] = useState(false);

  // Fetch cached or newly computed OpenCV face landmarks for this role/portrait
  useEffect(() => {
    if (!resolvedUrl || !role) {
      landmarksRef.current = DEFAULT_LANDMARKS;
      return;
    }
    const cacheKey = `${role}::${resolvedUrl}`;
    const cached = landmarksMemoryCache.get(cacheKey);
    if (cached) {
      landmarksRef.current = cached;
      return;
    }

    let cancelled = false;
    apiFetch<FaceLandmarks>(`/profiles/${encodeURIComponent(role)}/face-landmarks`)
      .then((data) => {
        if (cancelled) return;
        if (data && typeof data.fx === "number" && typeof data.fw === "number") {
          landmarksMemoryCache.set(cacheKey, data);
          landmarksRef.current = data;
        }
      })
      .catch(() => {
        if (!cancelled) {
          landmarksRef.current = DEFAULT_LANDMARKS;
        }
      });
    return () => {
      cancelled = true;
    };
  }, [role, resolvedUrl]);

  // Load portrait bitmap
  useEffect(() => {
    setImgReady(false);
    imgRef.current = null;
    if (!resolvedUrl) return;

    let cancelled = false;
    const img = new Image();
    img.decoding = "async";
    img.onload = () => {
      if (cancelled) return;
      imgRef.current = img;
      setImgReady(true);
    };
    img.onerror = () => {
      if (cancelled) return;
      imgRef.current = null;
      setImgReady(false);
    };
    img.src = resolvedUrl;

    return () => {
      cancelled = true;
    };
  }, [resolvedUrl]);

  // 60 FPS canvas animation loop: breathing, head sway, blinking, audio-reactive mouth/jaw
  useEffect(() => {
    if (!imgReady) return;
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let width = container.clientWidth || 320;
    let height = container.clientHeight || 320;
    const syncSize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = Math.max(1, container.clientWidth);
      height = Math.max(1, container.clientHeight);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    syncSize();

    const observer =
      typeof ResizeObserver !== "undefined" ? new ResizeObserver(syncSize) : null;
    observer?.observe(container);

    let rafId = 0;
    const startTime = performance.now();
    let nextBlinkAt = startTime + 2200;
    let smoothSpeech = 0;

    const drawFrame = (now: number) => {
      const img = imgRef.current;
      if (!img || !img.naturalWidth || !img.naturalHeight) {
        rafId = requestAnimationFrame(drawFrame);
        return;
      }

      const elapsed = (now - startTime) / 1000;
      let targetSpeech = Math.max(0, Math.min(1, speechRef.current));
      if (callStateRef.current === "SPEAKING" && targetSpeech < 0.04) {
        targetSpeech = 0.24 + 0.28 * Math.abs(Math.sin(elapsed * 9.2));
      }
      smoothSpeech += (targetSpeech - smoothSpeech) * 0.28;

      // Natural organic motion signals
      const breathe = Math.sin(elapsed * 1.45);
      const sway = Math.sin(elapsed * 0.62) + 0.45 * Math.sin(elapsed * 1.09);
      const speakNod = smoothSpeech * Math.sin(elapsed * 7.4) * 1.4;

      const overscan = variant === "card" ? 1.045 : 1.06;
      const breatheScale = 1 + 0.009 * breathe + smoothSpeech * 0.008;
      const totalScale = overscan * breatheScale;

      const rotRad = sway * (variant === "stage" ? 0.009 : 0.012);
      const offsetX = sway * (variant === "card" ? 1.6 : 2.2);
      const offsetY = breathe * 1.8 + speakNod;

      // Natural eye blink (165ms blink every 3.4-5.2s)
      let blink = 0;
      if (now >= nextBlinkAt && now <= nextBlinkAt + 165) {
        blink = Math.sin(((now - nextBlinkAt) / 165) * Math.PI);
      } else if (now > nextBlinkAt + 165) {
        nextBlinkAt = now + 3400 + ((Math.sin(elapsed * 11.7) + 1) * 900);
      }

      // Compute CSS object-cover source/dest layout biased softly toward upper portrait
      const imgAspect = img.naturalWidth / img.naturalHeight;
      const boxAspect = width / height;
      let dw = width;
      let dh = height;
      if (imgAspect > boxAspect) {
        dh = height;
        dw = height * imgAspect;
      } else {
        dw = width;
        dh = width / imgAspect;
      }
      const dx = (width - dw) * 0.5;
      const dy = (height - dh) * 0.24;

      const lm = landmarksRef.current;
      const faceX = dx + lm.fx * dw;
      const faceY = dy + lm.fy * dh;
      const faceW = lm.fw * dw;
      const faceH = lm.fh * dh;
      const pivotX = faceX + faceW * 0.5;
      const pivotY = faceY + faceH * 0.52;

      ctx.clearRect(0, 0, width, height);
      ctx.save();
      ctx.translate(pivotX + offsetX, pivotY + offsetY);
      ctx.rotate(rotRad);
      ctx.scale(totalScale, totalScale);
      ctx.translate(-pivotX, -pivotY);

      // Base animated portrait layer
      ctx.drawImage(img, dx, dy, dw, dh);

      // Subtle speaking jaw/mouth vertical warp using clipped source mouth strip
      if (smoothSpeech > 0.03) {
        const mouthSrcX = (lm.fx + lm.fw * 0.24) * img.naturalWidth;
        const mouthSrcY = (lm.fy + lm.fh * 0.66) * img.naturalHeight;
        const mouthSrcW = Math.max(8, lm.fw * 0.52 * img.naturalWidth);
        const mouthSrcH = Math.max(8, lm.fh * 0.25 * img.naturalHeight);

        const mouthDstX = faceX + faceW * 0.24;
        const mouthDstY = faceY + faceH * 0.66;
        const mouthDstW = faceW * 0.52;
        const mouthDstH = faceH * 0.25;
        const jawDrop = mouthDstH * 0.28 * smoothSpeech;

        ctx.save();
        ctx.beginPath();
        ctx.ellipse(
          mouthDstX + mouthDstW * 0.5,
          mouthDstY + mouthDstH * 0.52 + jawDrop * 0.35,
          mouthDstW * 0.54,
          mouthDstH * 0.56 + jawDrop * 0.6,
          0,
          0,
          Math.PI * 2
        );
        ctx.clip();

        ctx.drawImage(
          img,
          mouthSrcX,
          mouthSrcY,
          mouthSrcW,
          mouthSrcH,
          mouthDstX,
          mouthDstY,
          mouthDstW,
          mouthDstH + jawDrop
        );

        // Soft inner lip parting shadow
        const lipGrad = ctx.createRadialGradient(
          mouthDstX + mouthDstW * 0.5,
          mouthDstY + mouthDstH * 0.38 + jawDrop * 0.45,
          1,
          mouthDstX + mouthDstW * 0.5,
          mouthDstY + mouthDstH * 0.38 + jawDrop * 0.45,
          mouthDstW * 0.32
        );
        lipGrad.addColorStop(0, `rgba(38, 22, 20, ${(0.52 * smoothSpeech).toFixed(3)})`);
        lipGrad.addColorStop(1, "rgba(38, 22, 20, 0)");
        ctx.fillStyle = lipGrad;
        ctx.beginPath();
        ctx.ellipse(
          mouthDstX + mouthDstW * 0.5,
          mouthDstY + mouthDstH * 0.38 + jawDrop * 0.45,
          mouthDstW * 0.29,
          Math.max(1.8, mouthDstH * 0.24 * smoothSpeech),
          0,
          0,
          Math.PI * 2
        );
        ctx.fill();
        ctx.restore();
      }

      // Natural blinking eyelid dip sampled subtly over eye region
      if (blink > 0.04) {
        const leftEyeX = faceX + faceW * 0.31;
        const rightEyeX = faceX + faceW * 0.69;
        const eyeY = faceY + faceH * 0.39;
        const eyeW = faceW * 0.14;
        const eyeH = Math.max(2, faceH * 0.075 * blink);

        for (const ex of [leftEyeX, rightEyeX]) {
          const lidGrad = ctx.createLinearGradient(ex, eyeY - eyeH, ex, eyeY + eyeH);
          lidGrad.addColorStop(0, `rgba(218, 174, 142, ${(0.72 * blink).toFixed(3)})`);
          lidGrad.addColorStop(0.55, `rgba(74, 48, 36, ${(0.65 * blink).toFixed(3)})`);
          lidGrad.addColorStop(1, `rgba(218, 174, 142, ${(0.15 * blink).toFixed(3)})`);
          ctx.fillStyle = lidGrad;
          ctx.beginPath();
          ctx.ellipse(ex, eyeY, eyeW, eyeH, 0, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      ctx.restore();
      rafId = requestAnimationFrame(drawFrame);
    };

    rafId = requestAnimationFrame(drawFrame);
    return () => {
      cancelAnimationFrame(rafId);
      observer?.disconnect();
    };
  }, [imgReady, variant]);

  return (
    <div ref={containerRef} className={`relative h-full w-full overflow-hidden ${className}`}>
      {resolvedUrl ? (
        <>
          <canvas
            ref={canvasRef}
            aria-label={displayNameTh}
            className={`block h-full w-full transition-opacity duration-300 ${
              imgReady ? "opacity-100" : "opacity-0"
            }`}
          />
          {!imgReady && (
            <img
              src={resolvedUrl}
              alt={displayNameTh}
              className="absolute inset-0 h-full w-full object-cover object-[50%_24%]"
            />
          )}
        </>
      ) : (
        <IllustratedLivingAvatar
          role={role}
          displayNameTh={displayNameTh}
          nicknameTh={nicknameTh}
          selfPronoun={selfPronoun}
          callState={callState}
          speechLevel={speechLevel}
          variant={variant}
        />
      )}
    </div>
  );
}
