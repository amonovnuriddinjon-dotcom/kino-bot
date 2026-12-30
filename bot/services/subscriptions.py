from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from db.models import Subscription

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
    result = await session.execute(select(Subscription).where(
        Subscription.user_id == user_id, Subscription.tugash > now
    ).order_by(Subscription.tugash.desc()).with_for_update().limit(1))
    current = result.scalar_one_or_none()
    start = current.tugash if current else now
    subscription = Subscription(user_id=user_id, turi=turi, boshlanish=start, tugash=start + duration)
    session.add(subscription)
    return subscription
