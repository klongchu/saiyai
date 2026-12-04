"use client";

import { useCallback, useEffect, useRef, useState } from "react";

interface UseVoiceActivityOptions {
  enabled: boolean;
  isParentSpeaking: boolean;
  onFinalUtterance: (text: string) => void;
  onAudioUtterance?: (pcm16Base64: string) => void;
  onBargeIn: (durationMs: number) => void;
}

function downsampleTo16kPcm16(input: Float32Array, inputSampleRate: number): Int16Array {
  if (inputSampleRate === 16000) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i++) {
      const s = Math.max(-1, Math.min(1, input[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }
  const ratio = inputSampleRate / 16000;
  const newLength = Math.max(1, Math.floor(input.length / ratio));
  const out = new Int16Array(newLength);
  for (let i = 0; i < newLength; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    let count = 0;
    for (let j = start; j < end; j++) {
      sum += input[j];
      count++;
    }
    const sample = count > 0 ? sum / count : input[start] || 0;
    const s = Math.max(-1, Math.min(1, sample));
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return out;
}

function int16ChunksToBase64(chunks: Int16Array[], totalSamples: number): string {
  const merged = new Int16Array(totalSamples);
  let offset = 0;
  for (const chunk of chunks) {
    merged.set(chunk, offset);
    offset += chunk.length;
  }
  const bytes = new Uint8Array(merged.buffer);
  const blockSize = 0x8000;
  let binary = "";
  for (let i = 0; i < bytes.length; i += blockSize) {
    const slice = bytes.subarray(i, i + blockSize);
    binary += String.fromCharCode(...slice);
  }
  return btoa(binary);
}

export function useVoiceActivity({
  enabled,
  isParentSpeaking,
  onFinalUtterance,
  onAudioUtterance,
  onBargeIn,
}: UseVoiceActivityOptions) {
  const [micLevel, setMicLevel] = useState(0);
  const [parentAudioLevel, setParentAudioLevel] = useState(0);
  const [interimTranscript, setInterimTranscript] = useState("");
  const [micPermission, setMicPermission] = useState<"prompt" | "granted" | "denied">("prompt");

  const speechStartRef = useRef<number | null>(null);
  const bargeTriggeredRef = useRef<boolean>(false);
  const isParentSpeakingRef = useRef(isParentSpeaking);
  isParentSpeakingRef.current = isParentSpeaking;
  const playRafRef = useRef<number>(0);
  const smoothedParentLevelRef = useRef<number>(0);
  const playAnalyserRef = useRef<AnalyserNode | null>(null);

  const onBargeInRef = useRef(onBargeIn);
  onBargeInRef.current = onBargeIn;
  const onFinalUtteranceRef = useRef(onFinalUtterance);
  onFinalUtteranceRef.current = onFinalUtterance;
  const onAudioUtteranceRef = useRef(onAudioUtterance);
  onAudioUtteranceRef.current = onAudioUtterance;
  const lastSpeechRecFinalRef = useRef<number>(0);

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
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    cancelAnimationFrame(playRafRef.current);
    playRafRef.current = 0;
    smoothedParentLevelRef.current = 0;
    setParentAudioLevel(0);
  }, []);

  const startSpeechMonitor = useCallback(() => {
    if (playRafRef.current) return;
    let timeData: Uint8Array<ArrayBuffer> | null = null;

    const tick = (now: number) => {
      const analyser = playAnalyserRef.current;
      const ctx = playCtxRef.current;
      const hasPcm =
        activeSourcesRef.current.size > 0 ||
        Boolean(ctx && ctx.currentTime < nextPlayTimeRef.current + 0.06);
      const hasSpeechSynth =
        typeof window !== "undefined" &&
        "speechSynthesis" in window &&
        window.speechSynthesis.speaking;

      let target = 0;
      if (hasPcm && analyser) {
        if (!timeData || timeData.length !== analyser.fftSize) {
          timeData = new Uint8Array(new ArrayBuffer(analyser.fftSize));
        }
        analyser.getByteTimeDomainData(timeData);
        let sumSq = 0;
        for (let i = 0; i < timeData.length; i++) {
          const v = (timeData[i] - 128) / 128;
          sumSq += v * v;
        }
        const rms = Math.sqrt(sumSq / timeData.length);
        target = Math.min(1, rms * 4.2);
      } else if (hasSpeechSynth) {
        // Expressive organic speech envelope for browser SpeechSynthesis fallback
        const syllabic = 0.55 + 0.45 * Math.sin(now * 0.015);
        const cadence = 0.65 + 0.35 * Math.sin(now * 0.0047);
        target = Math.min(0.85, 0.18 + 0.52 * syllabic * cadence);
      }

      const smoothed = smoothedParentLevelRef.current * 0.45 + target * 0.55;
      smoothedParentLevelRef.current = smoothed;
      setParentAudioLevel(smoothed > 0.015 ? Number(smoothed.toFixed(3)) : 0);

      if (hasPcm || hasSpeechSynth || smoothed > 0.02) {
        playRafRef.current = requestAnimationFrame(tick);
      } else {
        playRafRef.current = 0;
        smoothedParentLevelRef.current = 0;
        setParentAudioLevel(0);
      }
    };

    playRafRef.current = requestAnimationFrame(tick);
  }, []);

  const speakFallbackTh = useCallback((text: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const clean = text.trim();
    if (!clean) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(clean);
      utter.lang = "th-TH";
      utter.rate = 0.96;
      const thVoice = window.speechSynthesis
        .getVoices()
        .find((v) => v.lang.toLowerCase().startsWith("th"));
      if (thVoice) utter.voice = thVoice;
      window.speechSynthesis.speak(utter);
      startSpeechMonitor();
    } catch {
      // ignore if speechSynthesis is blocked
    }
  }, [startSpeechMonitor]);

  const enqueuePcm24k = useCallback((base64Data: string) => {
    if (typeof window === "undefined") return;
    if (!playCtxRef.current) {
      const ctxNew = new AudioContext({ sampleRate: 24000 });
      const analyser = ctxNew.createAnalyser();
      analyser.fftSize = 256;
      analyser.smoothingTimeConstant = 0.55;
      analyser.connect(ctxNew.destination);
      playCtxRef.current = ctxNew;
      playAnalyserRef.current = analyser;
      nextPlayTimeRef.current = ctxNew.currentTime;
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
    source.connect(playAnalyserRef.current ?? ctx.destination);

    const startAt = Math.max(ctx.currentTime + 0.02, nextPlayTimeRef.current);
    nextPlayTimeRef.current = startAt + audioBuffer.duration;
    activeSourcesRef.current.add(source);
    source.onended = () => {
      activeSourcesRef.current.delete(source);
    };
    source.start(startAt);
    startSpeechMonitor();
  }, [startSpeechMonitor]);

  useEffect(() => {
    if (!enabled) {
      setMicLevel(0);
      return;
    }

    let cancelled = false;
    let stream: MediaStream | null = null;
    let audioCtx: AudioContext | null = null;
    let processor: ScriptProcessorNode | null = null;
    let silentGain: GainNode | null = null;
    let rafId = 0;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    let recognition: any = null;

    // 16kHz PCM16 speech capture buffer (feeds backend OpenRouter / Whisper STT)
    let capturedChunks: Int16Array[] = [];
    let capturedSamples = 0;
    let hasSpeechInBuffer = false;
    let silenceSince: number | null = null;

    const flushCapturedAudio = () => {
      if (!hasSpeechInBuffer || capturedSamples < 4800) {
        capturedChunks = [];
        capturedSamples = 0;
        hasSpeechInBuffer = false;
        silenceSince = null;
        return;
      }
      const chunks = capturedChunks;
      const samples = capturedSamples;
      capturedChunks = [];
      capturedSamples = 0;
      hasSpeechInBuffer = false;
      silenceSince = null;

      // Skip backend STT if browser SpeechRecognition just emitted a final transcript
      if (Date.now() - lastSpeechRecFinalRef.current < 1500) {
        return;
      }
      if (onAudioUtteranceRef.current) {
        const b64 = int16ChunksToBase64(chunks, samples);
        onAudioUtteranceRef.current(b64);
      }
    };

    const startMic = async () => {
      if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
        setMicPermission("denied");
        return;
      }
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

        // Capture real PCM frames to send to Backend STT (OpenRouter / Faster-Whisper)
        processor = audioCtx.createScriptProcessor(4096, 1, 1);
        silentGain = audioCtx.createGain();
        silentGain.gain.value = 0;
        source.connect(processor);
        processor.connect(silentGain);
        silentGain.connect(audioCtx.destination);

        const inSampleRate = audioCtx.sampleRate;
        processor.onaudioprocess = (ev) => {
          if (cancelled || !onAudioUtteranceRef.current) return;
          const input = ev.inputBuffer.getChannelData(0);
          let sumSq = 0;
          for (let i = 0; i < input.length; i++) {
            sumSq += input[i] * input[i];
          }
          const frameRms = Math.sqrt(sumSq / input.length);
          const now = performance.now();

          if (frameRms > 0.022 && (!isParentSpeakingRef.current || bargeTriggeredRef.current)) {
            hasSpeechInBuffer = true;
            silenceSince = null;
            const pcm16 = downsampleTo16kPcm16(input, inSampleRate);
            capturedChunks.push(pcm16);
            capturedSamples += pcm16.length;
            if (capturedSamples >= 16000 * 12) {
              flushCapturedAudio();
            }
          } else if (hasSpeechInBuffer) {
            const pcm16 = downsampleTo16kPcm16(input, inSampleRate);
            capturedChunks.push(pcm16);
            capturedSamples += pcm16.length;
            if (silenceSince === null) {
              silenceSince = now;
            } else if (now - silenceSince >= 750) {
              flushCapturedAudio();
            }
          }
        };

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

        // Browser Thai SpeechRecognition (runs alongside backend STT when supported)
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
                lastSpeechRecFinalRef.current = Date.now();
                capturedChunks = [];
                capturedSamples = 0;
                hasSpeechInBuffer = false;
                silenceSince = null;
                setInterimTranscript("");
                onFinalUtteranceRef.current(txt);
              } else {
                interim += txt;
              }
            }
            if (interim) setInterimTranscript(interim);
          };
          recognition.onerror = () => {
            // Fall back cleanly to backend STT via onAudioUtterance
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
      if (processor) {
        try {
          processor.disconnect();
        } catch {
          // ignore
        }
      }
      if (silentGain) {
        try {
          silentGain.disconnect();
        } catch {
          // ignore
        }
      }
      if (stream) stream.getTracks().forEach((t) => t.stop());
      if (audioCtx) void audioCtx.close();
    };
  }, [enabled, flushAudio]);

  useEffect(() => {
    return () => {
      cancelAnimationFrame(playRafRef.current);
      playRafRef.current = 0;
    };
  }, []);

  return {
    micLevel,
    parentAudioLevel,
    micPermission,
    interimTranscript,
    enqueuePcm24k,
    flushAudio,
    speakFallbackTh,
  };
}
