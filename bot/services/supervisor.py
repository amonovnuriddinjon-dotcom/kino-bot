"""Fon vazifalarini nazorat qilish va xatodan keyin qayta ishga tushirish."""
import asyncio
import logging
from collections.abc import Awaitable, Callable

log = logging.getLogger(__name__)


async def supervise_loop(name: str, factory: Callable[[], Awaitable[None]], *, initial_delay: float = 5.0, max_delay: float = 60.0) -> None:
    delay = initial_delay
    while True:
        try:
            await factory()
            log.warning("Fon vazifasi kutilmaganda to'xtadi: %s; qayta ishga tushiriladi", name)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Fon vazifasi xato bilan to'xtadi: %s", name)
        await asyncio.sleep(delay)
        delay = min(delay * 2, max_delay)
