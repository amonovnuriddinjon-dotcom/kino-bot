from aiogram import BaseMiddleware

from bot import texts
from db.models import ChannelRequest

MENU = {texts.BTN_OBUNA, texts.BTN_KANAL, texts.BTN_REKLAMA, texts.BTN_YORDAM}


class ResetFlowMiddleware(BaseMiddleware):
    """Menyu tugmasi yoki buyruq bosilsa, tugallanmagan jarayonni bekor qiladi.

    /cancel bundan mustasno: uni o'z handleri bajaradi.
    """

    async def __call__(self, handler, event, data):
        text = event.text or ""
        state = data.get("state")
        interrupts = text in MENU or (text.startswith("/") and not text.startswith("/cancel"))
        if interrupts and state and data.get("raw_state"):
            request_id = (await state.get_data()).get("channel_request_id")
            if request_id:
                session = data["session"]
                request = await session.get(ChannelRequest, request_id)
                if request and request.holat == "band":
                    request.holat = "bekor"
                    await session.commit()
            await state.clear()
            data["raw_state"] = None
        return await handler(event, data)
