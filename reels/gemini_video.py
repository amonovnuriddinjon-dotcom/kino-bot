"""Gemini File API orqali filmning birinchi qismini ko'rib, sharh yozish."""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from pathlib import Path

from reels.transcribe import (
    DEFAULT_GEMINI_MODEL,
    GEMINI_API_BASE,
    GeminiTranscriptionError,
    _GEMINI_MAX_ATTEMPTS,
    _GEMINI_RETRY_STATUSES,
    _gemini_request,
    _retry_delay,
)

log = logging.getLogger("reels.gemini_video")

UPLOAD_URL = "https://generativelanguage.googleapis.com/upload/v1beta/files"
POLL_SECONDS = 2.0
POLL_ATTEMPTS = 60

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
                log.warning("Gemini File API %s qaytardi; %.0f soniyadan keyin qayta uriniladi.", exc.code, delay)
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
    body = path.read_bytes()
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


def _story_prompt(part_seconds: float, plot_context: str) -> str:
    return (
        "Videoni va ovozni diqqat bilan ko'rib chiq. Faqat shu birinchi qismni ayt: "
        "setup va birinchi konflikt. Butun filmni xulosa qilma. "
        "O'zbekcha, do'stona, uzluksiz hikoya yoz: qahramon kim, nima xohlaydi, nima buziladi. "
        "Ism yoki rol ishlat. Syujetni ayt, kadrlarni tasvirlama. "
        "Kiyim rangi, 'ekranda', 'kadrda', 'ko'rinmoqda' taqiqlanadi. "
        "Birinchi gap voqea ichidan boshlansin. Gaplar sabab-oqibat bilan bog'lansin. "
        "Qism oxiridagi eng tarang joyda cliffhanger bilan to'xta. "
        "150–210 so'z, 8–20 gap. Har gapga shu gapni ko'rsatadigan 1–2 ta shot ber. "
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
        try:
            return _gemini_request(body, api_key, model or DEFAULT_GEMINI_MODEL)
        except GeminiTranscriptionError as exc:
            if "mediaResolution" not in str(exc) and "MEDIA_RESOLUTION" not in str(exc):
                # Ba'zi modellarda mediaResolution rad etilishi mumkin; bir marta usiz uriniladi.
                body["generationConfig"].pop("mediaResolution", None)
                log.warning("Gemini mediaResolution qabul qilinmadi; usiz qayta uriniladi.")
                return _gemini_request(body, api_key, model or DEFAULT_GEMINI_MODEL)
            raise
    finally:
        delete_gemini_file(uploaded, api_key)
