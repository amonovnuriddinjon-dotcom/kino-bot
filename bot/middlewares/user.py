import time

from aiogram import BaseMiddleware
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert

from db.models import User


class UserMiddleware(BaseMiddleware):
    """Har bir update uchun baza sessiyasini ochadi va shaxsiy chatdagi userni saqlaydi."""

    def __init__(self, sessionmaker):
        self.sessionmaker = sessionmaker

    async def __call__(self, handler, event, data):
        async with self.sessionmaker() as session:
            data["session"] = session
            user = data.get("event_from_user")
            chat = data.get("event_chat")
            if user and not user.is_bot and chat and chat.type == "private":
                values = {"username": user.username, "ism": user.full_name[:255], "faol": True}
                await session.execute(
                    insert(User)
                    .values(telegram_id=user.id, **values)
                    .on_conflict_do_update(
                        index_elements=[User.telegram_id],
                        set_={**values, "last_seen": func.now()},
                    )
                )
                await session.commit()
            return await handler(event, data)


class ThrottleMiddleware(BaseMiddleware):
    """Bir foydalanuvchidan juda tez kelgan xabarlarni o'tkazib yuboradi."""

    def __init__(self, delay: float = 0.5):
        self.delay = delay
        self.last: dict[int, float] = {}

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user:
            now = time.monotonic()
            if now - self.last.get(user.id, 0) < self.delay:
                return None
            if len(self.last) > 10_000:
                self.last.clear()
            self.last[user.id] = now
        return await handler(event, data)
