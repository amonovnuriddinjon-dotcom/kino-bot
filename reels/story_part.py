"""Sharh uchun filmning birinchi qismini kesish va Gemini uchun yengil proxy."""
from __future__ import annotations

import subprocess
from pathlib import Path

STORY_PART_RATIO = 0.35
DEFAULT_STORY_PART_MINUTES = 40.0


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
