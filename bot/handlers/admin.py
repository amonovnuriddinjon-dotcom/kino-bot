"""Yordam, admin statistikasi va foydalanuvchilarga ommaviy xabar."""
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram import F, Router, html
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts
from bot.services.subscriptions import TZ
from bot.states.admin import UserBroadcast
from config import get_settings
from db.models import Ad, Broadcast, Channel, Movie, Payment, Subscription, User

router = Router()
router.message.filter(F.chat.type == "private")


def admin_only(user_id: int) -> bool:
    return user_id in get_settings().admins


def confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Yuborishni boshlash", callback_data="sendusers:confirm")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="sendusers:cancel")],
    ])


def money(value: int | None) -> str:
    return f"{int(value or 0):,}".replace(",", " ") + " so'm"


async def build_stats(session: AsyncSession, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    local_now = now.astimezone(TZ)
    today_start = datetime.combine(local_now.date(), time.min, tzinfo=TZ).astimezone(timezone.utc)
    week_start = today_start - timedelta(days=6)
    month_start = datetime.combine(local_now.date().replace(day=1), time.min, tzinfo=TZ).astimezone(timezone.utc)

    async def count(model, *conditions) -> int:
        query = select(func.count()).select_from(model)
        if conditions:
            query = query.where(*conditions)
        return int(await session.scalar(query) or 0)

    total_users = await count(User)
    today_users = await count(User, User.created_at >= today_start)
    week_users = await count(User, User.created_at >= week_start)
    active_subscriptions = await count(Subscription, Subscription.tugash > now)
    active_channels = await count(Channel, Channel.holat == "faol")
    active_ads = await count(Ad, Ad.holat == "faol")
    active_movies = await count(Movie, Movie.holat == "faol")

    async def income(*conditions) -> int:
        query = select(func.coalesce(func.sum(Payment.summa), 0)).where(
            Payment.holat == "tasdiqlangan", *conditions
        )
        return int(await session.scalar(query) or 0)

    today_income = await income(Payment.hal_qilingan >= today_start)
    month_income = await income(Payment.hal_qilingan >= month_start)
    total_income = await income()

    top_movies = (await session.execute(
        select(Movie.kod, Movie.nom, Movie.sorov_soni)
        .where(Movie.holat == "faol", Movie.sorov_soni > 0)
        .order_by(Movie.sorov_soni.desc(), Movie.kod)
        .limit(10)
    )).all()
    top_text = "\n".join(
        f"{index}. {html.quote(name)} — {requests} marta (kod: {code})"
        for index, (code, name, requests) in enumerate(top_movies, 1)
    ) or "Hozircha so'rovlar yo'q."

    return (
        "📊 <b>Bot statistikasi</b>\n\n"
        f"👥 Foydalanuvchilar: <b>{total_users:,}</b>\n"
        f"• Bugun: {today_users:,}\n• Oxirgi 7 kun: {week_users:,}\n\n"
        f"💎 Faol obunalar: <b>{active_subscriptions:,}</b>\n"
        f"💰 Tushum:\n• Bugun: <b>{money(today_income)}</b>\n"
        f"• Shu oy: <b>{money(month_income)}</b>\n• Jami: <b>{money(total_income)}</b>\n\n"
        f"📢 Faol pulli kanallar: <b>{active_channels}</b>\n"
        f"📣 Faol reklamalar: <b>{active_ads}</b>\n"
        f"🎬 Faol kinolar: <b>{active_movies}</b>\n\n"
        f"🔥 <b>Eng ko'p so'ralgan 10 ta kino</b>\n{top_text}"
    )


@router.message(F.text == texts.BTN_YORDAM)
async def help_menu(message: Message):
    username = get_settings().admin_username.strip().lstrip("@")
    contact = f"https://t.me/{username}" if username else None
    keyboard = None
    if contact:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👤 Admin bilan bog'lanish", url=contact)]
        ])
    await message.answer(
        "ℹ️ <b>Yordam bo'limi</b>\n\n"
        "🎬 <b>Kino olish</b>\nKerakli kino kodini botga yuboring. Kino kodi postlarda ko'rsatiladi. "
        "Serial bo'lsa, keyingi qism tugmasidan foydalaning.\n\n"
        "💎 <b>Pulli obuna</b>\nObuna bo'limidan 1 haftalik yoki 1 oylik tarifni tanlang. "
        "To'lovdan so'ng chekni rasm yoki PDF qilib yuboring. Admin tasdiqlagach obuna faollashadi. "
        "Reklama xabarlari obunachilarga ham keladi.\n\n"
        "➕ <b>Majburiy kanal qo'shish</b>\nKanal yoki guruhingizni ulash uchun botni admin qiling, "
        "so'ng ko'rsatmalarga amal qiling. To'lov tasdiqlangach, kanal 14 kun faol bo'ladi.\n\n"
        "📣 <b>Reklama</b>\nReklama bo'limida bitta xabar ko'rinishidagi materialni yuboring, "
        "namunani tekshiring va chekni jo'nating. Admin tasdiqlagach, reklama 7 kun davomida "
        "kuniga ikki marta yuboriladi.\n\n"
        "Savollaringiz bo'lsa, admin bilan bog'laning.",
        reply_markup=keyboard,
    )


@router.message(Command("stats"))
async def stats_command(message: Message, session: AsyncSession):
    if not admin_only(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    await message.answer(await build_stats(session))


@router.message(Command("sendusers"))
async def sendusers_start(message: Message, state: FSMContext):
    if not admin_only(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    settings = get_settings()
    if not settings.storage_channel_id:
        await message.answer("⚠️ STORAGE_CHANNEL_ID sozlanmagan. Avval Railway Variables'da sozlang.")
        return
    await state.clear()
    await state.set_state(UserBroadcast.preview)
    await message.answer(
        "Barcha faol foydalanuvchilarga yuboriladigan bitta xabarni yuboring "
        "(matn, rasm, video yoki fayl).\n\nBekor qilish: /cancel"
    )


@router.message(UserBroadcast.preview, F.content_type.in_({"text", "photo", "video", "document", "animation"}))
async def sendusers_preview(message: Message, state: FSMContext):
    if not admin_only(message.from_user.id):
        await state.clear()
        await message.answer(texts.ADMIN_ONLY)
        return
    if message.media_group_id:
        await message.answer("Bir nechta rasmli albom emas, bitta xabar yuboring.")
        return
    settings = get_settings()
    try:
        saved = await message.bot.copy_message(
            settings.storage_channel_id, message.chat.id, message.message_id
        )
        await message.bot.copy_message(message.chat.id, settings.storage_channel_id, saved.message_id)
    except Exception:
        await message.answer("Xabarni ombor kanaliga saqlab bo'lmadi. Botning admin huquqini tekshiring.")
        return
    await state.update_data(storage_message_id=saved.message_id)
    await message.answer(
        "👁 <b>Namuna tayyor.</b> Yuqoridagi xabar barcha faol foydalanuvchilarga yuboriladi. "
        "Tasdiqlaysizmi?",
        reply_markup=confirm_keyboard(),
    )


@router.message(UserBroadcast.preview)
async def sendusers_wrong_type(message: Message):
    await message.answer("Matn, rasm, video yoki fayl yuboring. Albom yuborib bo'lmaydi.")


@router.callback_query(F.data == "sendusers:cancel")
async def sendusers_cancel(callback: CallbackQuery, state: FSMContext):
    if not admin_only(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text("Ommaviy yuborish bekor qilindi.")
    await callback.answer()


@router.callback_query(F.data == "sendusers:confirm")
async def sendusers_confirm(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    if not admin_only(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    data = await state.get_data()
    message_id = data.get("storage_message_id")
    if not message_id:
        await state.clear()
        await callback.answer("Namuna topilmadi. /sendusers bilan qayta boshlang.", show_alert=True)
        return
    job = Broadcast(
        turi="sendusers",
        ad_id=None,
        ombor_msg_id=message_id,
        vaqt=datetime.now(timezone.utc),
        holat="kutilmoqda",
    )
    session.add(job)
    await session.commit()
    await state.clear()
    await callback.message.edit_text(
        f"✅ Xabar navbatga qo'shildi.\nNavbat ID: <code>{job.id}</code>\n"
        "Yuborish boshlangach, yakuniy hisobot adminga keladi."
    )
    await callback.answer("Navbatga qo'shildi.")
