"""Environment settings for the Battle Shorts service."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PACKS_DIR = ROOT / "packs"
CACHE_DIR = Path(os.environ.get("BATTLE_CACHE_DIR", str(ROOT / "cache")))
OUTPUT_DIR = Path(os.environ.get("BATTLE_OUTPUT_DIR", str(ROOT / "output")))
HISTORY_PATH = Path(os.environ.get("BATTLE_HISTORY_PATH", str(ROOT / "history.sqlite")))

WIDTH = 1080
HEIGHT = 1920
FPS = 30
USER_AGENT = "BattleShorts/1.0 (https://github.com/amonovnuriddinjon-dotcom/kino-bot; educational shorts)"


def env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str) -> list[str]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def interval_hours() -> float:
    try:
        return max(0.1, float(os.environ.get("BATTLE_INTERVAL_HOURS", "8")))
    except ValueError:
        return 8.0
