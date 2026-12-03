"use client";

import { useCallback, useEffect, useRef, useState } from "react";

interface UseVoiceActivityOptions {
  enabled: boolean;
  isParentSpeaking: boolean;
  onFinalUtterance: (text: string) => void;
  onBargeIn: (durationMs: number) => void;
}

export function useVoiceActivity({
  enabled,
  isParentSpeaking,
  onFinalUtterance,
  onBargeIn,
}: UseVoiceActivityOptions) {
  const [micLevel, setMicLevel] = useState(0);
  const [interimTranscript, setInterimTranscript] = useState("");
  const [micPermission, setMicPermission] = useState<"prompt" | "granted" | "denied">("prompt");

  const speechStartRef = useRef<number | null>(null);
  const bargeTriggeredRef = useRef<boolean>(false);
  const isParentSpeakingRef = useRef(isParentSpeaking);
  isParentSpeakingRef.current = isParentSpeaking;

  const onBargeInRef = useRef(onBargeIn);
  onBargeInRef.current = onBargeIn;
  const onFinalUtteranceRef = useRef(onFinalUtterance);
  onFinalUtteranceRef.current = onFinalUtterance;

  // AudioContext PCM24k playback queue with instant flush for Barge-in
  const playCtxRef = useRef<AudioContext | null>(null);
  const nextPlayTimeRef = useRef<number>(0);
  const activeSourcesRef = useRef<Set<AudioBufferSourceNode>>(new Set());

  const flushAudio = useCallback(() => {
    activeSourcesRef.current.forEach((src) => {
      try {
        src.stop();
      } catch {
        // already stopped
      }
    });
    activeSourcesRef.current.clear();
    if (playCtxRef.current) {
      nextPlayTimeRef.current = playCtxRef.current.currentTime;
    }
  }, []);

  const enqueuePcm24k = useCallback((base64Data: string) => {
    if (typeof window === "undefined") return;
    if (!playCtxRef.current) {
      playCtxRef.current = new AudioContext({ sampleRate: 24000 });
      nextPlayTimeRef.current = playCtxRef.current.currentTime;
    }
    const ctx = playCtxRef.current;
    if (ctx.state === "suspended") {
      void ctx.resume();
    }

    const bin = atob(base64Data);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) {
      bytes[i] = bin.charCodeAt(i);
    }
    const int16 = new Int16Array(bytes.buffer);
    if (int16.length === 0) return;

    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) {
      float32[i] = int16[i] / 32768;
    }

    const audioBuffer = ctx.createBuffer(1, float32.length, 24000);
    audioBuffer.copyToChannel(float32, 0);

    const source = ctx.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(ctx.destination);

    const startAt = Math.max(ctx.currentTime + 0.02, nextPlayTimeRef.current);
    nextPlayTimeRef.current = startAt + audioBuffer.duration;
    activeSourcesRef.current.add(source);
    source.onended = () => {
      activeSourcesRef.current.delete(source);
    };
    source.start(startAt);
  }, []);

  useEffect(() => {
    if (!enabled) {
      setMicLevel(0);
      return;
    }

    let cancelled = false;
    let stream: MediaStream | null = null;
    let audioCtx: AudioContext | null = null;
    let rafId = 0;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    let recognition: any = null;

    const startMic = async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: {
            echoCancellation: true,
            noiseSuppression: true,
            autoGainControl: true,
          },
        });
        if (cancelled) {
          stream.getTracks().forEach((t) => t.stop());
          return;
        }
        setMicPermission("granted");

        audioCtx = new AudioContext();
        const source = audioCtx.createMediaStreamSource(stream);
        const analyser = audioCtx.createAnalyser();
        analyser.fftSize = 512;
        source.connect(analyser);
        const dataArray = new Uint8Array(analyser.frequencyBinCount);

        const tick = () => {
          if (cancelled) return;
          analyser.getByteTimeDomainData(dataArray);
          let sumSq = 0;
          for (let i = 0; i < dataArray.length; i++) {
            const v = (dataArray[i] - 128) / 128;
            sumSq += v * v;
          }
          const rms = Math.sqrt(sumSq / dataArray.length);
          setMicLevel(Math.min(1, rms * 4.5));

          const now = performance.now();
          if (rms > 0.045) {
            if (speechStartRef.current === null) {
              speechStartRef.current = now;
              bargeTriggeredRef.current = false;
            } else if (
              isParentSpeakingRef.current &&
              !bargeTriggeredRef.current &&
              now - speechStartRef.current >= 350
            ) {
              bargeTriggeredRef.current = true;
              flushAudio();
              onBargeInRef.current(Math.round(now - speechStartRef.current));
            }
          } else {
            speechStartRef.current = null;
            bargeTriggeredRef.current = false;
          }
          rafId = requestAnimationFrame(tick);
        };
        rafId = requestAnimationFrame(tick);

        // Browser Thai SpeechRecognition for instant zero-key local voice testing
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
        if (SpeechRec) {
          recognition = new SpeechRec();
          recognition.lang = "th-TH";
          recognition.continuous = true;
          recognition.interimResults = true;
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          recognition.onresult = (event: any) => {
            let interim = "";
            for (let i = event.resultIndex; i < event.results.length; i++) {
              const res = event.results[i];
              const txt = (res[0]?.transcript || "").trim();
              if (res.isFinal && txt) {
                setInterimTranscript("");
                onFinalUtteranceRef.current(txt);
              } else {
                interim += txt;
              }
            }
            if (interim) setInterimTranscript(interim);
          };
          recognition.onerror = () => {
            // Silent ignore if browser doesn't permit continuous speech API
          };
          recognition.onend = () => {
            if (!cancelled && enabled) {
              try {
                recognition.start();
              } catch {
                // ignore restart race
              }
            }
          };
          try {
            recognition.start();
          } catch {
            // ignore
          }
        }
      } catch {
        setMicPermission("denied");
      }
    };

    void startMic();

    return () => {
      cancelled = true;
      cancelAnimationFrame(rafId);
      if (recognition) {
        try {
          recognition.onend = null;
          recognition.stop();
        } catch {
          // ignore
        }
      }
      if (stream) stream.getTracks().forEach((t) => t.stop());
      if (audioCtx) void audioCtx.close();
    };
  }, [enabled, flushAudio]);

  return {
    micLevel,
    micPermission,
    interimTranscript,
    enqueuePcm24k,
    flushAudio,
  };
}
