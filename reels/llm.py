"""Gemini va DeepSeek uchun qayta urinish, jitter va zaxira model."""
from __future__ import annotations

import json
import logging
import random
import time
import urllib.error
import urllib.request

log = logging.getLogger("reels.llm")

GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 5
MIN_BACKOFF = 2.0
MAX_BACKOFF = 60.0


def parse_model_list(primary: str, fallbacks: str | list[str] | None = None) -> list[str]:
    names: list[str] = []
    raw = [primary]
    if isinstance(fallbacks, str):
        raw.extend(fallbacks.split(","))
    elif fallbacks:
        raw.extend(fallbacks)
    for item in raw:
        name = str(item or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def backoff_seconds(
    attempt: int,
    retry_after: str | float | None = None,
    rng: random.Random | None = None,
) -> float:
    if retry_after not in (None, ""):
        try:
            return min(max(float(retry_after), 1.0), MAX_BACKOFF)
        except (TypeError, ValueError):
            pass
    base = min(MIN_BACKOFF * (2 ** max(0, attempt)), MAX_BACKOFF)
    jitter_source = rng.random() if rng is not None else random.random()
    jitter = jitter_source * base * 0.25
    return min(base + jitter, MAX_BACKOFF)


def _header_retry_after(headers) -> str | None:
    if headers is None:
        return None
    try:
        return headers.get("Retry-After")
    except AttributeError:
        return None


def gemini_generate(body: dict, api_key: str, model: str, timeout: int = 300) -> dict:
    data = json.dumps(body).encode("utf-8")
    url = f"{GEMINI_API_BASE}/models/{model}:generateContent"
    last_error = ""
    for attempt in range(MAX_ATTEMPTS):
        request = urllib.request.Request(
            url, data=data, method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            last_error = f"HTTP {exc.code}: {detail}"
            if exc.code in RETRY_STATUSES and attempt < MAX_ATTEMPTS - 1:
                delay = backoff_seconds(attempt, _header_retry_after(exc.headers))
                log.warning("Gemini %s %s qaytardi; %.1f soniyadan keyin qayta uriniladi.", model, exc.code, delay)
                time.sleep(delay)
                continue
            raise RuntimeError(f"Gemini so'rovi bajarilmadi ({last_error})") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_error = type(exc).__name__
            if attempt < MAX_ATTEMPTS - 1:
                delay = backoff_seconds(attempt)
                log.warning("Gemini bilan aloqa uzildi (%s); %.1f soniyadan keyin qayta uriniladi.", last_error, delay)
                time.sleep(delay)
                continue
            raise RuntimeError(f"Gemini bilan aloqa bo'lmadi ({last_error})") from None
        except ValueError:
            raise RuntimeError("Gemini javobi JSON emas.") from None
    raise RuntimeError(f"Gemini so'rovi bajarilmadi ({last_error})")


def gemini_generate_with_fallback(
    body: dict,
    api_key: str,
    models: list[str],
    timeout: int = 300,
) -> dict:
    if not models:
        raise RuntimeError("Gemini modeli sozlanmagan.")
    last_error: Exception | None = None
    for index, model in enumerate(models):
        try:
            return gemini_generate(body, api_key, model, timeout=timeout)
        except RuntimeError as exc:
            last_error = exc
            retryable = any(token in str(exc) for token in ("HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504", "aloqa"))
            if index < len(models) - 1 and retryable:
                log.warning("Gemini modeli %s ishlamadi; zaxira modelga o'tiladi: %s", model, models[index + 1])
                continue
            raise
    raise last_error or RuntimeError("Gemini so'rovi bajarilmadi.")


def deepseek_json_with_retry(call, attempts: int = MAX_ATTEMPTS):
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            return call()
        except Exception as exc:
            last_error = exc
            message = str(exc).lower()
            retryable = any(token in message for token in ("429", "500", "502", "503", "504", "timeout", "temporar", "rate"))
            status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
            if status in RETRY_STATUSES:
                retryable = True
            if not retryable or attempt >= attempts - 1:
                raise
            delay = backoff_seconds(attempt)
            log.warning("DeepSeek vaqtincha xato (%s); %.1f soniyadan keyin qayta uriniladi.", type(exc).__name__, delay)
            time.sleep(delay)
    raise last_error or RuntimeError("DeepSeek so'rovi bajarilmadi.")
