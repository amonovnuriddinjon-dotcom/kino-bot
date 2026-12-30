import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from aiogram import F, Router, html
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from bot import texts
from bot.keyboards.channels import channel_admin_review, channel_payment_admin, channel_stop, channel_continue, bot_admin_ready, channel_receipt_cancel
from bot.keyboards.payments import payment_review
from bot.services.paid_channels import CHANNEL_DAYS, CHANNEL_PRICE, expire_old_reservations, reserve_slot, slot_status
from bot.services.channels import clear_all_membership_cache
from bot.states.channels import ChannelPurchase
from config import get_settings
from db.models import Channel, ChannelRequest, Payment, User

router = Router()
router.message.filter(F.chat.type == "private")

def is_admin(user_id: int) -> bool:
    return user_id in get_settings().admins

def channel_reference(message: Message) -> tuple[str | None, int | None]:
    if message.forward_origin and getattr(message.forward_origin, "type", None) in {"channel", "chat"}:
        chat = message.forward_origin.chat
        return None, chat.id
    raw = (message.text or "").strip()
    match = re.fullmatch(r"(?:https?://)?t\.me/(?:s/)?([A-Za-z0-9_]{5,})/?", raw)
    username = match.group(1) if match else raw.lstrip("@")
    if re.fullmatch(r"[A-Za-z0-9_]{5,}", username):
        return username, None
    return None, None

@router.message(F.text == texts.BTN_KANAL)
async def channel_menu(message: Message, session: AsyncSession):
    await expire_old_reservations(session)
    available, earliest, used, pending = await slot_status(session)
    if not available:
        if used == pending:
            await message.answer(texts.CHANNEL_WAIT)
        else:
            date = earliest.astimezone(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M") if earliest else "noma'lum"
            await message.answer(texts.CHANNEL_NO_SLOT.format(date=date))
        return
    await message.answer(texts.CHANNEL_INFO, reply_markup=channel_continue())

@router.callback_query(F.data == "channel:begin")
async def begin_channel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(ChannelPurchase.chat)
    await callback.message.answer(texts.CHANNEL_ADMIN_INSTRUCTION + "\n\n" + texts.CHANNEL_ADMIN_BUTTON + "\nBekor qilish: /cancel")
    await callback.answer()

@router.callback_query(F.data == "channel:cancel")
async def cancel_channel(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    request_id = data.get("channel_request_id")
    if request_id:
        request = await session.get(ChannelRequest, request_id)
        if request and request.holat == "band":
            request.holat = "bekor"
            await session.commit()
    await state.clear()
    await callback.message.answer(texts.CANCELLED)
    await callback.answer()

@router.message(ChannelPurchase.chat)
async def receive_channel_reference(message: Message, state: FSMContext):
    username, forwarded_id = channel_reference(message)
    if not username and not forwarded_id:
        await message.answer(texts.CHANNEL_NOT_FOUND)
        return
    await state.update_data(channel_username=username, channel_forward_id=forwarded_id)
    await state.set_state(ChannelPurchase.confirm_admin)
    await message.answer(texts.CHANNEL_ADMIN_BUTTON, reply_markup=bot_admin_ready())

@router.callback_query(F.data == "channel:verify")
async def verify_channel(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    await expire_old_reservations(session)
    data = await state.get_data()
    settings = get_settings()
    if not data.get("channel_forward_id") and not data.get("channel_username"):
        await callback.message.answer(texts.CHANNEL_NOT_FOUND + " Qaytadan boshlash uchun menyudan foydalaning.")
        await callback.answer()
        return
    try:
        if data.get("channel_forward_id"):
            chat = await callback.bot.get_chat(data["channel_forward_id"])
        else:
            chat = await callback.bot.get_chat("@" + data["channel_username"])
    except TelegramAPIError:
        await callback.message.answer(texts.CHANNEL_NOT_FOUND)
        await callback.answer()
        return
    if chat.type not in {"channel", "group", "supergroup"}:
        await callback.message.answer(texts.CHANNEL_NOT_FOUND)
        await callback.answer()
        return
    try:
        bot_member = await callback.bot.get_chat_member(chat.id, (await callback.bot.get_me()).id)
        if bot_member.status not in {"administrator", "creator"}:
            await callback.message.answer(texts.CHANNEL_BOT_NOT_ADMIN)
            await callback.answer()
            return
        owner_member = await callback.bot.get_chat_member(chat.id, callback.from_user.id)
        if owner_member.status not in {"administrator", "creator"}:
            await callback.message.answer(texts.CHANNEL_USER_NOT_ADMIN)
            await callback.answer()
            return
    except TelegramAPIError:
        await callback.message.answer(texts.CHANNEL_BOT_NOT_ADMIN)
        await callback.answer()
        return
    invite = chat.invite_link or (f"https://t.me/{chat.username}" if chat.username else "")
    if not invite:
        try:
            if not getattr(bot_member, "can_invite_users", False):
                raise RuntimeError("invite permission missing")
            invite = (await callback.bot.create_chat_invite_link(chat.id)).invite_link
        except Exception:
            await callback.message.answer(texts.CHANNEL_PRIVATE_LINK_ERROR)
            await callback.answer()
            return
    duplicate = await session.scalar(select(Channel.id).where(
        Channel.chat_id == chat.id, Channel.holat.in_(["faol", "xato"])
    ))
    pending = await session.scalar(select(ChannelRequest.id).where(
        ChannelRequest.chat_id == chat.id,
        or_(
            ChannelRequest.holat == "kutilmoqda",
            and_(ChannelRequest.holat == "band", ChannelRequest.reserved_until > datetime.now(timezone.utc))
        )
    ).limit(1))
    if duplicate or pending:
        await callback.message.answer(texts.CHANNEL_DUPLICATE)
        await callback.answer()
        return
    if not settings.card_number:
        await callback.message.answer("To'lov kartasi sozlanmagan. Adminga murojaat qiling.")
        await callback.answer()
        return
    request = ChannelRequest(user_id=callback.from_user.id, chat_id=chat.id,
        nom=(chat.title or chat.username or "Nomsiz kanal")[:255], havola=invite, holat="band")
    session.add(request)
    await session.flush()
    available, until, status = await reserve_slot(session, request)
    if not available:
        request.holat = "bekor"
        await session.commit()
        if status == "pending":
            await callback.message.answer(texts.CHANNEL_WAIT)
        else:
            date = until.astimezone(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M") if until else "noma'lum"
            await callback.message.answer(texts.CHANNEL_NO_SLOT.format(date=date), reply_markup=channel_payment_admin(settings.admin_username))
        await callback.answer()
        return
    await state.update_data(channel_request_id=request.id)
    await state.set_state(ChannelPurchase.receipt)
    await session.commit()
    await callback.message.answer(texts.CHANNEL_RESERVED.format(
        card=settings.card_number, holder=settings.card_holder or "Ko'rsatilmagan"),
        reply_markup=channel_receipt_cancel())
    await callback.answer()

@router.message(ChannelPurchase.receipt, F.photo)
async def channel_receipt_photo(message: Message, state: FSMContext, session: AsyncSession):
    await save_channel_receipt(message, state, session, message.photo[-1].file_id, "photo")

@router.message(ChannelPurchase.receipt, F.document)
async def channel_receipt_document(message: Message, state: FSMContext, session: AsyncSession):
    doc = message.document
    if doc.mime_type != "application/pdf" and not (doc.file_name or "").lower().endswith(".pdf"):
        await message.answer("Chekni rasm yoki PDF formatida yuboring.")
        return
    await save_channel_receipt(message, state, session, doc.file_id, "document")

@router.message(ChannelPurchase.receipt)
async def channel_receipt_wrong(message: Message):
    await message.answer("Chekni rasm yoki PDF formatida yuboring. Bekor qilish: /cancel")

async def save_channel_receipt(message: Message, state: FSMContext, session: AsyncSession, file_id: str, kind: str):
    data = await state.get_data()
    request = await session.get(ChannelRequest, data.get("channel_request_id"))
    if request is None or request.holat != "band":
        await state.clear()
        await message.answer(texts.CHANNEL_RESERVATION_EXPIRED)
        return
    now = datetime.now(timezone.utc)
    if request.reserved_until is None or request.reserved_until <= now:
        available, _, status = await reserve_slot(session, request, now)
        if not available:
            request.holat = "bekor"
            await session.commit()
            await state.clear()
            settings = get_settings()
            await message.answer(texts.CHANNEL_RESERVATION_EXPIRED, reply_markup=channel_payment_admin(settings.admin_username))
            return
    payment = Payment(user_id=message.from_user.id, turi="kanal", ref_id=request.id,
        summa=CHANNEL_PRICE, chek_file_id=file_id, chek_turi=kind, holat="kutilmoqda")
    request.holat = "kutilmoqda"
    request.reserved_until = None
    session.add(payment)
    await session.commit()
    user = await session.get(User, message.from_user.id)
    user_name = html.quote(user.ism if user else message.from_user.full_name)
    caption = texts.CHANNEL_PAYMENT_REVIEW.format(
        id=payment.id, user=f"<a href='tg://user?id={message.from_user.id}'>{user_name}</a>",
        name=html.quote(request.nom), chat_id=request.chat_id, url=request.havola or "Yopiq")
    for admin_id in get_settings().admins:
        try:
            if kind == "photo":
                await message.bot.send_photo(admin_id, file_id, caption=caption, reply_markup=channel_admin_review(payment.id))
            else:
                await message.bot.send_document(admin_id, file_id, caption=caption, reply_markup=channel_admin_review(payment.id))
        except TelegramAPIError:
            pass
    await state.clear()
    await message.answer(texts.CHANNEL_PAYMENT_RECEIVED)

@router.message(F.text == "/channels")
async def list_channels(message: Message, session: AsyncSession):
    if not is_admin(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    now = datetime.now(timezone.utc)
    rows = (await session.execute(select(Channel).where(
        Channel.doimiy.is_(False), Channel.holat.in_(["faol", "xato"]), Channel.tugash > now
    ).order_by(Channel.tugash, Channel.id))).scalars().all()
    if not rows:
        await message.answer(texts.CHANNELS_EMPTY)
        return
    await message.answer(texts.CHANNELS_TITLE.format(count=len(rows)))
    for channel in rows:
        until = channel.tugash.astimezone(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M")
        await message.answer(
            f"📢 <b>{html.quote(channel.nom)}</b>\nHolat: {html.quote(channel.holat)}\nEgasi: <code>{channel.owner_id}</code>\nTugaydi: {until}\n{html.quote(channel.havola)}",
            reply_markup=channel_stop(channel.id))
 
@router.callback_query(F.data.startswith("channels:stop:"))
async def stop_channel(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    channel_id = int(callback.data.rsplit(":", 1)[-1])
    channel = await session.get(Channel, channel_id)
    if channel is None or channel.holat not in {"faol", "xato"} or channel.doimiy:
        await callback.answer("Kanal topilmadi yoki allaqachon to'xtatilgan.", show_alert=True)
        return
    channel.holat = "toxtatilgan"
    await session.commit()
    clear_all_membership_cache()
    await callback.message.edit_text(f"⏹ {html.quote(channel.nom)} to'xtatildi.")
    await callback.answer(texts.CHANNEL_STOPPED)
