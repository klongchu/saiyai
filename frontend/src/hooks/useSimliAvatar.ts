"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { LogLevel, SimliClient } from "simli-client";

export type SimliConnState = "idle" | "connecting" | "connected" | "failed";

interface UseSimliAvatarOptions {
  enabled: boolean;
  sessionToken: string | null | undefined;
  onFallbackPcm24k: (base64Data: string) => void;
}

function resamplePcm24kBase64To16kBytes(base64Data: string): Uint8Array {
  const bin = atob(base64Data);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  const srcLen = Math.floor(bytes.byteLength / 2);
  if (srcLen === 0) return new Uint8Array(0);

  const src = new Int16Array(bytes.buffer, 0, srcLen);
  const dstLen = Math.max(1, Math.floor((srcLen * 16000) / 24000));
  const dst = new Int16Array(dstLen);

  for (let i = 0; i < dstLen; i++) {
    const pos = i * 1.5;
    const idx0 = Math.min(srcLen - 1, Math.floor(pos));
    const idx1 = Math.min(srcLen - 1, idx0 + 1);
    const frac = pos - idx0;
    dst[i] = Math.round(src[idx0] * (1 - frac) + src[idx1] * frac);
  }
  return new Uint8Array(dst.buffer);
}

export function useSimliAvatar({
  enabled,
  sessionToken,
  onFallbackPcm24k,
}: UseSimliAvatarOptions) {
  const simliVideoRef = useRef<HTMLVideoElement | null>(null);
  const simliAudioRef = useRef<HTMLAudioElement | null>(null);
  const clientRef = useRef<SimliClient | null>(null);
  const connStateRef = useRef<SimliConnState>("idle");
  const pendingQueueRef = useRef<string[]>([]);
  const onFallbackRef = useRef(onFallbackPcm24k);
  onFallbackRef.current = onFallbackPcm24k;

  const [simliConnState, setSimliConnState] = useState<SimliConnState>("idle");
  const [simliReady, setSimliReady] = useState(false);
  const [simliSpeaking, setSimliSpeaking] = useState(false);

  const updateState = useCallback((next: SimliConnState) => {
    connStateRef.current = next;
    setSimliConnState(next);
    setSimliReady(next === "connected");
  }, []);

  const drainPendingToFallback = useCallback(() => {
    const queued = pendingQueueRef.current.splice(0, pendingQueueRef.current.length);
    for (const chunk of queued) {
      onFallbackRef.current(chunk);
    }
  }, []);

  useEffect(() => {
    if (!enabled || !sessionToken) {
      updateState("idle");
      setSimliSpeaking(false);
      return;
    }

    const videoEl = simliVideoRef.current;
    const audioEl = simliAudioRef.current;
    if (!videoEl || !audioEl) {
      updateState("failed");
      return;
    }

    let cancelled = false;
    updateState("connecting");

    const client = new SimliClient(
      sessionToken,
      videoEl,
      audioEl,
      null,
      LogLevel.ERROR,
      "livekit"
    );
    clientRef.current = client;

    const markConnected = () => {
      if (cancelled || connStateRef.current === "connected") return;
      updateState("connected");
      const queued = pendingQueueRef.current.splice(0, pendingQueueRef.current.length);
      for (const b64 of queued) {
        try {
          const pcm16 = resamplePcm24kBase64To16kBytes(b64);
          if (pcm16.length > 0) client.sendAudioData(pcm16);
        } catch {
          onFallbackRef.current(b64);
        }
      }
    };

    const markFailed = () => {
      if (cancelled || connStateRef.current === "failed") return;
      updateState("failed");
      setSimliSpeaking(false);
      drainPendingToFallback();
    };

    const startupTimer = window.setTimeout(() => {
      if (!cancelled && connStateRef.current === "connecting") {
        markFailed();
        void client.stop().catch(() => undefined);
      }
    }, 6500);

    client.on("start", () => {
      window.clearTimeout(startupTimer);
      markConnected();
    });
    client.on("speaking", () => {
      if (!cancelled) setSimliSpeaking(true);
    });
    client.on("silent", () => {
      if (!cancelled) setSimliSpeaking(false);
    });
    client.on("startup_error", () => {
      window.clearTimeout(startupTimer);
      markFailed();
    });
    client.on("error", () => {
      if (connStateRef.current !== "connected") {
        window.clearTimeout(startupTimer);
        markFailed();
      }
    });
    client.on("stop", () => {
      if (!cancelled) {
        setSimliSpeaking(false);
      }
    });

    client
      .start()
      .then(() => {
        window.clearTimeout(startupTimer);
        markConnected();
      })
      .catch(() => {
        window.clearTimeout(startupTimer);
        markFailed();
      });

    return () => {
      cancelled = true;
      window.clearTimeout(startupTimer);
      clientRef.current = null;
      pendingQueueRef.current = [];
      setSimliSpeaking(false);
      void client.stop().catch(() => undefined);
    };
  }, [enabled, sessionToken, updateState, drainPendingToFallback]);

  const feedPcm24k = useCallback((base64Data: string): boolean => {
    const state = connStateRef.current;
    const client = clientRef.current;
    if (!enabled || !sessionToken || state === "idle" || state === "failed") {
      return false;
    }
    if (state === "connecting") {
      pendingQueueRef.current.push(base64Data);
      return true;
    }
    if (state === "connected" && client) {
      try {
        const pcm16 = resamplePcm24kBase64To16kBytes(base64Data);
        if (pcm16.length > 0) {
          client.sendAudioData(pcm16);
        }
        return true;
      } catch {
        updateState("failed");
        drainPendingToFallback();
        return false;
      }
    }
    return false;
  }, [enabled, sessionToken, updateState, drainPendingToFallback]);

  const clearSimliAudio = useCallback(() => {
    pendingQueueRef.current = [];
    if (clientRef.current && connStateRef.current === "connected") {
      try {
        clientRef.current.ClearBuffer();
      } catch {
        // ignore if socket closing
      }
    }
    setSimliSpeaking(false);
  }, []);

  return {
    simliVideoRef,
    simliAudioRef,
    simliReady,
    simliSpeaking,
    simliConnState,
    feedPcm24k,
    clearSimliAudio,
  };
}
