from aiogram import F, Router, html
from aiogram.filters import CommandStart
from aiogram.filters.command import CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession
from bot import texts
from bot.handlers.movies import deliver_movie
from bot.keyboards.main import main_menu
from bot.keyboards.subscription import required_channels as channels_keyboard
from bot.services.channels import check_membership, clear_membership_cache
from bot.services.movies import parse_movie_code
from config import get_settings

router = Router()
router.message.filter(F.chat.type == "private")

@router.message(CommandStart())
async def start(message: Message, command: CommandObject, session: AsyncSession, state: FSMContext):
    settings = get_settings()
    await message.answer(texts.START.format(ism=html.quote(message.from_user.first_name)), reply_markup=main_menu())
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

@router.callback_query(F.data == "subscription:check")
async def check_subscription_callback(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    clear_membership_cache(callback.from_user.id)
    ok, missing = await check_membership(callback.bot, session, get_settings(), callback.from_user.id, force=True)
    if not ok:
        await callback.message.answer(texts.CHECK_AGAIN, reply_markup=channels_keyboard(missing))
        await callback.answer()
        return
    data = await state.get_data()
    code = data.get("pending_movie_code")
    await state.update_data(pending_movie_code=None)
    await callback.message.answer(texts.SUBSCRIPTION_OK)
    if code is not None:
        await deliver_movie(callback.message, int(code), session)
    await callback.answer("Obuna tekshirildi.")

@router.message(F.text == texts.BTN_KANAL)
async def channel_soon(message: Message):
    await message.answer(texts.SOON)

@router.message(F.text == texts.BTN_REKLAMA)
async def ads_soon(message: Message):
    await message.answer(texts.SOON)

@router.message(F.text == texts.BTN_YORDAM)
async def help_soon(message: Message):
    await message.answer("🎬 Kino olish: kino kodini yuboring.\n💎 Obuna: haftalik yoki oylik tarifni tanlab, to'lov chekini yuboring.\n\nNarxlar: 1 hafta — 20 000 so'm, 1 oy — 30 000 so'm.\nReklama xabarlari obunachilarga ham keladi.")

@router.message(F.text)
async def movie_code(message: Message, session: AsyncSession):
    code = parse_movie_code(message.text)
    if code is None:
        await message.answer(texts.BAD_CODE)
        return
    ok, missing = await check_membership(message.bot, session, get_settings(), message.from_user.id)
    if not ok:
        await message.answer(texts.SUBSCRIBE_REQUIRED, reply_markup=channels_keyboard(missing))
        return
    await deliver_movie(message, code, session)
