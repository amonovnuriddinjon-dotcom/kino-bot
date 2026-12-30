from aiogram import F, Router, html
from aiogram.filters import CommandStart
from aiogram.types import Message

from bot import texts
from bot.keyboards.main import main_menu

router = Router()
router.message.filter(F.chat.type == "private")


@router.message(CommandStart())
async def start(message: Message):
    await message.answer(
        texts.START.format(ism=html.quote(message.from_user.first_name)),
        reply_markup=main_menu(),
    )


@router.message(F.text.in_({texts.BTN_OBUNA, texts.BTN_KANAL, texts.BTN_REKLAMA, texts.BTN_YORDAM}))
async def menu_soon(message: Message):
    await message.answer(texts.SOON)
