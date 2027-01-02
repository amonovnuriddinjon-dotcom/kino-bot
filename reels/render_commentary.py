"""Sharhni 720x1280 kadrda, 4:3 to'ldirish, tez montaj va diktor ovozi bilan yig'ish."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import shutil
import subprocess
from pathlib import Path

from reels.render import detect_letterbox_crop, run_ffmpeg
from reels.detect import probe_duration
from reels.shots import fit_shots_to_voice, pick_shots_for_segment
from reels.subtitles import (
    build_ass_filter,
    chunk_words,
    narration_subtitle_words,
    shift_chunks,
    write_ass_file,
)
from reels.tts import (
    DEFAULT_PITCH,
    DEFAULT_RATE,
    choose_tts_engine,
    synthesize_commentary,
    synthesize_gemini_tts,
    timings_for_audio,
)

log = logging.getLogger("reels.render_commentary")

FRAME_WIDTH = 1080
FRAME_HEIGHT = 1920
TARGET_FILL_RATIO = 0.52
MIN_TOTAL_SECONDS = 45.0
MAX_TOTAL_SECONDS = 120.0
TTS_SPEEDUP_RATES = ("+14%", "+20%")
TTS_CACHE_DIR = "tts-cache"
SEGMENT_GAP = 0.12
CLIFFHANGER_GAP = 0.15
MOVIE_AUDIO_VOLUME = 0.05
MUSIC_VOLUME = 0.12
BGM_DIR = Path(__file__).resolve().parent / "assets" / "bgm"


def _duration(path: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def _run(command: list[str]) -> None:
    run_ffmpeg(command)


def parse_crop_ratio(value: str | None) -> float:
    text = (value or "4:3").strip()
    if ":" in text:
        left, right = text.split(":", 1)
        width, height = float(left), float(right)
        if width > 0 and height > 0:
            return width / height
    try:
        ratio = float(text)
        if ratio > 0:
            return ratio
    except ValueError:
        pass
    return 4.0 / 3.0


def build_commentary_filter(
    letterbox: tuple[int, int, int, int] | None = None,
    crop_ratio: float = 4.0 / 3.0,
    layout: str = "letterbox",
) -> str:
    filters = []
    if letterbox is not None:
        width, height, left, top = letterbox
        filters.append(f"crop={width}:{height}:{left}:{top}")
    mode = (layout or "letterbox").strip().lower()
    if mode == "crop":
        filters.append(
            f"crop=w='min(iw,ih*{crop_ratio:.6f})':h=ih:x='(iw-ow)/2':y=0"
        )
        target_h = int(round(FRAME_HEIGHT * TARGET_FILL_RATIO))
        if target_h % 2:
            target_h += 1
        filters.append(f"scale={FRAME_WIDTH}:{target_h}:force_original_aspect_ratio=increase")
        filters.append(f"crop={FRAME_WIDTH}:{target_h}")
    else:
        # 16:9 footage scaled to width, centered, black bars. No crop, no blur.
        filters.append(f"scale={FRAME_WIDTH}:-2")
    filters.append(f"pad={FRAME_WIDTH}:{FRAME_HEIGHT}:(ow-iw)/2:(oh-ih)/2:black")
    filters.append("setsar=1")
    filters.append("format=yuv420p")
    return ",".join(filters)


def pick_bgm_track(movie_code: int) -> Path | None:
    tracks = sorted([*BGM_DIR.glob("*.mp3"), *BGM_DIR.glob("*.wav")]) if BGM_DIR.exists() else []
    if not tracks:
        return None
    return tracks[int(movie_code) % len(tracks)]


def prepare_bgm(movie_code: int, duration: float, output: Path, enabled: bool = True) -> Path | None:
    if not enabled:
        return None
    source = pick_bgm_track(movie_code)
    if source is None:
        generate_music_bed("tense", duration, output)
        return output
    fade_start = max(0.0, duration - 2.5)
    _run([
        "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(source),
        "-t", f"{max(1.0, duration):.3f}",
        "-af", f"afade=t=out:st={fade_start:.3f}:d=2.5",
        "-c:a", "aac", "-b:a", "128k", str(output),
    ])
    return output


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


def tts_cache_path(work: Path, text: str, rate: str, pitch: str = DEFAULT_PITCH) -> Path:
    digest = hashlib.sha256(f"{rate}\n{pitch}\n{text}".encode("utf-8")).hexdigest()[:20]
    cache_dir = work / TTS_CACHE_DIR
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{digest}.mp3"


def _boundaries_path(audio: Path) -> Path:
    return audio.with_suffix(".json")


async def synthesize_cached(
    text: str, work: Path, output: Path, rate: str = DEFAULT_RATE, pitch: str = DEFAULT_PITCH,
) -> tuple[Path, list[dict]]:
    cached = tts_cache_path(work, text, rate, pitch)
    cached_bounds = _boundaries_path(cached)
    if cached.exists() and cached.stat().st_size >= 1024:
        if cached.resolve() != output.resolve():
            shutil.copy2(cached, output)
        bounds = []
        if cached_bounds.exists():
            try:
                bounds = json.loads(cached_bounds.read_text(encoding="utf-8"))
            except ValueError:
                bounds = []
        return output, bounds if isinstance(bounds, list) else []
    await synthesize_commentary(text, cached, rate=rate, pitch=pitch, boundaries_path=cached_bounds)
    if cached.resolve() != output.resolve():
        shutil.copy2(cached, output)
    bounds = []
    if cached_bounds.exists():
        try:
            bounds = json.loads(cached_bounds.read_text(encoding="utf-8"))
        except ValueError:
            bounds = []
    return output, bounds if isinstance(bounds, list) else []


async def _synthesize_all(
    items: list[dict], work: Path, movie_code: int, rate: str,
) -> tuple[list[Path], list[float], list[list[dict]]]:
    voices = []
    durations = []
    all_bounds = []
    total = len(items)
    for index, item in enumerate(items, 1):
        text = narration_text(item, index, total, movie_code)
        voice = work / f"voice-{index:02}-{rate.replace('%', '').replace('+', 'p')}.mp3"
        _path, bounds = await synthesize_cached(text, work, voice, rate=rate)
        duration = await asyncio.to_thread(_duration, voice)
        if duration <= 0:
            raise RuntimeError("Sharhlovchi audiosining davomiyligi aniqlanmadi.")
        voices.append(voice)
        durations.append(duration)
        all_bounds.append(bounds)
    return voices, durations, all_bounds


def _split_wav(source: Path, output: Path, start: float, end: float) -> Path:
    _run([
        "ffmpeg", "-y", "-ss", f"{max(0.0, start):.3f}", "-t", f"{max(0.12, end - start):.3f}",
        "-i", str(source), "-ac", "1", "-ar", "24000", str(output),
    ])
    return output


async def _synthesize_gemini_all(
    items: list[dict],
    work: Path,
    movie_code: int,
    gemini_key: str,
    groq_key: str,
    model: str,
    fallback_model: str,
    voice: str,
) -> tuple[list[Path], list[float], list[list[dict]]]:
    texts = [narration_text(item, index, len(items), movie_code) for index, item in enumerate(items, 1)]
    full_text = " ".join(texts)
    full_wav = work / "gemini-narration.wav"
    await asyncio.to_thread(
        synthesize_gemini_tts, full_text, full_wav, gemini_key, model, fallback_model, voice,
    )
    duration = await asyncio.to_thread(_duration, full_wav)
    bounds = await asyncio.to_thread(timings_for_audio, full_wav, full_text, duration, groq_key)
    voices = []
    durations = []
    all_bounds = []
    cursor_word = 0
    for index, text in enumerate(texts, 1):
        words = text.split()
        piece = bounds[cursor_word:cursor_word + len(words)] if bounds else []
        cursor_word += len(words)
        if piece:
            start = float(piece[0]["start"])
            end = float(piece[-1]["end"])
        else:
            start = duration * (index - 1) / max(1, len(texts))
            end = duration * index / max(1, len(texts))
        if index == 1:
            start = 0.0
        if index == len(texts):
            end = duration
        voice_path = work / f"voice-{index:02}-gemini.wav"
        await asyncio.to_thread(_split_wav, full_wav, voice_path, start, end)
        local_bounds = []
        for item in piece:
            local_bounds.append({
                "text": item["text"],
                "start": max(0.0, float(item["start"]) - start),
                "end": max(0.05, float(item["end"]) - start),
            })
        piece_duration = await asyncio.to_thread(_duration, voice_path)
        voices.append(voice_path)
        durations.append(piece_duration)
        all_bounds.append(local_bounds)
    return voices, durations, all_bounds


async def fit_commentary_audio(
    items: list[dict],
    work: Path,
    movie_code: int,
    tts_engine: str = "gemini",
    gemini_key: str = "",
    groq_key: str = "",
    tts_model: str = "gemini-3.8-flash-tts",
    tts_fallback_model: str = "gemini-3.8-flash-lite-tts",
    tts_voice: str = "Charon",
):
    engine = choose_tts_engine(tts_engine, gemini_key)
    used = "edge:uz-UZ-SardorNeural"
    if engine == "gemini":
        estimated = [max(2.0, len(narration_text(item, index, len(items), movie_code).split()) / 2.2) for index, item in enumerate(items, 1)]
        if sum(estimated) > MAX_TOTAL_SECONDS and len(items) > 2:
            kept = choose_kept_indices(items, estimated)
            items = [items[i] for i in kept]
        try:
            voices, durations, bounds = await _synthesize_gemini_all(
                items, work, movie_code, gemini_key, groq_key, tts_model, tts_fallback_model, tts_voice,
            )
            used = f"gemini:{tts_voice or 'Charon'}"
            total = sum(durations)
            if total > MAX_TOTAL_SECONDS and len(items) > 2:
                kept = choose_kept_indices(items, durations)
                items = [items[i] for i in kept]
                voices = [voices[i] for i in kept]
                durations = [durations[i] for i in kept]
                bounds = [bounds[i] for i in kept]
                total = sum(durations)
            (work / "tts-voice.txt").write_text(used, encoding="utf-8")
            log.info("Sharh ovozi Gemini TTS (%s), %.1f s.", tts_voice, total)
            return items, voices, durations, bounds, used
        except Exception:
            log.exception("Gemini TTS ishlamadi; Edge TTS Sardor zaxirasiga o'tiladi.")
            engine = "edge"
    voices, durations, bounds = await _synthesize_all(items, work, movie_code, DEFAULT_RATE)
    rate = DEFAULT_RATE
    total = sum(durations)
    if total > MAX_TOTAL_SECONDS:
        for faster in TTS_SPEEDUP_RATES:
            log.info("Sharh ovozi %.1f s; TTS tezligi %s bilan qayta yoziladi.", total, faster)
            voices, durations, bounds = await _synthesize_all(items, work, movie_code, faster)
            rate = faster
            total = sum(durations)
            if total <= MAX_TOTAL_SECONDS:
                break
    kept_items = items
    if total > MAX_TOTAL_SECONDS:
        kept = choose_kept_indices(items, durations)
        kept_items = [items[i] for i in kept]
        voices = [voices[i] for i in kept]
        durations = [durations[i] for i in kept]
        bounds = [bounds[i] for i in kept]
        total = sum(durations)
    if total < MIN_TOTAL_SECONDS:
        log.warning("Sharh ovozi %.1f s; 45 soniyadan qisqa, baribir render qilinadi.", total)
    elif total > MAX_TOTAL_SECONDS:
        log.warning("Sharh ovozi %.1f s; 120 soniyadan uzun, baribir render qilinadi.", total)
    else:
        log.info("Sharh ovozi %.1f s, tezlik %s.", total, rate)
    (work / "tts-voice.txt").write_text(used, encoding="utf-8")
    return kept_items, voices, durations, bounds, used


def mood_from_items(items: list[dict]) -> str:
    for item in items:
        mood = str(item.get("kayfiyat") or "").strip().lower()
        if mood in {"tense", "emotional", "fun"}:
            return mood
    return "tense"


def generate_music_bed(mood: str, duration: float, output: Path) -> Path:
    duration = max(1.0, duration)
    if mood == "fun":
        expr = "0.04*sin(2*PI*196*t)+0.03*sin(2*PI*247*t)"
    elif mood == "emotional":
        expr = "0.045*sin(2*PI*130*t)+0.025*sin(2*PI*164*t)"
    else:
        expr = "0.05*sin(2*PI*82*t)+0.02*sin(2*PI*123*t)"
    _run([
        "ffmpeg", "-y", "-f", "lavfi",
        "-i", f"aevalsrc={expr}:s=44100:d={duration:.3f}",
        "-c:a", "aac", "-b:a", "96k", str(output),
    ])
    return output


def _concat_audio(files: list[Path], output: Path, work: Path) -> None:
    wavs = []
    for index, path in enumerate(files):
        wav = work / f"{output.stem}-{index:02}.wav"
        _run(["ffmpeg", "-y", "-i", str(path), "-ac", "2", "-ar", "44100", str(wav)])
        wavs.append(wav)
    listing = work / f"{output.stem}-audio.txt"
    listing.write_text("".join(f"file '{path.resolve().as_posix()}'\n" for path in wavs), encoding="utf-8")
    _run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c:a", "aac", "-b:a", "128k", str(output)])


def trim_voice_lead(path: Path, bounds: list[dict], max_lead: float = 0.25) -> tuple[Path, list[dict], float]:
    """Boshidagi jimlikni kesadi; birinchi so'z 0.3 soniyadan oldin chiqsin."""
    first = 0.0
    if bounds:
        try:
            first = float(bounds[0].get("start", 0.0))
        except (TypeError, ValueError):
            first = 0.0
    trim_at = max(0.0, first - 0.05) if first > max_lead else 0.0
    if trim_at <= 0.01:
        # TTS boshida jimlik bo'lishi mumkin; chegaralar bo'lmasa ham kesib ko'riladi.
        trimmed = path.with_name(path.stem + "-trim" + path.suffix)
        try:
            _run([
                "ffmpeg", "-y", "-i", str(path),
                "-af", "silenceremove=start_periods=1:start_duration=0:start_threshold=-45dB:start_silence=0.02",
                str(trimmed),
            ])
            if trimmed.exists() and trimmed.stat().st_size >= 512:
                new_duration = _duration(trimmed)
                old_duration = _duration(path)
                removed = max(0.0, old_duration - new_duration)
                if removed > 0.02:
                    trimmed.replace(path)
                    shifted = []
                    for item in bounds:
                        shifted.append({
                            **item,
                            "start": max(0.0, float(item.get("start", 0.0)) - removed),
                            "end": max(0.05, float(item.get("end", 0.0)) - removed),
                        })
                    return path, shifted, _duration(path)
        except Exception:
            log.warning("Ovoz boshidagi jimlik kesilmadi.", exc_info=True)
        return path, bounds, _duration(path)
    trimmed = path.with_name(path.stem + "-lead" + path.suffix)
    _run(["ffmpeg", "-y", "-ss", f"{trim_at:.3f}", "-i", str(path), "-c:a", "libmp3lame", str(trimmed)])
    trimmed.replace(path)
    shifted = []
    for item in bounds:
        shifted.append({
            **item,
            "start": max(0.0, float(item.get("start", 0.0)) - trim_at),
            "end": max(0.05, float(item.get("end", 0.0)) - trim_at),
        })
    return path, shifted, _duration(path)


def _silence(path: Path, seconds: float) -> Path:
    _run([
        "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-t", f"{seconds:.3f}", "-c:a", "aac", str(path),
    ])
    return path


def _media_ready(path: Path, expected: float | None = None) -> bool:
    if not path.exists() or path.stat().st_size < 1024:
        return False
    if expected is None:
        return True
    try:
        return abs(_duration(path) - expected) <= 0.2
    except Exception:
        return False


def build_audio_mix_filter(
    movie_volume: float = MOVIE_AUDIO_VOLUME,
    bgm_volume: float = MUSIC_VOLUME,
    has_movie: bool = True,
    has_bgm: bool = True,
) -> str:
    parts = []
    labels = ["[1:a]"]
    next_index = 2
    if has_movie:
        parts.append(f"[{next_index}:a]volume={movie_volume:.4f}[movie]")
        parts.append("[movie][1:a]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=250[ducked]")
        labels.append("[ducked]")
        next_index += 1
    if has_bgm:
        parts.append(f"[{next_index}:a]volume={bgm_volume:.4f}[bgmraw]")
        parts.append("[bgmraw][1:a]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=220[bgm]")
        labels.append("[bgm]")
    parts.append(
        f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,"
        "loudnorm=I=-14:LRA=11:TP=-1.5[a]"
    )
    return ";".join(parts)


def _mix_commentary(
    silent_video: Path,
    narration: Path,
    movie_bed: Path | None,
    music: Path | None,
    mixed: Path,
    subtitle_filter: str | None,
    movie_volume: float = MOVIE_AUDIO_VOLUME,
    bgm_volume: float = MUSIC_VOLUME,
) -> None:
    inputs = ["-i", str(silent_video), "-i", str(narration)]
    if movie_bed is not None:
        inputs.extend(["-i", str(movie_bed)])
    if music is not None:
        inputs.extend(["-i", str(music)])
    filter_parts = [build_audio_mix_filter(
        movie_volume, bgm_volume, movie_bed is not None, music is not None,
    )]
    if subtitle_filter:
        filter_parts.append(f"[0:v]{subtitle_filter}[v]")
        video_map = "[v]"
    else:
        video_map = "0:v:0"
    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", video_map, "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
        "-c:a", "aac", "-b:a", "128k", "-shortest",
        "-movflags", "+faststart", str(mixed),
    ])


async def render_commentary_video(
    video: Path,
    items: list[dict],
    output: Path,
    movie_code: int,
    work: Path,
    scenes: list[dict] | None = None,
    crop_ratio: str = "4:3",
    subtitles: bool = True,
    tts_engine: str = "gemini",
    gemini_key: str = "",
    groq_key: str = "",
    tts_model: str = "gemini-3.8-flash-tts",
    tts_fallback_model: str = "gemini-3.8-flash-lite-tts",
    tts_voice: str = "Charon",
    layout: str = "letterbox",
    movie_title: str = "",
    original_audio_volume: float = MOVIE_AUDIO_VOLUME,
    bgm_volume: float = MUSIC_VOLUME,
    bgm_enabled: bool = True,
    hook_seconds: float = 2.5,
    watermark_removal: bool = True,
    movie_id: int = 0,
) -> Path:
    if not items:
        raise ValueError("Sharh lavhalari soni noto'g'ri.")
    items, voices, durations, bounds, _rate = await fit_commentary_audio(
        items, work, movie_code, tts_engine, gemini_key, groq_key,
        tts_model, tts_fallback_model, tts_voice,
    )
    if voices:
        voices[0], bounds[0], durations[0] = await asyncio.to_thread(
            trim_voice_lead, voices[0], bounds[0],
        )
    from reels.picture import (
        build_delogo_filter,
        content_crop_filter,
        detect_watermark_boxes,
        load_picture_cache,
        sample_cropdetect,
        save_picture_cache,
    )
    from reels.render import probe_video_size
    cache = load_picture_cache(movie_id or movie_code)
    movie_duration_full = probe_duration(video)
    crop = cache.get("crop")
    if not crop:
        detected = sample_cropdetect(video, movie_duration_full, 20)
        crop = list(detected) if detected else None
        cache["crop"] = crop
    letterbox = tuple(crop) if crop else detect_letterbox_crop(video, 0.0, min(8.0, max(durations) if durations else 4.0))
    picture = build_commentary_filter(letterbox, parse_crop_ratio(crop_ratio), layout)
    extra = content_crop_filter(tuple(crop) if crop else None)
    if extra and letterbox:
        picture = picture.replace(
            f"crop={letterbox[0]}:{letterbox[1]}:{letterbox[2]}:{letterbox[3]}",
            extra,
            1,
        )
    if watermark_removal:
        boxes = cache.get("watermarks")
        if boxes is None:
            boxes = [list(box) for box in detect_watermark_boxes(video, movie_duration_full, 30)]
            cache["watermarks"] = boxes
        size = probe_video_size(video) or (1920, 1080)
        delogo = build_delogo_filter([tuple(box) for box in boxes], size[0], size[1])
        if delogo:
            picture = delogo + "," + picture
    save_picture_cache(movie_id or movie_code, cache)
    movie_duration = probe_duration(video)
    used_scenes: set[int] = set()
    video_parts: list[Path] = []
    movie_audio_parts: list[Path] = []
    narration_parts: list[Path] = []
    subtitle_chunks: list[dict] = []
    timeline = 0.0
    total = len(items)

    for index, (item, voice, voice_duration, word_bounds) in enumerate(
        zip(items, voices, durations, bounds), 1
    ):
        gap = CLIFFHANGER_GAP if index == total else SEGMENT_GAP
        shots = pick_shots_for_segment(item, scenes or [], used_scenes, voice_duration)
        if not shots:
            shots = [{"id": -1, "boshi": float(item["boshi"]), "oxiri": float(item["oxiri"])}]
        shots = fit_shots_to_voice(shots, voice_duration, movie_duration)
        for shot_index, shot in enumerate(shots, 1):
            start = float(shot["boshi"])
            hold = max(0.4, float(shot["oxiri"]) - start)
            cut = work / f"shot-{index:02}-{shot_index:02}.mp4"
            if not _media_ready(cut, hold):
                await asyncio.to_thread(_run, [
                    "ffmpeg", "-y", "-stream_loop", "-1", "-ss", f"{start:.3f}", "-t", f"{hold:.3f}",
                    "-i", str(video), "-vf", picture, "-an", "-t", f"{hold:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
                    "-movflags", "+faststart", str(cut),
                ])
                probe = subprocess.run(
                    ["ffmpeg", "-hide_banner", "-i", str(cut), "-vf", "blackdetect=d=0.08:pix_th=0.10", "-an", "-f", "null", "-"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                )
                from reels.picture import clip_needs_trim
                trim_start, trim_end = clip_needs_trim(probe.stderr or "", hold)
                if trim_start > 0.02 or trim_end < hold - 0.02:
                    trimmed = cut.with_name(cut.stem + "-trim.mp4")
                    await asyncio.to_thread(_run, [
                        "ffmpeg", "-y", "-ss", f"{trim_start:.3f}", "-t", f"{max(0.4, trim_end - trim_start):.3f}",
                        "-i", str(cut), "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", str(trimmed),
                    ])
                    trimmed.replace(cut)
            video_parts.append(cut)
            audio_cut = work / f"shot-{index:02}-{shot_index:02}.m4a"
            if not _media_ready(audio_cut, hold):
                await asyncio.to_thread(_run, [
                    "ffmpeg", "-y", "-stream_loop", "-1", "-ss", f"{start:.3f}", "-t", f"{hold:.3f}",
                    "-i", str(video), "-vn", "-t", f"{hold:.3f}", "-c:a", "aac", "-b:a", "96k",
                    str(audio_cut),
                ])
            movie_audio_parts.append(audio_cut)
        narration_parts.append(voice)
        text = narration_text(item, index, total, movie_code)
        words = narration_subtitle_words(text, word_bounds, voice_duration)
        from reels.subtitles import karaoke_groups
        subtitle_chunks.extend(shift_chunks(karaoke_groups(words), timeline))
        timeline += voice_duration
        if gap > 0:
            silence = work / f"gap-{index:02}.m4a"
            _silence(silence, min(gap, 0.15))
            narration_parts.append(silence)
            # Qora kadr qo'yilmaydi: oxirgi kadrni ushlab turish concatdagi qora chaqnashni oldini oladi.
            if video_parts:
                hold_frame = work / f"gap-{index:02}.mp4"
                last = video_parts[-1]
                if not _media_ready(hold_frame, min(gap, 0.15)):
                    await asyncio.to_thread(_run, [
                        "ffmpeg", "-y", "-sseof", "-0.08", "-i", str(last),
                        "-t", f"{min(gap, 0.15):.3f}", "-vf", f"fps=25,scale={FRAME_WIDTH}:{FRAME_HEIGHT}",
                        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "27",
                        str(hold_frame),
                    ])
                video_parts.append(hold_frame)
            gap_audio = work / f"gap-movie-{index:02}.m4a"
            if not _media_ready(gap_audio, gap):
                _silence(gap_audio, min(gap, 0.15))
            movie_audio_parts.append(gap_audio)
            timeline += gap

    silent_video = work / "commentary-video.mp4"
    concat_video = work / "commentary-video.txt"
    concat_video.write_text("".join(f"file '{part.resolve().as_posix()}'\n" for part in video_parts), encoding="utf-8")
    await asyncio.to_thread(_run, [
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_video),
        "-c", "copy", str(silent_video),
    ])

    narration = work / "narration.m4a"
    _concat_audio(narration_parts, narration, work)
    movie_bed = work / "movie-bed.m4a"
    try:
        _concat_audio(movie_audio_parts, movie_bed, work)
    except Exception:
        log.warning("Kino ovozi yig'ilmadi; faqat diktor ishlatiladi.")
        movie_bed = None

    music = work / "music-bed.m4a"
    prepared = prepare_bgm(movie_code, timeline + 0.5, music, bgm_enabled)
    if prepared is None:
        music = None

    mixed = work / "commentary-mix.mp4"
    subtitle_filter = None
    if subtitles and subtitle_chunks:
        try:
            hook_text = str(items[0].get("matn", "")).strip() if items else ""
            ass_path = write_ass_file(
                subtitle_chunks, work / "commentary.ass",
                hook_text=hook_text, hook_seconds=hook_seconds,
                title_text=movie_title,
            )
            subtitle_filter = build_ass_filter(ass_path)
        except Exception:
            log.warning("Subtitr fayli yozilmadi; video subtitorsiz davom etadi.", exc_info=True)
            subtitle_filter = None
    try:
        await asyncio.to_thread(
            _mix_commentary, silent_video, narration, movie_bed, music, mixed, subtitle_filter,
            original_audio_volume, bgm_volume,
        )
    except Exception:
        if not subtitle_filter:
            raise
        log.warning("Subtitr yozish muvaffaqiyatsiz; video subtitorsiz qayta yig'iladi.", exc_info=True)
        await asyncio.to_thread(
            _mix_commentary, silent_video, narration, movie_bed, music, mixed, None,
            original_audio_volume, bgm_volume,
        )
    mixed.replace(output)
    qa = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(output), "-vf", "blackdetect=d=0.08:pix_th=0.10,freezedetect=n=0.003:d=0.4", "-an", "-f", "null", "-"],
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    from reels.picture import parse_blackdetect
    blacks = parse_blackdetect(qa.stderr or "")
    freezes = re.findall(r"freeze_start:\s*([0-9.]+)", qa.stderr or "")
    (work / "render-qa.txt").write_text(
        f"black={len(blacks)} freeze={len(freezes)}",
        encoding="utf-8",
    )
    if blacks:
        log.warning("Yakuniy videoda qora kadrlar: %s", blacks[:6])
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
