"""Edge TTS orqali o'zbekcha Sardor ovozida sharh audio."""
import asyncio
from pathlib import Path

import edge_tts

VOICE = "uz-UZ-SardorNeural"


async def synthesize_commentary(text: str, output: Path, rate: str = "+0%") -> Path:
    cleaned = " ".join(str(text).split())
    if not cleaned:
        raise ValueError("Ovozga aylantirish uchun sharh matni bo'sh.")
    output.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(cleaned, VOICE, rate=rate)
    await communicate.save(str(output))
    if not output.exists() or output.stat().st_size < 1024:
        raise RuntimeError("Edge TTS audio faylini yaratmadi yoki fayl bo'sh.")
    return output


def synthesize_commentary_sync(text: str, output: Path) -> Path:
    return asyncio.run(synthesize_commentary(text, output))
