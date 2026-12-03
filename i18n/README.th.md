<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../assets/logo-dark.svg">
    <img src="../assets/logo-light.svg" width="230" alt="สายใย (SaiYai) by Klongchu">
  </picture>
</p>

<h1 align="center">สายใย (SaiYai) by Klongchu</h1>

<p align="center">
  <em>สายใยครอบครัว ที่คุยกันได้เสมอ — ระบบ Video &amp; Voice Call พูดคุยกับคุณพ่อคุณแม่ AI ที่จดจำเรื่องราวครอบครัวได้จริง</em>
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
  <img src="../assets/hero-banner.svg" width="880" alt="Klongchu-SaiYai: วิดีโอคอลและโทรด้วยเสียง ตอบสนองภาษาไทยต่ำกว่า 1.5 วินาที สลับ Cloud และ Local GPU ได้ทันที พร้อมความจำครอบครัว Qdrant + Obsidian">
</p>

<p align="center">
  <strong>เสียงจริงของพ่อแม่ ใบหน้าสมจริง ความทรงจำที่ยังอยู่ด้วยกันเสมอ</strong><br>
  <strong>ตอบสนองไทย &lt; 1.5 วินาที &middot; พูดแทรก 350ms &middot; สลับ Cloud ⇄ Local GPU ทันที &middot; เลือกได้ทั้งวิดีโอและเสียงล้วน</strong><br>
  <sub>ค่าเริ่มต้นพร้อมใช้งานทันทีด้วย SQLite + Embedded Qdrant (ไม่ต้องลง Docker) และรองรับ PostgreSQL 16 + LiveKit + Local GPU <a href="../ARCHITECTURE.md">สถาปัตยกรรมระบบ</a></sub>
</p>

<p align="center">
  <sub><a href="../README.md">English</a> &middot; <strong>ภาษาไทย</strong> &middot; <a href="https://klongchu.github.io/saiyai/">เว็บไซต์โปรเจกต์ (GitHub Pages)</a></sub>
</p>

<p align="center">
  <sub><a href="#การทำงานแบบเรียลไทม์และความหน่วง">การทำงานแบบเรียลไทม์</a> &middot; <a href="#hybrid-engine-สลับ-cloud-local-gpu-หรือผสมข้ามค่าย">Hybrid Engine</a> &middot; <a href="#ระบบความจำครอบครัว-2-ชั้น-และ-obsidian-vault">ความจำ &amp; Obsidian</a> &middot; <a href="#เลือกคุยได้ทั้งวิดีโอคอลและโทรด้วยเสียง">วิดีโอและเสียง</a> &middot; <a href="#เริ่มต้นใช้งานอย่างรวดเร็ว-quickstart">เริ่มใช้งาน</a> &middot; <a href="#สคริปต์และ-endpoints-สำคัญ">อ้างอิง</a> &middot; <a href="#คำถามที่พบบ่อย-faq">FAQ</a> &middot; <a href="#สนับสนุนโปรเจกต์">สนับสนุนโปรเจกต์</a></sub>
</p>

---

ลูกเพียงแค่แตะเลือก **คุณพ่อ** หรือ **คุณแม่** — ไม่กี่อึดใจ เสียงที่คุ้นเคยและอบอุ่นก็จะตอบรับกลับมา พร้อมจดจำเรื่องราววัยเด็ก อาหารที่ลูกชอบ อาการแพ้อาหาร คำสอนประจำบ้าน และเรื่องที่ลูกเพิ่งเล่าให้ฟังในสายเมื่อวาน

**สายใย (Klongchu-SaiYai)** รันได้ทั้งแบบ **Cloud Studio APIs** ที่ภาพและเสียงคมชัดระดับสตูดิโอ หรือ **100% Private Local GPU** เพื่อให้ใบหน้า เสียง และประวัติครอบครัวทั้งหมดอยู่ในเครื่องของคุณเอง 100%

## การทำงานแบบเรียลไทม์และความหน่วง

<p align="center">
  <img src="../assets/architecture-flow.svg" width="880" alt="Sentence-level Thai streaming pipeline: Child Mic/VAD to STT, 2-Tier RAG, LLM, Thai Clause Chunker, TTS, and Avatar or Voice Stage with 350ms Barge-in and 2.5s Cloud-to-Local auto-fallback.">
</p>

เพราะภาษาไทยไม่มีเครื่องหมายจุด (`.`) จบประโยค การรอให้ AI คิดจบทั้งย่อหน้าจะทำให้คุยไม่เป็นธรรมชาติ [`thai_text_cleaner.py`](../backend/app/utils/thai_text_cleaner.py) จึงช่วยลบ Markdown, อีโมจิ และบทกำกับท่าทางอย่าง `(ยิ้ม)` แปลงตัวเลข/เวลา/พ.ศ. เป็นคำอ่านไทย แล้วตัดส่งเข้า TTS ทันทีที่จบวลีหรือคำลงท้าย (`ครับ`, `ค่ะ`, `นะลูก`, `จ้ะ`)

และเมื่อลูกพูดแทรกขึ้นมาเกิน `350ms` ขณะที่พ่อแม่กำลังพูด ระบบ **Natural Barge-in** จะล้างคิว LLM, TTS และ `AudioContext` ในเบราว์เซอร์ทันที เพื่อกลับมารับฟังลูกอย่างเป็นธรรมชาติ

## Hybrid Engine: สลับ Cloud, Local GPU หรือผสมข้ามค่าย

สลับการทำงานทั้งระบบระหว่าง `Cloud Studio Mode`, `100% Private Local Mode` หรือ `Custom Hybrid` ได้ทันทีจากหน้า `/admin/engine` โดยไม่ต้องรีสตาร์ทเซิร์ฟเวอร์ และหาก Cloud API ตอบช้าเกิน `2.5` วินาที (`CLOUD_TIMEOUT_SECONDS`) [`provider_registry.py`](../backend/app/core/provider_registry.py) จะสลับไปใช้ Local ให้อัตโนมัติ

| โมดูล                     | Cloud Providers                                      | Local Providers                  | หมายเหตุ                         |
| ------------------------- | ---------------------------------------------------- | -------------------------------- | -------------------------------- |
| **STT** (รับเสียงไทย)     | Deepgram Nova-2                                      | Faster-Whisper + VAD             | ตัดจังหวะเงียบ `300ms` / `400ms` |
| **LLM** (สมอง + RAG)      | **OpenRouter (ค่าเริ่มต้น)** · Gemini 2.5 Flash      | Ollama (Typhoon 2 / Llama 3)     | เปลี่ยนโมเดล OpenRouter ได้ทันที |
| **TTS** (โคลนเสียงพ่อแม่) | ElevenLabs Flash v2.5                                | F5-TTS-Thai Server (`:8001`)     | สตรีม PCM 24kHz ทีละประโยค       |
| **Avatar** (ขยับใบหน้า)   | Simli · HeyGen                                       | MuseTalk + Idle Looper (`:8002`) | ข้ามการเรนเดอร์เมื่อโทรด้วยเสียง |
| **Embeddings**            | **OpenRouter (`baai/bge-m3`, ค่าเริ่มต้น)** · Gemini | `BAAI/bge-m3` + Thai Hash        | มี Fallback ทำงานออฟไลน์ได้ทันที |

> **รองรับเครื่องที่มีการ์ดจอคู่ (Dual-GPU Local Mode):** ออกแบบให้แบ่งโหลดลงตัว เช่น **RTX 3060 12GB** รัน Ollama + Whisper + `bge-m3` และ **RTX 3070 Ti 8GB** รัน F5-TTS-Thai + MuseTalk พร้อมดูค่า VRAM แบบสดๆ ได้ในหน้า `/admin/engine`

## ระบบความจำครอบครัว 2 ชั้น และ Obsidian Vault

<p align="center">
  <img src="../assets/memory-loop.svg" width="880" alt="Two-way sync between Obsidian Vault Markdown notes and Qdrant 2-tier collections: family_core_memories and child_episodic_memories.">
</p>

ทุกประโยคที่คุยจะค้นหาความจำ 2 ชั้นพร้อมกันผ่าน [`memory_retriever.py`](../backend/app/memory/memory_retriever.py): **ความจำถาวร (Core Top-4)** + **ความจำหลังวางสายล่าสุด 3 รายการ + Top-2 ที่เกี่ยวข้อง** และหลังวางสาย [`episodic_worker.py`](../backend/app/memory/episodic_worker.py) จะสรุปเหตุการณ์ อารมณ์ของลูก และประเด็นที่น่าถามต่อ (`follow_up_topic`) เก็บไว้สำหรับครั้งถัดไป

**เชื่อมต่อ Obsidian สองทาง (Two-Way Sync):** จดบันทึกเรื่องราวครอบครัวใน Obsidian Vault ของคุณเองได้เลย [`obsidian_sync.py`](../backend/app/memory/obsidian_sync.py) อ่าน YAML Frontmatter, `#tags` และ `[[Wikilinks]]` แล้วซิงก์เฉพาะส่วนที่เปลี่ยนแปลง (SHA-256 diff) เข้า Qdrant พร้อมส่งออกบันทึกหลังคุยสายกลับไปเก็บเป็นไฟล์ Markdown ในโฟลเดอร์ `Klongchu-Call-Journals/*.md`

```markdown
---
title: ทริปเชียงใหม่ครั้งแรก
parent_owner: shared
memory_type: family_trip
occurred_year: "2024"
tags: [trip, family]
---

## เช้าที่แม่ริม

ตอนเช้าข้าวปุ้นตื่นมาดูหมอกแล้วขอ [[คุณพ่อ|ป๊า]] กินโกโก้ร้อนกับปาท่องโก๋
```

## เลือกคุยได้ทั้งวิดีโอคอลและโทรด้วยเสียง

- **เลือกได้ตั้งแต่หน้าแรก:** การ์ดของทั้งคุณพ่อและคุณแม่บนหน้า `/` มีปุ่มให้เลือกชัดเจนทั้ง **วิดีโอคอล** (`/call/{role}?mode=video`) และ **โทรด้วยเสียง** (`/call/{role}?mode=voice`)
- **โหมดเสียงล้วนประหยัดทรัพยากร:** เมื่อเลือก `voice` ระบบจะไม่ขอเปิดกล้องของลูก, [`SeamlessAvatarPlayer.tsx`](../frontend/src/components/call/SeamlessAvatarPlayer.tsx) จะแสดงเวทีเสียงโทนอุ่นแทน `<video>`, และส่งสัญญาณ `AUDIO_ONLY` แทนการเรนเดอร์ใบหน้า
- **สลับกลางสายได้ทันที:** แตะปุ่ม **วิดีโอ / เสียงเท่านั้น** ที่แถบควบคุมด้านล่างเพื่อเปลี่ยนโหมดระหว่างคุยโดยสายไม่หลุด
- **สลับสถานะไร้จอดำกะพริบ:** ในโหมดวิดีโอ คลิป Idle Loop (`idle_seamless_loop.mp4`) และ Speaking Stream จะซ้อนกันอยู่ตลอดเวลาและ Cross-fade ด้วย CSS `opacity` เท่านั้น

## เริ่มต้นใช้งานอย่างรวดเร็ว (ไม่ต้องลง Docker)

ค่าเริ่มต้นของระบบใช้ **SQLite** (`data/klongchu_saiyai.db`) และ **Embedded Local Qdrant** (`data/qdrant_local/`) ในตัวทันที ไม่ต้องติดตั้งฐานข้อมูลหรือ Docker ใดๆ เพิ่ม

### วิธีที่ A: คลิกเดียวเปิดใช้งานทันที (Windows และ macOS)

- **Windows:** ดับเบิลคลิกไฟล์ **[`start.bat`](../start.bat)** (หรือรัน `.\start.ps1`)
- **macOS (MacBook):** รัน `chmod +x start.command` ครั้งแรกใน Terminal แล้วดับเบิลคลิก **[`start.command`](../start.command)** (หรือรัน `bash start.command`)

ระบบจะสร้าง `.env` ติดตั้งแพ็กเกจอัตโนมัติในครั้งแรก เติมข้อมูลตัวอย่างให้พร้อม แล้วเปิด **`http://localhost:3000`** ขึ้นมาให้ใช้งานได้เลย

### วิธีที่ B: เปิดผ่าน Terminal ด้วยตัวเอง

```powershell
# เทอร์มินัล 1 — Backend (สร้าง SQLite + Seed ความจำตัวอย่างให้อัตโนมัติ)
cd backend
uv venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

# เทอร์มินัล 2 — Frontend
cd frontend
npm install
npm run dev
```

เปิดเบราว์เซอร์ไปที่ **`http://localhost:3000`** สำหรับหน้าจอของลูก หรือ **`http://localhost:3000/admin`** (PIN เริ่มต้น: `2468`) เพื่อจัดการคีย์ `OPENROUTER_API_KEY`, เชื่อมต่อ Obsidian และปรับแต่งโปรไฟล์พ่อแม่

### วิธีที่ C: สร้างแอป Desktop (`.exe` บน Windows และ `.app`/`.dmg` บน macOS ด้วย Tauri v2)

```powershell
# Windows (.exe + NSIS Installer)
powershell -ExecutionPolicy Bypass -File scripts\build_desktop.ps1
```

```bash
# macOS (Apple Silicon และ Intel .app + .dmg)
bash scripts/build_mac.sh
```

สคริปต์จะแพ็กหน้าเว็บ Next.js 15 + Python Backend Sidecar เป็นโปรแกรม Desktop (`SaiYai-by-Klongchu` `.exe` บน Windows หรือ `.dmg`/`.app` บน Mac) สามารถใส่ API Keys ผ่านหน้า **Admin Studio → Hybrid Engine** ในแอปได้โดยตรง

### ตัวเลือกเพิ่มเติม: รันด้วย Docker (ค่าเริ่มต้น OpenRouter และโหมด Local ในเครื่อง)

```powershell
# โหมดค่าเริ่มต้น OpenRouter ผ่าน Docker (SQLite + Embedded Qdrant + OpenRouter)
docker compose up -d --build

# หรือโหมด 100% Local ในเครื่องคอมพิวเตอร์ (F5-TTS-Thai + MuseTalk + Ollama บนเครื่อง)
docker compose -f docker-compose-local.yml up -d --build

# หรือเปิด Qdrant Server + LiveKit เพิ่มเติม
docker compose --profile production up -d
```

## สคริปต์และ Endpoints สำคัญ

| เครื่องมือ / Route                            | หน้าที่การทำงาน                                                                                                                           |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `scripts/media_prep/prepare_voice_dataset.py` | ตัดเสียงรบกวน, Normalize `-16 LUFS`, หั่นคลิป 5–12 วินาทีตามจังหวะหายใจ, ถอดเสียงไทย และสร้างชุดไฟล์ `f5_tts_ref.wav` + `elevenlabs_pvc/` |
| `scripts/media_prep/prepare_avatar_video.py`  | ตรวจคุณภาพวิดีโอ, สร้างคลิป `idle_seamless_loop.mp4` แบบ Ping-pong ไร้รอยต่อ และคำนวณพิกัดใบหน้า/ปากลง `avatar_cache.pkl`                 |
| `scripts/media_prep/seed_sample_memories.py`  | นำเข้าตัวอย่างประวัติครอบครัวจาก [`data/sample_family_memories.md`](../data/sample_family_memories.md) ลง Qdrant `family_core_memories`   |
| `GET /api/v1/engine/health`                   | ตรวจสอบสถานะและความหน่วงของ STT/LLM/TTS/Avatar/Embedding พร้อมค่า VRAM ของการ์ดจอ NVIDIA                                                  |
| `POST /api/v1/obsidian/sync`                  | ซิงก์ไฟล์ Markdown จาก Obsidian Vault เข้า Qdrant แบบ Diff (`chunks_upserted`, `chunks_unchanged`, `chunks_deleted`)                      |
| `WS /ws/call/{session_id}`                    | ช่องทาง WebSocket สองทางสำหรับคำพูดลูก, `barge_in`, `set_call_mode`, คำบรรยายไทย และสตรีมเสียง PCM 24kHz                                  |

## คำถามที่พบบ่อย (FAQ)

**รันแบบส่วนตัว 100% โดยไม่ส่งรูปและเสียงขึ้นคลาวด์ได้ไหม?**
ได้ครับ เพียงเลือก **100% Private Local Mode** ใน `/admin/engine` หรือตั้งค่า `APP_MODE=local` ใน `.env` ข้อมูลเสียง วิดีโอ LLM TTS และ Qdrant ทั้งหมดจะรันอยู่ภายในเครื่องของคุณ

**ใช้โมเดลผ่าน OpenRouter แทน Gemini โดยตรงได้ไหม?**
ได้ครับ ใส่ `OPENROUTER_API_KEY` แล้วเลือก **OpenRouter (Cloud Multi-Model)** ใน `/admin/engine` จากนั้นเลือกหรือพิมพ์ชื่อโมเดลที่ต้องการ (`google/gemini-2.5-flash`, `openai/gpt-4o-mini`, `anthropic/claude-3.5-sonnet` ฯลฯ) ได้ทันที

**เชื่อมต่อกับ Obsidian Vault อย่างไร?**
เข้าไปที่ `/admin/memories` → แท็บ **Obsidian Vault** (PIN `2468`) ใส่ Path โฟลเดอร์ Vault ในเครื่อง กดบันทึก แล้วกด **ซิงก์โน้ตจาก Obsidian เข้า RAG** ส่วนบันทึกหลังวางสายจะถูกส่งออกไปที่ `Klongchu-Call-Journals/` ให้อัตโนมัติ

**ลูกจำเป็นต้องเปิดกล้องทุกครั้งที่คุยไหม?**
ไม่จำเป็นครับ สามารถกดปุ่ม **โทรด้วยเสียง** ตั้งแต่หน้าแรก (ระบบจะไม่ขอเปิดกล้อง) หรือกดสลับระหว่างโหมดวิดีโอกับเสียงเท่านั้นได้ตลอดเวลาระหว่างคุยสาย

## สนับสนุนโปรเจกต์

<p align="center">
  หากโปรเจกต์ <strong>สายใย (SaiYai) by Klongchu</strong> เป็นประโยชน์กับครอบครัวของคุณ สามารถร่วมสนับสนุนค่าพัฒนาและดูแลโปรเจกต์ได้ผ่าน PromptPay ครับ<br><br>
  <img src="../assets/promptpay.jpg" width="260" alt="คิวอาร์โค้ด PromptPay สนับสนุนโปรเจกต์ สายใย (SaiYai) by Klongchu">
</p>

## สัญญาอนุญาต (License)

[MIT](../LICENSE)
