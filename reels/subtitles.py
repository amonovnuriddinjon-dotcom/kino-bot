"""Sharh uchun ASS subtitr: so'z chegaralari, o'zbek apostroflari va libass filter."""
from __future__ import annotations

from pathlib import Path

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)
APOSTROPHE_VARIANTS = {"'", "`", "´", "ʻ", "ʼ", "ʹ", "′", "‘", "’", "‛"}
OG_LETTERS = set("oOgG")
PLAY_RES_X = 1080
PLAY_RES_Y = 1920
FONT_SIZE = 48
OUTLINE = 4
MARGIN_V = 220


def subtitle_font() -> str:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return path
    return FONT_CANDIDATES[-1]


def subtitle_fontsdir() -> str:
    return str(Path(subtitle_font()).parent)


def subtitle_fontname() -> str:
    font = Path(subtitle_font()).name.lower()
    if "noto" in font:
        return "Noto Sans"
    return "DejaVu Sans"


def normalize_uzbek_apostrophes(text: str) -> str:
    """o/g dan keyin ‘ (U+2018), boshqa tutuq belgilarida ’ (U+2019)."""
    chars = list(str(text or ""))
    out: list[str] = []
    for char in chars:
        if char in APOSTROPHE_VARIANTS:
            prev = out[-1] if out else ""
            out.append("\u2018" if prev in OG_LETTERS else "\u2019")
        else:
            out.append(char)
    return "".join(out)


def karaoke_groups(words: list[dict], min_words: int = 2, max_words: int = 5) -> list[dict]:
    groups = []
    current: list[dict] = []
    for word in words:
        if not str(word.get("text", "")).strip():
            continue
        current.append(word)
        if len(current) >= max_words:
            groups.append(_pack(current))
            current = []
    if current:
        if groups and len(current) < min_words:
            prev = groups.pop()
            groups.append(_pack(prev["words"] + current))
        else:
            groups.append(_pack(current))
    return groups


def karaoke_ass_text(group: dict, active_index: int) -> str:
    parts = []
    for index, word in enumerate(group.get("words") or []):
        token = escape_ass_text(str(word.get("text", "")))
        if index == active_index:
            parts.append(r"{\b1\c&H0000FFFF&}" + token + r"{\b0\c&H00FFFFFF&}")
        else:
            parts.append(token)
    return " ".join(parts)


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


def narration_subtitle_words(narration: str, boundaries: list[dict], duration: float) -> list[dict]:
    """Subtitr matni faqat diktor (TTS) gapidan olinadi; sahna tavsifi ishlatilmaydi."""
    spoken = " ".join(str(narration or "").split())
    tokens = spoken.split()
    timed = words_from_boundaries(boundaries, spoken, duration)
    if tokens and len(tokens) == len(timed):
        words = []
        for token, item in zip(tokens, timed):
            words.append({
                "text": normalize_uzbek_apostrophes(token),
                "start": item["start"],
                "end": item["end"],
            })
        return words
    if not tokens or duration <= 0:
        return []
    start = timed[0]["start"] if timed else 0.0
    end = timed[-1]["end"] if timed else duration
    span = max(0.12, end - start)
    step = span / len(tokens)
    return [
        {
            "text": normalize_uzbek_apostrophes(token),
            "start": start + index * step,
            "end": start + (index + 1) * step,
        }
        for index, token in enumerate(tokens)
    ]


def shift_chunks(chunks: list[dict], offset: float) -> list[dict]:
    shifted = []
    for chunk in chunks:
        words = []
        for word in chunk.get("words") or []:
            words.append({
                **word,
                "start": float(word.get("start", 0.0)) + offset,
                "end": float(word.get("end", 0.0)) + offset,
            })
        shifted.append({
            **chunk,
            "start": chunk["start"] + offset,
            "end": chunk["end"] + offset,
            "words": words or chunk.get("words"),
        })
    return shifted


def escape_ass_text(text: str) -> str:
    cleaned = normalize_uzbek_apostrophes(text)
    return (
        cleaned.replace("\\", r"\\")
        .replace("{", r"\{")
        .replace("}", r"\}")
        .replace("\n", r"\N")
    )


def wrap_ass_lines(text: str, max_chars: int = 28) -> str:
    words = escape_ass_text(text).split()
    if not words:
        return ""
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        candidate = f"{current} {word}"
        if len(lines) == 0 and len(candidate) > max_chars:
            lines.append(current)
            current = word
        elif len(lines) >= 1:
            current = candidate
        else:
            current = candidate
    lines.append(current)
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])]
    return r"\N".join(lines[:2])


def _ass_time(seconds: float) -> str:
    total = max(0.0, float(seconds))
    hours = int(total // 3600)
    minutes = int((total % 3600) // 60)
    secs = total % 60
    return f"{hours}:{minutes:02d}:{secs:05.2f}"


def write_ass_file(
    chunks: list[dict],
    output: Path,
    hook_text: str = "",
    hook_seconds: float = 2.5,
    title_text: str = "",
) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    fontname = subtitle_fontname()
    hook_lines = []
    hook_size = 56
    if hook_text:
        from reels.hook import hook_font_size, wrap_hook_lines
        hook_lines = wrap_hook_lines(hook_text, max_lines=3, max_chars=18)
        hook_size = hook_font_size(hook_lines, PLAY_RES_X)
    title_lines = []
    if title_text:
        from reels.hook import wrap_hook_lines
        title_lines = wrap_hook_lines(title_text, max_lines=2, max_chars=22)
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {PLAY_RES_X}",
        f"PlayResY: {PLAY_RES_Y}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        (
            f"Style: Default,{fontname},{FONT_SIZE},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
            f"-1,0,0,0,100,100,0,0,1,{OUTLINE},0,2,36,36,{MARGIN_V},1"
        ),
        (
            f"Style: Hook,{fontname},{hook_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
            f"-1,0,0,0,100,100,0,0,3,6,0,8,40,40,220,1"
        ),
        (
            f"Style: Title,{fontname},42,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
            f"-1,0,0,0,100,100,0,0,3,4,0,8,40,40,240,1"
        ),
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    if hook_lines:
        lines.append(
            "Dialogue: 1,{start},{end},Hook,,0,0,0,,{text}".format(
                start=_ass_time(0.0),
                end=_ass_time(hook_seconds),
                text=r"\N".join(hook_lines),
            )
        )
    if title_lines:
        last_end = max((float(chunk["end"]) for chunk in chunks), default=hook_seconds + 1.0)
        lines.append(
            "Dialogue: 1,{start},{end},Title,,0,0,0,,{text}".format(
                start=_ass_time(hook_seconds if hook_lines else 0.0),
                end=_ass_time(max(last_end, hook_seconds + 0.5)),
                text=r"\N".join(title_lines),
            )
        )
    for chunk in chunks:
        start = float(chunk["start"])
        end = float(chunk["end"])
        if hook_lines and end <= hook_seconds:
            continue
        if hook_lines and start < hook_seconds:
            start = hook_seconds
        words = chunk.get("words") or []
        if words:
            for index, word in enumerate(words):
                word_start = max(start, float(word.get("start", start)))
                word_end = float(word.get("end", end))
                if hook_lines and word_end <= hook_seconds:
                    continue
                if hook_lines and word_start < hook_seconds:
                    word_start = hook_seconds
                text = karaoke_ass_text(chunk, index)
                if not text:
                    continue
                lines.append(
                    "Dialogue: 0,{start},{end},Default,,0,0,0,,{text}".format(
                        start=_ass_time(word_start),
                        end=_ass_time(max(word_end, word_start + 0.08)),
                        text=text,
                    )
                )
            continue
        text = wrap_ass_lines(str(chunk.get("text", "")))
        if not text:
            continue
        lines.append(
            "Dialogue: 0,{start},{end},Default,,0,0,0,,{text}".format(
                start=_ass_time(start),
                end=_ass_time(end),
                text=text,
            )
        )
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


def escape_ffmpeg_filter_path(path: str | Path) -> str:
    text = Path(path).resolve().as_posix()
    return (
        text.replace("\\", r"\\")
        .replace(":", r"\:")
        .replace("'", r"\'")
        .replace("[", r"\[")
        .replace("]", r"\]")
        .replace(",", r"\,")
    )


def build_ass_filter(ass_path: Path, fontsdir: str | None = None) -> str:
    ass = escape_ffmpeg_filter_path(ass_path)
    fonts = escape_ffmpeg_filter_path(fontsdir or subtitle_fontsdir())
    return f"ass={ass}:fontsdir={fonts}"
