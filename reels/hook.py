"""Sharh Reels uchun hook gapi, birinchi kadr, muqova va Instagram izohi."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from reels.subtitles import normalize_uzbek_apostrophes, subtitle_font

MAX_HOOK_WORDS = 12
HOOK_OVERLAY_SECONDS = 2.5
COVER_WIDTH = 1080
COVER_HEIGHT = 1920
OPENING_SKIP_SECONDS = 8.0
BOT_USERNAME = "amonov_kino_bot"
DEFAULT_HASHTAGS = (
    "#kino",
    "#film",
    "#reels",
    "#uzkino",
    "#kinolar",
    "#кино",
    "#фильмы",
    "#movie",
    "#thriller",
)

EMOTION_BONUS = {
    "fear": 2.0, "shock": 2.0, "anger": 1.6, "panic": 2.0, "tense": 1.4,
    "qo'rquv": 2.0, "qorquv": 2.0, "dahshat": 2.0, "g'azab": 1.6, "hayrat": 1.8,
    "xavf": 1.5, "tahdid": 1.5,
}


def hook_words(text: str) -> list[str]:
    return [word for word in re.sub(r"\s+", " ", str(text or "")).strip().split() if word]


def hook_word_count(text: str) -> int:
    return len(hook_words(text))


def clamp_hook(text: str, max_words: int = MAX_HOOK_WORDS) -> str:
    words = hook_words(text)
    if not words:
        return ""
    clipped = " ".join(words[:max_words]).rstrip(" ,;:")
    if clipped[-1] not in ".!?…":
        clipped += "?" if "?" in text or clipped.lower().startswith(("nima", "nega", "qanday", "kim")) else "..."
    return clipped


def first_sentence(story: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(story or "")).strip()
    parts = [part.strip() for part in re.split(r"(?<=[.!?…])\s+", cleaned) if part.strip()]
    return parts[0] if parts else cleaned


def replace_first_sentence(story: str, hook: str) -> str:
    cleaned = re.sub(r"\s+", " ", str(story or "")).strip()
    hook = clamp_hook(hook)
    if not hook:
        return cleaned
    parts = [part.strip() for part in re.split(r"(?<=[.!?…])\s+", cleaned) if part.strip()]
    if not parts:
        return hook
    parts[0] = hook
    return " ".join(parts)


def score_hook_candidate(text: str) -> float:
    hook = clamp_hook(text)
    if not hook:
        return -1.0
    words = hook_word_count(hook)
    score = 5.0
    if words <= MAX_HOOK_WORDS:
        score += 2.0
    else:
        score -= (words - MAX_HOOK_WORDS)
    if words <= 8:
        score += 0.5
    lowered = hook.lower()
    if "?" in hook:
        score += 1.5
    if any(token in lowered for token in ("yo'qot", "xato", "sir", "xavf", "hech", "birdan", "oxirgi")):
        score += 1.2
    if any(token in lowered for token in ("salom", "bu hikoya", "bugun", "film haqida")):
        score -= 3.0
    return score


def pick_best_hook(candidates: list[str], fallback: str = "") -> str:
    pool = [clamp_hook(item) for item in candidates if clamp_hook(item)]
    if fallback:
        pool.append(clamp_hook(fallback))
    if not pool:
        return clamp_hook(fallback)
    return max(pool, key=score_hook_candidate)


def scene_drama_score(note: dict) -> float:
    try:
        quality = float(note.get("visual_quality", note.get("excitement", 5)))
    except (TypeError, ValueError):
        quality = 5.0
    try:
        excitement = float(note.get("excitement", quality))
    except (TypeError, ValueError):
        excitement = quality
    emotion = str(note.get("emotion") or "").lower()
    bonus = 0.0
    for key, value in EMOTION_BONUS.items():
        if key in emotion:
            bonus = max(bonus, value)
    what = str(note.get("what") or note.get("description") or "").lower()
    if any(token in what for token in ("yugur", "otish", "urush", "portla", "yiqil", "quv", "jang")):
        bonus += 1.0
    if note.get("is_spoiler_late_plot"):
        return -1.0
    if quality < 4:
        return -1.0
    return quality + excitement + bonus


def select_visual_hook_shot(notes: list[dict], part_seconds: float, shot_seconds: float = 4.0) -> dict:
    """Birinchi qismdagi eng dramatik kadr; film ochilishini iloji boricha olmaydi."""
    part_seconds = max(3.0, float(part_seconds))
    shot_seconds = min(7.0, max(3.0, float(shot_seconds)))
    ranked = []
    for note in notes or []:
        try:
            start = float(note.get("start", note.get("boshi", 0.0)))
            end = float(note.get("end", note.get("oxiri", start + shot_seconds)))
        except (TypeError, ValueError):
            continue
        if start >= part_seconds:
            continue
        score = scene_drama_score(note)
        if score < 0:
            continue
        ranked.append((score, start, end, note))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    chosen = None
    for score, start, end, note in ranked:
        if start >= OPENING_SKIP_SECONDS or not any(item[1] >= OPENING_SKIP_SECONDS for item in ranked):
            chosen = (score, start, end, note)
            break
    if chosen is None:
        start = min(OPENING_SKIP_SECONDS, max(0.0, part_seconds - shot_seconds))
        return {"start": round(start, 3), "end": round(min(part_seconds, start + shot_seconds), 3), "score": 0.0}
    _score, start, end, _note = chosen
    mid = start + max(0.0, (end - start) / 2.0)
    left = max(0.0, mid - shot_seconds / 2.0)
    right = min(part_seconds, left + shot_seconds)
    if right - left < 3.0:
        right = min(part_seconds, left + 3.0)
    return {"start": round(left, 3), "end": round(right, 3), "score": round(_score, 3)}


def apply_visual_hook(items: list[dict], notes: list[dict], part_seconds: float) -> list[dict]:
    if not items:
        return items
    hook_shot = select_visual_hook_shot(notes, part_seconds)
    updated = [dict(item) for item in items]
    first = dict(updated[0])
    shots = list(first.get("shots") or [])
    replacement = {"start": hook_shot["start"], "end": hook_shot["end"]}
    if shots:
        shots[0] = replacement
    else:
        shots = [replacement]
    first["shots"] = shots[:2]
    first["boshi"] = hook_shot["start"]
    first["oxiri"] = shots[-1]["end"] if shots else hook_shot["end"]
    updated[0] = first
    return updated


def wrap_hook_lines(text: str, max_lines: int = 3, max_chars: int = 18) -> list[str]:
    words = hook_words(normalize_uzbek_apostrophes(text))
    if not words:
        return []
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
            if len(lines) >= max_lines - 1:
                rest = [current, *words[words.index(word) + 1:]]
                lines.append(" ".join(rest))
                return lines[:max_lines]
    lines.append(current)
    return lines[:max_lines]


def hook_font_size(lines: list[str], frame_width: int = 720) -> int:
    longest = max((len(line) for line in lines), default=1)
    usable = max(200, frame_width - 80)
    size = int(usable / max(1, longest) * 1.55)
    return max(36, min(72, size))


def build_instagram_caption(hook: str, summary: str, movie_code: int, title: str = "") -> str:
    hook_line = clamp_hook(hook) or "Bu voqea nima bilan tugashini bilasizmi?"
    if "?" not in hook_line:
        hook_line = hook_line.rstrip(".!…") + "?"
    description = re.sub(r"\s+", " ", str(summary or title or "")).strip()
    if not description:
        description = "Birinchi qismdagi eng tarang voqea."
    if len(description) > 180:
        description = description[:177].rstrip() + "..."
    tags = " ".join(DEFAULT_HASHTAGS[:9])
    return (
        f"{hook_line}\n\n"
        f"{description}\n\n"
        f"Kino kodi: {int(movie_code)} — to'liq kinoni @{BOT_USERNAME} dan oling\n\n"
        f"Izohda yozing: davomini ko'rmoqchimisiz?\n\n"
        f"{tags}"
    )


def _run(command: list[str]) -> None:
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode != 0:
        detail = (result.stderr or b"").decode("utf-8", "replace")[-400:]
        raise RuntimeError(detail or "ffmpeg xatosi")


def render_cover_image(
    video: Path,
    output: Path,
    timestamp: float,
    title: str,
    work: Path,
) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    frame = work / "cover-frame.jpg"
    _run([
        "ffmpeg", "-y", "-ss", f"{max(0.0, timestamp):.3f}", "-i", str(video),
        "-frames:v", "1", "-q:v", "3", str(frame),
    ])
    lines = wrap_hook_lines(title or "Kino", max_lines=3, max_chars=16)
    font_size = hook_font_size(lines, COVER_WIDTH)
    font = subtitle_font().replace("\\", "/").replace(":", r"\:")
    text = r"\N".join(lines) if lines else "Kino"
    # drawtext apostrof muammosidan qochish uchun ASS ishlatiladi.
    ass_path = work / "cover.ass"
    ass_path.write_text(
        "\n".join([
            "[Script Info]",
            "ScriptType: v4.00+",
            f"PlayResX: {COVER_WIDTH}",
            f"PlayResY: {COVER_HEIGHT}",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
            "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
            "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            (
                f"Style: Cover,Noto Sans,{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
                f"-1,0,0,0,100,100,0,0,3,6,0,8,50,50,220,1"
            ),
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
            f"Dialogue: 0,0:00:00.00,0:00:05.00,Cover,,0,0,0,,{text}",
            "",
        ]),
        encoding="utf-8",
    )
    ass = str(ass_path.resolve()).replace("\\", "/").replace(":", r"\:")
    fonts = str(Path(subtitle_font()).parent).replace("\\", "/").replace(":", r"\:")
    _run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(frame),
        "-vf",
        (
            f"scale={COVER_WIDTH}:{COVER_HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={COVER_WIDTH}:{COVER_HEIGHT},ass={ass}:fontsdir={fonts}"
        ),
        "-frames:v", "1", "-q:v", "3", str(output),
    ])
    if not output.exists() or output.stat().st_size < 1024:
        raise RuntimeError("Muqova rasmi yaratilmadi.")
    return output
