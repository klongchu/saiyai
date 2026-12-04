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

app = FastAPI(title="Klongchu-SaiYai Local F5-TTS-Thai & Whisper Service")

_MALE_ROLES = {"father", "paternal_grandpa", "maternal_grandpa", "uncle"}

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

_whisper_engine: Any = None
_whisper_lock = threading.Lock()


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


def _transcribe_pcm_sync(pcm_bytes: bytes) -> str:
    global _whisper_engine
    with _whisper_lock:
        if _whisper_engine is None:
            from faster_whisper import WhisperModel  # type: ignore

            model_name = os.getenv("WHISPER_MODEL", "small").strip() or "small"
            hf_dir = _DATA_DIR / "hf_cache"
            hf_dir.mkdir(parents=True, exist_ok=True)
            try:
                import torch

                if torch.cuda.is_available():
                    _whisper_engine = WhisperModel(
                        model_name,
                        device="cuda",
                        compute_type="float16",
                        download_root=str(hf_dir),
                    )
                else:
                    _whisper_engine = WhisperModel(
                        model_name,
                        device="cpu",
                        compute_type="int8",
                        download_root=str(hf_dir),
                    )
            except Exception:
                _whisper_engine = WhisperModel(
                    model_name,
                    device="cpu",
                    compute_type="int8",
                    download_root=str(hf_dir),
                )

        audio = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
        if audio.size == 0:
            return ""
        segments, _ = _whisper_engine.transcribe(
            audio,
            language="th",
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 400},
        )
        return " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()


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


@app.get("/stt/health")
async def stt_health() -> dict:
    model_name = os.getenv("WHISPER_MODEL", "small").strip() or "small"
    if importlib.util.find_spec("faster_whisper") is None:
        return {
            "status": "degraded",
            "model": model_name,
            "detail": "ยังไม่ได้ติดตั้ง faster-whisper ในบริการ Local",
        }
    return {
        "status": "ok",
        "model": f"Faster-Whisper ({model_name})",
        "device": _detect_device_label(),
        "loaded": _whisper_engine is not None,
    }


@app.post("/stt/transcribe")
async def stt_transcribe(request: Request) -> dict:
    if importlib.util.find_spec("faster_whisper") is None:
        raise HTTPException(
            status_code=503,
            detail="ยังไม่ได้ติดตั้ง faster-whisper ในบริการ Local",
        )
    pcm_bytes = await request.body()
    if len(pcm_bytes) < 1600:
        return {"text": ""}
    try:
        text = await asyncio.to_thread(_transcribe_pcm_sync, pcm_bytes)
        return {"text": text}
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Faster-Whisper ถอดเสียงไม่สำเร็จ: {exc}",
        ) from exc


@app.post("/tts/stream")
async def tts_stream(req: TTSStreamRequest, request: Request) -> Response:
    """Synthesize PCM16 24kHz Thai speech cloned from the profile's reference audio."""
    if importlib.util.find_spec("f5_tts_th") is None:
        raise HTTPException(
            status_code=503,
            detail="ยังไม่ได้ติดตั้งแพ็กเกจ f5-tts-th กรุณารัน scripts/setup_f5_tts.ps1",
        )

    is_male = req.parent_role in _MALE_ROLES
    ref_raw = (req.ref_audio_path or "").strip()
    ref_path = Path(ref_raw) if ref_raw else None
    using_default = False
    if ref_path is None or not ref_path.is_file():
        default_name = "male_ref.wav" if is_male else "female_ref.wav"
        default_ref = _DATA_DIR / "default_voices" / default_name
        if default_ref.is_file():
            ref_path = default_ref
            using_default = True
        else:
            raise HTTPException(
                status_code=400,
                detail="ยังไม่มีไฟล์เสียงอ้างอิง (voice_ref.wav) สำหรับโปรไฟล์นี้ กรุณาอัดเสียงหรืออัปโหลดเสียงก่อน",
            )

    gen_text = (req.text or "").strip()
    if not gen_text:
        raise HTTPException(status_code=400, detail="ข้อความสำหรับสังเคราะห์เสียงว่างเปล่า")

    if using_default:
        ref_text = (
            "สวัสดีครับลูก วันนี้เป็นยังไงบ้าง"
            if is_male
            else "สวัสดีจ้ะลูก วันนี้เป็นยังไงบ้าง"
        )
    else:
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
