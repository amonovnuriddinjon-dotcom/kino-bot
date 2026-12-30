from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

from bot import texts


def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=texts.BTN_OBUNA)],
            [KeyboardButton(text=texts.BTN_KANAL)],
            [KeyboardButton(text=texts.BTN_REKLAMA), KeyboardButton(text=texts.BTN_YORDAM)],
        ],
        resize_keyboard=True,
    )
