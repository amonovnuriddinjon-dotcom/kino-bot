"""Original film title and year parsing for Wikipedia lookup."""
from __future__ import annotations

import re


def parse_original_title(text: str) -> tuple[str, str]:
    raw = str(text or "").strip()
    if not raw:
        return "", ""
    patterns = (
        r"(?i)original\s*:\s*([A-Za-z0-9][^,\n()]{0,80}?)\s+((?:19|20)\d{2})\b",
        r"\(([A-Za-z][^,\n()]{0,80}?),\s*((?:19|20)\d{2})\)",
        r"^/addcommentary\s+\d+\s+(.+?)\s+((?:19|20)\d{2})\s*$",
        r"^([A-Za-z][A-Za-z0-9 :'\-]{0,80}?)\s+((?:19|20)\d{2})\s*$",
    )
    for pattern in patterns:
        match = re.search(pattern, raw, flags=re.IGNORECASE | re.MULTILINE)
        if match:
            title = re.sub(r"\s+", " ", match.group(1)).strip(" -")
            return title, match.group(2)
    return "", ""


def identify_original_title(uzbek_title: str, notes: list[dict], transcript: list[dict], api_key: str, model: str, fallbacks: str = "") -> tuple[str, str, float]:
    if not api_key:
        return "", "", 0.0
    from reels.script import _gemini_text_json
    notes_blob = str(notes[:12])[:3000]
    transcript_blob = str(transcript[:20])[:2000]
    try:
        data = _gemini_text_json(
            "Quyidagi o'zbekcha nom, sahna izohlari va transkriptga qarab filmning original inglizcha nomi va yilini top. "
            "Faqat JSON: {\"original_title\":\"Trap\",\"year\":\"2024\",\"confidence\":0.8}. "
            f"Nom: {uzbek_title}. Sahnalar: {notes_blob}. Transkript: {transcript_blob}",
            api_key, model, fallbacks,
        )
        title = str(data.get("original_title") or "").strip()
        year = str(data.get("year") or "").strip()
        confidence = float(data.get("confidence") or 0)
        return title, year, confidence
    except Exception:
        return "", "", 0.0


def parse_addcommentary_args(text: str) -> tuple[int | None, str, str]:
    raw = str(text or "").strip()
    match = re.match(r"^/addcommentary(?:@\w+)?\s+(\d+)(?:\s+(.+))?$", raw, flags=re.IGNORECASE)
    if not match:
        return None, "", ""
    code = int(match.group(1))
    title, year = parse_original_title(match.group(2) or "")
    if not title and match.group(2):
        title, year = parse_original_title(match.group(2).strip())
    return code, title, year
