"""Sharh gapiga mos tabiiy uzunlikdagi kadrlar tanlash."""
from __future__ import annotations

import re

MIN_SHOT = 3.0
MAX_SHOT = 7.0
HARD_MAX_SHOT = 7.0
MIN_SHOTS = 1
MAX_SHOTS = 2


def _tokens(text: str) -> set[str]:
    return {token for token in re.findall(r"[0-9A-Za-zÀ-ÿʻʼ''`oOgG']+", text.lower()) if len(token) > 2}


def scene_id(scene: dict, fallback: int) -> int:
    try:
        return int(scene.get("id", fallback))
    except (TypeError, ValueError):
        return fallback


def _scene_window(scene: dict, length: float) -> tuple[float, float]:
    start = float(scene.get("start", scene.get("boshi", 0.0)))
    end = float(scene.get("end", scene.get("oxiri", start + length)))
    if end <= start:
        end = start + length
    available = end - start
    take = min(MAX_SHOT, max(MIN_SHOT, min(length, available if available > 0 else length)))
    mid = start + available / 2.0
    left = max(start, mid - take / 2.0)
    right = min(end, left + take)
    if right - left < MIN_SHOT:
        right = left + MIN_SHOT
    return round(left, 3), round(right, 3)


def requested_scene_ids(item: dict) -> list[int]:
    raw = item.get("sahnalar") or item.get("shots") or item.get("scenes") or []
    ids = []
    if not isinstance(raw, list):
        return ids
    for entry in raw:
        if isinstance(entry, dict) and ("start" in entry or "boshi" in entry) and "id" not in entry:
            continue
        if isinstance(entry, dict):
            value = entry.get("id", entry.get("scene_id"))
        else:
            value = entry
        try:
            ids.append(int(value))
        except (TypeError, ValueError):
            continue
    return ids


def explicit_shots(item: dict) -> list[dict]:
    raw = item.get("shots") or []
    shots = []
    if not isinstance(raw, list):
        return shots
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        try:
            start = float(entry.get("start", entry.get("boshi")))
            end = float(entry.get("end", entry.get("oxiri")))
        except (TypeError, ValueError):
            continue
        if end > start:
            shots.append({"id": entry.get("id", -1), "boshi": round(start, 3), "oxiri": round(end, 3)})
    return shots[:MAX_SHOTS]


def score_scene(sentence: str, scene: dict) -> float:
    description = str(scene.get("description", ""))
    overlap = len(_tokens(sentence) & _tokens(description))
    try:
        excitement = float(scene.get("excitement", 5))
    except (TypeError, ValueError):
        excitement = 5.0
    return overlap * 3.0 + excitement


def snap_time_to_cuts(value: float, cuts: list[float], prefer: str = "before") -> float:
    if not cuts:
        return value
    ordered = sorted(float(cut) for cut in cuts)
    if prefer == "before":
        earlier = [cut for cut in ordered if cut <= value + 0.05]
        return earlier[-1] if earlier else ordered[0]
    later = [cut for cut in ordered if cut >= value - 0.05]
    return later[0] if later else ordered[-1]


def snap_shots_to_cuts(shots: list[dict], cuts: list[float], part_seconds: float) -> list[dict]:
    snapped = []
    previous_end = 0.0
    for shot in shots:
        start = snap_time_to_cuts(float(shot.get("boshi", shot.get("start", 0.0))), cuts, "before")
        end = snap_time_to_cuts(float(shot.get("oxiri", shot.get("end", start + 5.0))), cuts, "after")
        start = max(previous_end, min(start, part_seconds))
        end = max(start, min(end, part_seconds))
        if end - start < MIN_SHOT:
            end = min(part_seconds, start + MIN_SHOT)
        if end - start > MAX_SHOT:
            end = start + MAX_SHOT
        if end <= start:
            continue
        snapped.append({
            "id": shot.get("id", -1),
            "boshi": round(start, 3),
            "oxiri": round(end, 3),
            "start": round(start, 3),
            "end": round(end, 3),
        })
        previous_end = end
    return snapped


def constrain_shot_plan(
    items: list[dict],
    part_seconds: float,
    tts_durations: list[float] | None = None,
) -> list[dict]:
    """Shotlar 3–7 s, birinchi qism ichida, ustma-ust tushmasin, TTS ni qoplasin."""
    used: list[tuple[float, float]] = []
    updated = []
    previous_end = 0.0
    for index, item in enumerate(items):
        raw = item.get("shots") or []
        shots = []
        for entry in raw[:MAX_SHOTS]:
            try:
                start = float(entry.get("start", entry.get("boshi")))
                end = float(entry.get("end", entry.get("oxiri")))
            except (TypeError, ValueError, AttributeError):
                continue
            start = max(0.0, min(start, part_seconds))
            end = max(0.0, min(end, part_seconds))
            if start < previous_end:
                start = previous_end
            if end - start < MIN_SHOT:
                end = min(part_seconds, start + MIN_SHOT)
            if end - start > MAX_SHOT:
                end = start + MAX_SHOT
            if end <= start:
                continue
            overlap = any(not (end <= left or start >= right) for left, right in used)
            if overlap:
                start = previous_end
                end = min(part_seconds, start + MIN_SHOT)
            if end <= start or end > part_seconds + 0.01:
                continue
            shots.append({"start": round(start, 3), "end": round(end, 3)})
            used.append((start, end))
            previous_end = end
        if not shots:
            start = min(max(0.0, previous_end), max(0.0, part_seconds - MIN_SHOT))
            end = min(part_seconds, start + 5.0)
            shots = [{"start": round(start, 3), "end": round(end, 3)}]
            used.append((start, end))
            previous_end = end
        needed = 0.0
        if tts_durations and index < len(tts_durations):
            needed = float(tts_durations[index])
        covered = sum(shot["end"] - shot["start"] for shot in shots)
        if needed > covered:
            extra = needed - covered
            last = shots[-1]
            new_end = min(part_seconds, last["end"] + extra)
            last["end"] = round(new_end, 3)
            if last["end"] - last["start"] < needed and len(shots) == 1:
                last["end"] = round(min(part_seconds, last["start"] + needed), 3)
            previous_end = last["end"]
        updated.append({
            **item,
            "shots": shots,
            "boshi": shots[0]["start"],
            "oxiri": shots[-1]["end"],
        })
    return updated


def fit_shots_to_voice(shots: list[dict], voice_duration: float, movie_duration: float | None = None) -> list[dict]:
    if not shots:
        return shots
    fitted = [dict(shot) for shot in shots]
    total = sum(max(0.0, float(shot["oxiri"]) - float(shot["boshi"])) for shot in fitted)
    if voice_duration > total:
        extra = voice_duration - total
        last = fitted[-1]
        new_end = float(last["oxiri"]) + extra
        if movie_duration is not None:
            new_end = min(movie_duration, new_end)
        last["oxiri"] = round(max(float(last["boshi"]) + 0.4, new_end), 3)
    return fitted


def pick_shots_for_segment(
    item: dict,
    scenes: list[dict],
    used: set[int],
    voice_duration: float,
) -> list[dict]:
    ready = explicit_shots(item)
    if ready:
        return ready
    sentence = str(item.get("matn", ""))
    target = max(voice_duration, MIN_SHOT)
    shot_count = 1 if target <= MAX_SHOT else 2
    shot_len = min(MAX_SHOT, max(MIN_SHOT, target / shot_count))

    indexed = []
    for index, scene in enumerate(scenes or []):
        indexed.append((scene_id(scene, index), scene))
    by_id = {sid: scene for sid, scene in indexed}

    chosen: list[tuple[int, dict]] = []
    for sid in requested_scene_ids(item):
        if sid in used or sid not in by_id:
            continue
        chosen.append((sid, by_id[sid]))
        if len(chosen) >= shot_count:
            break

    if len(chosen) < shot_count:
        ranked = sorted(
            ((score_scene(sentence, scene), sid, scene) for sid, scene in indexed if sid not in used and sid not in {c[0] for c in chosen}),
            key=lambda row: (-row[0], float(row[2].get("start", 0.0))),
        )
        for _score, sid, scene in ranked:
            chosen.append((sid, scene))
            if len(chosen) >= shot_count:
                break

    if not chosen:
        start = float(item.get("boshi", 0.0))
        end = float(item.get("oxiri", start + shot_len))
        chosen = [(-1, {"start": start, "end": max(end, start + shot_len), "description": sentence})]

    chosen.sort(key=lambda row: float(row[1].get("start", 0.0)))
    shots = []
    for sid, scene in chosen:
        start, end = _scene_window(scene, shot_len)
        shots.append({"id": sid, "boshi": start, "oxiri": round(end, 3)})
        if sid >= 0:
            used.add(sid)
    return shots
