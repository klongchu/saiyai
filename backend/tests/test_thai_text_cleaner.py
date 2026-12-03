from __future__ import annotations

from app.utils.thai_text_cleaner import ThaiSentenceChunker, clean_thai_for_tts, int_to_thai_words


def test_int_to_thai_words() -> None:
    assert int_to_thai_words(0) == "ศูนย์"
    assert int_to_thai_words(11) == "สิบเอ็ด"
    assert int_to_thai_words(21) == "ยี่สิบเอ็ด"
    assert int_to_thai_words(2569) == "สองพันห้าร้อยหกสิบเก้า"


def test_clean_thai_for_tts_removes_markdown_and_stage_notes() -> None:
    raw = "**สวัสดีจ้ะ** (ยิ้มอย่างอบอุ่น) *หัวเราะเบาๆ* วันนี้ 08:30 น. พ.ศ. 2569 😊"
    cleaned = clean_thai_for_tts(raw)
    assert "**" not in cleaned
    assert "ยิ้ม" not in cleaned
    assert "หัวเราะ" not in cleaned
    assert "😊" not in cleaned
    assert "แปดนาฬิกา สามสิบนาที" in cleaned
    assert "พุทธศักราช สองพันห้าร้อยหกสิบเก้า" in cleaned


def test_thai_sentence_chunker_emits_on_particles() -> None:
    chunker = ThaiSentenceChunker(min_chars=12, max_chars=80)
    tokens = ["สวัสดี", "จ้ะลูก ", "วันนี้", "กินข้าว", "อิ่มหรือยัง", "ครับ ", "เดี๋ยวพ่อ", "เล่าให้ฟัง"]
    emitted: list[str] = []
    for tok in tokens:
        emitted.extend(chunker.push(tok))
    emitted.extend(chunker.flush())

    assert len(emitted) >= 2
    assert any("สวัสดีจ้ะลูก" in c for c in emitted)
    assert any("เล่าให้ฟัง" in c for c in emitted)
