"""Sharh gapiga mos tezkor kadrlar tanlash."""
from __future__ import annotations

import re

MIN_SHOT = 1.2
MAX_SHOT = 3.0
HARD_MAX_SHOT = 3.5
MIN_SHOTS = 2
MAX_SHOTS = 4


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
    take = min(HARD_MAX_SHOT, max(MIN_SHOT, min(length, available if available > 0 else length)))
    mid = start + available / 2.0
    left = max(start, mid - take / 2.0)
    right = min(end, left + take)
    if right - left < MIN_SHOT:
        right = min(end, left + MIN_SHOT)
    return round(left, 3), round(right, 3)


def requested_scene_ids(item: dict) -> list[int]:
    raw = item.get("sahnalar") or item.get("shots") or item.get("scenes") or []
    ids = []
    if not isinstance(raw, list):
        return ids
    for entry in raw:
        if isinstance(entry, dict):
            value = entry.get("id", entry.get("scene_id"))
        else:
            value = entry
        try:
            ids.append(int(value))
        except (TypeError, ValueError):
            continue
    return ids


def score_scene(sentence: str, scene: dict) -> float:
    description = str(scene.get("description", ""))
    overlap = len(_tokens(sentence) & _tokens(description))
    try:
        excitement = float(scene.get("excitement", 5))
    except (TypeError, ValueError):
        excitement = 5.0
    return overlap * 3.0 + excitement


def pick_shots_for_segment(
    item: dict,
    scenes: list[dict],
    used: set[int],
    voice_duration: float,
) -> list[dict]:
    sentence = str(item.get("matn", ""))
    target = max(voice_duration, MIN_SHOT * MIN_SHOTS)
    shot_count = MIN_SHOTS if target < 4.5 else min(MAX_SHOTS, max(MIN_SHOTS, int(round(target / 2.2))))
    while shot_count < MAX_SHOTS and target / shot_count > HARD_MAX_SHOT:
        shot_count += 1
    shot_len = min(HARD_MAX_SHOT, max(MIN_SHOT, min(MAX_SHOT, target / shot_count)))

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
        chosen = [(-1, {"start": start, "end": end, "description": sentence})]

    chosen.sort(key=lambda row: float(row[1].get("start", 0.0)))
    shots = []
    for sid, scene in chosen:
        start, end = _scene_window(scene, shot_len)
        if end - start > HARD_MAX_SHOT:
            end = start + HARD_MAX_SHOT
        shots.append({"id": sid, "boshi": start, "oxiri": round(end, 3)})
        if sid >= 0:
            used.add(sid)
    while shots and target / len(shots) > HARD_MAX_SHOT and len(shots) < MAX_SHOTS:
        last = shots[-1]
        span = max(MIN_SHOT, (last["oxiri"] - last["boshi"]) / 2.0)
        mid = last["boshi"] + span
        shots[-1] = {**last, "oxiri": round(mid, 3)}
        shots.append({"id": last["id"], "boshi": round(mid, 3), "oxiri": round(min(last["oxiri"] + span, mid + HARD_MAX_SHOT), 3)})
    return shots
