"""Crop, watermark and black-frame helpers for commentary Reels."""
from __future__ import annotations

import json
import re
import statistics
import subprocess
from pathlib import Path

from reels.render import parse_cropdetect_output, probe_video_size

CACHE_DIR = Path("storage") / "picture-cache"


def median_crop(crops: list[tuple[int, int, int, int]]) -> tuple[int, int, int, int] | None:
    if not crops:
        return None
    width = int(statistics.median(item[0] for item in crops))
    height = int(statistics.median(item[1] for item in crops))
    left = int(statistics.median(item[2] for item in crops))
    top = int(statistics.median(item[3] for item in crops))
    width -= width % 2
    height -= height % 2
    if width < 16 or height < 16:
        return None
    return width, height, left, top


def sample_cropdetect(video: Path, duration: float, samples: int = 20) -> tuple[int, int, int, int] | None:
    if duration <= 0:
        return None
    crops = []
    for index in range(samples):
        stamp = duration * (index + 0.5) / samples
        command = [
            "ffmpeg", "-hide_banner", "-ss", f"{stamp:.3f}", "-t", "0.40",
            "-i", str(video), "-vf", "cropdetect=limit=24:round=2:reset=0",
            "-an", "-f", "null", "-",
        ]
        result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        found = parse_cropdetect_output(result.stderr)
        if found:
            crops.append(found[-1])
    return median_crop(crops)


def content_crop_filter(crop: tuple[int, int, int, int] | None) -> str:
    if not crop:
        return ""
    width, height, left, top = crop
    filters = [f"crop={width}:{height}:{left}:{top}"]
    if height > 0 and width / height > 2.0:
        target_h = height
        target_w = int(round(height * 1.9))
        target_w -= target_w % 2
        if target_w < width:
            left_cut = max(0, (width - target_w) // 2)
            filters.append(f"crop={target_w}:{target_h}:{left_cut}:0")
    return ",".join(filters)


def merge_boxes(boxes: list[tuple[int, int, int, int]], gap: int = 12) -> list[tuple[int, int, int, int]]:
    merged: list[list[int]] = []
    for x, y, w, h in boxes:
        placed = False
        for item in merged:
            if x <= item[0] + item[2] + gap and x + w + gap >= item[0] and y <= item[1] + item[3] + gap and y + h + gap >= item[1]:
                right = max(item[0] + item[2], x + w)
                bottom = max(item[1] + item[3], y + h)
                item[0] = min(item[0], x)
                item[1] = min(item[1], y)
                item[2] = right - item[0]
                item[3] = bottom - item[1]
                placed = True
                break
        if not placed:
            merged.append([x, y, w, h])
    return [tuple(item) for item in merged]


def build_delogo_filter(boxes: list[tuple[int, int, int, int]], frame_w: int, frame_h: int) -> str:
    parts = []
    for x, y, w, h in boxes:
        x = max(1, min(x, frame_w - 3))
        y = max(1, min(y, frame_h - 3))
        w = max(2, min(w, frame_w - x - 1))
        h = max(2, min(h, frame_h - y - 1))
        if x <= 1 or y <= 1 or x + w >= frame_w - 1 or y + h >= frame_h - 1:
            parts.append(f"delogo=x={x}:y={y}:w={w}:h={h}:show=0")
        else:
            parts.append(f"delogo=x={x}:y={y}:w={w}:h={h}")
    return ",".join(parts)


def detect_watermark_boxes(video: Path, duration: float, samples: int = 30) -> list[tuple[int, int, int, int]]:
    try:
        import cv2
        import numpy as np
    except Exception:
        return []
    size = probe_video_size(video)
    if not size or duration <= 0:
        return []
    width, height = size
    frames = []
    work = Path("/tmp") / "wm-frames"
    work.mkdir(parents=True, exist_ok=True)
    for index in range(samples):
        stamp = duration * (index + 0.5) / samples
        frame_path = work / f"f{index:02d}.jpg"
        subprocess.run(
            ["ffmpeg", "-y", "-ss", f"{stamp:.3f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=480:-2", str(frame_path)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        image = cv2.imread(str(frame_path), cv2.IMREAD_GRAYSCALE)
        if image is not None:
            frames.append(image)
        frame_path.unlink(missing_ok=True)
    if len(frames) < 6:
        return []
    stack = np.stack(frames).astype("float32")
    std = stack.std(axis=0)
    mean = stack.mean(axis=0)
    static = (std < 8.0) & ((mean < 40) | (mean > 200))
    scale_x = width / static.shape[1]
    scale_y = height / static.shape[0]
    edge = np.zeros_like(static, dtype=bool)
    band_y = max(1, int(static.shape[0] * 0.18))
    edge[:band_y, :] = True
    edge[-band_y:, :] = True
    mask = (static & edge).astype("uint8") * 255
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w < 18 or h < 8 or w * h < 200:
            continue
        boxes.append((
            int(x * scale_x), int(y * scale_y),
            max(2, int(w * scale_x)), max(2, int(h * scale_y)),
        ))
    return merge_boxes(boxes)


def parse_blackdetect(stderr: str) -> list[tuple[float, float]]:
    spans = []
    for match in re.finditer(r"black_start:([0-9.]+)\s+black_end:([0-9.]+)", stderr or ""):
        spans.append((float(match.group(1)), float(match.group(2))))
    return spans


def clip_needs_trim(stderr: str, duration: float) -> tuple[float, float]:
    start = 0.0
    end = duration
    for black_start, black_end in parse_blackdetect(stderr):
        if black_start <= 0.08:
            start = max(start, black_end)
        if black_end >= duration - 0.08:
            end = min(end, black_start)
    if end - start < 0.4:
        return 0.0, duration
    return start, end


def cache_path(movie_id: int) -> Path:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return CACHE_DIR / f"{movie_id}.json"


def load_picture_cache(movie_id: int) -> dict:
    path = cache_path(movie_id)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_picture_cache(movie_id: int, data: dict) -> None:
    cache_path(movie_id).write_text(json.dumps(data), encoding="utf-8")
