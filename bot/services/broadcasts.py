"""Reklama jadvali va ommaviy yuborish navbati."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramForbiddenError, TelegramRetryAfter
from sqlalchemy import func, select, text, update

from config import get_settings
from db.models import Ad, Broadcast, User

log = logging.getLogger(__name__)
TZ = ZoneInfo("Asia/Tashkent")
AD_PRICE = 30_000
AD_SLOTS = 14  # 7 kun x 2 marta
AD_HOURS = (10, 20)
GAP = timedelta(minutes=20)
ACTIVE = ("kutilmoqda", "yuborilmoqda")


def schedule_slots(now: datetime, taken: list[datetime], count: int = AD_SLOTS) -> list[datetime]:
    """10:00 va 20:00 (Toshkent) vaqtlari; band vaqtdan kamida 20 daqiqa uzoqda."""
    result: list[datetime] = []
    day = now.astimezone(TZ).date()
    while len(result) < count:
        for hour in AD_HOURS:
            slot = datetime(day.year, day.month, day.day, hour, tzinfo=TZ).astimezone(timezone.utc)
            if slot <= now or len(result) >= count:
                continue
            while any(abs(slot - other) < GAP for other in taken + result):
                slot += GAP
            result.append(slot)
        day += timedelta(days=1)
    return result


async def schedule_ad(session, ad: Ad, now: datetime) -> datetime:
    # Parallel admin approvals cannot reserve the same publication times.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(:key)"), {"key": 61528419}
    )
    taken = list((await session.scalars(select(Broadcast.vaqt).where(
        Broadcast.turi == "reklama", Broadcast.holat.in_(ACTIVE)
    ))).all())
    slots = schedule_slots(now, taken)
    session.add_all([
        Broadcast(turi="reklama", ad_id=ad.id, ombor_msg_id=ad.ombor_msg_id, vaqt=slot)
        for slot in slots
    ])
    return slots[0]


async def stop_ad(session, ad: Ad) -> None:
    ad.holat = "toxtatilgan"
    await session.execute(update(Broadcast).where(
        Broadcast.ad_id == ad.id, Broadcast.holat.in_(ACTIVE)
    ).values(holat="bekor"))
    await session.commit()


async def send_one(bot: Bot, session, user_id: int, message_id: int) -> bool:
    for _ in range(3):
        try:
            await bot.copy_message(user_id, get_settings().storage_channel_id, message_id)
            return True
        except TelegramRetryAfter as error:
            await asyncio.sleep(error.retry_after)
        except TelegramForbiddenError:
            await session.execute(update(User).where(User.telegram_id == user_id).values(faol=False))
            return False
        except TelegramAPIError:
            log.warning("Yuborilmadi: %s", user_id, exc_info=True)
            return False
    return False


async def next_job(session) -> Broadcast | None:
    job = await session.scalar(select(Broadcast).where(
        Broadcast.holat == "yuborilmoqda"
    ).order_by(Broadcast.vaqt).limit(1))
    if job:
        return job  # qayta ishga tushgandan keyin davom etadi
    now = datetime.now(timezone.utc)
    job = await session.scalar(select(Broadcast).where(
        Broadcast.holat == "kutilmoqda", Broadcast.vaqt <= now
    ).order_by(Broadcast.vaqt, Broadcast.id).limit(1))
    if job is None:
        return None
    if job.turi == "reklama":
        last = await session.scalar(select(func.max(Broadcast.boshlandi)).where(Broadcast.turi == "reklama"))
        if last and now - last < GAP:
            return None
    job.holat = "yuborilmoqda"
    job.boshlandi = now
    await session.commit()
    return job


async def run_job(bot: Bot, session, job: Broadcast) -> None:
    while True:
        state = await session.scalar(select(Broadcast.holat).where(Broadcast.id == job.id))
        if state != "yuborilmoqda":
            return  # admin to'xtatgan
        ids = list((await session.scalars(select(User.telegram_id).where(
            User.faol.is_(True), User.telegram_id > job.last_user_id
        ).order_by(User.telegram_id).limit(100))).all())
        if not ids:
            break
        for user_id in ids:
            if await send_one(bot, session, user_id, job.ombor_msg_id):
                job.yetdi += 1
            else:
                job.yetmadi += 1
            job.last_user_id = user_id
            await session.commit()
            await asyncio.sleep(0.04)  # ~25 xabar/s
    await session.execute(update(Broadcast).where(
        Broadcast.id == job.id, Broadcast.holat == "yuborilmoqda"
    ).values(holat="tugagan"))
    await session.commit()
    if job.ad_id:
        await finish_ad(bot, session, job.ad_id)
    elif job.turi == "sendusers":
        await finish_sendusers(bot, job)


async def finish_ad(bot: Bot, session, ad_id: int) -> None:
    left = await session.scalar(select(func.count(Broadcast.id)).where(
        Broadcast.ad_id == ad_id, Broadcast.holat.in_(ACTIVE)
    ))
    ad = await session.get(Ad, ad_id)
    if left or ad is None or ad.holat != "faol":
        return
    sent, failed = (await session.execute(select(
        func.sum(Broadcast.yetdi), func.sum(Broadcast.yetmadi)
    ).where(Broadcast.ad_id == ad_id))).one()
    ad.holat = "tugagan"
    await session.commit()
    report = f"📣 Reklama #{ad.id} tugadi.\nYetdi: {sent or 0}\nYetmadi: {failed or 0}"
    for chat_id in {ad.user_id, *get_settings().admins}:
        try:
            await bot.send_message(chat_id, report)
        except TelegramAPIError:
            log.warning("Hisobot yuborilmadi: %s", chat_id)

 
async def finish_sendusers(bot: Bot, job: Broadcast) -> None:
    report = (
        f"📨 Ommaviy xabar #{job.id} tugadi.\n"
        f"Yetdi: {job.yetdi}\nYetmadi: {job.yetmadi}"
    )
    for admin_id in get_settings().admins:
        try:
            await bot.send_message(admin_id, report)
        except TelegramAPIError:
            log.warning("Ommaviy yuborish hisoboti yuborilmadi: %s", admin_id)


BROADCAST_LOCK_KEY = 61528420


async def acquire_broadcast_lock(connection) -> bool:
    """Barcha bot nusxalari orasida faqat bitta broadcast worker ishlashini ta'minlaydi."""
    acquired = await connection.scalar(
        text("SELECT pg_try_advisory_lock(:key)"), {"key": BROADCAST_LOCK_KEY}
    )
    return bool(acquired)


async def broadcast_loop(bot: Bot, sessionmaker) -> None:
    # Alohida engine connection session-level lockni butun yuborish davomida ushlab turadi.
    # Connection uzilsa, PostgreSQL lockni avtomatik bo'shatadi.
    engine = sessionmaker.kw.get("bind")
    if engine is None:
        raise RuntimeError("Broadcast lock uchun SQLAlchemy engine topilmadi")
    async with engine.connect() as connection:
        while True:
            acquired = await acquire_broadcast_lock(connection)
            await connection.commit()
            if acquired:
                break
            log.warning("Boshqa bot nusxasi ommaviy yuborishni bajaryapti; kutilyapti")
            await asyncio.sleep(10)
        try:
            while True:
                try:
                    async with sessionmaker() as session:
                        if get_settings().storage_channel_id:
                            job = await next_job(session)
                            if job:
                                await run_job(bot, session, job)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    log.exception("Yuborish navbatida xato")
                await asyncio.sleep(20)
        finally:
            await connection.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": BROADCAST_LOCK_KEY}
            )
            await connection.commit()
