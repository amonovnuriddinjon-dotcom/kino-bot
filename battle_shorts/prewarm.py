"""Download pack images into the local cache."""
from __future__ import annotations

import logging

from battle_shorts.images import load_avatar
from battle_shorts.packs import load_packs

logging.basicConfig(level=logging.INFO)


def main() -> None:
    for pack in load_packs():
        for entry in pack["entries"]:
            load_avatar(entry, pack["kind"], 180)
            logging.info("Cache: %s / %s", pack["id"], entry["name"])


if __name__ == "__main__":
    main()
