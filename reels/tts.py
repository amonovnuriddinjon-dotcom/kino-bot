"""Edge TTS orqali o'zbekcha Sardor ovozida sharh audio."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import edge_tts

VOICE = "uz-UZ-SardorNeural"
DEFAULT_RATE = "+8%"
DEFAULT_PITCH = "+2Hz"


def _ticks_to_seconds(value) -> float:
    try:
        return float(value) / 10_000_000
    except (TypeError, ValueError):
        return 0.0


async def synthesize_commentary(
    text: str,
    output: Path,
    rate: str = DEFAULT_RATE,
    pitch: str = DEFAULT_PITCH,
    boundaries_path: Path | None = None,
) -> Path:
    cleaned = " ".join(str(text).split())
    if not cleaned:
        raise ValueError("Ovozga aylantirish uchun sharh matni bo'sh.")
    output.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(
        cleaned, VOICE, rate=rate, pitch=pitch, boundary="WordBoundary",
    )
    audio = bytearray()
    boundaries = []
    async for chunk in communicate.stream():
        kind = chunk.get("type")
        if kind == "audio":
            audio.extend(chunk.get("data") or b"")
        elif kind in {"WordBoundary", "SentenceBoundary"}:
            start = _ticks_to_seconds(chunk.get("offset", 0))
            duration = _ticks_to_seconds(chunk.get("duration", 0))
            word = str(chunk.get("text", "")).strip()
            if word:
                boundaries.append({"text": word, "start": start, "end": start + max(duration, 0.08)})
    output.write_bytes(bytes(audio))
    if boundaries_path is not None:
        boundaries_path.write_text(json.dumps(boundaries, ensure_ascii=False), encoding="utf-8")
    if not output.exists() or output.stat().st_size < 1024:
        raise RuntimeError("Edge TTS audio faylini yaratmadi yoki fayl bo'sh.")
    return output


def synthesize_commentary_sync(text: str, output: Path) -> Path:
    return asyncio.run(synthesize_commentary(text, output))
