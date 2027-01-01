"""Load and validate battle content packs."""
from __future__ import annotations

import json
from pathlib import Path

from battle_shorts.config import PACKS_DIR

REQUIRED_PACK = ("id", "kind", "titles", "entries", "hashtags")
REQUIRED_ENTRY = ("name", "color", "image")


def pack_paths(directory: Path | None = None) -> list[Path]:
    root = directory or PACKS_DIR
    return sorted(root.glob("*.json"))


def load_pack(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    validate_pack(data)
    return data


def load_packs(directory: Path | None = None, only: list[str] | None = None) -> list[dict]:
    packs = [load_pack(path) for path in pack_paths(directory)]
    if only:
        wanted = {item.lower() for item in only}
        packs = [pack for pack in packs if pack["id"].lower() in wanted]
    if not packs:
        raise ValueError("Hech qanday battle pack topilmadi.")
    return packs


def validate_pack(pack: dict) -> dict:
    if not isinstance(pack, dict):
        raise ValueError("Pack JSON obyekt bo'lishi kerak.")
    for key in REQUIRED_PACK:
        if key not in pack:
            raise ValueError(f"Packda {key} yo'q.")
    if pack["kind"] not in {"people", "brand", "flag"}:
        raise ValueError("Pack kind people, brand yoki flag bo'lishi kerak.")
    if not isinstance(pack["titles"], list) or not pack["titles"]:
        raise ValueError("Packda kamida bitta title bo'lishi kerak.")
    entries = pack["entries"]
    if not isinstance(entries, list) or not 15 <= len(entries) <= 40:
        raise ValueError("Packda 15–40 ta entry bo'lishi kerak.")
    names = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Entry obyekt bo'lishi kerak.")
        for key in REQUIRED_ENTRY:
            if not str(entry.get(key, "")).strip():
                raise ValueError(f"Entrydа {key} yo'q.")
        color = str(entry["color"])
        if not color.startswith("#") or len(color) not in {4, 7}:
            raise ValueError(f"Noto'g'ri rang: {color}")
        name = str(entry["name"]).strip().lower()
        if name in names:
            raise ValueError(f"Takroriy entry: {entry['name']}")
        names.add(name)
    if not isinstance(pack["hashtags"], list) or not pack["hashtags"]:
        raise ValueError("Packda hashtaglar bo'lishi kerak.")
    return pack
