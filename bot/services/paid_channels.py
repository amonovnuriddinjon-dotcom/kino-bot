from datetime import datetime, timedelta, timezone
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from db.models import Channel, ChannelRequest

CHANNEL_PRICE = 40_000
CHANNEL_DAYS = 14
PAID_CHANNEL_SLOTS = 6
RESERVATION_MINUTES = 30
LOCK_KEY = 58219473

async def slot_status(session: AsyncSession, now: datetime | None = None, *, exclude_request_id: int | None = None) -> tuple[bool, datetime | None, int, int]:
    now = now or datetime.now(timezone.utc)
    active = await session.execute(select(Channel).where(
        Channel.doimiy.is_(False), Channel.holat == "faol",
        Channel.tugash.is_not(None), Channel.tugash > now
    ))
    active_rows = active.scalars().all()
    request_query = select(ChannelRequest).where(
        ChannelRequest.holat.in_(["band", "kutilmoqda"])
    )
    if exclude_request_id is not None:
        request_query = request_query.where(ChannelRequest.id != exclude_request_id)
    requests = (await session.execute(request_query)).scalars().all()
    reserved_rows = [
        item for item in requests
        if item.holat == "kutilmoqda" or
        (item.holat == "band" and item.reserved_until is not None and item.reserved_until > now)
    ]
    used = len(active_rows) + len(reserved_rows)
    earliest = min((item.tugash for item in active_rows if item.tugash), default=None)
    return used < PAID_CHANNEL_SLOTS, earliest, used, len(reserved_rows)

async def reserve_slot(session: AsyncSession, request: ChannelRequest, now: datetime | None = None) -> tuple[bool, datetime | None, str]:
    now = now or datetime.now(timezone.utc)
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_KEY})
    available, earliest, used, pending_only = await slot_status(session, now, exclude_request_id=request.id)
    if not available:
        if used == pending_only:
            return False, None, "pending"
        return False, earliest, "full"
    request.holat = "band"
    request.reserved_until = now + timedelta(minutes=RESERVATION_MINUTES)
    return True, request.reserved_until, "ok"

async def expire_old_reservations(session: AsyncSession, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    rows = (await session.execute(select(ChannelRequest).where(
        ChannelRequest.holat == "band", ChannelRequest.reserved_until <= now
    ))).scalars().all()
    for row in rows:
        row.holat = "bekor"
    if rows:
        await session.commit()
    return len(rows)
