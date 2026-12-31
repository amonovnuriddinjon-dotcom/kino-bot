import asyncio
import logging
import time
from aiogram import Bot, Dispatcher, html
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.enums import ParseMode
from aiogram.types import ErrorEvent
from sqlalchemy import text
from bot.handlers import admin, ads, channels, movies, payments, reels, start
from bot.services.broadcasts import broadcast_loop
from bot.services.backup import daily_backup_loop
from bot.services.subscriptions import reminder_loop
from bot.services.paid_channels import paid_channel_lifecycle_loop
from bot.services.payment_notifications import payment_notification_loop
from bot.services.startup_checks import check_channel_permissions
from bot.services.supervisor import supervise_loop
from bot.middlewares.reset import ResetFlowMiddleware
from bot.middlewares.user import ThrottleMiddleware, UserMiddleware
from config import get_settings
from db.base import create_engine, make_sessionmaker

log = logging.getLogger(__name__)
_sent_errors: dict[str, float] = {}

async def on_error(event: ErrorEvent, bot: Bot):
    log.error("Kutilmagan xato", exc_info=event.exception)
    error_text = f"{type(event.exception).__name__}: {event.exception}"[:500]
    now = time.monotonic()
    if now - _sent_errors.get(error_text, -3600) < 3600:
        return
    _sent_errors[error_text] = now
    for admin_id in get_settings().admins:
        try:
            await bot.send_message(admin_id, "⚠️ Xato: " + html.quote(error_text))
        except Exception:
            log.warning("Adminga xabar yuborilmadi: %s", admin_id)

async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    if not settings.redis_url.strip():
        raise RuntimeError("REDIS_URL sozlanmagan. FSM ma'lumotlari yo'qolmasligi uchun Railway Redis ulang.")
    storage = RedisStorage.from_url(settings.redis_url)
    engine = create_engine(settings.db_url)
    sessionmaker = make_sessionmaker(settings.db_url, engine=engine)
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=storage)
    dp.message.outer_middleware(ThrottleMiddleware())
    dp.message.outer_middleware(ResetFlowMiddleware())
    dp.update.outer_middleware(UserMiddleware(sessionmaker))
    dp.errors.register(on_error)
    dp.include_router(payments.router)
    dp.include_router(movies.router)
    dp.include_router(channels.router)
    dp.include_router(ads.router)
    dp.include_router(admin.router)
    dp.include_router(reels.router)
    dp.include_router(start.router)
    tasks = []
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        log.info("PostgreSQL bilan aloqa muvaffaqiyatli")
        await storage.redis.ping()
        log.info("Redis FSM ombori bilan aloqa muvaffaqiyatli")
        await check_channel_permissions(bot, settings)
        await bot.delete_webhook()
        log.info("Bot ishga tushdi")
        tasks = [
            asyncio.create_task(supervise_loop("obuna eslatmalari", lambda: reminder_loop(bot, sessionmaker))),
            asyncio.create_task(supervise_loop("pulli kanal muddati", lambda: paid_channel_lifecycle_loop(bot, sessionmaker))),
            asyncio.create_task(supervise_loop("ommaviy yuborish", lambda: broadcast_loop(bot, sessionmaker))),
            asyncio.create_task(supervise_loop("to'lov cheklarini adminlarga yuborish", lambda: payment_notification_loop(bot, sessionmaker))),
            asyncio.create_task(supervise_loop("kunlik zaxira", lambda: daily_backup_loop(bot))),
        ]
        await dp.start_polling(bot)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await dp.storage.close()
        await bot.session.close()
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
