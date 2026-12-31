"""Ishga tushishda botning zarur kanal huquqlarini tekshiradi."""
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

log = logging.getLogger(__name__)


async def check_channel_permissions(bot: Bot, settings) -> list[str]:
    warnings: list[str] = []
    bot_id = (await bot.get_me()).id
    configured = (
        ("POST_CHANNEL_ID", settings.post_channel_id),
        ("STORAGE_CHANNEL_ID", settings.storage_channel_id),
    )
    for label, chat_id in configured:
        if chat_id is None:
            warnings.append(f"{label} sozlanmagan.")
            continue
        try:
            chat = await bot.get_chat(chat_id)
            member = await bot.get_chat_member(chat_id, bot_id)
            if member.status not in {"administrator", "creator"}:
                warnings.append(f"{label}: bot kanal/guruh administratori emas.")
                continue
            if chat.type == "channel" and member.status == "administrator":
                if not getattr(member, "can_post_messages", False):
                    warnings.append(f"{label}: botda xabar joylash huquqi yo'q.")
        except TelegramAPIError as error:
            log.exception("%s tekshiruvida Telegram xatosi", label)
            warnings.append(f"{label}: kanalga kirib bo'lmadi ({type(error).__name__}).")
    for warning in warnings:
        log.error("Ishga tushish tekshiruvi: %s", warning)
    if warnings:
        for admin_id in settings.admins:
            try:
                await bot.send_message(admin_id, "⚠️ <b>Bot kanal huquqlari tekshiruvi</b>\n" + "\n".join(warnings))
            except TelegramAPIError:
                log.exception("Kanal huquqlari haqida admin %s ga xabar yuborilmadi", admin_id)
    else:
        log.info("Post va ombor kanallaridagi bot huquqlari tekshirildi")
    return warnings
