import time

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import Settings
from db.models import Channel

_cache: dict[int, tuple[float, bool]] = {}
CACHE_SECONDS = 60


async def required_channels(session: AsyncSession, settings: Settings) -> list[tuple[int, str, str, bool]]:
    """Post kanali va barcha faol pulli/majburiy kanallarni tartib bilan qaytaradi."""
    items: list[tuple[int, str, str, bool]] = []
    if settings.post_channel_id:
        try:
            chat = await session.get(Channel, -abs(settings.post_channel_id))
        except Exception:
            chat = None
        # Post kanalining nomi va havolasi Telegram'dan olinadi; doimiy kanal ro'yxat boshida.
        items.append((settings.post_channel_id, "Asosiy kanal", "", True))

    result = await session.execute(
        select(Channel).where(Channel.holat == "faol").order_by(Channel.tartib, Channel.id)
    )
    for channel in result.scalars():
        if not any(existing[0] == channel.chat_id for existing in items):
            items.append((channel.chat_id, channel.nom, channel.havola, channel.doimiy))
    return items


async def check_membership(
    bot: Bot,
    session: AsyncSession,
    settings: Settings,
    user_id: int,
    *,
    force: bool = False,
) -> tuple[bool, list[tuple[str, str]]]:
    now = time.monotonic()
    cached = _cache.get(user_id)
    if not force and cached and now - cached[0] < CACHE_SECONDS:
        return cached[1], []

    missing: list[tuple[str, str]] = []
    items = await required_channels(session, settings)
    for chat_id, name, url, is_post in items:
        try:
            member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
            status = getattr(member, "status", "")
            is_member = status in {"creator", "administrator", "member"} or (
                status == "restricted" and bool(getattr(member, "is_member", False))
            )
            if not is_member:
                if not url:
                    chat = await bot.get_chat(chat_id)
                    url = chat.invite_link or (f"https://t.me/{chat.username}" if chat.username else "")
                missing.append((name, url))
        except (TelegramBadRequest, TelegramForbiddenError):
            if not is_post:
                await session.execute(
                    update(Channel).where(Channel.chat_id == chat_id).values(holat="xato")
                )
                await session.commit()
            # Tekshirib bo'lmaydigan kanal foydalanuvchini bloklamaydi.
            continue

    ok = not missing
    _cache[user_id] = (now, ok)
    if len(_cache) > 20_000:
        _cache.clear()
    return ok, missing


def clear_membership_cache(user_id: int) -> None:
    _cache.pop(user_id, None)
