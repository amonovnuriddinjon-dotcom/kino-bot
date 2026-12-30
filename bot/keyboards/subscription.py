from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot import texts


def required_channels(items: list[tuple[str, str]]) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text=f"📢 {name}", url=url)]
        for name, url in items
        if url
    ]
    rows.append([InlineKeyboardButton(text=texts.CHECK_SUBSCRIPTION, callback_data="subscription:check")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
