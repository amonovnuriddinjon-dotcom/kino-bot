"""Railway/service entry: render on an interval and send to Telegram."""
from __future__ import annotations

import logging
import time

from battle_shorts.config import env_bool, interval_hours
from battle_shorts.generate import generate_one
from battle_shorts.telegram import send_video

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("battle_shorts")


def run_once() -> None:
    result = generate_one()
    log.info("Video tayyor: %s", result["output"])
    try:
        send_video(result["output"], result["caption"])
        log.info("Telegramga yuborildi.")
    except Exception:
        log.exception("Telegramga yuborilmadi; fayl diskda qoldi: %s", result["output"])


def main() -> None:
    if env_bool("BATTLE_RUN_ON_START", True):
        run_once()
    hours = interval_hours()
    while True:
        log.info("Keyingi video %.2f soatdan keyin.", hours)
        time.sleep(hours * 3600)
        run_once()


if __name__ == "__main__":
    main()
