# สายใย (SaiYai) by Klongchu

> **สายใยครอบครัว ที่คุยกันได้เสมอ** — Hybrid Cloud/Local Interactive AI Parent Video Call System

## System Architecture

Klongchu-SaiYai connects a Next.js 15 warm family video-call interface to a modular FastAPI + LiveKit/WebSocket orchestration backend using a **Hybrid Provider Adapter Pattern**. Every AI capability (STT, LLM, TTS, Avatar, Embeddings) can be switched at runtime between **Cloud Studio APIs** and **100% Private Local GPU Services**—or mixed in **Custom Hybrid** mode—with automatic fallback (`AUTO_FALLBACK_TO_LOCAL=true`) when Cloud latency exceeds `CLOUD_TIMEOUT_SECONDS` (default `2.5s`).

```
Child (Browser / Mobile)
  │  WebRTC / WebSocket (PCM16 16kHz + Webcam + Control/Barge-in)
  ▼
Frontend (Next.js 15 — Warm Cream & Soft Amber UI + Dual-Layer Seamless Avatar Player)
  │
  ▼
Backend Orchestrator (FastAPI + LiveKit Bridge + CallOrchestrator)
  ├── 1. STT Adapter      : Deepgram Nova-2 (Cloud) ◄──► Faster-Whisper + Silero VAD (Local)
  ├── 2. Memory Engine    : Qdrant (Core Family RAG + Episodic Daily Memory, 1024-dim)
  ├── 3. LLM Adapter      : Gemini 2.5 Flash (Cloud) ◄──► Ollama / Typhoon 2 (Local)
  ├── 4. Thai Normalizer  : Clean markdown/stage-notes + Thai particle sentence chunker
  ├── 5. TTS Adapter      : ElevenLabs Flash v2.5 (Cloud) ◄──► F5-TTS-Thai Server (Local)
  └── 6. Avatar Adapter   : Simli / HeyGen (Cloud) ◄──► MuseTalk + Idle Looper (Local)
```

## Latency Budget (< 1.5s Time-to-First-Audio/Video)

1. **VAD / Endpointing**: `300ms` (Deepgram) / `400ms` (Local Silero VAD)
2. **Parallel 2-Tier RAG Retrieval**: `< 80ms` (`family_core_memories` + `child_episodic_memories`)
3. **LLM First Thai Phrase (`15-30 chars` or Thai particle)**: `~250-450ms`
4. **TTS First PCM 24kHz Chunk**: `~200-350ms`
5. **Avatar First Lip-Synced Frame**: `~80-150ms`

## Dual-GPU Local Mode Allocation

Designed to run smoothly on multi-GPU workstations (such as **RTX 3060 12GB + RTX 3070 Ti 8GB**):

- **GPU 0 (RTX 3060 12GB)**: `Ollama` (Typhoon 2 / Gemma / Llama 3) + `BAAI/bge-m3` embeddings + `Faster-Whisper`
- **GPU 1 (RTX 3070 Ti 8GB)**: `F5-TTS-Thai` (Port `8001`) + `MuseTalk Avatar Service` (Port `8002`)

## Database & Storage

- **PostgreSQL 16** (`SQLAlchemy 2.0 Async + Alembic`): `parent_profiles`, `system_runtime_config`, `call_sessions`, `conversation_turns`.
- **Qdrant**: `family_core_memories` and `child_episodic_memories` (`1024`-dim Cosine vectors).
- **LiveKit**: WebRTC room media signaling and participant JWT tokens.
