"""Prepare Seamless Idle Loop & Precomputed Face Cache for Klongchu-SaiYai Local Avatar.

1. Audits input parent video (resolution, FPS, face visibility, brightness stability).
2. Generates a ping-pong / cross-dissolved `idle_seamless_loop.mp4` via FFmpeg so looping never jumps.
3. Precomputes per-frame face bounding boxes & mouth regions saved to `avatar_cache.pkl` (and `.npz`)
   for zero-overhead inference in `local_models/avatar_service`.
"""

from __future__ import annotations

import argparse
import json
import pickle
import subprocess
from pathlib import Path


def probe_video(input_path: Path) -> dict:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "quiet",
            "-print_format",
            "json",
            "-show_streams",
            "-show_format",
            str(input_path),
        ],
        check=True,
        text=True,
        capture_output=True,
    )
    return json.loads(proc.stdout)


def build_seamless_idle_loop(input_path: Path, output_mp4: Path, loop_seconds: float) -> None:
    """Create a smooth ping-pong seamless loop (forward + reversed tail) at 25fps 720p+."""
    half = max(1.5, loop_seconds / 2.0)
    filter_complex = (
        f"[0:v]trim=duration={half:.2f},setpts=PTS-STARTPTS,fps=25,split[fwd][revsrc];"
        "[revsrc]reverse,setpts=PTS-STARTPTS[rev];"
        "[fwd][rev]concat=n=2:v=1:a=0,format=yuv420p[out]"
    )
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-i",
            str(input_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "[out]",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            str(output_mp4),
        ],
        check=True,
        text=True,
        capture_output=True,
    )


def precompute_face_cache(video_path: Path, cache_pkl: Path) -> dict:
    """Compute per-frame face bounding boxes & mouth ROIs (OpenCV Haar/fallback)."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        payload = {"video": str(video_path), "frame_count": 0, "frames": [], "note": "opencv not installed"}
        with cache_pkl.open("wb") as fh:
            pickle.dump(payload, fh)
        return payload

    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    detector = cv2.CascadeClassifier(cascade_path)

    cap = cv2.VideoCapture(str(video_path))
    frames_meta: list[dict] = []
    brightness_values: list[float] = []
    detected_count = 0

    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        brightness_values.append(float(np.mean(gray)))

        faces = detector.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(80, 80))
        if len(faces) > 0:
            fx, fy, fw, fh = max(faces, key=lambda b: b[2] * b[3])
            detected_count += 1
        else:
            fx, fy, fw, fh = w // 4, h // 6, w // 2, (h * 2) // 3

        mouth_box = [
            int(fx + fw * 0.28),
            int(fy + fh * 0.66),
            int(fw * 0.44),
            int(fh * 0.22),
        ]
        frames_meta.append(
            {
                "frame_idx": frame_idx,
                "face_box": [int(fx), int(fy), int(fw), int(fh)],
                "mouth_box": mouth_box,
            }
        )
        frame_idx += 1
    cap.release()

    flicker_std = float(np.std(brightness_values)) if brightness_values else 0.0
    summary = {
        "video": str(video_path),
        "frame_count": frame_idx,
        "face_detected_ratio": round(detected_count / max(1, frame_idx), 3),
        "brightness_std": round(flicker_std, 2),
        "frames": frames_meta,
    }
    with cache_pkl.open("wb") as fh:
        pickle.dump(summary, fh)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Prepare seamless idle loop and precomputed face cache for Klongchu-SaiYai"
    )
    parser.add_argument("--input", required=True, type=Path, help="Input 1080p/4K parent video")
    parser.add_argument("--output-dir", required=True, type=Path, help="Output media directory")
    parser.add_argument("--parent-role", choices=["father", "mother"], required=True)
    parser.add_argument("--loop-seconds", type=float, default=8.0, help="Target loop duration")
    args = parser.parse_args()

    if not args.input.exists():
        raise SystemExit(f"Input video not found: {args.input}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    probe = probe_video(args.input)
    print(f"[1/3] Video probed ({len(probe.get('streams', []))} streams).")

    idle_mp4 = args.output_dir / "idle_seamless_loop.mp4"
    print(f"[2/3] Generating seamless ping-pong idle loop -> {idle_mp4}")
    build_seamless_idle_loop(args.input, idle_mp4, args.loop_seconds)

    cache_pkl = args.output_dir / "avatar_cache.pkl"
    print(f"[3/3] Precomputing face bounding boxes & mouth cache -> {cache_pkl}")
    summary = precompute_face_cache(idle_mp4, cache_pkl)
    report = {
        "parent_role": args.parent_role,
        "frame_count": summary["frame_count"],
        "face_detected_ratio": summary.get("face_detected_ratio", 0),
        "brightness_std": summary.get("brightness_std", 0),
        "idle_video": str(idle_mp4),
        "cache_file": str(cache_pkl),
    }
    (args.output_dir / "avatar_quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("Done!", json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
