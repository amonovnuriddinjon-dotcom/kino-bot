import asyncio
import logging
import time

from aiogram import Bot, Dispatcher, html
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import ErrorEvent

from bot.handlers import start
from bot.middlewares.user import ThrottleMiddleware, UserMiddleware
from config import get_settings
from db.base import make_sessionmaker

log = logging.getLogger(__name__)
_sent_errors: dict[str, float] = {}


async def on_error(event: ErrorEvent, bot: Bot):
    log.error("Kutilmagan xato", exc_info=event.exception)
    text = f"{type(event.exception).__name__}: {event.exception}"[:500]
    now = time.monotonic()
    if now - _sent_errors.get(text, -3600) < 3600:  # bir xil xato soatiga bir marta
        return
    _sent_errors[text] = now
    for admin_id in get_settings().admins:
        try:
            await bot.send_message(admin_id, "⚠️ Xato: " + html.quote(text))
        except Exception:
            log.warning("Adminga xabar yuborilmadi: %s", admin_id)


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.message.outer_middleware(ThrottleMiddleware())
    dp.update.outer_middleware(UserMiddleware(make_sessionmaker(settings.db_url)))
    dp.errors.register(on_error)
    dp.include_router(start.router)
    await bot.delete_webhook()
    log.info("Bot ishga tushdi")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
