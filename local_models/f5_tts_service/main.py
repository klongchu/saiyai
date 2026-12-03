from __future__ import annotations

import asyncio
import importlib.util
import os
import threading
from pathlib import Path
from typing import Any

os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
os.environ.setdefault("HF_HOME", str(_DATA_DIR / "hf_cache"))
os.environ.setdefault("TORCH_HOME", str(_DATA_DIR / "torch_cache"))

import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel

app = FastAPI(title="Klongchu-SaiYai Local F5-TTS-Thai Service")

_tts_engine: Any = None
_infer_lock = threading.Lock()
_async_infer_lock: asyncio.Lock | None = None
_async_infer_lock_loop: asyncio.AbstractEventLoop | None = None


def _get_async_infer_lock() -> asyncio.Lock:
    global _async_infer_lock, _async_infer_lock_loop
    loop = asyncio.get_running_loop()
    if _async_infer_lock is None or _async_infer_lock_loop is not loop:
        _async_infer_lock = asyncio.Lock()
        _async_infer_lock_loop = loop
    return _async_infer_lock


def _resolve_nfe_steps() -> int:
    raw = (os.getenv("F5_TTS_STEPS") or "").strip()
    if raw:
        try:
            val = int(raw)
            if val > 0:
                return val
        except ValueError:
            pass
    try:
        import torch

        if torch.cuda.is_available():
            return 24
    except Exception:
        pass
    return 16


class TTSStreamRequest(BaseModel):
    text: str
    parent_role: str = "mother"
    ref_audio_path: str = ""
    ref_text: str = ""
    speed: float = 0.95
    sample_rate: int = 24000


def _detect_device_label() -> str:
    try:
        import torch

        if torch.cuda.is_available():
            return f"CUDA: {torch.cuda.get_device_name(0)}"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "Apple Silicon GPU (MPS)"
        return "CPU"
    except Exception:
        return "CPU"


def _synthesize_sync(
    ref_audio: str,
    ref_text: str,
    gen_text: str,
    speed: float,
) -> bytes:
    global _tts_engine
    with _infer_lock:
        if _tts_engine is None:
            from f5_tts_th.tts import TTS  # type: ignore

            model_ver = os.getenv("F5_TTS_MODEL_VERSION", "v1").strip() or "v1"
            hf_dir = _DATA_DIR / "hf_cache"
            hf_dir.mkdir(parents=True, exist_ok=True)
            _tts_engine = TTS(model=model_ver, hf_cache_dir=str(hf_dir))

        result = _tts_engine.infer(
            ref_audio=ref_audio,
            ref_text=ref_text,
            gen_text=gen_text,
            step=_resolve_nfe_steps(),
            cfg=2.0,
            speed=float(speed),
        )
        wav = result[0] if isinstance(result, tuple) else result
        if hasattr(wav, "detach"):
            wav = wav.detach().cpu().numpy()
        arr = np.asarray(wav, dtype=np.float32).squeeze()
        if arr.size == 0:
            raise RuntimeError("F5-TTS-Thai created an empty audio buffer")
        return (np.clip(arr, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()


@app.get("/health")
async def health() -> dict:
    if importlib.util.find_spec("f5_tts_th") is None:
        return {
            "status": "degraded",
            "model": "F5-TTS-Thai",
            "detail": "ยังไม่ได้ติดตั้งแพ็กเกจ f5-tts-th (กรุณารัน scripts/setup_f5_tts.ps1)",
        }
    return {
        "status": "ok",
        "model": f"F5-TTS-Thai ({os.getenv('F5_TTS_MODEL_VERSION', 'v1')})",
        "device": _detect_device_label(),
        "loaded": _tts_engine is not None,
    }


@app.post("/tts/stream")
async def tts_stream(req: TTSStreamRequest, request: Request) -> Response:
    """Synthesize PCM16 24kHz Thai speech cloned from the profile's reference audio."""
    if importlib.util.find_spec("f5_tts_th") is None:
        raise HTTPException(
            status_code=503,
            detail="ยังไม่ได้ติดตั้งแพ็กเกจ f5-tts-th กรุณารัน scripts/setup_f5_tts.ps1",
        )

    ref_raw = (req.ref_audio_path or "").strip()
    ref_path = Path(ref_raw) if ref_raw else None
    if ref_path is None or not ref_path.is_file():
        raise HTTPException(
            status_code=400,
            detail="ยังไม่มีไฟล์เสียงอ้างอิง (voice_ref.wav) สำหรับโปรไฟล์นี้ กรุณาอัดเสียงหรืออัปโหลดเสียงก่อน",
        )

    gen_text = (req.text or "").strip()
    if not gen_text:
        raise HTTPException(status_code=400, detail="ข้อความสำหรับสังเคราะห์เสียงว่างเปล่า")

    ref_text = (req.ref_text or "").strip() or "สวัสดีจ้ะ วันนี้เป็นยังไงบ้าง คิดถึงนะ"

    if await request.is_disconnected():
        return Response(status_code=499)

    try:
        async with _get_async_infer_lock():
            if await request.is_disconnected():
                return Response(status_code=499)
            pcm_bytes = await asyncio.to_thread(
                _synthesize_sync,
                str(ref_path.resolve()),
                ref_text,
                gen_text,
                req.speed,
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"F5-TTS-Thai สังเคราะห์เสียงไม่สำเร็จ: {exc}",
        ) from exc

    return Response(content=pcm_bytes, media_type="audio/pcm")
