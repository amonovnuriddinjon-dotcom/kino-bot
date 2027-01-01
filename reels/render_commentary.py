"""Sharhni 720x1280 qora fonda, markazda kino va faqat diktor ovozi bilan montaj."""
from __future__ import annotations

import asyncio
import hashlib
import logging
import shutil
import subprocess
from pathlib import Path

from reels.render import run_ffmpeg
from reels.tts import synthesize_commentary

log = logging.getLogger("reels.render_commentary")

FRAME_WIDTH = 720
FRAME_HEIGHT = 1280
MIN_TOTAL_SECONDS = 45.0
MAX_TOTAL_SECONDS = 120.0
TTS_SPEEDUP_RATES = ("+10%", "+20%")
TTS_CACHE_DIR = "tts-cache"


def _duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def _run(command: list[str]) -> None:
    run_ffmpeg(command)


def build_commentary_filter(pts_factor: float) -> str:
    return (
        f"[0:v]setpts={pts_factor:.6f}*PTS,"
        f"scale={FRAME_WIDTH}:{FRAME_HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={FRAME_WIDTH}:{FRAME_HEIGHT}:(ow-iw)/2:(oh-ih)/2:black,"
        "setsar=1,format=yuv420p[v]"
    )


def montage_windows(start: float, end: float, max_cuts: int = 3) -> list[tuple[float, float]]:
    duration = max(0.0, end - start)
    if duration <= 0:
        return []
    cuts = 1 if duration < 6 else min(max_cuts, max(2, int(duration // 4)))
    piece = duration / cuts
    windows = []
    for index in range(cuts):
        left = start + index * piece
        right = end if index == cuts - 1 else left + piece
        windows.append((left, right))
    return windows


def narration_text(item: dict, index: int, total: int, movie_code: int) -> str:
    text = str(item.get("matn", "")).strip()
    if index == total:
        text = text.rstrip(" .") + f". Davomi botda, kod: {movie_code}."
    return text


def segment_interest(item: dict) -> float:
    if item.get("excitement") is not None:
        try:
            return float(item["excitement"])
        except (TypeError, ValueError):
            pass
    return float(len(str(item.get("matn", "")).split()))


def choose_kept_indices(items: list[dict], durations: list[float],
                        max_total: float = MAX_TOTAL_SECONDS) -> list[int]:
    """Uzun sharhdan birinchi va oxirgi bo'lakni saqlab, past qiziqishli o'rtalarni tashlaydi."""
    if len(items) != len(durations):
        raise ValueError("Sharh bo'laklari va ovoz uzunliklari mos emas.")
    kept = list(range(len(items)))
    if len(kept) <= 2:
        return kept
    while sum(durations[i] for i in kept) > max_total and len(kept) > 2:
        middle = kept[1:-1]
        drop_at = min(middle, key=lambda i: (segment_interest(items[i]), -i))
        kept.remove(drop_at)
    return kept


def tts_cache_path(work: Path, text: str, rate: str) -> Path:
    digest = hashlib.sha256(f"{rate}\n{text}".encode("utf-8")).hexdigest()[:20]
    cache_dir = work / TTS_CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{digest}.mp3"


async def synthesize_cached(text: str, work: Path, output: Path, rate: str = "+0%") -> Path:
    cached = tts_cache_path(work, text, rate)
    if cached.exists() and cached.stat().st_size >= 1024:
        if cached.resolve() != output.resolve():
            shutil.copy2(cached, output)
        return output
    await synthesize_commentary(text, cached, rate=rate)
    if cached.resolve() != output.resolve():
        shutil.copy2(cached, output)
    return output


async def _synthesize_all(items: list[dict], work: Path, movie_code: int, rate: str) -> tuple[list[Path], list[float]]:
    voices = []
    durations = []
    total = len(items)
    for index, item in enumerate(items, 1):
        text = narration_text(item, index, total, movie_code)
        voice = work / f"voice-{index:02}-{rate.replace('%', '').replace('+', 'p')}.mp3"
        await synthesize_cached(text, work, voice, rate=rate)
        duration = await asyncio.to_thread(_duration, voice)
        if duration <= 0:
            raise RuntimeError("Sharhlovchi audiosining davomiyligi aniqlanmadi.")
        voices.append(voice)
        durations.append(duration)
    return voices, durations


async def fit_commentary_audio(items: list[dict], work: Path, movie_code: int) -> tuple[list[dict], list[Path], list[float], str]:
    voices, durations = await _synthesize_all(items, work, movie_code, "+0%")
    rate = "+0%"
    total = sum(durations)
    if total > MAX_TOTAL_SECONDS:
        for faster in TTS_SPEEDUP_RATES:
            log.info("Sharh ovozi %.1f s; TTS tezligi %s bilan qayta yoziladi.", total, faster)
            voices, durations = await _synthesize_all(items, work, movie_code, faster)
            rate = faster
            total = sum(durations)
            if total <= MAX_TOTAL_SECONDS:
                break
    kept_items = items
    if total > MAX_TOTAL_SECONDS:
        kept = choose_kept_indices(items, durations)
        log.info(
            "Sharh hali %.1f s; o'rta bo'laklar qisqartiriladi: %s -> %s",
            total, len(items), len(kept),
        )
        kept_items = [items[i] for i in kept]
        voices = [voices[i] for i in kept]
        durations = [durations[i] for i in kept]
        total = sum(durations)
    if total < MIN_TOTAL_SECONDS:
        log.warning("Sharh ovozi %.1f s; 45 soniyadan qisqa, baribir render qilinadi.", total)
    elif total > MAX_TOTAL_SECONDS:
        log.warning("Sharh ovozi %.1f s; 120 soniyadan uzun, baribir render qilinadi.", total)
    else:
        log.info("Sharh ovozi %.1f s, tezlik %s.", total, rate)
    return kept_items, voices, durations, rate


async def render_commentary_video(video: Path, items: list[dict], output: Path,
                                  movie_code: int, work: Path) -> Path:
    if not items:
        raise ValueError("Sharh lavhalari soni noto'g'ri.")
    items, voices, durations, _rate = await fit_commentary_audio(items, work, movie_code)
    parts = []
    for index, (item, voice, voice_duration) in enumerate(zip(items, voices, durations), 1):
        source_start = float(item["boshi"])
        source_end = float(item["oxiri"])
        source_duration = source_end - source_start
        if source_start < 0 or source_duration <= 0:
            raise ValueError("Sharh uchun kino lavhasi vaqti noto'g'ri.")
        windows = montage_windows(source_start, source_end)
        window_voice = voice_duration / max(1, len(windows))
        cut_files = []
        for cut_index, (cut_start, cut_end) in enumerate(windows, 1):
            cut_duration = max(0.2, cut_end - cut_start)
            pts_factor = window_voice / cut_duration
            cut_path = work / f"commentary-{index:02}-{cut_index:02}.mp4"
            await asyncio.to_thread(_run, [
                "ffmpeg", "-y", "-ss", str(cut_start), "-t", str(cut_duration),
                "-i", str(video), "-filter_complex", build_commentary_filter(pts_factor),
                "-map", "[v]", "-an", "-t", f"{window_voice:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
                "-movflags", "+faststart", str(cut_path),
            ])
            cut_files.append(cut_path)
        silent = cut_files[0]
        if len(cut_files) > 1:
            silent = work / f"commentary-{index:02}-silent.mp4"
            concat_cuts = work / f"commentary-{index:02}-cuts.txt"
            concat_cuts.write_text(
                "".join(f"file '{part.resolve().as_posix()}'\n" for part in cut_files),
                encoding="utf-8",
            )
            await asyncio.to_thread(_run, [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_cuts),
                "-c", "copy", str(silent),
            ])
        part = work / f"commentary-{index:02}.mp4"
        await asyncio.to_thread(_run, [
            "ffmpeg", "-y", "-i", str(silent), "-i", str(voice),
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k", "-shortest",
            "-movflags", "+faststart", str(part),
        ])
        parts.append(part)
    concat_file = work / "commentary-concat.txt"
    concat_file.write_text(
        "".join(f"file '{part.resolve().as_posix()}'\n" for part in parts), encoding="utf-8"
    )
    await asyncio.to_thread(_run, [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
        "-c", "copy", "-movflags", "+faststart", str(output),
    ])
    if output.stat().st_size > 49 * 1024 * 1024:
        smaller = output.with_name(output.stem + "-small.mp4")
        await asyncio.to_thread(_run, [
            "ffmpeg", "-y", "-i", str(output), "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "32", "-maxrate", "2M", "-bufsize", "4M", "-c:a", "aac",
            "-b:a", "96k", "-movflags", "+faststart", str(smaller),
        ])
        output.unlink(missing_ok=True)
        smaller.replace(output)
        if output.stat().st_size > 49 * 1024 * 1024:
            raise RuntimeError("Sharhli Reels 50 MB limitidan kichik qilib siqilmadi.")
    return output
