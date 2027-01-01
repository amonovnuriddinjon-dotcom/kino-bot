"""Procedural sound effects and an original beat. No copyrighted music."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 44100


def _tone(freq: float, duration: float, volume: float = 0.3, decay: float = 8.0) -> np.ndarray:
    n = int(SAMPLE_RATE * duration)
    t = np.arange(n) / SAMPLE_RATE
    env = np.exp(-decay * t)
    return (volume * env * np.sin(2 * np.pi * freq * t)).astype(np.float32)


def _noise(duration: float, volume: float = 0.25, decay: float = 10.0) -> np.ndarray:
    n = int(SAMPLE_RATE * duration)
    t = np.arange(n) / SAMPLE_RATE
    rng = np.random.default_rng(0)
    return (volume * np.exp(-decay * t) * rng.uniform(-1, 1, n)).astype(np.float32)


def _mix_clips(*clips: np.ndarray) -> np.ndarray:
    length = max(len(clip) for clip in clips)
    out = np.zeros(length, dtype=np.float32)
    for clip in clips:
        out[: len(clip)] += clip
    return out


def sfx_bounce() -> np.ndarray:
    return _mix_clips(_tone(420, 0.08, 0.22, 18), _tone(180, 0.08, 0.12, 14))


def sfx_damage() -> np.ndarray:
    return _mix_clips(_noise(0.07, 0.18, 22), _tone(880, 0.05, 0.08, 30))


def sfx_boom() -> np.ndarray:
    return _mix_clips(_noise(0.35, 0.4, 7), _tone(70, 0.35, 0.35, 6))


def sfx_pickup() -> np.ndarray:
    return _mix_clips(_tone(660, 0.09, 0.2, 12), _tone(990, 0.12, 0.16, 10))


def sfx_beep(high: bool = False) -> np.ndarray:
    return _tone(880 if high else 520, 0.16, 0.28, 8)


def sfx_fanfare() -> np.ndarray:
    parts = [_tone(f, 0.18, 0.22, 5) for f in (523, 659, 784, 1046)]
    out = np.zeros(int(SAMPLE_RATE * 0.9), dtype=np.float32)
    for index, part in enumerate(parts):
        start = int(index * 0.16 * SAMPLE_RATE)
        out[start : start + len(part)] += part
    return out


def beat_loop(duration: float, bpm: float = 142.0) -> np.ndarray:
    n = int(SAMPLE_RATE * duration)
    out = np.zeros(n, dtype=np.float32)
    beat = 60.0 / bpm
    t = np.arange(n) / SAMPLE_RATE
    bass = 0.11 * np.tanh(2.4 * np.sin(2 * np.pi * 46 * t)) * (0.55 + 0.45 * np.sin(2 * np.pi * t / (beat * 2)))
    out += bass.astype(np.float32)
    step = int(beat * SAMPLE_RATE)
    kick = _tone(52, 0.14, 0.34, 12)
    snare = _noise(0.08, 0.16, 18)
    hat = _noise(0.03, 0.10, 48)
    cowbell = _tone(840, 0.06, 0.07, 20)
    for index, start in enumerate(range(0, n, max(1, step // 2))):
        if index % 2 == 0:
            out[start : start + len(kick)] += kick[: max(0, n - start)]
        else:
            out[start : start + len(snare)] += snare[: max(0, n - start)]
        out[start : start + len(hat)] += hat[: max(0, n - start)]
        if index % 4 == 2:
            out[start : start + len(cowbell)] += cowbell[: max(0, n - start)]
    return out


def mix_timeline(duration: float, events: list[tuple[float, np.ndarray]]) -> np.ndarray:
    track = beat_loop(duration)
    for when, clip in events:
        start = int(max(0.0, when) * SAMPLE_RATE)
        end = min(len(track), start + len(clip))
        if start >= len(track):
            continue
        track[start:end] += clip[: end - start]
    peak = float(np.max(np.abs(track))) or 1.0
    if peak > 0.95:
        track *= 0.95 / peak
    return track


def write_wav(path: Path, samples: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(samples, -1, 1)
    pcm = (pcm * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(pcm.tobytes())
    return path
