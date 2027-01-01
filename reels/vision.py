"""Gemini orqali sahna kadrlarini tushunish: kalit kadr, tavsif, kesh."""
from __future__ import annotations

import base64
import json
import logging
import subprocess
import time
from pathlib import Path

from reels.detect import detect_scene_boundaries
from reels.transcribe import DEFAULT_GEMINI_MODEL, GeminiTranscriptionError, _gemini_request

log = logging.getLogger("reels.vision")

KEYFRAME_WIDTH = 320
MAX_KEYFRAMES = 200
MIN_KEYFRAMES = 150
BATCH_SIZE = 8
BATCH_PAUSE_SECONDS = 1.2
CACHE_NAME = "scene_notes.json"

_VISION_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "scenes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "index": {"type": "INTEGER"},
                    "description": {"type": "STRING"},
                    "excitement": {"type": "NUMBER"},
                },
                "required": ["index", "description", "excitement"],
            },
        },
    },
    "required": ["scenes"],
}


def scene_ranges(boundaries: list[float], duration: float) -> list[tuple[float, float]]:
    points = sorted({max(0.0, min(float(point), duration)) for point in boundaries})
    if not points or points[0] > 0:
        points = [0.0, *points]
    if points[-1] < duration:
        points.append(duration)
    ranges = []
    for start, end in zip(points, points[1:]):
        if end - start >= 0.4:
            ranges.append((round(start, 3), round(end, 3)))
    if not ranges and duration > 0:
        ranges.append((0.0, round(duration, 3)))
    return ranges


def sample_scenes(scenes: list[tuple[float, float]], cap: int = MAX_KEYFRAMES) -> list[tuple[float, float]]:
    if len(scenes) <= cap:
        return list(scenes)
    if cap <= 1:
        return [scenes[len(scenes) // 2]]
    last = len(scenes) - 1
    indexes = sorted({round(i * last / (cap - 1)) for i in range(cap)})
    return [scenes[index] for index in indexes]


def extract_keyframe(video: Path, timestamp: float, output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-ss", f"{max(0.0, timestamp):.3f}", "-i", str(video),
            "-frames:v", "1", "-vf", f"scale={KEYFRAME_WIDTH}:-2", "-q:v", "6", str(output),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    if not output.exists() or output.stat().st_size < 32:
        raise RuntimeError("Kalit kadr yaratilmadi.")
    return output


def _parse_scene_notes(response: dict, batch: list[dict]) -> list[dict]:
    candidates = response.get("candidates") or []
    if not candidates:
        raise GeminiTranscriptionError("Gemini sahna tavsifini qaytarmadi.")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    content = "".join(str(part.get("text", "")) for part in parts if not part.get("thought")).strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.lower().startswith("json"):
            content = content[4:]
        content = content.strip()
    parsed = json.loads(content)
    items = parsed.get("scenes", parsed) if isinstance(parsed, dict) else parsed
    if not isinstance(items, list):
        raise GeminiTranscriptionError("Gemini sahna ro'yxatini qaytarmadi.")
    by_index = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("index"))
        except (TypeError, ValueError):
            continue
        description = str(item.get("description") or "").strip()
        try:
            excitement = float(item.get("excitement", 5))
        except (TypeError, ValueError):
            excitement = 5.0
        if description:
            by_index[index] = (description[:400], max(1.0, min(10.0, excitement)))
    notes = []
    for scene in batch:
        description, excitement = by_index.get(
            scene["index"],
            ("Sahna tavsifi olinmadi.", 5.0),
        )
        notes.append({
            "id": scene["index"],
            "start": scene["start"],
            "end": scene["end"],
            "description": description,
            "excitement": excitement,
        })
    return notes


def _describe_batch(batch: list[dict], api_key: str, model: str) -> list[dict]:
    prompt = (
        "You are analyzing movie keyframes for an Uzbek recap Reel. "
        "For each image, describe in short Uzbek or English: who is present, what happens, "
        "the emotion, and how exciting it is from 1 to 10. Do not invent names that are not visible. "
        "Return ONLY JSON: {\"scenes\":[{\"index\":0,\"description\":\"...\",\"excitement\":7}]}. "
        "Use the provided scene index values."
    )
    parts: list[dict] = [{"text": prompt}]
    for scene in batch:
        parts.append({
            "text": (
                f"Scene index={scene['index']} start={scene['start']:.2f}s "
                f"end={scene['end']:.2f}s mid={scene['mid']:.2f}s"
            )
        })
        parts.append({"inline_data": {"mime_type": "image/jpeg", "data": scene["jpeg_b64"]}})
    body = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "responseSchema": _VISION_SCHEMA,
        },
    }
    response = _gemini_request(body, api_key, model)
    return _parse_scene_notes(response, batch)


def load_cached_scene_notes(work: Path, payload: dict | None = None) -> list[dict]:
    cached = (payload or {}).get("scene_notes")
    if isinstance(cached, list) and cached:
        return cached
    cache_path = work / CACHE_NAME
    if cache_path.exists():
        try:
            data = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if isinstance(data, list):
            return data
    return []


def save_scene_notes(work: Path, notes: list[dict]) -> None:
    work.mkdir(parents=True, exist_ok=True)
    (work / CACHE_NAME).write_text(json.dumps(notes, ensure_ascii=False), encoding="utf-8")


def describe_movie_scenes(
    video: Path,
    work: Path,
    api_key: str,
    model: str = DEFAULT_GEMINI_MODEL,
    duration: float | None = None,
    payload: dict | None = None,
) -> list[dict]:
    cached = load_cached_scene_notes(work, payload)
    if cached:
        log.info("Sahna tavsiflari keshdan olindi: %s ta", len(cached))
        return cached
    if not api_key:
        log.warning("GEMINI_API_KEY yo'q; sharh faqat subtitrlar bilan yoziladi.")
        return []
    try:
        if duration is None:
            from reels.detect import probe_duration
            duration = probe_duration(video)
        boundaries = detect_scene_boundaries(video)
        scenes = sample_scenes(scene_ranges(boundaries, duration), MAX_KEYFRAMES)
        log.info("Sahna tahlili: %s ta kalit kadr", len(scenes))
        frames_dir = work / "scene-frames"
        prepared = []
        for index, (start, end) in enumerate(scenes):
            mid = start + max(0.05, (end - start) / 2.0)
            frame = extract_keyframe(video, mid, frames_dir / f"scene-{index:03d}.jpg")
            prepared.append({
                "index": index,
                "start": start,
                "end": end,
                "mid": mid,
                "jpeg_b64": base64.b64encode(frame.read_bytes()).decode("ascii"),
            })
        notes: list[dict] = []
        for offset in range(0, len(prepared), BATCH_SIZE):
            batch = prepared[offset:offset + BATCH_SIZE]
            notes.extend(_describe_batch(batch, api_key, model or DEFAULT_GEMINI_MODEL))
            if offset + BATCH_SIZE < len(prepared):
                time.sleep(BATCH_PAUSE_SECONDS)
        save_scene_notes(work, notes)
        return notes
    except Exception:
        log.exception("Gemini sahna tahlili ishlamadi; subtitrlar bilan davom etiladi.")
        return []
