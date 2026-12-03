from __future__ import annotations

import re

_THAI_DIGITS = str.maketrans("๐๑๒๓๔๕๖๗๘๙", "0123456789")
_DIGIT_WORDS = ["ศูนย์", "หนึ่ง", "สอง", "สาม", "สี่", "ห้า", "หก", "เจ็ด", "แปด", "เก้า"]

_BOLD_RE = re.compile(r"\*\*([^*]+?)\*\*|__([^_]+?)__")
_STAGE_DIRECTION_RE = re.compile(r"(\([^)]*\)|\[[^\]]*\]|\*[^*\n]{1,60}\*)")
_MARKDOWN_RE = re.compile(r"(^#{1,6}\s*|[*_`~>#])", re.MULTILINE)
_BULLET_RE = re.compile(r"^\s*[-•+]\s+", re.MULTILINE)
_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\u2600-\u27BF"
    "\uFE0F"
    "]+",
    flags=re.UNICODE,
)
_YEAR_BE_RE = re.compile(r"พ\.ศ\.\s*(\d{4})")
_TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\s*(?:น\.|นาฬิกา)?")
_INT_RE = re.compile(r"\b(\d{1,6})\b")

_THAI_END_PARTICLES = (
    "นะครับ",
    "นะคะ",
    "นะลูก",
    "ครับ",
    "ค่ะ",
    "คะ",
    "จ้ะ",
    "จ้า",
    "เหรอ",
    "หรือเปล่า",
    "มั้ย",
    "ไหม",
    "เลยนะ",
    "นะ",
)


def int_to_thai_words(num: int) -> str:
    """Convert non-negative integer (< 1,000,000) to natural spoken Thai."""
    if num == 0:
        return "ศูนย์"
    if num >= 1_000_000:
        return "".join(_DIGIT_WORDS[int(c)] for c in str(num))

    parts: list[str] = []
    units = [
        (100_000, "แสน"),
        (10_000, "หมื่น"),
        (1_000, "พัน"),
        (100, "ร้อย"),
    ]
    rem = num
    for place, label in units:
        digit, rem = divmod(rem, place)
        if digit:
            parts.append(_DIGIT_WORDS[digit] + label)

    tens, ones = divmod(rem, 10)
    if tens == 1:
        parts.append("สิบ")
    elif tens == 2:
        parts.append("ยี่สิบ")
    elif tens > 2:
        parts.append(_DIGIT_WORDS[tens] + "สิบ")

    if ones:
        if ones == 1 and (tens > 0 or num >= 100):
            parts.append("เอ็ด")
        else:
            parts.append(_DIGIT_WORDS[ones])

    return "".join(parts)


def _replace_year_be(match: re.Match[str]) -> str:
    year = int(match.group(1))
    return f"พุทธศักราช {int_to_thai_words(year)}"


def _replace_time(match: re.Match[str]) -> str:
    hour = int(match.group(1))
    minute = int(match.group(2))
    if hour > 23 or minute > 59:
        return match.group(0)
    spoken_hour = int_to_thai_words(hour)
    if minute == 0:
        return f"{spoken_hour}นาฬิกาตรง"
    return f"{spoken_hour}นาฬิกา {int_to_thai_words(minute)}นาที"


def _replace_int(match: re.Match[str]) -> str:
    val = int(match.group(1))
    return int_to_thai_words(val)


def clean_thai_for_tts(text: str) -> str:
    """Normalize Thai text for natural TTS synthesis without markdown, emojis, or stage notes."""
    if not text:
        return ""
    cleaned = text.translate(_THAI_DIGITS)
    cleaned = _BOLD_RE.sub(lambda m: m.group(1) or m.group(2) or "", cleaned)
    cleaned = _STAGE_DIRECTION_RE.sub(" ", cleaned)
    cleaned = _BULLET_RE.sub("", cleaned)
    cleaned = _MARKDOWN_RE.sub("", cleaned)
    cleaned = _EMOJI_RE.sub("", cleaned)
    cleaned = _YEAR_BE_RE.sub(_replace_year_be, cleaned)
    cleaned = _TIME_RE.sub(_replace_time, cleaned)
    cleaned = _INT_RE.sub(_replace_int, cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip()


class ThaiSentenceChunker:
    """Stateful streaming chunker for Thai LLM token streams to achieve <1.5s TTFB.

    Emits speakable phrases once enough characters (>= min_chars) accumulate and
    a natural Thai boundary (double space, newline, punctuation, or ending particle)
    is encountered.
    """

    def __init__(self, min_chars: int = 15, max_chars: int = 85) -> None:
        self.min_chars = min_chars
        self.max_chars = max_chars
        self._buffer = ""

    def push(self, token: str) -> list[str]:
        if not token:
            return []
        self._buffer += token
        emitted: list[str] = []

        while True:
            chunk = self._try_extract_chunk()
            if chunk is None:
                break
            cleaned = clean_thai_for_tts(chunk)
            if cleaned:
                emitted.append(cleaned)
        return emitted

    def flush(self) -> list[str]:
        if not self._buffer.strip():
            self._buffer = ""
            return []
        cleaned = clean_thai_for_tts(self._buffer)
        self._buffer = ""
        return [cleaned] if cleaned else []

    def reset(self) -> None:
        self._buffer = ""

    def _try_extract_chunk(self) -> str | None:
        buf = self._buffer
        if len(buf.strip()) < self.min_chars:
            return None

        # 1. Explicit newlines or double spaces after min_chars
        for sep in ("\n", "  ", "?", "!", "…"):
            idx = buf.find(sep, self.min_chars)
            if idx != -1:
                cut = idx + len(sep)
                chunk = buf[:cut]
                self._buffer = buf[cut:].lstrip()
                return chunk

        # 2. Thai natural ending particles followed by whitespace or punctuation
        for particle in _THAI_END_PARTICLES:
            pattern = re.compile(rf"({re.escape(particle)})(?=\s|$|[?!…])")
            for match in pattern.finditer(buf):
                end_pos = match.end()
                if end_pos >= self.min_chars:
                    # Wait for one more char if at exact end of current buffer so we don't split mid-word
                    if end_pos == len(buf) and len(buf) < self.max_chars:
                        continue
                    chunk = buf[:end_pos]
                    self._buffer = buf[end_pos:].lstrip()
                    return chunk

        # 3. Single space if buffer is getting long
        if len(buf) >= int(self.max_chars * 0.65):
            space_idx = buf.rfind(" ", self.min_chars, self.max_chars)
            if space_idx != -1:
                chunk = buf[:space_idx]
                self._buffer = buf[space_idx + 1 :].lstrip()
                return chunk

        # 4. Hard cap flush
        if len(buf) >= self.max_chars:
            chunk = buf[: self.max_chars]
            self._buffer = buf[self.max_chars :].lstrip()
            return chunk

        return None
