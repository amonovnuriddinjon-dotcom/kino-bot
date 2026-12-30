from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy import update

from bot import texts
from bot.services.channels import check_membership
from bot.services.movies import find_movie
from config import get_settings
from db.models import Movie

router = Router()
router.message.filter(F.chat.type == "private")


class AddMovie(StatesGroup):
    video = State()
    name = State()


async def deliver_movie(message: Message, code: int, session) -> None:
    settings = get_settings()
    movie = await find_movie(session, code)
    if movie is None:
        await message.answer(texts.MOVIE_NOT_FOUND)
        return
    if not settings.storage_channel_id:
        await message.answer("⚠️ Ombor kanali sozlanmagan. Adminga xabar bering.")
        return
    await message.bot.copy_message(
        chat_id=message.chat.id,
        from_chat_id=settings.storage_channel_id,
        message_id=movie.ombor_msg_id,
    )
    await session.execute(
        update(Movie).where(Movie.kod == code).values(sorov_soni=Movie.sorov_soni + 1)
    )
    await session.commit()


@router.message(Command("addmovie"))
async def add_movie_start(message: Message, state: FSMContext):
    if message.from_user.id not in get_settings().admins:
        await message.answer(texts.ADMIN_ONLY)
        return
    await state.set_state(AddMovie.video)
    await message.answer(texts.ADD_MOVIE_VIDEO)


@router.message(Command("cancel"))
async def cancel_add_movie(message: Message, state: FSMContext):
    if await state.get_state():
        await state.clear()
        await message.answer(texts.CANCELLED)


@router.message(AddMovie.video, F.video | F.document)
async def add_movie_video(message: Message, state: FSMContext):
    settings = get_settings()
    if not settings.storage_channel_id:
        await state.clear()
        await message.answer("⚠️ STORAGE_CHANNEL_ID sozlanmagan.")
        return
    copied = await message.bot.copy_message(
        chat_id=settings.storage_channel_id,
        from_chat_id=message.chat.id,
        message_id=message.message_id,
    )
    await state.update_data(ombor_msg_id=copied.message_id)
    await state.set_state(AddMovie.name)
    await message.answer(texts.ADD_MOVIE_NAME)


@router.message(AddMovie.video)
async def add_movie_wrong_video(message: Message):
    await message.answer(texts.ADD_MOVIE_VIDEO)


@router.message(AddMovie.name, F.text)
async def add_movie_name(message: Message, state: FSMContext, session):
    name = message.text.strip()
    if not name or len(name) > 255:
        await message.answer("Kino nomi 1–255 ta belgidan iborat bo'lsin. Qayta yuboring.")
        return
    data = await state.get_data()
    movie = Movie(nom=name, ombor_msg_id=data["ombor_msg_id"], holat="faol")
    session.add(movie)
    await session.commit()
    await state.clear()
    await message.answer(texts.MOVIE_SAVED.format(kod=movie.kod))


@router.message(AddMovie.name)
async def add_movie_wrong_name(message: Message):
    await message.answer(texts.ADD_MOVIE_NAME)


@router.callback_query(F.data == "subscription:check")
async def check_subscription_callback(callback: CallbackQuery, session, state: FSMContext):
    settings = get_settings()
    ok, missing = await check_membership(
        callback.bot, session, settings, callback.from_user.id, force=True
    )
    if ok:
        await callback.message.edit_text(texts.SUBSCRIPTION_OK)
        data = await state.get_data()
        pending_code = data.get("pending_movie_code")
        if pending_code is not None:
            await state.update_data(pending_movie_code=None)
            await deliver_movie(callback.message, int(pending_code), session)
        await callback.answer()
    else:
        await callback.answer(texts.CHECK_AGAIN, show_alert=True)
