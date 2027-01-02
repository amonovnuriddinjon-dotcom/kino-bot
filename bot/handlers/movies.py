import asyncio
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts
from bot.keyboards.movies import (
    add_movie_series_mode, cancel_keyboard, delete_keyboard, movie_post_keyboard,
    next_episode_keyboard, poster_keyboard, preview_keyboard, rights_keyboard,
)
from bot.keyboards.subscription import required_channels
from bot.services.channels import check_membership
from bot.services.movies import find_movie, get_next_episode, get_or_create_series, parse_movie_code
from bot.states.movies import AddMovie, DeleteMovie
from config import get_settings
from db.models import ChannelRequest, Movie, ReelsJob
from reels.download import validate_source_url

router = Router()
router.message.filter(F.chat.type == "private")


def default_reels_job(is_link: bool, source_url: str | None = None, poster_file_id: str | None = None) -> tuple[str, dict]:
    if is_link:
        return "yuklash", {"url": source_url, "poster_file_id": poster_file_id}
    return "sharh", {"step": "draft"}
RIGHTS = {
    "public_domain": "Public domain",
    "licensed": "Litsenziya",
    "own_content": "O'z kontentim",
}


def admin(user_id: int) -> bool:
    return user_id in get_settings().admins


async def deliver_movie(message: Message, code: int, session: AsyncSession) -> None:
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
    next_movie = await get_next_episode(session, movie)
    if next_movie is not None:
        await message.answer(
            f"📺 {movie.nom} — {movie.qism}-qism",
            reply_markup=next_episode_keyboard(movie.kod),
        )


@router.message(Command("addmovie"))
async def add_movie_start(message: Message, state: FSMContext):
    if not admin(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    await state.clear()
    await state.set_state(AddMovie.video)
    await message.answer(texts.ADD_MOVIE_VIDEO + "\n" + texts.ADD_MOVIE_SOURCE_PROMPT, reply_markup=cancel_keyboard())


@router.message(Command("delmovie"))
async def delete_movie_start(message: Message, state: FSMContext):
    if not admin(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    await state.clear()
    await state.set_state(DeleteMovie.code)
    await message.answer(texts.DELETE_MOVIE_CODE + "\nBekor qilish: /cancel")


@router.message(Command("cancel"))
async def cancel_flow(message: Message, state: FSMContext, session: AsyncSession):
    if await state.get_state():
        data = await state.get_data()
        request_id = data.get("channel_request_id")
        if request_id:
            request = await session.get(ChannelRequest, request_id)
            if request and request.holat == "band":
                request.holat = "bekor"
                await session.commit()
        await state.clear()
        await message.answer(texts.CANCELLED)


@router.message(AddMovie.video, F.video | F.document)
async def add_movie_video(message: Message, state: FSMContext):
    settings = get_settings()
    if not settings.storage_channel_id:
        await state.clear()
        await message.answer("⚠️ STORAGE_CHANNEL_ID sozlanmagan.")
        return
    if message.document and not (message.document.mime_type or "").startswith("video/"):
        await message.answer("Iltimos, video fayl yuboring.")
        return
    copied = await message.bot.copy_message(
        chat_id=settings.storage_channel_id,
        from_chat_id=message.chat.id,
        message_id=message.message_id,
    )
    from reels.titles import parse_original_title
    original_title, original_year = parse_original_title(message.caption or "")
    await state.update_data(
        ombor_msg_id=copied.message_id,
        original_title=original_title or None,
        original_year=original_year or None,
    )
    await state.set_state(AddMovie.name)
    await message.answer(texts.ADD_MOVIE_NAME, reply_markup=cancel_keyboard())


@router.message(AddMovie.video, F.text)
async def add_movie_source_link(message: Message, state: FSMContext):
    if not admin(message.from_user.id):
        await state.clear()
        await message.answer(texts.ADMIN_ONLY)
        return
    try:
        source_url = await asyncio.to_thread(validate_source_url, message.text)
    except (ValueError, OSError):
        await message.answer(
            texts.ADD_MOVIE_LINK_INVALID
        )
        return
    await state.update_data(source_url=source_url)
    await state.set_state(AddMovie.name)
    await message.answer(texts.ADD_MOVIE_NAME + "\n" + texts.ADD_MOVIE_LINK_ACCEPTED, reply_markup=cancel_keyboard())

@router.message(AddMovie.video)
async def add_movie_wrong_video(message: Message):
    await message.answer(texts.ADD_MOVIE_VIDEO + " " + texts.ADD_MOVIE_SOURCE_PROMPT, reply_markup=cancel_keyboard())


@router.message(AddMovie.name, F.text)
async def add_movie_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not name or len(name) > 255:
        await message.answer("Kino nomi 1–255 ta belgidan iborat bo'lsin. Qayta yuboring.")
        return
    await state.update_data(nom=name)
    await state.set_state(AddMovie.series_mode)
    await message.answer("Bu kino serialmi?", reply_markup=add_movie_series_mode())


@router.callback_query(F.data == "addmovie:single")
async def add_movie_single(callback: CallbackQuery, state: FSMContext):
    if not admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    await state.update_data(series_id=None, qism=None)
    await state.set_state(AddMovie.rights)
    await callback.message.answer(texts.ADD_MOVIE_RIGHTS_PROMPT, reply_markup=rights_keyboard())
    await callback.answer()


@router.callback_query(F.data == "addmovie:series")
async def add_movie_series(callback: CallbackQuery, state: FSMContext):
    if not admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    await state.set_state(AddMovie.series_name)
    await callback.message.answer(texts.ADD_MOVIE_SERIES_NAME)
    await callback.answer()


@router.message(AddMovie.series_name, F.text)
async def add_movie_series_name(message: Message, state: FSMContext):
    name = message.text.strip()
    if not name or len(name) > 255:
        await message.answer("Serial nomi 1–255 ta belgidan iborat bo'lsin.")
        return
    await state.update_data(series_name=name)
    await state.set_state(AddMovie.episode)
    await message.answer(texts.ADD_MOVIE_EPISODE)


@router.message(AddMovie.episode, F.text)
async def add_movie_episode(message: Message, state: FSMContext, session: AsyncSession):
    episode = parse_movie_code(message.text)
    if episode is None or episode < 1:
        await message.answer(texts.ADD_MOVIE_EPISODE)
        return
    await state.update_data(qism=episode)
    await state.set_state(AddMovie.rights)
    await message.answer("Kino huquq holatini tanlang. Faqat foydalanish huquqingiz bor kontentni qo'shing:", reply_markup=rights_keyboard())


@router.callback_query(F.data.startswith("addmovie:rights:"))
async def add_movie_rights(callback: CallbackQuery, state: FSMContext):
    if not admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    right = callback.data.rsplit(":", 1)[-1]
    if right not in RIGHTS:
        await callback.answer("Noto'g'ri tanlov.", show_alert=True)
        return
    await state.update_data(huquq_holati=right)
    await state.set_state(AddMovie.poster)
    await callback.message.answer(texts.ADD_MOVIE_POSTER, reply_markup=poster_keyboard())
    await callback.answer()


@router.message(AddMovie.poster, F.photo)
async def add_movie_poster(message: Message, state: FSMContext):
    await state.update_data(poster_file_id=message.photo[-1].file_id)
    await show_preview(message, state)


@router.callback_query(F.data == "addmovie:no_poster")
async def add_movie_no_poster(callback: CallbackQuery, state: FSMContext):
    if not admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    await state.update_data(poster_file_id=None)
    await show_preview(callback.message, state)
    await callback.answer()


async def show_preview(message: Message, state: FSMContext):
    data = await state.get_data()
    await state.set_state(AddMovie.preview)
    kind = "Serial" if data.get("series_name") else "Yakka kino"
    episode = f"\nQism: {data['qism']}" if data.get("qism") else ""
    source_note = texts.ADD_MOVIE_SOURCE_LINK if data.get("source_url") else texts.ADD_MOVIE_SOURCE_FILE
    caption = (
        f"🎬 <b>{data['nom']}</b>\nTuri: {kind}{episode}"
        f"\nManba: {source_note}\nHuquq: {RIGHTS[data['huquq_holati']]}\n\n{texts.ADD_MOVIE_PREVIEW}"
    )
    if data.get("poster_file_id"):
        await message.answer_photo(
            data["poster_file_id"], caption=caption, reply_markup=preview_keyboard()
        )
    else:
        await message.answer(caption, reply_markup=preview_keyboard())


@router.callback_query(F.data == "addmovie:confirm")
async def add_movie_confirm(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    if not admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    data = await state.get_data()
    required = ("nom", "huquq_holati")
    if any(data.get(key) is None for key in required) or not (data.get("ombor_msg_id") or data.get("source_url")):
        await state.clear()
        await callback.answer("Ma'lumotlar topilmadi. /addmovie bilan qayta boshlang.", show_alert=True)
        return
    series_id = None
    if data.get("series_name"):
        series = await get_or_create_series(session, data["series_name"])
        series_id = series.id
    is_link = bool(data.get("source_url"))
    job_kind, job_payload = default_reels_job(is_link, data.get("source_url"), data.get("poster_file_id"))
    movie = Movie(
        nom=data["nom"], ombor_msg_id=data.get("ombor_msg_id") or 0,
        original_title=data.get("original_title"),
        original_year=data.get("original_year"),
        source_url=data.get("source_url"),
        series_id=series_id, qism=data.get("qism"),
        huquq_holati=data["huquq_holati"],
        holat="tayyorlanmoqda" if is_link else "faol",
    )
    session.add(movie)
    await session.flush()
    reels_job = ReelsJob(
        movie_id=movie.kod,
        turi=job_kind,
        holat="pending",
        payload=job_payload,
    )
    session.add(reels_job)
    settings = get_settings()
    if settings.post_channel_id and not is_link:
        me = await callback.bot.get_me()
        caption = f"🎬 <b>{movie.nom}</b>\n🔢 Kino kodi: <code>{movie.kod}</code>"
        if movie.qism:
            caption += f"\n📺 {movie.qism}-qism"
        keyboard = movie_post_keyboard(me.username, movie.kod)
        if data.get("poster_file_id"):
            post = await callback.bot.send_photo(
                settings.post_channel_id, data["poster_file_id"],
                caption=caption, reply_markup=keyboard,
            )
        else:
            post = await callback.bot.send_message(
                settings.post_channel_id, caption, reply_markup=keyboard
            )
        movie.post_msg_id = post.message_id
    await session.commit()
    await state.clear()
    status_note = (
        "\n" + texts.ADD_MOVIE_LINK_QUEUED
        if is_link else "\n" + texts.ADD_MOVIE_REELS_QUEUED
    )
    await callback.message.answer(texts.MOVIE_SAVED.format(kod=movie.kod) + status_note)
    await callback.answer("Kino saqlandi.")


@router.message(DeleteMovie.code, F.text)
async def delete_movie_find(message: Message, state: FSMContext, session: AsyncSession):
    code = parse_movie_code(message.text)
    if code is None:
        await message.answer(texts.BAD_CODE)
        return
    from sqlalchemy import select
    movie = await session.scalar(select(Movie).where(Movie.kod == code, Movie.holat != "ochirilgan"))
    if movie is None:
        await message.answer(texts.MOVIE_NOT_FOUND)
        return
    await state.update_data(kod=code)
    await message.answer(
        texts.DELETE_MOVIE_CONFIRM.format(nom=movie.nom, kod=code),
        reply_markup=delete_keyboard(code),
    )


@router.callback_query(F.data.startswith("delmovie:confirm:"))
async def delete_movie_confirm(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    if not admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    code = int(callback.data.rsplit(":", 1)[-1])
    from sqlalchemy import select
    movie = await session.scalar(select(Movie).where(Movie.kod == code, Movie.holat != "ochirilgan"))
    if movie is None:
        await state.clear()
        await callback.answer("Kino topilmadi yoki allaqachon o'chirilgan.", show_alert=True)
        return
    settings = get_settings()
    if movie.post_msg_id and settings.post_channel_id:
        try:
            await callback.bot.delete_message(settings.post_channel_id, movie.post_msg_id)
        except Exception as exc:
            await callback.bot.send_message(
                callback.from_user.id,
                f"⚠️ Kanal postini o'chirib bo'lmadi. Post ID: {movie.post_msg_id}. {str(exc)[:250]}",
            )
    movie.holat = "ochirilgan"
    await session.commit()
    await state.clear()
    await callback.message.edit_text(f"🗑 <b>{movie.nom}</b> (kod: {code}) o'chirilgan deb belgilandi.")
    await callback.answer("Kino o'chirildi.")


@router.callback_query(F.data == "addmovie:cancel")
async def cancel_callback(callback: CallbackQuery, state: FSMContext):
    if not admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(texts.CANCELLED)
    await callback.answer()


@router.callback_query(F.data.startswith("movie:next:"))
async def next_episode(callback: CallbackQuery, session: AsyncSession):
    code = int(callback.data.rsplit(":", 1)[-1])
    movie = await find_movie(session, code)
    if movie is None:
        await callback.answer(texts.MOVIE_NOT_FOUND, show_alert=True)
        return
    settings = get_settings()
    ok, missing = await check_membership(
        callback.bot, session, settings, callback.from_user.id, force=True
    )
    if not ok:
        await callback.message.answer(
            texts.SUBSCRIBE_REQUIRED, reply_markup=required_channels(missing)
        )
        await callback.answer()
        return
    following = await get_next_episode(session, movie)
    if following is None:
        await callback.answer("Keyingi qism hozircha mavjud emas.", show_alert=True)
        return
    await deliver_movie(callback.message, following.kod, session)
    await callback.answer()
