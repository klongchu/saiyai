from __future__ import annotations

import pickle
from pathlib import Path

import cv2
import numpy as np

DEFAULT_LANDMARKS: dict[str, float | bool] = {
    "detected": False,
    "fx": 0.34,
    "fy": 0.22,
    "fw": 0.32,
    "fh": 0.38,
}
PORTRAIT_CANDIDATES = (
    "portrait.jpg",
    "portrait.jpeg",
    "portrait.png",
    "portrait.webp",
)


class IdleLoopStreamer:
    """Loads idle_seamless_loop.mp4 + precomputed face bounding box/landmarks cache."""

    def __init__(self, media_root: Path) -> None:
        self.media_root = media_root
        self._frames_cache: dict[str, list[np.ndarray]] = {}
        self._landmarks_cache: dict[str, list[dict]] = {}
        self._face_landmarks_cache: dict[str, dict[str, float | bool]] = {}
        self._source_mtime: dict[str, tuple[str, float]] = {}
        cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        self._face_cascade = (
            cv2.CascadeClassifier(str(cascade_path)) if cascade_path.exists() else None
        )

    def _resolve_media_source(self, parent_role: str) -> tuple[Path | None, bool]:
        role_dir = self.media_root / parent_role
        for name in ("idle_seamless_loop.mp4", "idle_loop.mp4"):
            video_path = role_dir / name
            if video_path.exists():
                return video_path, True
        for name in PORTRAIT_CANDIDATES:
            img_path = role_dir / name
            if img_path.exists():
                return img_path, False
        return None, False

    def _invalidate_if_changed(self, parent_role: str) -> tuple[Path | None, bool]:
        source_path, is_video = self._resolve_media_source(parent_role)
        sig = (
            (str(source_path), source_path.stat().st_mtime)
            if source_path and source_path.exists()
            else ("", -1.0)
        )
        if self._source_mtime.get(parent_role) != sig:
            self._frames_cache.pop(parent_role, None)
            self._landmarks_cache.pop(parent_role, None)
            self._face_landmarks_cache.pop(parent_role, None)
            self._source_mtime[parent_role] = sig
        return source_path, is_video

    def _detect_face_box(self, frame: np.ndarray) -> dict[str, float | bool]:
        if frame is None or frame.size == 0 or self._face_cascade is None or self._face_cascade.empty():
            return dict(DEFAULT_LANDMARKS)

        h, w = frame.shape[:2]
        if h <= 0 or w <= 0:
            return dict(DEFAULT_LANDMARKS)

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)
        min_dim = max(32, int(min(w, h) * 0.14))
        faces = self._face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=4,
            minSize=(min_dim, min_dim),
        )
        if len(faces) == 0:
            return dict(DEFAULT_LANDMARKS)

        # Pick the largest prominent face
        x, y, fw_px, fh_px = max(faces, key=lambda box: int(box[2]) * int(box[3]))
        return {
            "detected": True,
            "fx": round(max(0.0, min(0.95, float(x) / w)), 4),
            "fy": round(max(0.0, min(0.95, float(y) / h)), 4),
            "fw": round(max(0.08, min(1.0, float(fw_px) / w)), 4),
            "fh": round(max(0.08, min(1.0, float(fh_px) / h)), 4),
        }

    def load_parent(self, parent_role: str) -> tuple[list[np.ndarray], list[dict]]:
        source_path, is_video = self._invalidate_if_changed(parent_role)
        if parent_role in self._frames_cache:
            return self._frames_cache[parent_role], self._landmarks_cache.get(parent_role, [])

        role_dir = self.media_root / parent_role
        frames: list[np.ndarray] = []
        if source_path is not None:
            if is_video:
                cap = cv2.VideoCapture(str(source_path))
                while True:
                    ok, frame = cap.read()
                    if not ok:
                        break
                    frames.append(frame)
                cap.release()
            else:
                img = cv2.imread(str(source_path))
                if img is not None:
                    frames.append(img)

        cache_path = role_dir / "avatar_cache.pkl"
        meta: list[dict] = []
        if cache_path.exists():
            with cache_path.open("rb") as fh:
                data = pickle.load(fh)
                meta = data.get("frames", [])
        elif frames:
            face_meta = self._detect_face_box(frames[0])
            self._face_landmarks_cache[parent_role] = face_meta
            h, w = frames[0].shape[:2]
            fx = float(face_meta["fx"])
            fy = float(face_meta["fy"])
            fw = float(face_meta["fw"])
            fh = float(face_meta["fh"])
            mx = int((fx + fw * 0.24) * w)
            my = int((fy + fh * 0.67) * h)
            mw = max(12, int(fw * 0.52 * w))
            mh = max(8, int(fh * 0.24 * h))
            meta = [{"mouth_box": [mx, my, mw, mh]}]

        self._frames_cache[parent_role] = frames
        self._landmarks_cache[parent_role] = meta
        return frames, meta

    def detect_face_landmarks(self, parent_role: str) -> dict[str, float | bool]:
        self._invalidate_if_changed(parent_role)
        if parent_role in self._face_landmarks_cache:
            return self._face_landmarks_cache[parent_role]

        frames, _ = self.load_parent(parent_role)
        if not frames:
            result = dict(DEFAULT_LANDMARKS)
        else:
            result = self._detect_face_box(frames[0])
        self._face_landmarks_cache[parent_role] = result
        return result
