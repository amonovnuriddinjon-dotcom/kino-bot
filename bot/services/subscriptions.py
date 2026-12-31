import asyncio
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from db.models import Subscription, User

log = logging.getLogger(__name__)
PLANS = {"week": ("hafta", 20_000, timedelta(days=7)), "month": ("oy", 30_000, timedelta(days=30))}

async def active_subscription(session: AsyncSession, user_id: int, now: datetime | None = None) -> Subscription | None:
    now = now or datetime.now(timezone.utc)
    result = await session.execute(select(Subscription).where(
        Subscription.user_id == user_id, Subscription.tugash > now
    ).order_by(Subscription.tugash.desc()).limit(1))
    return result.scalar_one_or_none()

async def grant_subscription(session: AsyncSession, user_id: int, plan: str, now: datetime | None = None) -> Subscription:
    if plan not in PLANS:
        raise ValueError("Noma'lum obuna tarifi")
    now = now or datetime.now(timezone.utc)
    turi, _, duration = PLANS[plan]
    # Lock the user's stable row first. Locking only an existing subscription is
    # insufficient when this user has no active subscription yet: two concurrent
    # approvals could both observe no row and create overlapping subscriptions.
    await session.execute(
        select(User.telegram_id).where(User.telegram_id == user_id).with_for_update()
    )
    result = await session.execute(select(Subscription).where(
        Subscription.user_id == user_id, Subscription.tugash > now
    ).order_by(Subscription.tugash.desc()).with_for_update().limit(1))
    current = result.scalar_one_or_none()
    start = current.tugash if current else now
    subscription = Subscription(user_id=user_id, turi=turi, boshlanish=start, tugash=start + duration)
    session.add(subscription)
    return subscription

async def reminder_loop(bot: Bot, sessionmaker) -> None:
    """Har soatda tugashiga 24 soatdan kam qolgan obunachiga bir martalik eslatma."""
    while True:
        now = datetime.now(timezone.utc)
        async with sessionmaker() as session:
            result = await session.execute(select(Subscription).where(
                Subscription.tugash > now,
                Subscription.tugash <= now + timedelta(days=1),
                Subscription.eslatma_yuborilgan.is_(False),
            ).with_for_update(skip_locked=True))
            subscriptions = result.scalars().all()
            for subscription in subscriptions:
                local_until = subscription.tugash.astimezone(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M")
                try:
                    await bot.send_message(
                        subscription.user_id,
                        f"⏰ Eslatma: pulli obunangiz {local_until} da tugaydi. Uzaytirish uchun 💎 Obuna bo'limiga o'ting."
                    )
                    subscription.eslatma_yuborilgan = True
                    await session.commit()
                except Exception:
                    await session.rollback()
                    log.exception("Obuna eslatmasi yuborilmadi: user_id=%s", subscription.user_id)
        await asyncio.sleep(3600)
