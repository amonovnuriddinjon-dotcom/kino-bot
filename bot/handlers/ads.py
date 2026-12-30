from aiogram import F, Router, html
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts, texts_ads
from bot.keyboards.payments import payment_review
from bot.services.broadcasts import AD_PRICE, stop_ad
from bot.states.ads import AdPurchase
from config import get_settings
from db.models import Ad, Broadcast, Payment

router = Router()
router.message.filter(F.chat.type == "private")
ALLOWED = {"text", "photo", "video", "document", "animation"}


def not_command(message: Message) -> bool:
    return not (message.text or "").startswith("/")


def buttons(*rows: tuple[str, str]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=text, callback_data=data)] for text, data in rows
    ])


@router.message(F.text == texts.BTN_REKLAMA)
async def ad_menu(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(texts_ads.INFO, reply_markup=buttons(("✅ Ha", "ads:yes"), ("❌ Yo'q", "ads:no")))


@router.callback_query(F.data == "ads:no")
async def ad_no(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.answer(texts.CANCELLED)
    await callback.answer()


@router.callback_query(F.data == "ads:yes")
async def ad_yes(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    settings = get_settings()
    if not settings.storage_channel_id or not settings.card_number:
        await callback.answer(texts_ads.NOT_READY, show_alert=True)
        return
    pending = await session.scalar(select(Payment.id).where(
        Payment.user_id == callback.from_user.id, Payment.turi == "reklama",
        Payment.holat == "kutilmoqda"
    ).limit(1))
    if pending:
        await callback.answer(texts.PAYMENT_PENDING, show_alert=True)
        return
    await state.clear()
    await state.set_state(AdPurchase.material)
    await callback.message.answer(
        texts_ads.MATERIAL, reply_markup=buttons(("❌ Bekor qilish", "ads:no"))
    )
    await callback.answer()


@router.message(AdPurchase.material, not_command)
async def ad_material(message: Message, state: FSMContext):
    if message.media_group_id or message.content_type not in ALLOWED:
        await message.answer(texts_ads.WRONG_MATERIAL)
        return
    storage = get_settings().storage_channel_id
    try:
        saved = await message.bot.copy_message(storage, message.chat.id, message.message_id)
        await message.bot.copy_message(message.chat.id, storage, saved.message_id)
    except TelegramAPIError:
        await message.answer(texts_ads.STORAGE_ERROR)
        return
    await state.update_data(ad_msg_id=saved.message_id)
    await state.set_state(AdPurchase.confirm)
    await message.answer(
        texts_ads.CONFIRM, reply_markup=buttons(("✅ Davom etish", "ads:confirm"), ("❌ Bekor qilish", "ads:no"))
    )


@router.callback_query(AdPurchase.confirm, F.data == "ads:confirm")
async def ad_confirm(callback: CallbackQuery, state: FSMContext):
    settings = get_settings()
    await state.set_state(AdPurchase.receipt)
    await callback.message.answer(
        texts_ads.CARD.format(
            card=settings.card_number, holder=html.quote(settings.card_holder or "Ko'rsatilmagan")
        ),
        reply_markup=buttons(("❌ Bekor qilish", "ads:no")),
    )
    await callback.answer()


@router.message(AdPurchase.confirm, not_command)
async def ad_confirm_text(message: Message):
    await message.answer(texts_ads.USE_BUTTONS)


@router.message(AdPurchase.receipt, F.photo)
async def ad_receipt_photo(message: Message, state: FSMContext, session: AsyncSession):
    await save_receipt(message, state, session, message.photo[-1].file_id, "photo")


@router.message(AdPurchase.receipt, F.document)
async def ad_receipt_document(message: Message, state: FSMContext, session: AsyncSession):
    document = message.document
    if document.mime_type != "application/pdf" and not (document.file_name or "").lower().endswith(".pdf"):
        await message.answer(texts_ads.BAD_RECEIPT)
        return
    await save_receipt(message, state, session, document.file_id, "document")


@router.message(AdPurchase.receipt, not_command)
async def ad_receipt_wrong(message: Message):
    await message.answer(texts_ads.BAD_RECEIPT)


async def save_receipt(message: Message, state: FSMContext, session: AsyncSession, file_id: str, kind: str):
    message_id = (await state.get_data()).get("ad_msg_id")
    if not message_id:
        await state.clear()
        await message.answer(texts.CANCELLED)
        return
    ad = Ad(user_id=message.from_user.id, ombor_msg_id=message_id, holat="kutilmoqda")
    session.add(ad)
    await session.flush()
    payment = Payment(user_id=message.from_user.id, turi="reklama", ref_id=ad.id, summa=AD_PRICE,
                      chek_file_id=file_id, chek_turi=kind, holat="kutilmoqda")
    session.add(payment)
    await session.commit()
    await state.clear()
    user = f"<a href='tg://user?id={message.from_user.id}'>{html.quote(message.from_user.full_name)}</a>"
    caption = texts_ads.REVIEW.format(id=payment.id, user=user)
    settings = get_settings()
    for admin_id in settings.admins:
        try:
            await message.bot.copy_message(admin_id, settings.storage_channel_id, message_id)
            send = message.bot.send_photo if kind == "photo" else message.bot.send_document
            await send(admin_id, file_id, caption=caption, reply_markup=payment_review(payment.id))
        except TelegramAPIError:
            pass
    await message.answer(texts_ads.RECEIVED)


@router.message(Command("ads"))
async def list_ads(message: Message, session: AsyncSession):
    if message.from_user.id not in get_settings().admins:
        await message.answer(texts.ADMIN_ONLY)
        return
    ads = (await session.scalars(select(Ad).where(Ad.holat == "faol").order_by(Ad.id))).all()
    if not ads:
        await message.answer(texts_ads.EMPTY)
        return
    for ad in ads:
        left = await session.scalar(select(func.count(Broadcast.id)).where(
            Broadcast.ad_id == ad.id, Broadcast.holat.in_(["kutilmoqda", "yuborilmoqda"])
        ))
        await message.answer(
            f"📣 Reklama #{ad.id}\nEgasi: <code>{ad.user_id}</code>\nQolgan yuborishlar: {left}",
            reply_markup=buttons(("⏹ To'xtatish", f"ads:stop:{ad.id}")),
        )


@router.callback_query(F.data.startswith("ads:stop:"))
async def stop_callback(callback: CallbackQuery, session: AsyncSession):
    if callback.from_user.id not in get_settings().admins:
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    ad = await session.get(Ad, int(callback.data.rsplit(":", 1)[-1]))
    if ad is None or ad.holat != "faol":
        await callback.answer("Reklama allaqachon tugagan.", show_alert=True)
        return
    await stop_ad(session, ad)
    try:
        await callback.bot.send_message(ad.user_id, f"⏹ Reklama #{ad.id} admin tomonidan to'xtatildi.")
    except TelegramAPIError:
        pass
    await callback.message.edit_text(f"⏹ Reklama #{ad.id} to'xtatildi.")
    await callback.answer()
