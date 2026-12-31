"""1080x1920 vertikal, xira fonli, subtitrli lavha tayyorlash."""
import logging
import subprocess
from pathlib import Path

log = logging.getLogger("reels.render")

SUBTITLE_FORCE_STYLE = (
    "FontName=DejaVu Sans,FontSize=20,"
    "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,"
    "Outline=2,Shadow=1,Alignment=2,MarginV=180"
)
FFMPEG_ERROR_TAIL = 3500


def _stamp(seconds: float) -> str:
    value = max(0, int(seconds * 1000))
    hours, value = divmod(value, 3_600_000)
    minutes, value = divmod(value, 60_000)
    seconds, millis = divmod(value, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def write_srt(segments: list[dict], start: float, end: float, output: Path) -> None:
    lines = []
    index = 1
    for segment in segments:
        left = max(start, float(segment["start"]))
        right = min(end, float(segment["end"]))
        text = str(segment["text"]).replace("-->", "—").strip()
        if right <= left or not text:
            continue
        lines.extend([str(index), f"{_stamp(left-start)} --> {_stamp(right-start)}", text, ""])
        index += 1
    output.write_text("\n".join(lines) or "1\n00:00:00,000 --> 00:00:01,000\n\n", encoding="utf-8")


def escape_filter_path(path: Path | str) -> str:
    """FFmpeg filter grafida yo'lni xavfsiz ishlatish uchun maxsus belgilarni qochiradi."""
    value = Path(path).as_posix()
    escaped = []
    for char in value:
        if char in {"\\", "'", ":", ",", ";", "[", "]"}:
            escaped.append("\\" + char)
        else:
            escaped.append(char)
    return "".join(escaped)


def build_clip_filter(subtitle_path: Path | str) -> str:
    escaped = escape_filter_path(subtitle_path)
    return (
        "[0:v]split=2[bgsrc][fgsrc];"
        "[bgsrc]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,boxblur=24:12[bg];"
        "[fgsrc]scale=1000:1450:force_original_aspect_ratio=decrease,"
        "scale=trunc(iw/2)*2:trunc(ih/2)*2[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2,"
        f"subtitles=filename='{escaped}':force_style='{SUBTITLE_FORCE_STYLE}'[v]"
    )


def build_render_command(video: Path, start: float, duration: float, filter_graph: str, output: Path) -> list[str]:
    return [
        "ffmpeg", "-y", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(video),
        "-filter_complex", filter_graph, "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
        "-maxrate", "3M", "-bufsize", "6M", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output),
    ]


def _stderr_tail(stderr: bytes | str | None) -> str:
    if not stderr:
        return ""
    text = stderr.decode("utf-8", "replace") if isinstance(stderr, (bytes, bytearray)) else str(stderr)
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    tail = "\n".join(lines[-20:])
    return tail[-FFMPEG_ERROR_TAIL:].strip()


def run_ffmpeg(command: list[str]) -> None:
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode == 0:
        return
    tail = _stderr_tail(result.stderr)
    log.error("FFmpeg xatosi (%s): %s", result.returncode, tail or "stderr bo'sh")
    detail = f"FFmpeg xatosi ({result.returncode})"
    if tail:
        detail = f"{detail}: {tail}"
    raise RuntimeError(detail)


def render_clip(video: Path, segments: list[dict], clip: dict, output: Path, movie_code: int) -> Path:
    start, end = float(clip["boshi"]), float(clip["oxiri"])
    subtitles = output.with_suffix(".srt")
    write_srt(segments, start, end, subtitles)
    filter_graph = build_clip_filter(subtitles)
    command = build_render_command(video, start, end - start, filter_graph, output)
    try:
        run_ffmpeg(command)
        if output.stat().st_size > 49 * 1024 * 1024:
            smaller = output.with_name(output.stem + "-small.mp4")
            command[command.index("-crf") + 1] = "32"
            command[-1] = str(smaller)
            run_ffmpeg(command)
            output.unlink(missing_ok=True)
            smaller.replace(output)
    finally:
        subtitles.unlink(missing_ok=True)
    return output
