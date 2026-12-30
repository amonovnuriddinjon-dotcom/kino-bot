import time
from aiogram import Bot, html
from aiogram.exceptions import TelegramAPIError
from datetime import datetime, timezone
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from config import Settings
from db.models import Channel
from bot.services.subscriptions import active_subscription

_cache: dict[int, tuple[float, bool, list[tuple[str, str]]]] = {}
CACHE_SECONDS = 60

async def required_channels(session: AsyncSession, settings: Settings, *, paid: bool = False) -> list[tuple[int, str, str, bool]]:
    items: list[tuple[int, str, str, bool]] = []
    if settings.post_channel_id:
        items.append((settings.post_channel_id, "Asosiy kanal", "", True))
    if paid:
        return items
    result = await session.execute(select(Channel).where(
        Channel.holat == "faol",
        or_(Channel.doimiy.is_(True), Channel.tugash.is_(None), Channel.tugash > datetime.now(timezone.utc))
    ).order_by(Channel.tartib, Channel.id))
    for channel in result.scalars():
        if not any(existing[0] == channel.chat_id for existing in items):
            items.append((channel.chat_id, channel.nom, channel.havola, channel.doimiy))
    return items

async def check_membership(bot: Bot, session: AsyncSession, settings: Settings, user_id: int, *, force: bool = False) -> tuple[bool, list[tuple[str, str]]]:
    now = time.monotonic()
    cached = _cache.get(user_id)
    if not force and cached and now - cached[0] < CACHE_SECONDS:
        return cached[1], list(cached[2])
    paid = await active_subscription(session, user_id) is not None
    missing: list[tuple[str, str]] = []
    for chat_id, name, url, is_post in await required_channels(session, settings, paid=paid):
        try:
            member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
            status = getattr(member, "status", "")
            joined = status in {"creator", "administrator", "member"} or (
                status == "restricted" and bool(getattr(member, "is_member", False)))
            if not joined:
                if not url:
                    chat = await bot.get_chat(chat_id)
                    url = chat.invite_link or (f"https://t.me/{chat.username}" if chat.username else "")
                missing.append((name, url))
        except TelegramAPIError as exc:
            if not is_post:
                await session.execute(update(Channel).where(Channel.chat_id == chat_id).values(holat="xato"))
                await session.commit()
            for admin_id in settings.admins:
                try:
                    await bot.send_message(admin_id, "⚠️ Kanal obunasini tekshirib bo'lmadi: " + html.quote(f"{name} ({chat_id}) — {exc}")[:700])
                except TelegramAPIError:
                    pass
            continue
    ok = not missing
    _cache[user_id] = (now, ok, list(missing))
    if len(_cache) > 20_000:
        _cache.clear()
    return ok, missing

def clear_membership_cache(user_id: int) -> None:
    _cache.pop(user_id, None)


def clear_all_membership_cache() -> None:
    _cache.clear()
