"""Render a battle Short and optional CLI entry point."""
from __future__ import annotations

import argparse
import logging
import subprocess
from pathlib import Path

from battle_shorts.audio import (
    mix_timeline,
    sfx_beep,
    sfx_boom,
    sfx_bounce,
    sfx_damage,
    sfx_fanfare,
    sfx_pickup,
    write_wav,
)
from battle_shorts.config import FPS, HEIGHT, OUTPUT_DIR, WIDTH
from battle_shorts.draw import draw_frame
from battle_shorts.images import load_avatar
from battle_shorts.packs import load_packs
from battle_shorts.sim import battle_finished, make_battle, step_battle

log = logging.getLogger("battle_shorts.render")

SFX = {
    "bounce": sfx_bounce,
    "damage": sfx_damage,
    "boom": sfx_boom,
    "pickup": sfx_pickup,
    "beep": sfx_beep,
    "win": sfx_fanfare,
    "go": lambda: sfx_beep(True),
}


def _ffmpeg_encode(frames_cmd: list[str], audio: Path, output: Path, crf: int = 20) -> None:
    command = frames_cmd + [
        "-i", str(audio),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", str(crf), "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "160k",
        "-af", "loudnorm=I=-14:LRA=11:TP=-1.5",
        "-shortest", "-movflags", "+faststart", str(output),
    ]
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-800:])


def render_battle(pack: dict, mode: str, entries: list[dict], title: str, seed: int, output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    avatars = [load_avatar(entry, pack["kind"], 180) for entry in entries]
    state, rng = make_battle(mode, title, entries, seed)
    raw_video = output.with_suffix(".raw.mp4")
    wav = output.with_suffix(".wav")
    command = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS),
        "-i", "pipe:0",
    ]
    process = subprocess.Popen(
        command + ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "veryfast", str(raw_video)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    assert process.stdin is not None
    frames = 0
    max_frames = FPS * 45
    try:
        while frames < max_frames:
            frame = draw_frame(state, avatars)
            process.stdin.write(frame.tobytes())
            frames += 1
            step_battle(state, rng)
            if battle_finished(state):
                break
    finally:
        process.stdin.close()
        stderr = process.stderr.read() if process.stderr else b""
        code = process.wait()
        if code != 0:
            raise RuntimeError(stderr.decode("utf-8", "replace")[-800:])

    duration = frames / FPS
    clips = []
    for when, kind in state.events:
        factory = SFX.get(kind)
        if factory:
            clips.append((when, factory()))
    write_wav(wav, mix_timeline(duration + 0.2, clips))
    mux = [
        "ffmpeg", "-y", "-i", str(raw_video), "-i", str(wav),
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
        "-af", "loudnorm=I=-14:LRA=11:TP=-1.5", "-ar", "44100",
        "-shortest", "-movflags", "+faststart", str(output),
    ]
    result = subprocess.run(mux, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    raw_video.unlink(missing_ok=True)
    wav.unlink(missing_ok=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-800:])
    if output.stat().st_size > 49 * 1024 * 1024:
        smaller = output.with_name(output.stem + "-small.mp4")
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(output), "-c:v", "libx264", "-crf", "28", "-preset", "veryfast",
             "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(smaller)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )
        output.unlink(missing_ok=True)
        smaller.replace(output)
    log.info("Render tayyor: %s (%.1f s, %s kadr)", output, duration, frames)
    return output


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Render one battle Short")
    parser.add_argument("--pack", required=True)
    parser.add_argument("--mode", choices=("rays", "duel"), default="rays")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--out", required=True)
    parser.add_argument("--title", default="")
    args = parser.parse_args(argv)
    pack = load_packs(only=[args.pack])[0]
    count = 2 if args.mode == "duel" else 8
    rng_entries = pack["entries"][:count]
    title = args.title or pack["titles"][0]
    render_battle(pack, args.mode, rng_entries, title, args.seed, Path(args.out))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
