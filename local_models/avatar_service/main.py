from __future__ import annotations

import json
import os
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from idle_streamer import IdleLoopStreamer
from musetalk_engine import MuseTalkEngine

MEDIA_DIR = Path(
    os.getenv("MEDIA_STORAGE_DIR")
    or str(Path(__file__).resolve().parents[2] / "data" / "media")
)
app = FastAPI(title="Klongchu-SaiYai Local MuseTalk Avatar Service")

streamer = IdleLoopStreamer(MEDIA_DIR)
engine = MuseTalkEngine()


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "mode": "musetalk_fp16" if engine.has_weights else "precomputed_feather_proxy",
        "media_dir": str(MEDIA_DIR),
    }


@app.get("/landmarks/{parent_role}")
async def get_landmarks(parent_role: str) -> dict:
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", parent_role):
        raise HTTPException(status_code=400, detail="Invalid parent_role")
    return streamer.detect_face_landmarks(parent_role)


@app.websocket("/ws/avatar/{parent_role}")
async def ws_avatar(websocket: WebSocket, parent_role: str) -> None:
    await websocket.accept()
    frames, meta = streamer.load_parent(parent_role)
    idx = 0
    try:
        while True:
            msg = await websocket.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("text"):
                data = json.loads(msg["text"])
                if data.get("action") == "end_utterance":
                    await websocket.send_json({"event": "utterance_done"})
                continue
            audio_bytes = msg.get("bytes") or b""
            if frames:
                base_frame = frames[idx % len(frames)]
                face_meta = meta[idx % len(meta)] if meta else None
                idx += 1
                jpg = engine.render_frame(base_frame, audio_bytes, face_meta)
                if jpg:
                    await websocket.send_bytes(jpg)
    except WebSocketDisconnect:
        pass
