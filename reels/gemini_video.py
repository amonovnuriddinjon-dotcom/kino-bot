"""Gemini File API orqali filmni ko'rish va sahna izohlarini olish."""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from pathlib import Path

from reels.llm import gemini_generate_with_fallback, parse_model_list
from reels.story_part import chunk_windows, cut_proxy_chunk
from reels.transcribe import (
    DEFAULT_GEMINI_MODEL,
    GEMINI_API_BASE,
    GeminiTranscriptionError,
    _GEMINI_MAX_ATTEMPTS,
    _GEMINI_RETRY_STATUSES,
    _retry_delay,
)

log = logging.getLogger("reels.gemini_video")

UPLOAD_URL = "https://generativelanguage.googleapis.com/upload/v1beta/files"
POLL_SECONDS = 2.0
POLL_ATTEMPTS = 60
CHUNK_PAUSE_SECONDS = 2.0

_NOTES_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "scenes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "start": {"type": "NUMBER"},
                    "end": {"type": "NUMBER"},
                    "what": {"type": "STRING"},
                    "who": {"type": "STRING"},
                    "emotion": {"type": "STRING"},
                    "dialogue": {"type": "STRING"},
                    "visual_quality": {"type": "NUMBER"},
                    "is_spoiler_late_plot": {"type": "BOOLEAN"},
                },
                "required": ["start", "end", "what"],
            },
        },
    },
    "required": ["scenes"],
}

_STORY_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title_hint": {"type": "STRING"},
        "story": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "text": {"type": "STRING"},
                    "shots": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "start": {"type": "NUMBER"},
                                "end": {"type": "NUMBER"},
                            },
                            "required": ["start", "end"],
                        },
                    },
                },
                "required": ["text", "shots"],
            },
        },
    },
    "required": ["story"],
}


def _http_json(request: urllib.request.Request, timeout: int = 120) -> tuple[dict, object]:
    last_error = ""
    for attempt in range(_GEMINI_MAX_ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8") or "{}")
                return payload, response.headers
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            last_error = f"HTTP {exc.code}: {detail}"
            if exc.code in _GEMINI_RETRY_STATUSES and attempt < _GEMINI_MAX_ATTEMPTS - 1:
                delay = _retry_delay(exc.headers, attempt)
                log.warning("Gemini File API %s qaytardi; %.1f soniyadan keyin qayta uriniladi.", exc.code, delay)
                time.sleep(delay)
                continue
            raise GeminiTranscriptionError(f"Gemini File API bajarilmadi ({last_error})") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as exc:
            last_error = type(exc).__name__
            if attempt < _GEMINI_MAX_ATTEMPTS - 1:
                time.sleep(_retry_delay(None, attempt))
                continue
            raise GeminiTranscriptionError(f"Gemini File API bilan aloqa bo'lmadi ({last_error})") from None
    raise GeminiTranscriptionError(f"Gemini File API bajarilmadi ({last_error})")


def upload_gemini_file(path: Path, api_key: str, mime_type: str = "video/mp4") -> dict:
    size = path.stat().st_size
    start = urllib.request.Request(
        UPLOAD_URL,
        data=json.dumps({"file": {"display_name": path.name}}).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(size),
            "X-Goog-Upload-Header-Content-Type": mime_type,
        },
    )
    last_error = ""
    upload_url = ""
    for attempt in range(_GEMINI_MAX_ATTEMPTS):
        try:
            with urllib.request.urlopen(start, timeout=60) as response:
                upload_url = response.headers.get("X-Goog-Upload-URL") or ""
            break
        except urllib.error.HTTPError as exc:
            last_error = f"HTTP {exc.code}"
            if exc.code in _GEMINI_RETRY_STATUSES and attempt < _GEMINI_MAX_ATTEMPTS - 1:
                time.sleep(_retry_delay(exc.headers, attempt))
                continue
            raise GeminiTranscriptionError(f"Gemini yuklash boshlanmadi ({last_error})") from None
    if not upload_url:
        raise GeminiTranscriptionError("Gemini yuklash manzili qaytmadi.")
    with path.open("rb") as handle:
        body = handle.read()
    finish = urllib.request.Request(
        upload_url,
        data=body,
        method="POST",
        headers={
            "Content-Length": str(size),
            "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize",
        },
    )
    payload, _headers = _http_json(finish, timeout=300)
    file_info = payload.get("file") if isinstance(payload.get("file"), dict) else payload
    if not file_info.get("name") and not file_info.get("uri"):
        raise GeminiTranscriptionError("Gemini yuklangan fayl ma'lumotini qaytarmadi.")
    return file_info


def wait_for_gemini_file(file_info: dict, api_key: str) -> dict:
    name = str(file_info.get("name") or "")
    if not name:
        uri = str(file_info.get("uri") or "")
        name = uri.rsplit("/v1beta/", 1)[-1] if "/v1beta/" in uri else uri
    if name.startswith("https://"):
        name = name.split("/v1beta/", 1)[-1]
    for _attempt in range(POLL_ATTEMPTS):
        request = urllib.request.Request(
            f"{GEMINI_API_BASE}/{name}",
            method="GET",
            headers={"x-goog-api-key": api_key},
        )
        payload, _headers = _http_json(request, timeout=60)
        state = str(payload.get("state") or "").upper()
        if state == "ACTIVE":
            return payload
        if state == "FAILED":
            raise GeminiTranscriptionError("Gemini video faylini qayta ishlay olmadi.")
        time.sleep(POLL_SECONDS)
    raise GeminiTranscriptionError("Gemini video fayli ACTIVE holatiga o'tmadi.")


def delete_gemini_file(file_info: dict, api_key: str) -> None:
    name = str(file_info.get("name") or "")
    if not name:
        return
    request = urllib.request.Request(
        f"{GEMINI_API_BASE}/{name}",
        method="DELETE",
        headers={"x-goog-api-key": api_key},
    )
    try:
        urllib.request.urlopen(request, timeout=30).read()
    except Exception:
        log.warning("Gemini vaqtinchalik video fayli o'chirilmadi: %s", name)


def _models(model: str, fallbacks: str = "") -> list[str]:
    return parse_model_list(model or DEFAULT_GEMINI_MODEL, fallbacks)


def _generate(body: dict, api_key: str, model: str, fallbacks: str = "") -> dict:
    try:
        return gemini_generate_with_fallback(body, api_key, _models(model, fallbacks))
    except RuntimeError as exc:
        if "mediaResolution" in str(exc) or "MEDIA_RESOLUTION" in str(exc):
            body = json.loads(json.dumps(body))
            body.get("generationConfig", {}).pop("mediaResolution", None)
            log.warning("Gemini mediaResolution qabul qilinmadi; usiz qayta uriniladi.")
            return gemini_generate_with_fallback(body, api_key, _models(model, fallbacks))
        raise GeminiTranscriptionError(str(exc)) from None


def _response_json(response: dict) -> dict | list:
    candidates = response.get("candidates") or []
    if not candidates:
        reason = (response.get("promptFeedback") or {}).get("blockReason", "javob bo'sh")
        raise ValueError(f"Gemini javob qaytarmadi ({reason}).")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    content = "".join(str(part.get("text", "")) for part in parts if not part.get("thought")).strip()
    if content.startswith("```"):
        content = content.strip("`")
        if content.lower().startswith("json"):
            content = content[4:]
        content = content.strip()
    return json.loads(content)


def parse_chunk_notes(response: dict, chunk_start: float, chunk_end: float) -> list[dict]:
    data = response if isinstance(response, dict) and ("scenes" in response or "notes" in response) else _response_json(response)
    raw = []
    if isinstance(data, dict):
        raw = data.get("scenes") or data.get("notes") or []
    elif isinstance(data, list):
        raw = data
    notes = []
    chunk_len = max(0.2, chunk_end - chunk_start)
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict):
            continue
        try:
            start = float(entry.get("start", entry.get("boshi", 0.0)))
            end = float(entry.get("end", entry.get("oxiri", start + 4.0)))
        except (TypeError, ValueError):
            continue
        # Gemini ko'pincha bo'lak ichidagi nisbiy vaqtni qaytaradi.
        if end <= chunk_len + 2.0 and start < chunk_len + 2.0:
            start += chunk_start
            end += chunk_start
        start = max(chunk_start, min(start, chunk_end))
        end = max(chunk_start, min(end, chunk_end))
        if end <= start:
            end = min(chunk_end, start + 3.0)
        if end <= start:
            continue
        try:
            quality = float(entry.get("visual_quality", entry.get("quality", 6)))
        except (TypeError, ValueError):
            quality = 6.0
        notes.append({
            "id": index + 1,
            "start": round(start, 3),
            "end": round(end, 3),
            "what": str(entry.get("what") or entry.get("description") or "").strip(),
            "who": str(entry.get("who") or "").strip(),
            "emotion": str(entry.get("emotion") or "").strip(),
            "dialogue": str(entry.get("dialogue") or entry.get("dialogue_gist") or "").strip(),
            "visual_quality": max(1.0, min(10.0, quality)),
            "is_spoiler_late_plot": bool(entry.get("is_spoiler_late_plot") or entry.get("spoiler")),
            "description": str(entry.get("what") or entry.get("description") or "").strip(),
            "excitement": max(1.0, min(10.0, quality)),
        })
    return notes


def _chunk_prompt(chunk_start: float, chunk_end: float) -> str:
    return (
        "Videoni va ovozni ko'rib chiq. Bu butun filmning bir bo'lagi. "
        "Muhim sahnalarni JSON qilib yoz. Vaqtlar SHU BO'LAK boshidan soniyada bo'lsin. "
        "Har sahna: start, end, what (nima bo'ladi), who, emotion, dialogue (qisqa mazmun), "
        "visual_quality 1-10, is_spoiler_late_plot (film oxiridagi sir bo'lsa true). "
        "Qora kadr, titr, logotip, reklama yoki suv belgisini past visual_quality bilan belgilang. "
        f"Bo'lak film ichida {chunk_start:.1f}-{chunk_end:.1f} soniya. "
        "Faqat JSON qaytar."
    )


def watch_video_chunk(
    chunk: Path,
    api_key: str,
    model: str,
    chunk_start: float,
    chunk_end: float,
    fallbacks: str = "",
) -> list[dict]:
    uploaded = upload_gemini_file(chunk, api_key)
    try:
        active = wait_for_gemini_file(uploaded, api_key)
        file_uri = active.get("uri") or uploaded.get("uri")
        mime = active.get("mimeType") or "video/mp4"
        body = {
            "contents": [{
                "role": "user",
                "parts": [
                    {"file_data": {"mime_type": mime, "file_uri": file_uri}, "videoMetadata": {"fps": 1}},
                    {"text": _chunk_prompt(chunk_start, chunk_end)},
                ],
            }],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "responseSchema": _NOTES_SCHEMA,
                "mediaResolution": "MEDIA_RESOLUTION_LOW",
            },
        }
        response = _generate(body, api_key, model, fallbacks)
        notes = parse_chunk_notes(response, chunk_start, chunk_end)
        if not notes:
            raise ValueError("Gemini sahna izohini qaytarmadi.")
        return notes
    finally:
        delete_gemini_file(uploaded, api_key)


def watch_whole_movie(
    proxy: Path,
    work: Path,
    api_key: str,
    model: str,
    duration: float,
    fallbacks: str = "",
    chunk_seconds: float = 12 * 60,
) -> list[dict]:
    notes: list[dict] = []
    windows = chunk_windows(duration, chunk_seconds)
    log.info("Butun film %s ta bo'lakda ko'riladi.", len(windows))
    for index, (start, end) in enumerate(windows, 1):
        chunk = work / f"whole-chunk-{index:02d}.mp4"
        try:
            cut_proxy_chunk(proxy, chunk, start, end)
            piece = watch_video_chunk(chunk, api_key, model, start, end, fallbacks)
            notes.extend(piece)
            log.info("Bo'lak %s/%s izohlari olindi: %s ta sahna", index, len(windows), len(piece))
        finally:
            chunk.unlink(missing_ok=True)
        if index < len(windows):
            time.sleep(CHUNK_PAUSE_SECONDS)
    for index, note in enumerate(notes, 1):
        note["id"] = index
    if not notes:
        raise ValueError("Gemini butun film uchun sahna izohi qaytarmadi.")
    return notes


def _story_prompt(part_seconds: float, plot_context: str) -> str:
    return (
        "Videoni va ovozni diqqat bilan ko'rib chiq. Faqat shu birinchi qismni ayt: "
        "setup va birinchi konflikt. Butun filmni xulosa qilma. "
        "O'zbekcha, do'stona, uzluksiz hikoya yoz: qahramon kim, nima xohlaydi, nima buziladi. "
        "Ism yoki rol ishlat. Syujetni ayt, kadrlarni tasvirlama. "
        "Kiyim rangi, 'ekranda', 'kadrda', 'ko'rinmoqda' taqiqlanadi. "
        "Birinchi gap voqea ichidan boshlansin. Gaplar sabab-oqibat bilan bog'lansin. "
        "Qism oxiridagi eng tarang joyda cliffhanger bilan to'xta. "
        "90–230 so'z, 8–20 gap. Har gapga shu gapni ko'rsatadigan 1–2 ta shot ber. "
        "Shotlar 3–7 soniya, aniq start/end shu qism ichida bo'lsin. Tez kesma qilma. "
        f"Qism davomiyligi: {part_seconds:.2f} soniya. "
        f"Admin syujet izohi: {plot_context[:2000]}. "
        "Faqat JSON qaytar."
    )


def watch_story_part(
    proxy: Path,
    api_key: str,
    model: str,
    part_seconds: float,
    plot_context: str = "",
    fallbacks: str = "",
) -> dict:
    uploaded = upload_gemini_file(proxy, api_key)
    try:
        active = wait_for_gemini_file(uploaded, api_key)
        file_uri = active.get("uri") or uploaded.get("uri")
        mime = active.get("mimeType") or "video/mp4"
        body = {
            "contents": [{
                "role": "user",
                "parts": [
                    {
                        "file_data": {"mime_type": mime, "file_uri": file_uri},
                        "videoMetadata": {"fps": 1},
                    },
                    {"text": _story_prompt(part_seconds, plot_context)},
                ],
            }],
            "generationConfig": {
                "temperature": 0.3,
                "responseMimeType": "application/json",
                "responseSchema": _STORY_SCHEMA,
                "mediaResolution": "MEDIA_RESOLUTION_LOW",
            },
        }
        return _generate(body, api_key, model, fallbacks)
    finally:
        delete_gemini_file(uploaded, api_key)
