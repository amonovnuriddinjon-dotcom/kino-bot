"""To'lov cheklarini adminlarga qayta urinish bilan yetkazish outbox xizmati."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot, html
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import or_, select

from bot import texts, texts_ads
from bot.keyboards.channels import channel_admin_review
from bot.keyboards.payments import payment_review
from config import get_settings
from db.models import Ad, AdminPaymentNotification, ChannelRequest, Payment, User

log = logging.getLogger(__name__)
LEASE = timedelta(minutes=2)
MAX_ATTEMPTS = 10


def enqueue_payment_notifications(session, payment: Payment, admin_ids: set[int]) -> None:
    """To'lov bilan bir tranzaksiyada har bir admin uchun navbat yozadi."""
    for admin_id in sorted(admin_ids):
        session.add(AdminPaymentNotification(payment_id=payment.id, admin_id=admin_id))


def retry_delay(attempts: int) -> int:
    """Xatolardan keyingi kutish: 5, 10, 20... maksimal 1 soat."""
    return min(5 * (2 ** max(0, attempts - 1)), 3600)


async def _claim_one(sessionmaker) -> tuple[int, int] | None:
    now = datetime.now(timezone.utc)
    async with sessionmaker() as session:
        query = select(AdminPaymentNotification).where(
            or_(
                (AdminPaymentNotification.holat == "pending") & (AdminPaymentNotification.next_attempt_at <= now),
                (AdminPaymentNotification.holat == "sending") & (AdminPaymentNotification.locked_until <= now),
            )
        ).order_by(AdminPaymentNotification.id).limit(1).with_for_update(skip_locked=True)
        row = await session.scalar(query)
        if row is None:
            return None
        row.holat = "sending"
        row.locked_until = now + LEASE
        row.attempts += 1
        payment = await session.get(Payment, row.payment_id)
        if payment is None:
            row.holat = "failed"
            row.last_error = "To'lov yozuvi topilmadi"
            row.locked_until = None
            await session.commit()
            return None
        user = await session.get(User, payment.user_id)
        ad = await session.get(Ad, payment.ref_id) if payment.turi == "reklama" and payment.ref_id else None
        channel = await session.get(ChannelRequest, payment.ref_id) if payment.turi == "kanal" and payment.ref_id else None
        payload = {
            "notification_id": row.id, "admin_id": row.admin_id,
            "payment_id": payment.id, "user_id": payment.user_id,
            "user_name": user.ism if user else str(payment.user_id),
            "username": user.username if user else None,
            "type": payment.turi, "ref_id": payment.ref_id, "amount": payment.summa,
            "file_id": payment.chek_file_id, "file_type": payment.chek_turi,
            "ad_message_id": ad.ombor_msg_id if ad else None,
            "channel_name": channel.nom if channel else "Kanal topilmadi",
            "channel_id": channel.chat_id if channel else None,
            "channel_url": channel.havola if channel else "Yopiq",
        }
        await session.commit()
        return payload


async def _send_notification(bot: Bot, payload: dict) -> None:
    user_label = html.quote(
        f"{payload['user_name']} (@{payload['username']})" if payload["username"] else payload["user_name"]
    )
    user_link = f"<a href='tg://user?id={payload['user_id']}'>{user_label}</a>"
    payment_id = payload["payment_id"]
    if payload["type"] == "kanal":
        caption = texts.CHANNEL_PAYMENT_REVIEW.format(
            id=payment_id, user=user_link, name=html.quote(payload["channel_name"]),
            chat_id=payload["channel_id"] or "—", url=html.quote(payload["channel_url"] or "Yopiq"),
        )
        keyboard = channel_admin_review(payment_id)
    elif payload["type"] == "reklama":
        caption = texts_ads.REVIEW.format(id=payment_id, user=user_link)
        keyboard = payment_review(payment_id)
        if payload["ad_message_id"] is None or not get_settings().storage_channel_id:
            raise RuntimeError("Reklama materiali yoki STORAGE_CHANNEL_ID topilmadi")
        await bot.copy_message(
            payload["admin_id"], get_settings().storage_channel_id, payload["ad_message_id"]
        )
    else:
        plan = "1 hafta" if payload["ref_id"] == 7 else "1 oy"
        caption = texts.PAYMENT_REVIEW.format(
            id=payment_id, user=user_link, plan=plan, amount=payload["amount"],
        )
        keyboard = payment_review(payment_id)
    if payload["file_type"] == "photo":
        await bot.send_photo(payload["admin_id"], payload["file_id"], caption=caption, reply_markup=keyboard)
    else:
        await bot.send_document(payload["admin_id"], payload["file_id"], caption=caption, reply_markup=keyboard)


async def _finish(notification_id: int, sessionmaker, *, error: Exception | None = None) -> None:
    now = datetime.now(timezone.utc)
    async with sessionmaker() as session:
        row = await session.get(AdminPaymentNotification, notification_id)
        if row is None or row.holat == "sent":
            return
        row.locked_until = None
        if error is None:
            row.holat = "sent"
            row.sent_at = now
            row.last_error = None
        else:
            row.last_error = str(error)[:1000]
            if row.attempts >= MAX_ATTEMPTS:
                row.holat = "failed"
                log.error("To'lov xabari %s %s urinishdan keyin yuborilmadi: %s", row.id, row.attempts, error)
            else:
                row.holat = "pending"
                row.next_attempt_at = now + timedelta(seconds=retry_delay(row.attempts))
        await session.commit()


async def payment_notification_loop(bot: Bot, sessionmaker) -> None:
    """Adminlarga to'lov xabarlarini navbat bilan yetkazadi; xatoda qayta urinadi."""
    while True:
        payload = await _claim_one(sessionmaker)
        if payload is None:
            await asyncio.sleep(2)
            continue
        try:
            await _send_notification(bot, payload)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            log.warning("To'lov xabari yuborilmadi: notification_id=%s", payload["notification_id"], exc_info=True)
            await _finish(payload["notification_id"], sessionmaker, error=error)
        else:
            await _finish(payload["notification_id"], sessionmaker)
