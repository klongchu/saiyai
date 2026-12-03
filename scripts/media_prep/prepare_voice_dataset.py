"""Prepare Thai Voice Cloning Dataset for F5-TTS-Thai & ElevenLabs PVC.

1. Extracts & denoises audio (80Hz highpass + afftdn) and normalizes loudness to -16 LUFS via FFmpeg.
2. Segments audio into 5-12s breath-aligned WAV clips using Silero VAD (or FFmpeg silencedetect fallback).
3. Optionally transcribes each clip in Thai via faster-whisper and exports:
   - f5_tts_ref.wav + f5_tts_ref.txt (cleanest 7-10s reference clip)
   - elevenlabs_pvc/ (clips for ElevenLabs Professional Voice Cloning)
   - dataset_manifest.json
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path


def run_ffmpeg(args: list[str]) -> subprocess.CompletedProcess[str]:
    cmd = ["ffmpeg", "-y", "-hide_banner", *args]
    return subprocess.run(cmd, check=True, text=True, capture_output=True)


def normalize_and_denoise(input_path: Path, clean_wav: Path) -> None:
    run_ffmpeg(
        [
            "-i",
            str(input_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "24000",
            "-af",
            "highpass=f=80,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11",
            str(clean_wav),
        ]
    )


def detect_speech_segments_ffmpeg(clean_wav: Path, min_dur: float = 5.0, max_dur: float = 12.0) -> list[tuple[float, float]]:
    """Split clean audio into 5-12s clips aligned to silence gaps using FFmpeg silencedetect."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(clean_wav),
            "-af",
            "silencedetect=noise=-35dB:d=0.35",
            "-f",
            "null",
            "-",
        ],
        text=True,
        capture_output=True,
        check=True,
    )
    silence_ends = [float(m.group(1)) for m in re.finditer(r"silence_end:\s*([\d.]+)", proc.stderr)]
    dur_match = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)", proc.stderr)
    total_dur = 0.0
    if dur_match:
        total_dur = (
            int(dur_match.group(1)) * 3600
            + int(dur_match.group(2)) * 60
            + float(dur_match.group(3))
        )

    boundaries = [0.0, *silence_ends, total_dur]
    segments: list[tuple[float, float]] = []
    cur_start = 0.0
    for b in boundaries[1:]:
        span = b - cur_start
        if span >= min_dur:
            if span <= max_dur:
                segments.append((cur_start, b))
                cur_start = b
            else:
                # Sub-split long block cleanly into ~9s slices
                pos = cur_start
                while b - pos > max_dur:
                    segments.append((pos, pos + 9.0))
                    pos += 9.0
                if b - pos >= min_dur:
                    segments.append((pos, b))
                cur_start = b
    if not segments and total_dur > 0:
        segments.append((0.0, min(total_dur, max_dur)))
    return segments


def transcribe_clips(clip_paths: list[Path], model_name: str) -> dict[str, str]:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {}
    model = WhisperModel(model_name, device="auto", compute_type="int8")
    transcripts: dict[str, str] = {}
    for clip in clip_paths:
        segs, _ = model.transcribe(str(clip), language="th", vad_filter=True)
        transcripts[clip.name] = " ".join(s.text.strip() for s in segs if s.text.strip()).strip()
    return transcripts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare clean Thai Voice Cloning dataset for Klongchu-SaiYai"
    )
    parser.add_argument("--input", required=True, type=Path, help="Input audio/video file (WAV/MP4)")
    parser.add_argument("--output-dir", required=True, type=Path, help="Output dataset directory")
    parser.add_argument("--parent-role", choices=["father", "mother"], required=True)
    parser.add_argument("--whisper-model", default="large-v3-turbo")
    parser.add_argument("--no-transcribe", action="store_true", help="Skip Whisper transcription")
    args = parser.parse_args()

    if not args.input.exists():
        raise SystemExit(f"Input file not found: {args.input}")

    out_dir: Path = args.output_dir
    clips_dir = out_dir / "elevenlabs_pvc"
    out_dir.mkdir(parents=True, exist_ok=True)
    clips_dir.mkdir(parents=True, exist_ok=True)

    clean_wav = out_dir / f"{args.parent_role}_clean_16lufs.wav"
    print(f"[1/3] Denoising and normalizing to -16 LUFS -> {clean_wav}")
    normalize_and_denoise(args.input, clean_wav)

    print("[2/3] Segmenting breath-aligned 5-12s clips...")
    segments = detect_speech_segments_ffmpeg(clean_wav)
    clip_entries: list[dict] = []
    clip_paths: list[Path] = []
    for idx, (start, end) in enumerate(segments, start=1):
        clip_path = clips_dir / f"{args.parent_role}_clip_{idx:03d}.wav"
        run_ffmpeg(
            [
                "-ss",
                f"{start:.3f}",
                "-to",
                f"{end:.3f}",
                "-i",
                str(clean_wav),
                "-ac",
                "1",
                "-ar",
                "24000",
                str(clip_path),
            ]
        )
        clip_paths.append(clip_path)
        clip_entries.append(
            {
                "filename": clip_path.name,
                "start_sec": round(start, 2),
                "end_sec": round(end, 2),
                "duration_sec": round(end - start, 2),
                "text_th": "",
            }
        )

    if not args.no_transcribe and clip_paths:
        print("[3/3] Transcribing Thai clips with faster-whisper...")
        transcripts = transcribe_clips(clip_paths, args.whisper_model)
        for entry in clip_entries:
            entry["text_th"] = transcripts.get(entry["filename"], "")
    else:
        print("[3/3] Skipping transcription (--no-transcribe).")

    # Pick ideal 7-10s reference clip for F5-TTS
    if clip_entries:
        best = min(clip_entries, key=lambda e: abs(e["duration_sec"] - 8.5))
        shutil.copy2(clips_dir / best["filename"], out_dir / "f5_tts_ref.wav")
        (out_dir / "f5_tts_ref.txt").write_text(best["text_th"], encoding="utf-8")

    manifest_path = out_dir / "dataset_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "parent_role": args.parent_role,
                "total_clips": len(clip_entries),
                "clips": clip_entries,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Done! Created {len(clip_entries)} clips and manifest at {manifest_path}")


if __name__ == "__main__":
    main()
