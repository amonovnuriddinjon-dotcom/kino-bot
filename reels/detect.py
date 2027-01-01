"""Sahna chegaralari va sekundlik audio RMS cho'qqilarini aniqlash."""
import json
import math
import struct
import subprocess
from pathlib import Path

from scenedetect import ContentDetector, SceneManager, open_video

SHOT_CACHE_DIR = Path("storage") / "shot-cuts"


def detect_scene_boundaries(video_path: Path) -> list[float]:
    video = open_video(str(video_path))
    manager = SceneManager()
    try:
        from scenedetect import AdaptiveDetector
        manager.add_detector(AdaptiveDetector(min_scene_len=12))
    except Exception:
        manager.add_detector(ContentDetector(threshold=27.0, min_scene_len=12))
    manager.detect_scenes(video, show_progress=False, frame_skip=2)
    scenes = manager.get_scene_list()
    points = [0.0]
    for _, end in scenes:
        points.append(float(end.get_seconds()))
    return sorted(set(round(point, 3) for point in points))


def shot_cache_path(movie_id: int) -> Path:
    SHOT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return SHOT_CACHE_DIR / f"{movie_id}.json"


def load_cached_shot_cuts(movie_id: int) -> list[float]:
    path = shot_cache_path(movie_id)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if isinstance(data, list):
        return [float(item) for item in data]
    return []


def save_shot_cuts(movie_id: int, cuts: list[float]) -> None:
    shot_cache_path(movie_id).write_text(json.dumps(cuts), encoding="utf-8")


def detect_shot_cuts_cached(video_path: Path, movie_id: int, work: Path) -> list[float]:
    cached = load_cached_shot_cuts(movie_id)
    if cached:
        return cached
    proxy = work / "shot-proxy.mp4"
    command = [
        "ffmpeg", "-y", "-i", str(video_path),
        "-vf", "scale=320:-2,fps=8",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "32",
        str(proxy),
    ]
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    source = proxy if result.returncode == 0 and proxy.exists() else video_path
    cuts = detect_scene_boundaries(source)
    if cuts:
        save_shot_cuts(movie_id, cuts)
    proxy.unlink(missing_ok=True)
    return cuts


def detect_audio_activity(video_path: Path) -> list[float]:
    """Audio oqimini sekundlik bo'laklarda o'lchab, eng baland 40 nuqtani qaytaradi."""
    command = [
        "ffmpeg", "-v", "error", "-i", str(video_path), "-vn",
        "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1",
    ]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    peaks: list[tuple[float, float]] = []
    elapsed = 0.0
    try:
        while True:
            chunk = process.stdout.read(8000 * 2)
            if not chunk:
                break
            usable = len(chunk) - (len(chunk) % 2)
            if not usable:
                break
            samples = struct.unpack("<" + "h" * (usable // 2), chunk[:usable])
            rms = math.sqrt(sum(sample * sample for sample in samples) / len(samples))
            peaks.append((elapsed, rms))
            elapsed += len(samples) / 8000
        return [point for point, _ in sorted(peaks, key=lambda item: item[1], reverse=True)[:40]]
    finally:
        if process.stdout:
            process.stdout.close()
        process.wait()


def probe_duration(video_path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())
