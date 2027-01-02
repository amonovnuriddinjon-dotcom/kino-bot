"""Sharh ovozi: Gemini TTS (asosiy) yoki Edge TTS Sardor (zaxira)."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import subprocess
import time
import wave
from pathlib import Path

import edge_tts

from reels.llm import RETRY_STATUSES, backoff_seconds, parse_model_list

log = logging.getLogger("reels.tts")

VOICE = "uz-UZ-SardorNeural"
DEFAULT_RATE = "+8%"
DEFAULT_PITCH = "+2Hz"
DEFAULT_GEMINI_TTS_MODEL = "gemini-3.8-flash-tts"
DEFAULT_GEMINI_TTS_FALLBACK = "gemini-3.8-flash-lite-tts"
DEFAULT_GEMINI_TTS_VOICE = "Charon"
GEMINI_PCM_RATE = 24000
STYLE_PROMPT = (
    "O'zbek tilida, kino treyleri sharhlovchisidek o'qi. Umumiy temp tez va jonli bo'lsin. "
    "Suspense joyida ovozni biroz pasaytir va sekinlashtir, hissiyotni oshir. "
    "Oxirgi cliffhanger savolidan oldin qisqa pauza qil. So'zlarni aniq ayt:"
)


def _ticks_to_seconds(value) -> float:
    try:
        return float(value) / 10_000_000
    except (TypeError, ValueError):
        return 0.0


async def synthesize_commentary(
    text: str,
    output: Path,
    rate: str = DEFAULT_RATE,
    pitch: str = DEFAULT_PITCH,
    boundaries_path: Path | None = None,
) -> Path:
    cleaned = " ".join(str(text).split())
    if not cleaned:
        raise ValueError("Ovozga aylantirish uchun sharh matni bo'sh.")
    output.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(
        cleaned, VOICE, rate=rate, pitch=pitch, boundary="WordBoundary",
    )
    audio = bytearray()
    boundaries = []
    async for chunk in communicate.stream():
        kind = chunk.get("type")
        if kind == "audio":
            audio.extend(chunk.get("data") or b"")
        elif kind in {"WordBoundary", "SentenceBoundary"}:
            start = _ticks_to_seconds(chunk.get("offset", 0))
            duration = _ticks_to_seconds(chunk.get("duration", 0))
            word = str(chunk.get("text", "")).strip()
            if word:
                boundaries.append({"text": word, "start": start, "end": start + max(duration, 0.08)})
    output.write_bytes(bytes(audio))
    if boundaries_path is not None:
        boundaries_path.write_text(json.dumps(boundaries, ensure_ascii=False), encoding="utf-8")
    if not output.exists() or output.stat().st_size < 1024:
        raise RuntimeError("Edge TTS audio faylini yaratmadi yoki fayl bo'sh.")
    return output


def synthesize_commentary_sync(text: str, output: Path) -> Path:
    return asyncio.run(synthesize_commentary(text, output))


def pcm_to_wav(pcm: bytes, output: Path, sample_rate: int = GEMINI_PCM_RATE) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    if pcm[:4] == b"RIFF":
        output.write_bytes(pcm)
        return output
    with wave.open(str(output), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm)
    if not output.exists() or output.stat().st_size < 64:
        raise RuntimeError("PCM audio WAV ga o'girilmadi.")
    return output


def choose_tts_engine(requested: str, gemini_key: str) -> str:
    engine = (requested or "gemini").strip().lower()
    if engine == "edge":
        return "edge"
    if engine == "gemini" and gemini_key:
        return "gemini"
    return "edge"


def _normalize_token(text: str) -> str:
    return re.sub(r"[^\wʻʼ''`]+", "", str(text or "").lower())


def proportional_word_timings(text: str, duration: float, spans: list[tuple[float, float]] | None = None) -> list[dict]:
    words = [word for word in str(text or "").split() if word]
    if not words or duration <= 0:
        return []
    if spans and len(spans) >= 1:
        sentences = [part.strip() for part in re.split(r"(?<=[.!?…])\s+", text.strip()) if part.strip()]
        if len(sentences) == len(spans):
            timed = []
            for sentence, (start, end) in zip(sentences, spans):
                timed.extend(_spread_words(sentence.split(), start, max(end, start + 0.12)))
            if timed:
                return timed
    return _spread_words(words, 0.0, duration)


def _spread_words(words: list[str], start: float, end: float) -> list[dict]:
    if not words:
        return []
    weights = [max(1, len(word)) for word in words]
    total = sum(weights)
    cursor = start
    span = max(0.12, end - start)
    out = []
    for word, weight in zip(words, weights):
        piece = span * weight / total
        out.append({"text": word, "start": round(cursor, 3), "end": round(cursor + piece, 3)})
        cursor += piece
    if out:
        out[-1]["end"] = round(end, 3)
    return out


def align_script_words(script: str, whisper_words: list[dict], duration: float) -> list[dict]:
    script_words = [word for word in str(script or "").split() if word]
    if not script_words:
        return []
    if not whisper_words:
        return proportional_word_timings(script, duration)
    aligned: list[dict] = []
    cursor = 0
    for word in script_words:
        target = _normalize_token(word)
        match = None
        for index in range(cursor, min(len(whisper_words), cursor + 8)):
            heard = _normalize_token(whisper_words[index].get("text", ""))
            if heard and (heard == target or target in heard or heard in target):
                match = index
                break
        if match is None:
            aligned.append({"text": word, "start": None, "end": None})
            continue
        item = whisper_words[match]
        aligned.append({
            "text": word,
            "start": float(item.get("start", 0.0)),
            "end": float(item.get("end", item.get("start", 0.0) + 0.12)),
        })
        cursor = match + 1
    known = [item for item in aligned if item["start"] is not None]
    if not known:
        return proportional_word_timings(script, duration)
    for index, item in enumerate(aligned):
        if item["start"] is not None:
            continue
        prev_end = 0.0
        for left in range(index - 1, -1, -1):
            if aligned[left]["start"] is not None:
                prev_end = float(aligned[left]["end"])
                break
        next_start = duration
        for right in range(index + 1, len(aligned)):
            if aligned[right]["start"] is not None:
                next_start = float(aligned[right]["start"])
                break
        item["start"] = round(prev_end, 3)
        item["end"] = round(max(prev_end + 0.08, next_start), 3)
    return aligned


def detect_silence_spans(audio: Path, duration: float) -> list[tuple[float, float]]:
    command = [
        "ffmpeg", "-i", str(audio),
        "-af", "silencedetect=noise=-35dB:d=0.22",
        "-f", "null", "-",
    ]
    result = subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    starts = [float(value) for value in re.findall(r"silence_start:\s*([0-9.]+)", result.stderr or "")]
    ends = [float(value) for value in re.findall(r"silence_end:\s*([0-9.]+)", result.stderr or "")]
    cuts = [0.0]
    for start, end in zip(starts, ends):
        cuts.append(round((start + end) / 2.0, 3))
    cuts.append(duration)
    spans = []
    for left, right in zip(cuts, cuts[1:]):
        if right - left >= 0.2:
            spans.append((left, right))
    return spans or [(0.0, duration)]


def groq_word_timings(audio: Path, api_key: str) -> list[dict]:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1", max_retries=3)
    with audio.open("rb") as handle:
        result = client.audio.transcriptions.create(
            model="whisper-large-v3",
            file=handle,
            response_format="verbose_json",
            timestamp_granularities=["word"],
        )
    words = []
    raw_words = getattr(result, "words", None) or []
    for item in raw_words:
        text = item.get("word") if isinstance(item, dict) else getattr(item, "word", "")
        start = item.get("start") if isinstance(item, dict) else getattr(item, "start", 0.0)
        end = item.get("end") if isinstance(item, dict) else getattr(item, "end", 0.0)
        if text:
            words.append({"text": str(text).strip(), "start": float(start), "end": float(end)})
    return words


def timings_for_audio(audio: Path, script: str, duration: float, groq_key: str = "") -> list[dict]:
    if groq_key:
        try:
            whisper_words = groq_word_timings(audio, groq_key)
            aligned = align_script_words(script, whisper_words, duration)
            if aligned:
                return aligned
        except Exception as exc:
            log.warning("Groq so'z vaqtlari olinmadi: %s", exc)
    spans = detect_silence_spans(audio, duration)
    sentences = [part.strip() for part in re.split(r"(?<=[.!?…])\s+", script.strip()) if part.strip()]
    if len(spans) != len(sentences):
        spans = None
    return proportional_word_timings(script, duration, spans)


def _extract_audio_bytes(response) -> bytes:
    candidates = getattr(response, "candidates", None) or []
    if not candidates and isinstance(response, dict):
        candidates = response.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini TTS audio qaytarmadi.")
    content = candidates[0].content if hasattr(candidates[0], "content") else candidates[0].get("content")
    parts = content.parts if hasattr(content, "parts") else (content or {}).get("parts") or []
    for part in parts:
        inline = getattr(part, "inline_data", None) or getattr(part, "inlineData", None)
        if inline is None and isinstance(part, dict):
            inline = part.get("inlineData") or part.get("inline_data")
        if not inline:
            continue
        data = getattr(inline, "data", None) if not isinstance(inline, dict) else inline.get("data")
        if isinstance(data, str):
            return base64.b64decode(data)
        if isinstance(data, (bytes, bytearray)):
            return bytes(data)
    raise RuntimeError("Gemini TTS javobida audio yo'q.")


def _retryable(exc: Exception) -> bool:
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None) or getattr(exc, "status", None)
    if status in RETRY_STATUSES:
        return True
    message = str(exc).lower()
    return any(token in message for token in ("429", "500", "502", "503", "504", "timeout", "unavailable"))


def synthesize_gemini_tts(
    text: str,
    output: Path,
    api_key: str,
    model: str = DEFAULT_GEMINI_TTS_MODEL,
    fallback_model: str = DEFAULT_GEMINI_TTS_FALLBACK,
    voice: str = DEFAULT_GEMINI_TTS_VOICE,
) -> Path:
    cleaned = " ".join(str(text).split())
    if not cleaned:
        raise ValueError("Ovozga aylantirish uchun sharh matni bo'sh.")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY yo'q.")
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    prompt = f"{STYLE_PROMPT} {cleaned}"
    last_error: Exception | None = None
    for current_model in parse_model_list(model or DEFAULT_GEMINI_TTS_MODEL, fallback_model):
        for attempt in range(5):
            try:
                response = client.models.generate_content(
                    model=current_model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_modalities=["AUDIO"],
                        speech_config=types.SpeechConfig(
                            voice_config=types.VoiceConfig(
                                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                    voice_name=voice or DEFAULT_GEMINI_TTS_VOICE,
                                )
                            )
                        ),
                    ),
                )
                pcm_to_wav(_extract_audio_bytes(response), output)
                return output
            except Exception as exc:
                last_error = exc
                if _retryable(exc) and attempt < 4:
                    delay = backoff_seconds(attempt)
                    log.warning("Gemini TTS %s xatosi; %.1f s kutib qayta uriniladi.", current_model, delay)
                    time.sleep(delay)
                    continue
                log.warning("Gemini TTS modeli %s ishlamadi: %s", current_model, exc)
                break
    raise RuntimeError(f"Gemini TTS ishlamadi: {last_error}")


async def synthesize_gemini_tts_async(*args, **kwargs) -> Path:
    return await asyncio.to_thread(synthesize_gemini_tts, *args, **kwargs)
