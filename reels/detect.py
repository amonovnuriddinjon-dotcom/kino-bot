"""Sahna chegaralari va ovoz faolligi nuqtalarini aniqlash."""
import re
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
    result = subprocess.run(
        ["ffmpeg", "-i", str(video_path), "-vn", "-af", "silencedetect=noise=-32dB:d=0.35",
         "-f", "null", "-"],
        capture_output=True, text=True,
    )
    output = result.stderr
    silence_ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", output)]
    silence_starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", output)]
    # Jimlik oralig'idan keyin boshlangan ovozli qismlar faollik nuqtasi sifatida beriladi.
    return sorted(set(silence_ends + [max(0.0, x - 1.0) for x in silence_starts]))


def probe_duration(video_path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())
