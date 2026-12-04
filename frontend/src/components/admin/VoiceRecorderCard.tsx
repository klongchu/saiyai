"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Check, Loader2, Mic, RotateCcw, Square } from "lucide-react";
import { ParentProfile, resolveMediaUrl } from "@/lib/api";
import { RecordedAudio, WavVoiceRecorder } from "@/lib/wavRecorder";

interface VoiceRecorderCardProps {
  profile: ParentProfile;
  voiceVersion: number;
  onSaveRecording: (file: File, transcriptToSave: string | null) => Promise<void>;
}

const MAX_RECORDING_SECONDS = 60;

function defaultReadingScript(profile: ParentProfile): string {
  const existing = (profile.voice_ref_text_local || "").trim();
  if (existing) {
    return existing;
  }
  const selfPronoun = profile.self_pronoun || profile.nickname_th || "แม่";
  const childPronoun = profile.child_pronoun || "ลูก";
  return `สวัสดีจ้ะ${childPronoun} ${selfPronoun}คิดถึงนะ วันนี้เป็นยังไงบ้าง กินข้าวอิ่มหรือยัง ดูแลสุขภาพดีๆ นะ มีอะไรก็โทรมาคุยกับ${selfPronoun}ได้เสมอเลย`;
}

function formatTimer(seconds: number): string {
  const totalSec = Math.max(0, Math.floor(seconds));
  const mins = Math.floor(totalSec / 60)
    .toString()
    .padStart(2, "0");
  const secs = (totalSec % 60).toString().padStart(2, "0");
  return `${mins}:${secs}`;
}

function durationHint(elapsedSec: number): string {
  if (elapsedSec < 5) {
    return "พูดต่ออีกนิด (แนะนำ 6–15 วินาที)";
  }
  if (elapsedSec <= 20) {
    return "ความยาวกำลังดี";
  }
  return "กดหยุดอัดเสียงได้เลย";
}

export function VoiceRecorderCard({
  profile,
  voiceVersion,
  onSaveRecording,
}: VoiceRecorderCardProps) {
  const [scriptText, setScriptText] = useState(() => defaultReadingScript(profile));
  const [autoFillTranscript, setAutoFillTranscript] = useState(true);
  const [isRecording, setIsRecording] = useState(false);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [level, setLevel] = useState(0);
  const [recording, setRecording] = useState<RecordedAudio | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const recorderRef = useRef<WavVoiceRecorder | null>(null);
  const recordingUrlRef = useRef<string | null>(null);
  const autoStoppingRef = useRef(false);

  const revokePreviewUrl = useCallback((url: string | null) => {
    if (url) {
      URL.revokeObjectURL(url);
    }
  }, []);

  useEffect(() => {
    setScriptText(defaultReadingScript(profile));
  }, [profile]);

  useEffect(() => {
    recordingUrlRef.current = recording?.url ?? null;
  }, [recording]);

  useEffect(() => {
    return () => {
      recorderRef.current?.dispose();
      recorderRef.current = null;
      revokePreviewUrl(recordingUrlRef.current);
    };
  }, [revokePreviewUrl]);

  const handleStopRecording = useCallback(async () => {
    const recorder = recorderRef.current;
    if (!recorder) {
      setIsRecording(false);
      return;
    }
    try {
      const captured = await recorder.stop();
      setIsRecording(false);
      setLevel(0);
      if (!captured) {
        setErrorMsg("ไม่พบสัญญาณเสียงที่บันทึกไว้ กรุณาลองอัดใหม่อีกครั้ง");
        return;
      }
      setRecording((prev) => {
        if (prev?.url) {
          revokePreviewUrl(prev.url);
        }
        return captured;
      });
    } catch (err) {
      setIsRecording(false);
      setLevel(0);
      setErrorMsg(
        err instanceof Error ? err.message : "เกิดข้อผิดพลาดขณะหยุดอัดเสียง"
      );
    }
  }, [revokePreviewUrl]);

  const handleStartRecording = async () => {
    setErrorMsg("");
    if (
      typeof navigator !== "undefined" &&
      (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") &&
      typeof window !== "undefined" &&
      window.location.protocol === "http:"
    ) {
      setErrorMsg(
        `เบราว์เซอร์บล็อกไมโครโฟนบน HTTP กรุณาเปิดผ่าน https://${window.location.hostname}:3443${window.location.pathname}`
      );
      return;
    }
    autoStoppingRef.current = false;
    setRecording((prev) => {
      if (prev?.url) {
        revokePreviewUrl(prev.url);
      }
      return null;
    });

    if (!recorderRef.current) {
      recorderRef.current = new WavVoiceRecorder();
    }

    setElapsedSec(0);
    setLevel(0);
    setIsRecording(true);

    try {
      await recorderRef.current.start((metrics) => {
        setElapsedSec(metrics.elapsedSec);
        setLevel(metrics.level);
        if (
          metrics.elapsedSec >= MAX_RECORDING_SECONDS &&
          !autoStoppingRef.current
        ) {
          autoStoppingRef.current = true;
          void handleStopRecording();
        }
      });
    } catch (err) {
      setIsRecording(false);
      setLevel(0);
      setErrorMsg(
        err instanceof Error ? err.message : "ไม่สามารถเริ่มอัดเสียงได้"
      );
    }
  };

  const handleDiscardRecording = () => {
    setErrorMsg("");
    setRecording((prev) => {
      if (prev?.url) {
        revokePreviewUrl(prev.url);
      }
      return null;
    });
    setElapsedSec(0);
    setLevel(0);
  };

  const handleConfirmSave = async () => {
    if (!recording || isSaving) return;
    setErrorMsg("");
    setIsSaving(true);
    try {
      const transcriptToSave = autoFillTranscript
        ? scriptText.trim() || null
        : null;
      await onSaveRecording(recording.file, transcriptToSave);
      revokePreviewUrl(recording.url);
      setRecording(null);
      setElapsedSec(0);
      setLevel(0);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "ไม่สามารถบันทึกเสียงอ้างอิงได้"
      );
    } finally {
      setIsSaving(false);
    }
  };

  const savedFilename = profile.voice_ref_audio_local
    ? profile.voice_ref_audio_local.split(/[/\\]/).pop() || ""
    : "";
  const savedAudioUrl = savedFilename
    ? `${resolveMediaUrl(`/media/${profile.role}/${savedFilename}`)}?v=${voiceVersion}`
    : "";

  return (
    <div className="space-y-3 rounded-2xl border border-[var(--border-warm)] bg-[var(--bg-cream)] p-4">
      <div className="space-y-1.5">
        <label className="block text-xs font-medium text-[var(--ink-umber)]">
          ข้อความสำหรับอ่านอัดเสียง (แนะนำ 6–15 วินาที)
        </label>
        <textarea
          rows={2}
          value={scriptText}
          onChange={(e) => setScriptText(e.target.value)}
          disabled={isRecording || isSaving}
          className="w-full rounded-xl border border-[var(--border-warm)] bg-[var(--bg-card)] px-3 py-2 text-xs text-[var(--ink-espresso)] focus:border-[var(--accent-amber)] focus:outline-none disabled:opacity-60"
        />
        <label className="flex cursor-pointer items-center gap-2 text-xs text-[var(--ink-umber)]">
          <input
            type="checkbox"
            checked={autoFillTranscript}
            onChange={(e) => setAutoFillTranscript(e.target.checked)}
            disabled={isSaving}
            className="h-3.5 w-3.5 rounded accent-[var(--accent-amber)]"
          />
          <span>บันทึกข้อความนี้เป็นข้อความถอดเสียงอ้างอิงอัตโนมัติ</span>
        </label>
      </div>

      {errorMsg && (
        <div className="rounded-xl border border-[#c24f38]/30 bg-[#fdf1ed] px-3 py-2 text-xs text-[var(--accent-terracotta)]">
          {errorMsg}
        </div>
      )}

      {!isRecording && !recording && (
        <button
          type="button"
          onClick={() => void handleStartRecording()}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-[var(--accent-amber)] bg-[#fdf6ea] px-4 py-2.5 text-sm font-semibold text-[var(--accent-honey)] transition hover:bg-[#f9ebd4]"
        >
          <Mic className="h-4 w-4" />
          อัดเสียงในระบบด้วยไมโครโฟน
        </button>
      )}

      {isRecording && (
        <div className="space-y-3 rounded-xl border border-[#c24f38]/30 bg-[#fdf1ed] p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-[var(--accent-terracotta)]" />
              <span className="text-xs font-semibold text-[var(--accent-terracotta)]">
                กำลังอัดเสียง...
              </span>
            </div>
            <span className="font-mono text-sm font-bold tabular-nums text-[var(--ink-espresso)]">
              {formatTimer(elapsedSec)}
            </span>
          </div>

          <div className="h-2 w-full overflow-hidden rounded-full bg-[#eed9d2]">
            <div
              className="h-full rounded-full bg-[var(--accent-terracotta)] transition-all duration-75"
              style={{ width: `${Math.max(4, Math.round(level * 100))}%` }}
            />
          </div>

          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] text-[var(--ink-umber)]">
              {durationHint(elapsedSec)}
            </span>
            <button
              type="button"
              onClick={() => void handleStopRecording()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--accent-terracotta)] px-3.5 py-1.5 text-xs font-semibold text-white hover:opacity-90"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
              หยุดอัดเสียง
            </button>
          </div>
        </div>
      )}

      {!isRecording && recording && (
        <div className="space-y-2.5 rounded-xl border border-[var(--border-warm)] bg-[var(--bg-card)] p-3">
          <audio controls src={recording.url} className="h-9 w-full" />
          <p className="text-[11px] text-[var(--ink-umber)]">
            {recording.durationSec.toFixed(1)} วินาที • WAV 24kHz •{" "}
            {Math.max(1, Math.round(recording.sizeBytes / 1024))} KB
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleConfirmSave()}
              disabled={isSaving}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-[var(--accent-amber)] px-3 py-2 text-xs font-semibold text-white hover:bg-[var(--accent-honey)] disabled:opacity-60"
            >
              {isSaving ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Check className="h-3.5 w-3.5" />
              )}
              บันทึกเป็นเสียงอ้างอิง
            </button>
            <button
              type="button"
              onClick={handleDiscardRecording}
              disabled={isSaving}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--border-warm)] bg-[var(--bg-cream)] px-3 py-2 text-xs font-semibold text-[var(--ink-umber)] hover:border-[var(--accent-amber)] disabled:opacity-60"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              อัดใหม่
            </button>
          </div>
        </div>
      )}

      {savedFilename && savedAudioUrl && (
        <div className="space-y-1.5 border-t border-[var(--border-warm)] pt-3">
          <p className="text-[11px] font-medium text-[var(--ink-umber)]">
            เสียงอ้างอิงที่บันทึกไว้แล้ว ({savedFilename})
          </p>
          <audio controls src={savedAudioUrl} className="h-9 w-full" />
        </div>
      )}
    </div>
  );
}
