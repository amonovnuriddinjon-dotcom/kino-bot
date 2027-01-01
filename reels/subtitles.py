"""Sharh uchun so'z chegaralaridan 3–6 so'zlik subtitr bo'laklari."""
from __future__ import annotations

from pathlib import Path

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def subtitle_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    return FONT_CANDIDATES[-1]


def chunk_words(words: list[dict], min_words: int = 3, max_words: int = 6) -> list[dict]:
    chunks = []
    current: list[dict] = []
    for word in words:
        text = str(word.get("text", "")).strip()
        if not text:
            continue
        current.append(word)
        if len(current) >= max_words:
            chunks.append(_pack(current))
            current = []
    if current:
        if chunks and len(current) < min_words:
            prev = chunks.pop()
            merged_words = prev["words"] + current
            chunks.append(_pack(merged_words))
        else:
            chunks.append(_pack(current))
    return chunks


def _pack(words: list[dict]) -> dict:
    start = float(words[0]["start"])
    end = float(words[-1]["end"])
    text = " ".join(str(word["text"]).strip() for word in words)
    return {"start": start, "end": max(end, start + 0.12), "text": text, "words": words}


def words_from_boundaries(boundaries: list[dict], fallback_text: str, duration: float) -> list[dict]:
    words = []
    for item in boundaries:
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        start = float(item.get("start", 0.0))
        end = float(item.get("end", start + 0.2))
        words.append({"text": text, "start": start, "end": max(end, start + 0.08)})
    if words:
        return words
    tokens = fallback_text.split()
    if not tokens or duration <= 0:
        return []
    step = duration / len(tokens)
    return [
        {"text": token, "start": index * step, "end": (index + 1) * step}
        for index, token in enumerate(tokens)
    ]


def shift_chunks(chunks: list[dict], offset: float) -> list[dict]:
    shifted = []
    for chunk in chunks:
        shifted.append({
            **chunk,
            "start": chunk["start"] + offset,
            "end": chunk["end"] + offset,
        })
    return shifted


def escape_drawtext(text: str) -> str:
    return (
        text.replace("\\", r"\\")
        .replace(":", r"\:")
        .replace("'", r"\'")
        .replace("%", r"\%")
    )


def build_subtitle_filter(chunks: list[dict], fontfile: str | None = None) -> str:
    font = fontfile or subtitle_font()
    filters = []
    for chunk in chunks:
        text = escape_drawtext(chunk["text"])
        filters.append(
            "drawtext="
            f"fontfile={font}:"
            f"text='{text}':"
            "fontcolor=white:fontsize=42:"
            "borderw=4:bordercolor=black:"
            "x=(w-text_w)/2:y=h-210:"
            f"enable='between(t,{chunk['start']:.3f},{chunk['end']:.3f})'"
        )
    return ",".join(filters)
