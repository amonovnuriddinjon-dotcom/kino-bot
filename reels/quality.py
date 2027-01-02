"""Sharh sifati, egasi bahosi va o'rganilgan saboqlar."""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from reels.script import PROMPT_VERSION, _gemini_text_json
from reels.vision import extract_keyframe

log = logging.getLogger("reels.quality")

LESSONS_LIMIT = 15
EXAMPLE_LIMIT = 3
NOTES_CACHE_DIR = Path("storage") / "movie-notes"


def notes_cache_path(movie_id: int) -> Path:
    NOTES_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return NOTES_CACHE_DIR / f"{movie_id}.json"


def load_notes_file(movie_id: int) -> list[dict]:
    path = notes_cache_path(movie_id)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return data if isinstance(data, list) else []


def save_notes_file(movie_id: int, notes: list[dict]) -> None:
    notes_cache_path(movie_id).write_text(json.dumps(notes, ensure_ascii=False), encoding="utf-8")


def inject_lessons(prompt: str, lessons: str, good_examples: list[str], bad_examples: list[dict]) -> str:
    blocks = [prompt]
    if lessons:
        bullets = [line.strip() for line in lessons.splitlines() if line.strip()][:LESSONS_LIMIT]
        if bullets:
            blocks.append("Oldingi saboqlar:\n" + "\n".join(f"- {item.lstrip('- ').strip()}" for item in bullets))
    if good_examples:
        blocks.append("Yaxshi namunalar:\n" + "\n\n".join(good_examples[:EXAMPLE_LIMIT]))
    if bad_examples:
        lines = []
        for item in bad_examples[:EXAMPLE_LIMIT]:
            script = str(item.get("script") or "")[:500]
            notes = str(item.get("notes") or "")[:300]
            lines.append(f"Yomon namuna: {script}\nXato: {notes}")
        blocks.append("Quyidagi xatolardan qoch:\n" + "\n\n".join(lines))
    return "\n\n".join(blocks)


def apply_owner_feedback(record: dict, vote: str, comment: str = "") -> dict:
    updated = dict(record)
    updated["owner_vote"] = 1 if vote in {"good", "up", "1", 1} else -1
    updated["owner_comment"] = (comment or "").strip()[:1000]
    return updated


def pick_learning_examples(rows: list[dict], limit: int = EXAMPLE_LIMIT) -> tuple[list[str], list[dict]]:
    good = []
    bad = []
    ranked_good = sorted(
        rows,
        key=lambda row: (
            1 if row.get("owner_vote") == 1 else 0,
            float(row.get("score") or 0),
        ),
        reverse=True,
    )
    ranked_bad = sorted(
        rows,
        key=lambda row: (
            1 if row.get("owner_vote") == -1 else 0,
            -float(row.get("score") or 10),
        ),
        reverse=True,
    )
    for row in ranked_good:
        script = str(row.get("script") or "").strip()
        if not script:
            continue
        if row.get("owner_vote") == 1 or float(row.get("score") or 0) >= 8:
            good.append(script)
        if len(good) >= limit:
            break
    for row in ranked_bad:
        if row.get("owner_vote") == -1 or (row.get("score") is not None and float(row.get("score") or 0) <= 5):
            bad.append(row)
        if len(bad) >= limit:
            break
    return good, bad


def regenerate_lessons_text(previous: str, rows: list[dict], api_key: str, model: str, fallbacks: str = "") -> str:
    if not api_key or not rows:
        return previous
    compact = []
    for row in rows[:12]:
        compact.append({
            "score": row.get("score"),
            "vote": row.get("owner_vote"),
            "notes": str(row.get("notes") or "")[:240],
            "comment": str(row.get("owner_comment") or "")[:160],
        })
    try:
        data = _gemini_text_json(
            "Quyidagi Reels baholaridan ko'pi bilan 15 ta qisqa saboq yoz. "
            "Agar izohda sharh ma'nosiz yoki faqat kadr tasviri deyilgan bo'lsa, "
            "keyingi matn premise, konflikt va sabab-oqibatni aytsin. "
            "Har qator bitta saboq bo'lsin. Faqat JSON: {\"lessons\":[\"...\"]}. "
            f"Oldingi saboqlar: {previous[:1500]}. Baholar: {json.dumps(compact, ensure_ascii=False)}",
            api_key, model, fallbacks,
        )
        lessons = data.get("lessons") or []
        bullets = [str(item).strip() for item in lessons if str(item).strip()][:LESSONS_LIMIT]
        return "\n".join(f"- {item.lstrip('- ').strip()}" for item in bullets) or previous
    except Exception as exc:
        log.warning("Saboqlar yangilanmadi: %s", exc)
        return previous


def rate_rendered_reel(
    video: Path,
    script: str,
    work: Path,
    api_key: str,
    model: str,
    fallbacks: str = "",
    duration: float = 0.0,
) -> dict:
    if not api_key:
        return {"score": None, "notes": "Gemini yo'q; yakuniy baho berilmadi."}
    stamps = [1.0]
    if duration > 8:
        stamps = [1.0, duration * 0.35, duration * 0.7, max(1.0, duration - 1.5)]
    parts: list[dict] = [{
        "text": (
            "Bu o'zbekcha sharhli Reels. Kadrlar va matnga qarab 1-10 bahola, muammolarni yoz. "
            "Faqat JSON: {\"score\":8,\"notes\":\"...\"}. Matn: " + script[:2000]
        )
    }]
    frames_dir = work / "qa-frames"
    for index, stamp in enumerate(stamps):
        try:
            frame = extract_keyframe(video, stamp, frames_dir / f"qa-{index}.jpg")
            import base64
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(frame.read_bytes()).decode("ascii")}})
        except Exception:
            continue
    try:
        from reels.llm import gemini_generate_with_fallback, parse_model_list
        from reels.script import _gemini_response_json
        body = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
        }
        response = gemini_generate_with_fallback(body, api_key, parse_model_list(model, fallbacks))
        data = _gemini_response_json(response)
        score = float(data.get("score", 0))
        notes = str(data.get("notes") or data.get("critique") or "")
        return {"score": max(1.0, min(10.0, score)), "notes": notes[:2000]}
    except Exception as exc:
        log.warning("Yakuniy QA ishlamadi: %s", exc)
        return {"score": None, "notes": f"QA ishlamadi: {exc}"}


def quality_payload(
    job_id: int,
    movie_id: int,
    score: float | None,
    notes: str,
    script: str,
    pipeline: str,
) -> dict:
    return {
        "job_id": job_id,
        "movie_id": movie_id,
        "score": score,
        "notes": notes,
        "prompt_version": PROMPT_VERSION,
        "script": script,
        "pipeline": pipeline,
        "created_at": datetime.now(timezone.utc),
    }
