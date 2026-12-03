<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img src="assets/logo-light.svg" width="230" alt="สายใย (SaiYai) by Klongchu">
  </picture>
</p>

<h1 align="center">สายใย (SaiYai) by Klongchu</h1>

<p align="center">
  <em>สายใยครอบครัว ที่คุยกันได้เสมอ — Interactive AI Parent Video &amp; Voice Call with Family Memory.</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Next.js-15-111111?style=flat-square" alt="Next.js 15">
  <img src="https://img.shields.io/badge/FastAPI-Async-111111?style=flat-square" alt="FastAPI">
  <img src="https://img.shields.io/badge/Qdrant-2--Tier%20RAG-111111?style=flat-square" alt="Qdrant 2-Tier RAG">
  <img src="https://img.shields.io/badge/Obsidian-2--Way%20Sync-111111?style=flat-square" alt="Obsidian 2-Way Sync">
  <img src="https://img.shields.io/badge/LLM-Gemini%20%C2%B7%20OpenRouter%20%C2%B7%20Ollama-111111?style=flat-square" alt="Gemini OpenRouter Ollama">
  <img src="https://img.shields.io/badge/Call-Video%20%26%20Voice-9D621E?style=flat-square" alt="Video and Voice">
</p>

<p align="center">
  <img src="assets/hero-banner.svg" width="880" alt="Klongchu-SaiYai: Video and Voice Call, under 1.5s Thai streaming, Cloud to Local GPU Hybrid, and 2-Tier Qdrant + Obsidian Family Memory.">
</p>

<p align="center">
  <strong>Real parent voices. Lifelike faces. Shared family memories.</strong><br>
  <strong>&lt; 1.5s Thai streaming &middot; 350ms Barge-in &middot; Cloud ⇄ Local GPU Hot-Swap &middot; Video or Voice-Only</strong><br>
  <sub>Zero-setup SQLite + Embedded Qdrant by default (no Docker required), with optional PostgreSQL 16 + LiveKit + Local GPU stack. <a href="ARCHITECTURE.md">Architecture</a>.</sub>
</p>

<p align="center">
  <sub><strong>English</strong> &middot; <a href="i18n/README.th.md">ภาษาไทย</a> &middot; <a href="https://klongchu.github.io/saiyai/">Project Website (GitHub Pages)</a></sub>
</p>

<p align="center">
  <sub><a href="#real-time-pipeline--latency">Pipeline</a> &middot; <a href="#hybrid-engine-cloud-local-gpu-or-custom-mix">Hybrid Engine</a> &middot; <a href="#2-tier-family-memory--obsidian-vault">Memory &amp; Obsidian</a> &middot; <a href="#video-call-or-voice-only--childs-choice">Video &amp; Voice</a> &middot; <a href="#quickstart">Quickstart</a> &middot; <a href="#scripts--endpoints">Reference</a> &middot; <a href="#faq">FAQ</a> &middot; <a href="#support-this-project">Support</a></sub>
</p>

---

A child taps **คุณพ่อ** or **คุณแม่**. Within seconds, a warm familiar voice answers—remembering childhood trips, allergies, favorite dishes, and whatever happened on yesterday's call.

Klongchu-SaiYai runs equally well on **Cloud Studio APIs** for studio clarity or **100% Private Local GPUs** so family faces, voices, and stories never leave home.

## Real-time Pipeline & Latency

<p align="center">
  <img src="assets/architecture-flow.svg" width="880" alt="Sentence-level Thai streaming pipeline: Child Mic/VAD to STT, 2-Tier RAG, LLM, Thai Clause Chunker, TTS, and Avatar or Voice Stage with 350ms Barge-in and 2.5s Cloud-to-Local auto-fallback.">
</p>

Because Thai has no full-stop punctuation, waiting for an entire paragraph ruins conversation flow. [`thai_text_cleaner.py`](backend/app/utils/thai_text_cleaner.py) strips markdown, emojis, and stage notes like `(ยิ้ม)`, converts times/numbers/พ.ศ. into natural spoken Thai, and streams phrases to TTS the moment a Thai ending particle (`ครับ`, `ค่ะ`, `นะลูก`, `จ้ะ`) completes.

If the child speaks over the parent for `≥ 350ms`, **Natural Barge-in** flushes LLM, TTS, and browser `AudioContext` buffers at once and returns cleanly to `LISTENING`.

## Hybrid Engine: Cloud, Local GPU, or Custom Mix

Switch the entire stack between `Cloud Studio Mode`, `100% Private Local Mode`, or `Custom Hybrid` at runtime from `/admin/engine`—no server restart required. When Cloud latency exceeds `2.5s` (`CLOUD_TIMEOUT_SECONDS`), [`provider_registry.py`](backend/app/core/provider_registry.py) fails over to Local automatically.

| Module                  | Cloud Providers                                  | Local Providers                  | Notes                           |
| ----------------------- | ------------------------------------------------ | -------------------------------- | ------------------------------- |
| **STT** (Thai Speech)   | Deepgram Nova-2                                  | Faster-Whisper + VAD             | `300ms` / `400ms` endpointing   |
| **LLM** (Persona + RAG) | **OpenRouter (default)** · Gemini 2.5 Flash      | Ollama (Typhoon 2 / Llama 3)     | Multi-model runtime switching   |
| **TTS** (Voice Clone)   | ElevenLabs Flash v2.5                            | F5-TTS-Thai Server (`:8001`)     | PCM 24kHz sentence streaming    |
| **Avatar** (Lip-Sync)   | Simli · HeyGen                                   | MuseTalk + Idle Looper (`:8002`) | Skipped in Voice-Only calls     |
| **Embeddings**          | **OpenRouter (`baai/bge-m3`, default)** · Gemini | `BAAI/bge-m3` + Thai Hash        | Instant offline vector fallback |

> **Dual-GPU Local Mode:** Designed to split cleanly across multi-GPU setups (e.g. **RTX 3060 12GB** for Ollama + Whisper + `bge-m3`, and **RTX 3070 Ti 8GB** for F5-TTS-Thai + MuseTalk). Live VRAM utilization is visible directly inside `/admin/engine`.

## 2-Tier Family Memory & Obsidian Vault

<p align="center">
  <img src="assets/memory-loop.svg" width="880" alt="Two-way sync between Obsidian Vault Markdown notes and Qdrant 2-tier collections: family_core_memories and child_episodic_memories.">
</p>

Every turn retrieves **Top-4 Core Family Memories** alongside the **3 most recent + Top-2 semantic Episodic Memories** in parallel via [`memory_retriever.py`](backend/app/memory/memory_retriever.py). After hanging up, [`episodic_worker.py`](backend/app/memory/episodic_worker.py) summarizes the call, logs the child's mood, and extracts `follow_up_topic` for next time.

**Two-Way Obsidian Integration:** Maintain family stories inside your own Obsidian Vault—[`obsidian_sync.py`](backend/app/memory/obsidian_sync.py) parses YAML frontmatter, `#tags`, and `[[Wikilinks]]` with SHA-256 diffing into Qdrant, and exports post-call summaries back into `Klongchu-Call-Journals/*.md`.

```markdown
---
title: ทริปเชียงใหม่ครั้งแรก
parent_owner: shared
memory_type: family_trip
occurred_year: "2024"
tags: [trip, family]
---

## เช้าที่แม่ริม

ตอนเช้าไซเฟอร์ตื่นมาดูหมอกแล้วขอ [[คุณพ่อ|ป๊า]] กินโกโก้ร้อนกับปาท่องโก๋
```

## Video Call or Voice-Only — Child's Choice

- **Choose Before Calling:** Every parent card on `/` offers both **วิดีโอคอล** (`/call/{role}?mode=video`) and **โทรด้วยเสียง** (`/call/{role}?mode=voice`).
- **Voice-Only Efficiency:** In `voice` mode, the browser never requests webcam permission, [`SeamlessAvatarPlayer.tsx`](frontend/src/components/call/SeamlessAvatarPlayer.tsx) skips `<video>` rendering for a cozy audio stage, and the orchestrator marks audio packets `AUDIO_ONLY`.
- **Switch Mid-Call:** Tap the **วิดีโอ / เสียงเท่านั้น** toggle in the call dock anytime to switch modes without dropping the call.
- **Zero-Flash Avatar Switching:** In `video` mode, the Idle Loop (`idle_seamless_loop.mp4`) and Speaking layer stay mounted together and cross-fade strictly via CSS `opacity`.

## Quickstart (Zero-Docker Default)

Out of the box, Klongchu-SaiYai stores profiles and call logs in **SQLite** (`data/klongchu_saiyai.db`) and family vectors in **Embedded Local Qdrant** (`data/qdrant_local/`)—no Docker or external database setup needed.

### Option A: One-Click Launcher (Windows & macOS)

- **Windows:** Double-click **[`start.bat`](start.bat)** (or run `.\start.ps1`).
- **macOS (MacBook):** Run `chmod +x start.command` once in Terminal, then double-click **[`start.command`](start.command)** (or run `bash start.command`).

It automatically creates `.env`, installs Python & Node dependencies on first run, starts Backend & Frontend, seeds sample family memories, and opens **`http://localhost:3000`** in your browser.

### Option B: Manual Terminal Start

```powershell
# Terminal 1 — Backend (SQLite + Embedded Qdrant auto-seeded on first boot)
cd backend
uv venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

# Terminal 2 — Frontend
cd frontend
npm install
npm run dev
```

Open **`http://localhost:3000`** for the child's home screen, or **`http://localhost:3000/admin`** (default PIN: `2468`) to paste your `OPENROUTER_API_KEY` or configure Obsidian, voices, and profiles.

### Option C: Build Native Desktop App (`.exe` on Windows / `.app` + `.dmg` on macOS)

```powershell
# Windows (.exe + NSIS Installer)
powershell -ExecutionPolicy Bypass -File scripts\build_desktop.ps1
```

```bash
# macOS (Apple Silicon & Intel .app + .dmg)
bash scripts/build_mac.sh
```

Packages the Next.js 15 UI + Python FastAPI Sidecar into a native desktop app (`SaiYai-by-Klongchu` `.exe` on Windows or `.dmg`/`.app` on macOS). API keys can be entered directly inside **Admin Studio → Hybrid Engine** without editing `.env`.

### Optional: Docker Stack (OpenRouter Default & Local PC Mode)

```powershell
# OpenRouter Cloud Mode via Docker (SQLite + Embedded Qdrant + OpenRouter)
docker compose up -d --build

# Or 100% Private Local PC GPU Mode (F5-TTS-Thai + MuseTalk + Host Ollama)
docker compose -f docker-compose-local.yml up -d --build

# Optional external Qdrant Server + LiveKit
docker compose --profile production up -d
```

## Scripts & Endpoints

| Tool / Route                                  | What it does                                                                                                                                             |
| --------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/media_prep/prepare_voice_dataset.py` | Denoises raw recordings, normalizes to `-16 LUFS`, splits 5–12s breath-aligned WAVs, transcribes Thai, and exports `f5_tts_ref.wav` + `elevenlabs_pvc/`. |
| `scripts/media_prep/prepare_avatar_video.py`  | Audits parent video quality, renders seamless ping-pong `idle_seamless_loop.mp4`, and precomputes face/mouth ROIs to `avatar_cache.pkl`.                 |
| `scripts/media_prep/seed_sample_memories.py`  | Ingests [`data/sample_family_memories.md`](data/sample_family_memories.md) into Qdrant `family_core_memories`.                                           |
| `GET /api/v1/engine/health`                   | Reports live status & latency of active STT/LLM/TTS/Avatar/Embedding providers plus real NVIDIA GPU VRAM telemetry.                                      |
| `POST /api/v1/obsidian/sync`                  | Diff-syncs Obsidian Vault Markdown notes into Qdrant (`chunks_upserted`, `chunks_unchanged`, `chunks_deleted`).                                          |
| `WS /ws/call/{session_id}`                    | Bidirectional call stream carrying child utterances, `barge_in`, `set_call_mode`, Thai subtitles, and PCM 24kHz audio chunks.                            |

## FAQ

**Can I run everything privately without uploading my parents' faces or voices?**
Yes. Switch to **100% Private Local Mode** in `/admin/engine` or set `APP_MODE=local` in `.env`. All audio, video, LLM, TTS, and Qdrant vectors stay inside your machine.

**Can I use OpenRouter models instead of Google Gemini directly?**
Yes. Set `OPENROUTER_API_KEY` and select **OpenRouter (Cloud Multi-Model)** in `/admin/engine` to pick or swap any OpenRouter model (`google/gemini-2.5-flash`, `openai/gpt-4o-mini`, `anthropic/claude-3.5-sonnet`, etc.) at runtime.

**How do I connect my Obsidian Vault?**
Open `/admin/memories` → **Obsidian Vault** tab (PIN `2468`), paste your local Vault path, save, and click **ซิงก์โน้ตจาก Obsidian เข้า RAG**. Post-call summaries are automatically written back to `Klongchu-Call-Journals/`.

**Does the child have to use a camera every time?**
No. They can choose **โทรด้วยเสียง** on the home screen (no camera permission requested) or toggle between video and voice-only anytime during the call.

## Support This Project

<p align="center">
  If <strong>สายใย (SaiYai) by Klongchu</strong> helps keep your family closer, you can support ongoing development via PromptPay.<br><br>
  <img src="assets/promptpay.jpg" width="260" alt="PromptPay QR Code — Support สายใย (SaiYai) by Klongchu">
</p>

## License

[MIT](LICENSE)
