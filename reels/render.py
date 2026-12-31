"""Qora hoshiyani kesib, kinoning o'z nisbatida lavha tayyorlash."""
from __future__ import annotations

import logging
import re
import subprocess
from collections import Counter
from pathlib import Path

log = logging.getLogger("reels.render")

FFMPEG_ERROR_TAIL = 3500
CROPDETECT_LIMIT = 24
CROPDETECT_SAMPLE_SECONDS = 2.0
CROPDETECT_MIN_RATIO = 0.5
CROPDETECT_FULL_FRAME_SLACK = 8
CROP_RE = re.compile(r"crop=(\d+):(\d+):(\d+):(\d+)")
CropBox = tuple[int, int, int, int]
# Kenglik 1920 dan oshmasin; landshaft balandligi 1080 dan oshmasin. Nisbat saqlanadi, o'lcham juft.
NATIVE_SCALE_FILTER = (
    "scale=w='min(1920,iw)':h='if(gte(iw,ih),min(1080,ih),-2)'"
    ":force_original_aspect_ratio=decrease,"
    "scale=trunc(iw/2)*2:trunc(ih/2)*2"
)


def round_even(value: int) -> int:
    """H.264 yuv420p uchun o'lcham va siljishni juft songa yaxlitlaydi."""
    return max(0, int(round(value / 2.0) * 2))


def parse_cropdetect_output(stderr: str | bytes | None) -> list[CropBox]:
    if not stderr:
        return []
    text = stderr.decode("utf-8", "replace") if isinstance(stderr, (bytes, bytearray)) else str(stderr)
    crops: list[CropBox] = []
    for match in CROP_RE.finditer(text):
        width, height, left, top = (int(part) for part in match.groups())
        crops.append((width, height, left, top))
    return crops


def sanitize_crop(crop: CropBox, source_width: int, source_height: int) -> CropBox | None:
    width, height, left, top = (round_even(part) for part in crop)
    if source_width <= 0 or source_height <= 0:
        return None
    if width < 16 or height < 16 or left < 0 or top < 0:
        return None
    if left >= source_width or top >= source_height:
        return None
    if left + width > source_width:
        width = round_even(source_width - left)
    if top + height > source_height:
        height = round_even(source_height - top)
    if width < 16 or height < 16:
        return None
    if width < source_width * CROPDETECT_MIN_RATIO or height < source_height * CROPDETECT_MIN_RATIO:
        return None
    removes_bars = (
        width <= source_width - CROPDETECT_FULL_FRAME_SLACK
        or height <= source_height - CROPDETECT_FULL_FRAME_SLACK
        or left >= CROPDETECT_FULL_FRAME_SLACK
        or top >= CROPDETECT_FULL_FRAME_SLACK
    )
    if not removes_bars:
        return None
    return (width, height, left, top)


def choose_crop(crops: list[CropBox], source_width: int, source_height: int) -> CropBox | None:
    cleaned = [
        sanitized
        for crop in crops
        if (sanitized := sanitize_crop(crop, source_width, source_height)) is not None
    ]
    if not cleaned:
        return None
    counts = Counter(cleaned)
    best, _count = max(counts.items(), key=lambda item: (item[1], item[0][0] * item[0][1]))
    return best


def sample_windows(start: float, duration: float) -> list[tuple[float, float]]:
    if duration <= 0:
        return []
    sample = min(CROPDETECT_SAMPLE_SECONDS, duration)
    if duration <= sample + 0.25:
        return [(start, duration)]
    windows = [(start, sample)]
    middle = start + max(0.0, (duration - sample) / 2.0)
    windows.append((middle, sample))
    if duration >= 8:
        windows.append((start + duration - sample, sample))
    unique: list[tuple[float, float]] = []
    for window in windows:
        if window not in unique:
            unique.append(window)
    return unique


def probe_video_size(video: Path) -> tuple[int, int] | None:
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video),
            ],
            check=True, capture_output=True, text=True,
        )
        width_text, height_text = result.stdout.strip().split(",", 1)
        width, height = int(width_text), int(height_text)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None
    if width <= 0 or height <= 0:
        return None
    return width, height


def _cropdetect_sample(video: Path, start: float, duration: float) -> list[CropBox]:
    command = [
        "ffmpeg", "-hide_banner", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
        "-i", str(video), "-vf", f"cropdetect=limit={CROPDETECT_LIMIT}:round=2:reset=0",
        "-an", "-f", "null", "-",
    ]
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode != 0:
        tail = _stderr_tail(result.stderr)
        log.warning("cropdetect ishlamadi (%s): %s", result.returncode, tail or "stderr bo'sh")
        return []
    return parse_cropdetect_output(result.stderr)


def detect_letterbox_crop(video: Path, start: float, duration: float) -> CropBox | None:
    size = probe_video_size(video)
    if size is None:
        log.warning("Video o'lchami aniqlanmadi; qora hoshiya kesilmaydi.")
        return None
    source_width, source_height = size
    crops: list[CropBox] = []
    try:
        for sample_start, sample_duration in sample_windows(start, duration):
            crops.extend(_cropdetect_sample(video, sample_start, sample_duration))
    except OSError as exc:
        log.warning("cropdetect ishga tushmadi: %s", exc)
        return None
    crop = choose_crop(crops, source_width, source_height)
    if crop is None:
        log.info("Qora hoshiya topilmadi yoki cropdetect ishonchsiz; to'liq kadr ishlatiladi.")
        return None
    log.info("Qora hoshiya kesiladi: crop=%s:%s:%s:%s", *crop)
    return crop


def build_clip_filter(crop: CropBox | None = None) -> str:
    filters = []
    if crop is not None:
        width, height, left, top = crop
        filters.append(f"crop={width}:{height}:{left}:{top}")
    filters.append(NATIVE_SCALE_FILTER)
    return "[0:v]" + ",".join(filters) + "[v]"


def build_render_command(video: Path, start: float, duration: float, filter_graph: str, output: Path) -> list[str]:
    return [
        "ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(video),
        "-filter_complex", filter_graph, "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
        "-maxrate", "3M", "-bufsize", "6M", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output),
    ]


def _stderr_tail(stderr: bytes | str | None) -> str:
    if not stderr:
        return ""
    text = stderr.decode("utf-8", "replace") if isinstance(stderr, (bytes, bytearray)) else str(stderr)
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    tail = "\n".join(lines[-20:])
    return tail[-FFMPEG_ERROR_TAIL:].strip()


def run_ffmpeg(command: list[str]) -> None:
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode == 0:
        return
    tail = _stderr_tail(result.stderr)
    log.error("FFmpeg xatosi (%s): %s", result.returncode, tail or "stderr bo'sh")
    detail = f"FFmpeg xatosi ({result.returncode})"
    if tail:
        detail = f"{detail}: {tail}"
    raise RuntimeError(detail)


def render_clip(video: Path, segments: list[dict], clip: dict, output: Path, movie_code: int) -> Path:
    # Transkript lavha tanlashda ishlatiladi; renderga subtitr yozilmaydi.
    del segments, movie_code
    start, end = float(clip["boshi"]), float(clip["oxiri"])
    duration = end - start
    crop = detect_letterbox_crop(video, start, duration)
    filter_graph = build_clip_filter(crop)
    command = build_render_command(video, start, duration, filter_graph, output)
    run_ffmpeg(command)
    if output.stat().st_size > 49 * 1024 * 1024:
        smaller = output.with_name(output.stem + "-small.mp4")
        command[command.index("-crf") + 1] = "32"
        command[-1] = str(smaller)
        run_ffmpeg(command)
        output.unlink(missing_ok=True)
        smaller.replace(output)
    return output
