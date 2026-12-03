from __future__ import annotations

import pickle
from pathlib import Path

import cv2
import numpy as np


class IdleLoopStreamer:
    """Loads idle_seamless_loop.mp4 + precomputed face bounding box/landmarks cache."""

    def __init__(self, media_root: Path) -> None:
        self.media_root = media_root
        self._frames_cache: dict[str, list[np.ndarray]] = {}
        self._landmarks_cache: dict[str, list[dict]] = {}

    def load_parent(self, parent_role: str) -> tuple[list[np.ndarray], list[dict]]:
        if parent_role in self._frames_cache:
            return self._frames_cache[parent_role], self._landmarks_cache.get(parent_role, [])

        role_dir = self.media_root / parent_role
        video_path = role_dir / "idle_seamless_loop.mp4"
        if not video_path.exists():
            video_path = role_dir / "idle_loop.mp4"

        frames: list[np.ndarray] = []
        if video_path.exists():
            cap = cv2.VideoCapture(str(video_path))
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                frames.append(frame)
            cap.release()

        cache_path = role_dir / "avatar_cache.pkl"
        meta: list[dict] = []
        if cache_path.exists():
            with cache_path.open("rb") as fh:
                data = pickle.load(fh)
                meta = data.get("frames", [])

        self._frames_cache[parent_role] = frames
        self._landmarks_cache[parent_role] = meta
        return frames, meta
