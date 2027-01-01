"""Remember recent matchups so the same fight is not repeated immediately."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from battle_shorts.config import HISTORY_PATH


def _connect(path: Path | None = None) -> sqlite3.Connection:
    db = path or HISTORY_PATH
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS matchups (key TEXT PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    return conn


def matchup_key(pack_id: str, mode: str, names: list[str]) -> str:
    return f"{pack_id}|{mode}|{'|'.join(sorted(names))}"


def seen_recently(key: str, path: Path | None = None, keep: int = 40) -> bool:
    conn = _connect(path)
    try:
        row = conn.execute("SELECT 1 FROM matchups WHERE key = ?", (key,)).fetchone()
        return row is not None
    finally:
        conn.close()


def remember(key: str, path: Path | None = None, keep: int = 40) -> None:
    conn = _connect(path)
    try:
        conn.execute("INSERT OR REPLACE INTO matchups(key) VALUES (?)", (key,))
        conn.execute(
            "DELETE FROM matchups WHERE key NOT IN (SELECT key FROM matchups ORDER BY created_at DESC LIMIT ?)",
            (keep,),
        )
        conn.commit()
    finally:
        conn.close()
