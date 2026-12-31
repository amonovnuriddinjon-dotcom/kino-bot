"""Tasdiqlangan sharhni qora fonli, markazda kino va faqat diktor ovozi bilan montaj."""
import asyncio
import subprocess
from pathlib import Path

from reels.tts import synthesize_commentary


def _duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def _run(command: list[str]) -> None:
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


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
        source_duration = float(item["oxiri"]) - source_start
        if source_start < 0 or source_duration <= 0:
            raise ValueError("Sharh uchun kino lavhasi vaqti noto'g'ri.")
        part = work / f"commentary-{index:02}.mp4"
        # Video bo'lagi diktor ovozi davomiyligiga mos tezlashtiriladi/sekinlashtiriladi.
        pts_factor = voice_duration / source_duration
        filter_graph = (
            f"[0:v]setpts={pts_factor:.6f}*PTS,"
            "scale=960:1080:force_original_aspect_ratio=decrease,"
            "pad=960:1080:(ow-iw)/2:(oh-ih)/2:black,"
            "pad=1080:1920:60:420:black,setsar=1,format=yuv420p[v]"
        )
        await asyncio.to_thread(_run, [
            "ffmpeg", "-y", "-ss", str(source_start), "-t", str(source_duration),
            "-i", str(video), "-i", str(voice),
            "-filter_complex", filter_graph, "-map", "[v]", "-map", "1:a:0",
            "-t", f"{voice_duration:.3f}", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "27", "-c:a", "aac", "-b:a", "128k", "-shortest",
            "-movflags", "+faststart", str(part),
        ])
        parts.append(part)
        total_voice += voice_duration
    if not 90 <= total_voice <= 120:
        raise ValueError(
            f"Sharh ovozi {total_voice:.1f} soniya chiqdi; 90–120 soniya bo'lishi kerak. "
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
