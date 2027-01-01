"""Sharhni 720x1280 qora fonda, markazda kino va faqat diktor ovozi bilan montaj."""
import asyncio
import subprocess
from pathlib import Path

from reels.render import run_ffmpeg
from reels.tts import synthesize_commentary

FRAME_WIDTH = 720
FRAME_HEIGHT = 1280
MIN_TOTAL_SECONDS = 60.0
MAX_TOTAL_SECONDS = 90.0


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


async def render_commentary_video(video: Path, items: list[dict], output: Path,
                                  movie_code: int, work: Path) -> Path:
    if not 8 <= len(items) <= 24:
        raise ValueError("Sharh lavhalari soni noto'g'ri.")
    parts = []
    total_voice = 0.0
    for index, item in enumerate(items, 1):
        voice = work / f"voice-{index:02}.mp3"
        narration = str(item["matn"]).strip()
        if index == len(items):
            narration = narration.rstrip(" .") + f". Davomi botda, kod: {movie_code}."
        await synthesize_commentary(narration, voice)
        voice_duration = await asyncio.to_thread(_duration, voice)
        if voice_duration <= 0:
            raise RuntimeError("Sharhlovchi audiosining davomiyligi aniqlanmadi.")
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
        total_voice += voice_duration
    if not MIN_TOTAL_SECONDS <= total_voice <= MAX_TOTAL_SECONDS:
        raise ValueError(
            f"Sharh ovozi {total_voice:.1f} soniya chiqdi; 60–90 soniya bo'lishi kerak. "
            "Ssenariyni qayta yozing."
        )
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
