"""Reels navbati va tarjima namunasi uchun admin tasdig'i."""
from datetime import timezone
from zoneinfo import ZoneInfo

from aiogram import F, Router, html
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot import texts
from config import get_settings
from db.models import Movie, ReelsJob, ReelsQuality
from bot.states.reels import CommentaryEditState
from reels.script import replace_commentary_segment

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
        await callback.answer(texts.REELS_INVALID_JOB_ID, show_alert=True)
        return
    job = await session.get(ReelsJob, job_id)
    if job is None or job.holat != "waiting_approval":
        await callback.answer(texts.REELS_NOT_WAITING, show_alert=True)
        return
    job.holat = "failed"
    job.error_message = texts.REELS_REJECTED_ERROR
    await session.commit()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(texts.REELS_REJECTED.format(job_id=job_id))
    await callback.answer(texts.REELS_REJECTED_ALERT)



def _commentary_preview(items: list[dict], job_id: int) -> str:
    lines = [
        f"🎙 <b>Sharhli Reels ssenariysi — vazifa #{job_id}</b>",
        "Tahrirlash uchun bo'lak raqamini va yangi matnni yuboring.",
        "",
    ]
    length = sum(len(line) + 1 for line in lines)
    for index, item in enumerate(items, 1):
        line = (
            f"<b>{index}.</b> <code>{int(item['boshi'])}–{int(item['oxiri'])} s</code> "
            f"{html.quote(str(item['matn']))}"
        )
        if length + len(line) + 1 > 3800:
            lines.append("<i>Qolgan matn qisqartirildi.</i>")
            break
        lines.append(line)
        length += len(line) + 1
    return "\n".join(lines)


def _commentary_keyboard(job_id: int):
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Sharhni tasdiqlash", callback_data=f"reels:commentary:approve:{job_id}")],
        [InlineKeyboardButton(text="✏️ Matnni tahrirlash", callback_data=f"reels:commentary:edit:{job_id}")],
        [InlineKeyboardButton(text="🔄 Qayta yozish", callback_data=f"reels:commentary:rewrite:{job_id}")],
        [InlineKeyboardButton(text="📝 Syujet qo'shish", callback_data=f"reels:commentary:plot:{job_id}")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"reels:commentary:reject:{job_id}")],
    ])


@router.message(Command("addcommentary"))
async def add_commentary_job(message: Message, session: AsyncSession):
    if not _is_admin(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    from reels.titles import parse_addcommentary_args
    code, original_title, original_year = parse_addcommentary_args(message.text or "")
    if code is None:
        await message.answer("Foydalanish: /addcommentary KINO_KODI [Original title year]")
        return
    movie = await session.get(Movie, code)
    if movie is None or movie.holat != "faol" or not movie.ombor_msg_id:
        await message.answer("Bu kodda faol kino topilmadi yoki video omborda mavjud emas.")
        return
    if original_title:
        movie.original_title = original_title
        movie.original_year = original_year or None
    existing = (await session.execute(
        select(ReelsJob).where(
            ReelsJob.movie_id == code,
            ReelsJob.turi == "sharh",
            ReelsJob.holat.in_({"pending", "processing", "waiting_approval"}),
        ).limit(1)
    )).scalar_one_or_none()
    if existing:
        await message.answer(f"Bu kino uchun sharhli Reels allaqachon navbatda. Vazifa: #{existing.id}")
        return
    job = ReelsJob(movie_id=code, turi="sharh", holat="pending", payload={"step": "draft"})
    session.add(job)
    await session.commit()
    await message.answer(
        f"✅ <b>{html.quote(movie.nom)}</b> uchun sharhli Reels navbatga qo'shildi. "
        f"Vazifa: #{job.id}"
    )


@router.callback_query(F.data.startswith("reels:commentary:approve:"))
async def approve_commentary(callback: CallbackQuery, session: AsyncSession):
    if not _is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    try:
        job_id = int(callback.data.rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(texts.REELS_INVALID_JOB_ID, show_alert=True)
        return
    job = await session.get(ReelsJob, job_id)
    if job is None or job.turi != "sharh" or job.holat != "waiting_approval":
        await callback.answer(texts.REELS_NOT_WAITING, show_alert=True)
        return
    payload = dict(job.payload or {})
    if not payload.get("commentary"):
        await callback.answer("Sharh matni topilmadi.", show_alert=True)
        return
    payload["step"] = "render_commentary"
    job.payload = payload
    job.holat = "pending"
    job.attempts = 0
    job.error_message = None
    await session.commit()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer("✅ Sharh tasdiqlandi. Video tayyorlash navbatga qo'shildi.")
    await callback.answer("Tasdiqlandi.")


@router.callback_query(F.data.startswith("reels:commentary:edit:"))
async def edit_commentary_start(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    if not _is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    try:
        job_id = int(callback.data.rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(texts.REELS_INVALID_JOB_ID, show_alert=True)
        return
    job = await session.get(ReelsJob, job_id)
    if job is None or job.turi != "sharh" or job.holat != "waiting_approval":
        await callback.answer(texts.REELS_NOT_WAITING, show_alert=True)
        return
    await state.update_data(commentary_job_id=job_id)
    await state.set_state(CommentaryEditState.waiting_segment_text)
    await callback.message.answer(
        "Tahrirni quyidagi ko'rinishda yuboring:\n<b>3: yangi sharh matni</b>"
    )
    await callback.answer()


@router.message(CommentaryEditState.waiting_segment_text)
async def save_commentary_edit(message: Message, session: AsyncSession, state: FSMContext):
    if not _is_admin(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    data = await state.get_data()
    job = await session.get(ReelsJob, int(data.get("commentary_job_id", 0)))
    if job is None or job.holat != "waiting_approval":
        await state.clear()
        await message.answer(texts.REELS_NOT_WAITING)
        return
    raw = (message.text or "").strip()
    if ":" not in raw:
        await message.answer("Format noto'g'ri. Masalan: <b>3: yangi sharh matni</b>")
        return
    number, new_text = raw.split(":", 1)
    try:
        items = replace_commentary_segment(
            list((job.payload or {}).get("commentary") or []), int(number.strip()), new_text
        )
    except (ValueError, TypeError):
        await message.answer("Bo'lak raqami yoki matn noto'g'ri. Qayta yuboring.")
        return
    payload = dict(job.payload or {})
    payload["commentary"] = items
    job.payload = payload
    await session.commit()
    await state.clear()
    await message.answer(_commentary_preview(items, job.id), reply_markup=_commentary_keyboard(job.id))


@router.callback_query(F.data.startswith("reels:commentary:plot:"))
async def add_plot_context_start(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    if not _is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    try:
        job_id = int(callback.data.rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(texts.REELS_INVALID_JOB_ID, show_alert=True)
        return
    job = await session.get(ReelsJob, job_id)
    if job is None or job.turi != "sharh" or job.holat != "waiting_approval":
        await callback.answer(texts.REELS_NOT_WAITING, show_alert=True)
        return
    await state.update_data(commentary_job_id=job_id)
    await state.set_state(CommentaryEditState.waiting_plot_context)
    await callback.message.answer(
        "Syujet bo'yicha qo'shimcha izoh yuboring. DeepSeek undan faqat transkript tasdiqlagan joylarda foydalanadi."
    )
    await callback.answer()


@router.message(CommentaryEditState.waiting_plot_context)
async def save_plot_context(message: Message, session: AsyncSession, state: FSMContext):
    if not _is_admin(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    plot = (message.text or "").strip()
    if not plot or len(plot) > 3000:
        await message.answer("Syujet izohi 1–3000 belgi bo'lishi kerak.")
        return
    data = await state.get_data()
    job = await session.get(ReelsJob, int(data.get("commentary_job_id", 0)))
    if job is None or job.holat != "waiting_approval":
        await state.clear()
        await message.answer(texts.REELS_NOT_WAITING)
        return
    payload = dict(job.payload or {})
    payload["plot_context"] = plot
    payload["step"] = "rewrite"
    job.payload = payload
    job.holat = "pending"
    job.attempts = 0
    await session.commit()
    await state.clear()
    await message.answer("📝 Syujet izohi saqlandi. Sharh yangidan yozilmoqda.")


@router.callback_query(F.data.startswith("reels:commentary:rewrite:"))
async def rewrite_commentary(callback: CallbackQuery, session: AsyncSession):
    if not _is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    try:
        job_id = int(callback.data.rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(texts.REELS_INVALID_JOB_ID, show_alert=True)
        return
    job = await session.get(ReelsJob, job_id)
    if job is None or job.turi != "sharh" or job.holat != "waiting_approval":
        await callback.answer(texts.REELS_NOT_WAITING, show_alert=True)
        return
    payload = dict(job.payload or {})
    payload["step"] = "rewrite"
    job.payload = payload
    job.holat = "pending"
    job.attempts = 0
    await session.commit()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer("🔄 Sharh qayta yozish navbatiga qo'shildi.")
    await callback.answer("Qayta yozilmoqda.")


@router.callback_query(F.data.startswith("reels:commentary:reject:"))
async def reject_commentary(callback: CallbackQuery, session: AsyncSession):
    if not _is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    try:
        job_id = int(callback.data.rsplit(":", 1)[-1])
    except ValueError:
        await callback.answer(texts.REELS_INVALID_JOB_ID, show_alert=True)
        return
    job = await session.get(ReelsJob, job_id)
    if job is None or job.turi != "sharh" or job.holat != "waiting_approval":
        await callback.answer(texts.REELS_NOT_WAITING, show_alert=True)
        return
    job.holat = "failed"
    job.error_message = "Admin sharh ssenariysini bekor qildi."
    await session.commit()
    await callback.message.edit_reply_markup(reply_markup=None)
    await callback.message.answer(f"❌ Sharhli Reels vazifasi #{job_id} bekor qilindi.")
    await callback.answer("Bekor qilindi.")


async def _save_quality_vote(session: AsyncSession, job_id: int, vote: int, comment: str = "") -> ReelsQuality | None:
    job = await session.get(ReelsJob, job_id)
    if job is None:
        return None
    row = (await session.execute(
        select(ReelsQuality).where(ReelsQuality.job_id == job_id).order_by(ReelsQuality.id.desc())
    )).scalars().first()
    if row is None:
        row = ReelsQuality(
            job_id=job_id,
            movie_id=job.movie_id,
            prompt_version="whole-movie-v1",
            script=" ".join(str(item.get("matn", "")) for item in (job.payload or {}).get("commentary") or []),
            pipeline=str((job.payload or {}).get("pipeline") or ""),
        )
        session.add(row)
    row.owner_vote = vote
    if comment:
        row.owner_comment = comment[:1000]
    await session.commit()
    return row


@router.callback_query(F.data.startswith("reels:quality:"))
async def rate_commentary_quality(callback: CallbackQuery, session: AsyncSession, state: FSMContext):
    if not _is_admin(callback.from_user.id):
        await callback.answer(texts.ADMIN_ONLY, show_alert=True)
        return
    parts = (callback.data or "").split(":")
    if len(parts) != 4 or parts[2] not in {"good", "bad"}:
        await callback.answer(texts.REELS_INVALID_JOB_ID, show_alert=True)
        return
    try:
        job_id = int(parts[3])
    except ValueError:
        await callback.answer(texts.REELS_INVALID_JOB_ID, show_alert=True)
        return
    vote = 1 if parts[2] == "good" else -1
    row = await _save_quality_vote(session, job_id, vote)
    if row is None:
        await callback.answer("Vazifa topilmadi.", show_alert=True)
        return
    await state.set_state(CommentaryEditState.waiting_quality_comment)
    await state.update_data(quality_job_id=job_id)
    await callback.message.edit_reply_markup(reply_markup=None)
    label = "Yaxshi" if vote == 1 else "Yomon"
    await callback.message.answer(
        f"{label} deb belgilandi. Xohlasangiz, izoh yozing yoki /skip yuboring."
        + (" Masalan: ma'nosiz, faqat kadrni tasvirlaydi." if vote == -1 else "")
    )
    await callback.answer("Bahoyingiz saqlandi.")


@router.message(CommentaryEditState.waiting_quality_comment)
async def commentary_quality_comment(message: Message, session: AsyncSession, state: FSMContext):
    if not _is_admin(message.from_user.id):
        await message.answer(texts.ADMIN_ONLY)
        return
    data = await state.get_data()
    job_id = int(data.get("quality_job_id") or 0)
    text = (message.text or "").strip()
    await state.clear()
    if not job_id or text.lower() in {"/skip", "skip", "-"}:
        await message.answer("Izohsiz saqlandi.")
        return
    row = (await session.execute(
        select(ReelsQuality).where(ReelsQuality.job_id == job_id).order_by(ReelsQuality.id.desc())
    )).scalars().first()
    if row is None:
        await message.answer("Baho topilmadi.")
        return
    row.owner_comment = text[:1000]
    await session.commit()
    await message.answer("Izoh saqlandi. Keyingi sharhlar shu fikrdan o'rganadi.")
