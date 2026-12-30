"""Reels navbati va tarjima namunasi uchun admin tasdig'i."""
from datetime import timezone
from zoneinfo import ZoneInfo

from aiogram import F, Router, html
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts
from config import get_settings
from db.models import Movie, ReelsJob

router = Router()
router.message.filter(F.chat.type == "private")
TZ = ZoneInfo("Asia/Tashkent")

def _is_admin(user_id: int) -> bool:
    return user_id in get_settings().admins


@router.message(Command("reels"))
async def reels_status(message: Message, session: AsyncSession):
    if not _is_admin(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    rows = (await session.execute(
        select(ReelsJob, Movie)
        .join(Movie, Movie.kod == ReelsJob.movie_id)
        .order_by(ReelsJob.created_at.desc(), ReelsJob.id.desc())
        .limit(10)
    )).all()
    if not rows:
        await message.answer(texts.REELS_QUEUE_EMPTY)
        return
    lines = [texts.REELS_QUEUE_TITLE]
    for job, movie in rows:
        created = job.created_at
        if created and created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        stamp = created.astimezone(TZ).strftime("%d.%m %H:%M") if created else "—"
        lines.append(
            f"\n<b>#{job.id}</b> — {html.quote(movie.nom)} (kod: <code>{movie.kod}</code>)"
            f"\n{texts.REELS_KINDS.get(job.turi, job.turi)} · {texts.REELS_STATUS.get(job.holat, job.holat)} · {stamp}"
        )
        if job.error_message and job.holat == "failed":
            lines.append(f"\nXato: {html.quote(job.error_message[:180])}")
    await message.answer("\n".join(lines))


@router.callback_query(F.data.startswith("reels:approve:"))
async def approve_transcript(callback: CallbackQuery, session: AsyncSession):
    if not _is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    try:
        job_id = int(callback.data.rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(texts.REELS_INVALID_JOB_ID, show_alert=True)
        return
    job = await session.get(ReelsJob, job_id)
    if job is None or job.holat != "waiting_approval":
        await callback.answer(texts.REELS_NOT_WAITING, show_alert=True)
        return
    job.holat = "pending"
    job.attempts = 0
    job.payload = {"step": "full_transcribe"}
    job.error_message = None
    await session.commit()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(texts.REELS_APPROVED.format(job_id=job_id))
    await callback.answer(texts.REELS_APPROVED_ALERT)


@router.callback_query(F.data.startswith("reels:reject:"))
async def reject_reels_job(callback: CallbackQuery, session: AsyncSession):
    if not _is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    try:
        job_id = int(callback.data.rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer("Noto'g'ri vazifa raqami.", show_alert=True)
        return
    job = await session.get(ReelsJob, job_id)
    if job is None or job.holat != "waiting_approval":
        await callback.answer("Bu vazifa tasdiq kutmayapti.", show_alert=True)
        return
    job.holat = "failed"
    job.error_message = texts.REELS_REJECTED_ERROR
    await session.commit()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(texts.REELS_REJECTED.format(job_id=job_id))
    await callback.answer(texts.REELS_REJECTED_ALERT)
