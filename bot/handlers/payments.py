from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram import html
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts, texts_ads
from bot.keyboards.payments import admin_contact, payment_review, subscription_plans
from bot.services.broadcasts import schedule_ad
from bot.services.subscriptions import PLANS, active_subscription, grant_subscription
from bot.services.channels import clear_membership_cache, clear_all_membership_cache
from bot.services.paid_channels import CHANNEL_DAYS
from bot.states.payments import SubscriptionPurchase
from config import get_settings
from db.models import Ad, Channel, ChannelRequest, Payment, User

router = Router()
router.message.filter(F.chat.type == "private")


def is_admin(user_id: int) -> bool:
    return user_id in get_settings().admins


@router.message(F.text == texts.BTN_OBUNA)
async def subscription_menu(message: Message, session: AsyncSession):
    current = await active_subscription(session, message.from_user.id)
    if current:
        until = current.tugash.astimezone(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M")
        await message.answer(f"✅ Sizda faol obuna bor. Tugash vaqti: <b>{until}</b>\n\n{texts.SUBSCRIPTION_INFO}", reply_markup=subscription_plans())
        return
    await message.answer(texts.SUBSCRIPTION_INFO, reply_markup=subscription_plans())


@router.callback_query(F.data.startswith("sub:plan:"))
async def choose_plan(callback: CallbackQuery, state: FSMContext, session: AsyncSession):
    plan = callback.data.rsplit(":", 1)[-1]
    if plan not in PLANS:
        await callback.answer("Tarif topilmadi.", show_alert=True)
        return
    pending = await session.scalar(select(Payment.id).where(
        Payment.user_id == callback.from_user.id, Payment.turi == "obuna",
        Payment.holat == "kutilmoqda"
    ).limit(1))
    if pending:
        await callback.answer(texts.PAYMENT_PENDING, show_alert=True)
        return
    settings = get_settings()
    if not settings.card_number:
        await callback.answer("To'lov kartasi hali sozlanmagan. Adminga murojaat qiling.", show_alert=True)
        return
    _, amount, _ = PLANS[plan]
    await state.clear()
    await state.set_state(SubscriptionPurchase.receipt)
    await state.update_data(plan=plan)
    await callback.message.answer(
        texts.PAYMENT_CARD.format(card=settings.card_number, holder=settings.card_holder or "Ko'rsatilmagan", amount=amount)
    )
    await callback.answer()


@router.message(SubscriptionPurchase.receipt, F.photo)
async def receive_receipt_photo(message: Message, state: FSMContext, session: AsyncSession):
    await save_receipt(message, state, session, message.photo[-1].file_id, "photo")


@router.message(SubscriptionPurchase.receipt, F.document)
async def receive_receipt_document(message: Message, state: FSMContext, session: AsyncSession):
    doc = message.document
    if doc.mime_type != "application/pdf" and not (doc.file_name or "").lower().endswith(".pdf"):
        await message.answer("Chekni rasm yoki PDF formatida yuboring.")
        return
    await save_receipt(message, state, session, doc.file_id, "document")


@router.message(SubscriptionPurchase.receipt, lambda message: not (message.text or "").startswith("/"))
async def receipt_wrong_format(message: Message):
    await message.answer("Chekni rasm yoki PDF formatida yuboring. Bekor qilish: /cancel")


async def save_receipt(message: Message, state: FSMContext, session: AsyncSession, file_id: str, kind: str):
    data = await state.get_data()
    plan = data.get("plan")
    if plan not in PLANS:
        await state.clear()
        await message.answer("Tarif ma'lumoti yo'qoldi. 💎 Obuna bo'limidan qayta boshlang.")
        return
    _, amount, _ = PLANS[plan]
    payment = Payment(user_id=message.from_user.id, turi="obuna", summa=amount,
                      chek_file_id=file_id, chek_turi=kind, holat="kutilmoqda", ref_id=plan == "month" and 30 or 7)
    session.add(payment)
    await session.commit()
    user = message.from_user
    user_line = html.quote(f"{user.full_name} (@{user.username})" if user.username else user.full_name)
    caption = texts.PAYMENT_REVIEW.format(
        id=payment.id, user=f"<a href='tg://user?id={user.id}'>{user_line}</a>",
        plan="1 hafta" if plan == "week" else "1 oy", amount=amount,
    )
    settings = get_settings()
    for admin_id in settings.admins:
        try:
            if kind == "photo":
                await message.bot.send_photo(admin_id, file_id, caption=caption, reply_markup=payment_review(payment.id))
            else:
                await message.bot.send_document(admin_id, file_id, caption=caption, reply_markup=payment_review(payment.id))
        except Exception:
            pass
    await state.clear()
    await message.answer(texts.PAYMENT_RECEIVED)


@router.message(Command("pending"))
async def pending_payments(message: Message, session: AsyncSession):
    if not is_admin(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    rows = (await session.execute(select(Payment).where(
        Payment.holat == "kutilmoqda"
    ).order_by(Payment.created_at, Payment.id).limit(50))).scalars().all()
    if not rows:
        await message.answer(texts.NO_PENDING)
        return
    for payment in rows:
        user = await session.get(User, payment.user_id)
        user_label = html.quote(f"{user.ism} (@{user.username})" if user and user.username else (user.ism if user else str(payment.user_id)))
        if payment.turi == "kanal":
            request = await session.get(ChannelRequest, payment.ref_id)
            caption = texts.CHANNEL_PAYMENT_REVIEW.format(
                id=payment.id, user=user_label,
                name=html.quote(request.nom if request else "Kanal topilmadi"),
                chat_id=request.chat_id if request else "—",
                url=html.quote(request.havola if request and request.havola else "Yopiq"),
            )
        elif payment.turi == "reklama":
            ad = await session.get(Ad, payment.ref_id)
            if ad:
                try:
                    await message.bot.copy_message(message.chat.id, get_settings().storage_channel_id, ad.ombor_msg_id)
                except Exception:
                    await message.answer("⚠️ Reklama namunasini ko'rsatib bo'lmadi.")
            caption = texts_ads.REVIEW.format(id=payment.id, user=user_label)
        else:
            caption = texts.PAYMENT_REVIEW.format(
                id=payment.id, user=user_label,
                plan="1 hafta" if payment.ref_id == 7 else "1 oy",
                amount=payment.summa,
            )
        if payment.chek_turi == "photo":
            await message.answer_photo(payment.chek_file_id, caption=caption, reply_markup=payment_review(payment.id))
        else:
            await message.answer_document(payment.chek_file_id, caption=caption, reply_markup=payment_review(payment.id))


@router.callback_query(F.data.startswith("payment:approve:"))
async def approve_payment(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    payment_id = int(callback.data.rsplit(":", 1)[-1])
    payment = await session.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    if payment is None or payment.holat != "kutilmoqda":
        await callback.answer("Bu to'lov allaqachon ko'rib chiqilgan.", show_alert=True)
        return
    now = datetime.now(timezone.utc)
    if payment.turi == "obuna":
        plan = "week" if payment.ref_id == 7 else "month"
        await grant_subscription(session, payment.user_id, plan)
        payment.holat = "tasdiqlangan"
        payment.admin_id = callback.from_user.id
        payment.hal_qilingan = now
        await session.commit()
        clear_membership_cache(payment.user_id)
        subscription = await active_subscription(session, payment.user_id)
        until = subscription.tugash.astimezone(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M") if subscription else "noma'lum"
        user_message = texts.PAYMENT_APPROVED.format(until=until)
    elif payment.turi == "kanal":
        request = await session.scalar(select(ChannelRequest).where(
            ChannelRequest.id == payment.ref_id
        ).with_for_update())
        if request is None or request.holat != "kutilmoqda":
            await callback.answer("Kanal so'rovi topilmadi yoki ko'rib chiqilgan.", show_alert=True)
            return
        channel = await session.scalar(select(Channel).where(
            Channel.chat_id == request.chat_id
        ).with_for_update())
        if channel and channel.holat in {"faol", "xato"}:
            payment.holat = "rad"
            payment.rad_sababi = "Kanal allaqachon faol"
            payment.admin_id = callback.from_user.id
            payment.hal_qilingan = now
            request.holat = "rad"
            await session.commit()
            await callback.answer("Bu kanal allaqachon faol. To'lov rad etildi.", show_alert=True)
            return
        if channel is None:
            channel = Channel(chat_id=request.chat_id, nom=request.nom, havola=request.havola,
                tartib=100 + request.id, doimiy=False)
            session.add(channel)
        channel.nom = request.nom
        channel.havola = request.havola
        channel.tartib = 100 + request.id
        channel.doimiy = False
        channel.holat = "faol"
        channel.owner_id = payment.user_id
        channel.boshlanish = now
        channel.tugash = now + timedelta(days=CHANNEL_DAYS)
        channel.eslatma_yuborilgan = False
        request.holat = "tasdiqlangan"
        payment.holat = "tasdiqlangan"
        payment.admin_id = callback.from_user.id
        payment.hal_qilingan = now
        await session.commit()
        clear_all_membership_cache()
        user_message = texts.CHANNEL_APPROVED
    elif payment.turi == "reklama":
        ad = await session.scalar(select(Ad).where(Ad.id == payment.ref_id).with_for_update())
        if ad is None or ad.holat != "kutilmoqda":
            await callback.answer("Reklama topilmadi yoki ko'rib chiqilgan.", show_alert=True)
            return
        first = await schedule_ad(session, ad, now)
        ad.holat = "faol"
        payment.holat = "tasdiqlangan"
        payment.admin_id = callback.from_user.id
        payment.hal_qilingan = now
        await session.commit()
        user_message = texts_ads.APPROVED.format(
            first=first.astimezone(ZoneInfo("Asia/Tashkent")).strftime("%d.%m.%Y %H:%M")
        )
    else:
        await callback.answer("Noma'lum to'lov turi.", show_alert=True)
        return
    try:
        await callback.bot.send_message(payment.user_id, user_message)
    except Exception:
        pass
    await callback.message.edit_caption(caption=(callback.message.caption or "") + "\n\n✅ TASDIQLANDI")
    await callback.answer("To'lov tasdiqlandi.")

@router.callback_query(F.data.startswith("payment:reject:"))
async def reject_payment(callback: CallbackQuery, session: AsyncSession):
    if not is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    payment_id = int(callback.data.rsplit(":", 1)[-1])
    payment = await session.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    if payment is None or payment.holat != "kutilmoqda":
        await callback.answer("Bu to'lov allaqachon ko'rib chiqilgan.", show_alert=True)
        return
    payment.holat = "rad"
    payment.admin_id = callback.from_user.id
    payment.rad_sababi = "Chek tasdiqlanmadi"
    payment.hal_qilingan = datetime.now(timezone.utc)
    reason = "\nSabab: Chek tasdiqlanmadi."
    user_message = texts.PAYMENT_REJECTED.format(reason=reason)
    if payment.turi == "kanal":
        request = await session.get(ChannelRequest, payment.ref_id)
        if request:
            request.holat = "rad"
        user_message = texts.CHANNEL_REJECTED.format(reason=reason)
    elif payment.turi == "reklama":
        ad = await session.get(Ad, payment.ref_id)
        if ad:
            ad.holat = "rad"
        user_message = texts_ads.REJECTED.format(reason=reason)
    await session.commit()
    settings = get_settings()
    try:
        await callback.bot.send_message(
            payment.user_id, user_message,
            reply_markup=admin_contact(settings.admin_username),
        )
    except Exception:
        pass
    await callback.message.edit_caption(caption=(callback.message.caption or "") + "\n\n❌ RAD ETILDI")
    await callback.answer("To'lov rad etildi.")
