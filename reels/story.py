"""Syujetga asoslangan sharh: tahlil JSON, 3 nomzod va tanlash."""
from __future__ import annotations

import json
import logging
import re

log = logging.getLogger("reels.story")

BANNED_META = re.compile(
    r"\b(kadrda|ekranda|kamera|biz ko['ʻʼ`’‘]?ramiz|bu sahnada|ko['ʻʼ`’‘]?rinmoqda)\b",
    re.IGNORECASE,
)

FEW_SHOTS = (
    "Ota yetti farzandni yashirincha katta qiladi, lekin dunyo haddan tashqari ko'paygani uchun "
    "hukumat har oilaga faqat bitta bola ruxsat beradi. Shu sababli u bolalarni yashirishga majbur bo'ladi, "
    "lekin bir kuni sir ochilish arafasida qoladi. Endi u qaysi farzandini qutqara oladi?",
    "Yosh yigit oilasini asrashni xohlaydi, lekin eski dushmanlari uni topib oladi. "
    "U hech narsa demaydi, shunda xavf uy ostonasiga keladi. Oxiri u tanlov oldida qoladi: oilasimi yoki o'z jonimi?",
    "Ayol yangi hayot boshlamoqchi bo'ladi, ammo o'tmishi uni qo'yib yubormaydi. "
    "Natijada u qochish o'rniga haqiqatni ochishga majbur bo'ladi. Lekin bu qaror kimga qimmatga tushadi?",
)


def parse_story_analysis(data: dict, part_seconds: float) -> dict:
    if not isinstance(data, dict):
        raise ValueError("Syujet tahlili JSON emas.")
    premise = str(data.get("core_premise") or data.get("premise") or data.get("world_rule") or "").strip()
    goal = str(data.get("goal") or "").strip()
    obstacle = str(data.get("obstacle") or data.get("antagonist") or "").strip()
    stakes = str(data.get("stakes") or "").strip()
    protagonists = data.get("protagonists") or data.get("qahramonlar") or []
    if isinstance(protagonists, str):
        protagonists = [{"name": protagonists, "identity": protagonists}]
    cleaned_heroes = []
    for item in protagonists if isinstance(protagonists, list) else []:
        if isinstance(item, dict):
            name = str(item.get("name") or item.get("ism") or "").strip()
            identity = str(item.get("identity") or item.get("tavsif") or name).strip()
        else:
            name = str(item).strip()
            identity = name
        if name:
            cleaned_heroes.append({"name": name, "identity": identity})
    beats = []
    for index, beat in enumerate(data.get("beats") or data.get("voqealar") or [], 1):
        if not isinstance(beat, dict):
            continue
        summary = str(beat.get("summary") or beat.get("matn") or "").strip()
        scenes = []
        raw_scenes = beat.get("scenes") or beat.get("timestamps") or []
        if isinstance(raw_scenes, dict):
            raw_scenes = [raw_scenes]
        for scene in raw_scenes if isinstance(raw_scenes, list) else []:
            if not isinstance(scene, dict):
                continue
            try:
                start = float(scene.get("start", scene.get("boshi", 0.0)))
                end = float(scene.get("end", scene.get("oxiri", start + 3.0)))
            except (TypeError, ValueError):
                continue
            start = max(0.0, min(start, part_seconds))
            end = max(start + 0.4, min(end, part_seconds))
            scenes.append({"start": round(start, 3), "end": round(end, 3)})
        if summary:
            beats.append({"order": index, "summary": summary, "scenes": scenes})
    if not premise or not cleaned_heroes or not goal or len(beats) < 4:
        raise ValueError("Syujet tahlilida premise, qahramon, maqsad yoki voqealar yetarli emas.")
    return {
        "premise": premise,
        "protagonists": cleaned_heroes,
        "goal": goal,
        "obstacle": obstacle,
        "stakes": stakes,
        "beats": beats[:10],
    }


def premise_matches_synopsis(story: dict, synopsis: str) -> bool:
    text = str(synopsis or "").lower()
    if not text:
        return True
    first_act = text[:1800]
    markers = ("butcher", "serial killer", "qotil", "trap", "tuzoq", "killer")
    if not any(marker in first_act for marker in markers):
        return True
    blob = " ".join([
        str(story.get("premise") or ""),
        str(story.get("core_premise") or ""),
        " ".join(str(item.get("identity") or "") for item in story.get("protagonists") or []),
    ]).lower()
    return any(marker in blob for marker in markers)


def contains_banned_phrase(text: str) -> bool:
    return bool(BANNED_META.search(str(text or "")))


def candidate_total(scores: dict) -> float:
    keys = ("premise", "hook", "coherence", "curiosity")
    values = []
    for key in keys:
        try:
            values.append(float(scores.get(key, 0)))
        except (TypeError, ValueError):
            values.append(0.0)
    return round(sum(values) / max(1, len(values)), 2)


def pick_best_candidate(candidates: list[dict]) -> dict:
    usable = [item for item in candidates if str(item.get("matn") or "").strip()]
    if not usable:
        raise ValueError("Sharh nomzodi yo'q.")
    return max(usable, key=lambda item: float(item.get("score") or candidate_total(item.get("scores") or {})))


def analysis_prompt(notes_blob: str, transcript_blob: str, synopsis: str, part_seconds: float) -> str:
    synopsis_note = synopsis[:2500] if synopsis else "Syujet topilmadi."
    return (
        "Filmni sahna izohlari, transkript va ixtiyoriy Wikipedia syujeti asosida tushun. "
        "Wikipedia matnini ko'chirma, faqat voqeani to'g'ri tushunish uchun ishlat. "
        "Faqat BIRINCHI QISM: setup va o'sib borayotgan konflikt. Oxirini ochma. "
        "core_premise — birinchi aktda ma'lum bo'lgan eng g'ayrioddiy fakt, jumladan erta ochilgan sir, masalan yashirin shaxs. "
        f"Birinchi qism {part_seconds:.1f} soniya. "
        "Faqat JSON qaytar: "
        "{\"core_premise\":\"...\",\"premise\":\"...\",\"protagonists\":[{\"name\":\"...\",\"identity\":\"...\"}],"
        "\"goal\":\"...\",\"obstacle\":\"...\",\"stakes\":\"...\","
        "\"beats\":[{\"summary\":\"...\",\"scenes\":[{\"start\":1.0,\"end\":4.0}]}]}. "
        "6-10 ta tartibli beat bo'lsin. "
        f"Syujet: {synopsis_note}. Transkript: {transcript_blob[:8000]}. Sahnalar: {notes_blob[:12000]}"
    )


def script_prompt(story: dict, angle: str, learning: str, min_words: int, max_words: int) -> str:
    examples = "\n\n".join(f"Namuna {index}: {text}" for index, text in enumerate(FEW_SHOTS, 1))
    return (
        "Quyidagi syujet JSON dan o'zbekcha sharh yoz. Kadr tavsifi yozma. "
        "1-gap hook: core_premise ni qiziq fakt yoki savol qilib ayt. Qahramonning haqiqiy holatini yashirma. "
        "Keyin qahramon kim, nima xohlaydi, nima to'sqinlik qiladi va voqea qanday kuchayadi. "
        "Sabab-oqibat: shu sababli, lekin, shunda. Oddiy og'zaki o'zbekcha, o'tgan zamon, ismlar bilan. "
        "Taqiq: kadrda, ekranda, kamera, biz ko'ramiz, bu sahnada. "
        "Oxiri cliffhanger savol. Faqat birinchi qism. "
        f"{min_words}–{max_words} so'z, 2 daqiqagacha bo'lishi mumkin. "
        f"Burchak: {angle}. {learning} "
        f"{examples} "
        "Faqat JSON: {\"matn\":\"...\"}. "
        f"Syujet: {json.dumps(story, ensure_ascii=False)[:8000]}"
    )


def score_prompt(text: str) -> str:
    return (
        "O'zbekcha sharhni 1-10 bahola: premise aniqligi, hook kuchi, sabab-oqibat, qiziqish. "
        "Kadr tavsifi bo'lsa past baho ber. Faqat JSON: "
        "{\"premise\":8,\"hook\":8,\"coherence\":8,\"curiosity\":8}. Matn: " + text
    )


def shots_for_sentence(index: int, total: int, beats: list[dict], part_seconds: float) -> list[dict]:
    if not beats:
        start = part_seconds * index / max(1, total)
        return [{"start": round(start, 3), "end": round(min(part_seconds, start + 3.0), 3)}]
    beat = beats[min(len(beats) - 1, int(index * len(beats) / max(1, total)))]
    shots = []
    for scene in beat.get("scenes") or []:
        start = float(scene.get("start", 0.0))
        end = min(part_seconds, start + 3.0, float(scene.get("end", start + 3.0)))
        if end - start < 1.5:
            end = min(part_seconds, start + 1.5)
        shots.append({"start": round(start, 3), "end": round(end, 3)})
        if len(shots) >= 2:
            break
    return shots or [{"start": 0.0, "end": min(part_seconds, 3.0)}]
