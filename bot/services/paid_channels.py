from datetime import datetime, timedelta, timezone
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from db.models import Channel, ChannelRequest

CHANNEL_PRICE = 40_000
CHANNEL_DAYS = 14
PAID_CHANNEL_SLOTS = 6
RESERVATION_MINUTES = 30
LOCK_KEY = 58219473

def has_free_slot(active_channels: int, held_requests: int) -> bool:
    return active_channels >= 0 and held_requests >= 0 and active_channels + held_requests < PAID_CHANNEL_SLOTS

async def slot_status(session: AsyncSession, now: datetime | None = None, *, exclude_request_id: int | None = None) -> tuple[bool, datetime | None, int, int]:
    now = now or datetime.now(timezone.utc)
    active = await session.execute(select(Channel).where(
        Channel.doimiy.is_(False), Channel.holat.in_(["faol", "xato"]),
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
    return has_free_slot(len(active_rows), len(reserved_rows)), earliest, used, len(reserved_rows)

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

 
async def paid_channel_lifecycle_loop(bot, sessionmaker) -> None:
    import asyncio
    import logging
    from zoneinfo import ZoneInfo
    from bot import texts
    from db.models import Channel
    log = logging.getLogger(__name__)
    while True:
        now = datetime.now(timezone.utc)
        async with sessionmaker() as session:
            await expire_old_reservations(session, now)
            expiring = (await session.execute(select(Channel).where(
                Channel.doimiy.is_(False), Channel.holat.in_(["faol", "xato"]),
                Channel.tugash > now, Channel.tugash <= now + timedelta(days=2),
                Channel.eslatma_yuborilgan.is_(False), Channel.owner_id.is_not(None)
            ))).scalars().all()
            for channel in expiring:
                until = channel.tugash.astimezone(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M")
                try:
                    await bot.send_message(channel.owner_id, texts.CHANNEL_REMINDER.format(until=until))
                    channel.eslatma_yuborilgan = True
                except Exception:
                    log.exception("Kanal egasiga eslatma yuborilmadi: channel_id=%s", channel.id)
            expired = (await session.execute(select(Channel).where(
                Channel.doimiy.is_(False), Channel.holat == "faol",
                Channel.tugash.is_not(None), Channel.tugash <= now,
                Channel.owner_id.is_not(None)
            ))).scalars().all()
            for channel in expired:
                channel.holat = "tugagan"
                try:
                    await bot.send_message(channel.owner_id, texts.CHANNEL_EXPIRED)
                except Exception:
                    log.exception("Kanal egasiga tugash xabari yuborilmadi: channel_id=%s", channel.id)
            if expiring or expired:
                await session.commit()
            if expired:
                from bot.services.channels import clear_all_membership_cache
                clear_all_membership_cache()
        await asyncio.sleep(3600)
