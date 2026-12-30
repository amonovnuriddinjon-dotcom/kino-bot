from aiogram import F, Router, html
from aiogram.filters import CommandStart
from aiogram.filters.command import CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts
from bot.handlers.movies import deliver_movie
from bot.keyboards.main import main_menu
from bot.keyboards.subscription import required_channels as channels_keyboard
from bot.services.channels import check_membership
from bot.services.movies import parse_movie_code
from config import get_settings

router = Router()
router.message.filter(F.chat.type == "private")


@router.message(CommandStart())
async def start(message: Message, command: CommandObject, session: AsyncSession, state: FSMContext):
    settings = get_settings()
    await message.answer(
        texts.START.format(ism=html.quote(message.from_user.first_name)),
        reply_markup=main_menu(),
    )
    code = parse_movie_code(command.args) if command.args else None
    if command.args and code is None:
        await message.answer(texts.BAD_CODE)
        return
    ok, missing = await check_membership(message.bot, session, settings, message.from_user.id)
    if not ok:
        if code is not None:
            await state.update_data(pending_movie_code=code)
        await message.answer(texts.SUBSCRIBE_REQUIRED, reply_markup=channels_keyboard(missing))
        return
    if code is not None:
        await deliver_movie(message, code, session)
    else:
        await message.answer(texts.ASK_CODE)


@router.message(F.text.in_({texts.BTN_OBUNA, texts.BTN_KANAL, texts.BTN_REKLAMA, texts.BTN_YORDAM}))
async def menu_soon(message: Message):
    await message.answer(texts.SOON)


@router.message(F.text)
async def movie_code(message: Message, session: AsyncSession):
    code = parse_movie_code(message.text)
    if code is None:
        await message.answer(texts.BAD_CODE)
        return
    settings = get_settings()
    ok, missing = await check_membership(message.bot, session, settings, message.from_user.id)
    if not ok:
        await message.answer(texts.SUBSCRIBE_REQUIRED, reply_markup=channels_keyboard(missing))
        return
    await deliver_movie(message, code, session)
