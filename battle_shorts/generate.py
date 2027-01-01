"""Pick a pack, mode, entries, and seed, then render one Short."""
from __future__ import annotations

import random
from pathlib import Path

from battle_shorts.captions import build_caption
from battle_shorts.config import OUTPUT_DIR, env_list
from battle_shorts.history import matchup_key, remember, seen_recently
from battle_shorts.packs import load_packs
from battle_shorts.render import render_battle


def choose_match(seed: int | None = None) -> dict:
    rng = random.Random(seed)
    packs = load_packs(only=env_list("BATTLE_PACKS") or None)
    modes = env_list("BATTLE_MODES") or ["rays", "duel"]
    for _attempt in range(30):
        pack = rng.choice(packs)
        mode = rng.choice(modes)
        count = 2 if mode == "duel" else min(8, len(pack["entries"]))
        entries = rng.sample(pack["entries"], count)
        names = [entry["name"] for entry in entries]
        key = matchup_key(pack["id"], mode, names)
        if not seen_recently(key):
            title = rng.choice(pack["titles"])
            if mode == "duel" and len(entries) == 2:
                title = f"{entries[0]['name'].upper()} VS {entries[1]['name'].upper()}"
            return {
                "pack": pack,
                "mode": mode,
                "entries": entries,
                "title": title,
                "seed": rng.randint(1, 10_000_000),
                "key": key,
                "names": names,
            }
    pack = packs[0]
    entries = pack["entries"][:8]
    return {
        "pack": pack,
        "mode": "rays",
        "entries": entries,
        "title": pack["titles"][0],
        "seed": seed or 1,
        "key": matchup_key(pack["id"], "rays", [e["name"] for e in entries]),
        "names": [e["name"] for e in entries],
    }


def generate_one(seed: int | None = None) -> dict:
    match = choose_match(seed)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = OUTPUT_DIR / f"{match['pack']['id']}-{match['mode']}-{match['seed']}.mp4"
    render_battle(match["pack"], match["mode"], match["entries"], match["title"], match["seed"], output)
    remember(match["key"])
    caption = build_caption(match["title"], match["pack"], match["mode"], match["names"])
    return {**match, "output": output, **caption}
