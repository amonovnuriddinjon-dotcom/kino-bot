"""Sharh uchun film proxy'si, birinchi qism va Gemini bo'laklari."""
from __future__ import annotations

import subprocess
from pathlib import Path

STORY_PART_RATIO = 0.35
DEFAULT_STORY_PART_MINUTES = 40.0
DEFAULT_CHUNK_SECONDS = 12 * 60
WHOLE_PROXY_FPS = 0.5


def story_part_seconds(duration: float, max_minutes: float = DEFAULT_STORY_PART_MINUTES) -> float:
    if duration <= 0:
        raise ValueError("Video davomiyligi noto'g'ri.")
    cap = max(1.0, float(max_minutes) * 60.0)
    return round(min(duration, duration * STORY_PART_RATIO, cap), 3)


def build_story_proxy(video: Path, output: Path, part_seconds: float) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-y", "-t", f"{part_seconds:.3f}", "-i", str(video),
        "-vf", "scale=360:-2,fps=1",
        "-ac", "1", "-ar", "16000",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "32",
        "-c:a", "aac", "-b:a", "48k",
        "-movflags", "+faststart", str(output),
    ]
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode != 0 or not output.exists() or output.stat().st_size < 1024:
        detail = (result.stderr or b"").decode("utf-8", "replace")[-400:]
        raise RuntimeError(f"Sharh proxy videosi yaratilmadi: {detail}")
    return output


def build_whole_proxy(video: Path, output: Path) -> Path:
    """Butun filmning past sifatli, sekin kadrli nusxasi. Xotira uchun oqim bilan yoziladi."""
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-y", "-i", str(video),
        "-vf", f"scale=240:-2,fps={WHOLE_PROXY_FPS}",
        "-ac", "1", "-ar", "16000",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "34",
        "-c:a", "aac", "-b:a", "32k",
        "-movflags", "+faststart", str(output),
    ]
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode != 0 or not output.exists() or output.stat().st_size < 1024:
        detail = (result.stderr or b"").decode("utf-8", "replace")[-400:]
        raise RuntimeError(f"Butun film proxy videosi yaratilmadi: {detail}")
    return output


def chunk_windows(duration: float, chunk_seconds: float = DEFAULT_CHUNK_SECONDS) -> list[tuple[float, float]]:
    if duration <= 0:
        raise ValueError("Video davomiyligi noto'g'ri.")
    size = max(60.0, float(chunk_seconds))
    windows = []
    start = 0.0
    while start < duration - 0.05:
        end = min(duration, start + size)
        windows.append((round(start, 3), round(end, 3)))
        start = end
    return windows


def cut_proxy_chunk(proxy: Path, output: Path, start: float, end: float) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{max(0.2, end - start):.3f}",
        "-i", str(proxy),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "34",
        "-c:a", "aac", "-b:a", "32k",
        "-movflags", "+faststart", str(output),
    ]
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode != 0 or not output.exists() or output.stat().st_size < 512:
        detail = (result.stderr or b"").decode("utf-8", "replace")[-400:]
        raise RuntimeError(f"Proxy bo'lagi kesilmadi: {detail}")
    return output
