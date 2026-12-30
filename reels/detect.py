"""Sahna chegaralari va sekundlik audio RMS cho'qqilarini aniqlash."""
import math
import struct
import subprocess
from pathlib import Path

from scenedetect import ContentDetector, SceneManager, open_video


def detect_scene_boundaries(video_path: Path) -> list[float]:
    video = open_video(str(video_path))
    manager = SceneManager()
    manager.add_detector(ContentDetector(threshold=27.0, min_scene_len=15))
    manager.detect_scenes(video, show_progress=False)
    scenes = manager.get_scene_list()
    points = [0.0]
    for _, end in scenes:
        points.append(float(end.get_seconds()))
    return sorted(set(points))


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
