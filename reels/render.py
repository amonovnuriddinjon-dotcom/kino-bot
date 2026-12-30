"""1080x1920 vertikal, xira fonli, subtitrli lavha tayyorlash."""
import subprocess
from pathlib import Path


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


def render_clip(video: Path, segments: list[dict], clip: dict, output: Path, movie_code: int) -> Path:
    start, end = float(clip["boshi"]), float(clip["oxiri"])
    subtitles = output.with_suffix(".srt")
    write_srt(segments, start, end, subtitles)
    subtitle_path = str(subtitles).replace("\\", "/").replace(":", r"\:")
    filter_graph = (
        "[0:v]split=2[bgsrc][fgsrc];"
        "[bgsrc]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,boxblur=24:12[bg];"
        "[fgsrc]scale=1000:1450:force_original_aspect_ratio=decrease[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2,"
        f"subtitles='{subtitle_path}':force_style='FontName=DejaVu Sans,FontSize=20,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,"
        "Outline=2,Shadow=1,Alignment=2,MarginV=180',"
        f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
        f"text='KINO KODI: {movie_code}':fontcolor=white:fontsize=30:"
        "box=1:boxcolor=black@0.45:x=(w-text_w)/2:y=55,"
        f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
        f"text='Kino kodi: {movie_code}':fontcolor=white:fontsize=38:"
        "box=1:boxcolor=black@0.65:x=(w-text_w)/2:y=h-150:"
        f"enable='gte(t,{max(0.0, end-start-3.0):.2f})'[v]"
    )
    command = [
        "ffmpeg", "-y", "-ss", str(start), "-t", str(end-start), "-i", str(video),
        "-filter_complex", filter_graph, "-map", "[v]", "-map", "0:a?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
        "-maxrate", "3M", "-bufsize", "6M", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(output),
    ]
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if output.stat().st_size > 49 * 1024 * 1024:
        smaller = output.with_name(output.stem + "-small.mp4")
        command[command.index("-crf") + 1] = "32"
        command[-1] = str(smaller)
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        output.unlink(missing_ok=True)
        smaller.replace(output)
    subtitles.unlink(missing_ok=True)
    return output
