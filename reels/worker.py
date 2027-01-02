"""Alohida VPS'da ishlaydigan Reels worker: python -m reels.worker."""
import asyncio
import base64
import hashlib
import logging
import shutil
import socket
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from aiogram import Bot, html
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup
from cryptography.fernet import Fernet, InvalidToken
from telethon import TelegramClient
from telethon.sessions import StringSession
from sqlalchemy import select, text

from bot import texts
from config import get_settings
from db.base import create_engine, make_sessionmaker
from db.models import Movie, MoviePlotSynopsis, MovieSceneNotes, ReelsJob, ReelsLesson, ReelsQuality, Transcript, WorkerSession
from bot.keyboards.movies import movie_post_keyboard
from reels.download import download_authorized_video
from reels.detect import detect_audio_activity, detect_scene_boundaries, probe_duration
from reels.queue import claim_next_job, extend_lease, fail_or_retry
from reels.render import render_clip
from reels.select_clips import choose_clips
from reels.transcribe import transcribe_to_uzbek
from reels.script import generate_commentary, generate_story_from_video
from reels.render_commentary import render_commentary_video
from reels.vision import describe_movie_scenes, load_cached_scene_notes, verify_placed_shots
from reels.quality import (
    inject_lessons,
    load_notes_file,
    pick_learning_examples,
    quality_payload,
    rate_rendered_reel,
    regenerate_lessons_text,
    save_notes_file,
)
from reels.shots import constrain_shot_plan, snap_shots_to_cuts
from reels.story_part import story_part_seconds

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("reels.worker")
LINK_MOVIE_POST_CAPTION = "🎬 <b>{title}</b>\n🔢 Kino kodi: <code>{code}</code>"


def _session_cipher(bot_token: str) -> Fernet:
    key = base64.urlsafe_b64encode(hashlib.sha256(bot_token.encode("utf-8")).digest())
    return Fernet(key)


def _encrypt_session(session_string: str, bot_token: str) -> str:
    return _session_cipher(bot_token).encrypt(session_string.encode("utf-8")).decode("ascii")


def _decrypt_session(encrypted: str, bot_token: str) -> str:
    return _session_cipher(bot_token).decrypt(encrypted.encode("ascii")).decode("utf-8")


async def telethon_client(sessionmaker, settings) -> TelegramClient:
    if not settings.api_id or not settings.api_hash or not settings.storage_channel_id:
        raise RuntimeError("Worker uchun API_ID, API_HASH va STORAGE_CHANNEL_ID kerak.")
    async with sessionmaker() as session:
        stored = await session.get(WorkerSession, 1)
        encrypted_session = stored.session_string if stored else ""
    try:
        session_string = _decrypt_session(encrypted_session, settings.bot_token) if encrypted_session else ""
    except (InvalidToken, ValueError):
        log.warning("Saqlangan Telethon sessiyasi ochilmadi; yangi sessiya yaratiladi.")
        session_string = ""
    client = TelegramClient(StringSession(session_string or ""), settings.api_id, settings.api_hash)
    await client.connect()
    if not await client.is_user_authorized():
        await client.disconnect()
        client = TelegramClient(StringSession(), settings.api_id, settings.api_hash)
        await client.start(bot_token=settings.bot_token)
        session_string = client.session.save()
        encrypted_session = _encrypt_session(session_string, settings.bot_token)
        async with sessionmaker() as session:
            stored = await session.get(WorkerSession, 1)
            if stored is None:
                session.add(WorkerSession(id=1, session_string=encrypted_session))
            else:
                stored.session_string = encrypted_session
            await session.commit()
    return client


def _preview_text(segments: list[dict]) -> str:
    lines = [texts.REELS_TRANSLATION_PREVIEW_TITLE, texts.REELS_TRANSLATION_PREVIEW_HINT]
    current_length = sum(len(line) for line in lines)
    for item in segments:
        if float(item["start"]) > 300:
            break
        stamp = int(item["start"])
        line = f"<code>{stamp//60:02}:{stamp%60:02}</code> {html.quote(str(item['text'])[:180])}"
        if current_length + len(line) + 1 > 3800:
            break
        lines.append(line)
        current_length += len(line) + 1
    return "\n".join(lines)


def _approval_keyboard(job_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Tarjima yaxshi — davom etish", callback_data=f"reels:approve:{job_id}")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"reels:reject:{job_id}")],
    ])


def _commentary_keyboard(job_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Sharhni tasdiqlash", callback_data=f"reels:commentary:approve:{job_id}")],
        [InlineKeyboardButton(text="✏️ Matnni tahrirlash", callback_data=f"reels:commentary:edit:{job_id}")],
        [InlineKeyboardButton(text="🔄 Qayta yozish", callback_data=f"reels:commentary:rewrite:{job_id}")],
        [InlineKeyboardButton(text="📝 Syujet qo'shish", callback_data=f"reels:commentary:plot:{job_id}")],
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data=f"reels:commentary:reject:{job_id}")],
    ])


def _commentary_preview(items: list[dict], job_id: int) -> str:
    lines = [
        f"🎙 <b>Sharhli Reels ssenariysi — vazifa #{job_id}</b>",
        "Ko'rib chiqing. Tahrirlash uchun bo'lak raqami va yangi matnni yuboring.",
        "",
    ]
    length = sum(len(line) + 1 for line in lines)
    for index, item in enumerate(items, 1):
        line = (
            f"<b>{index}.</b> <code>{int(item['boshi'])}–{int(item['oxiri'])} s</code> "
            f"{html.quote(str(item['matn']))}"
        )
        if length + len(line) + 1 > 3800:
            lines.append("<i>Qolgan matn qisqartirildi; to'liq ssenariy bazada saqlangan.</i>")
            break
        lines.append(line)
        length += len(line) + 1
    return "\n".join(lines)


def apply_transcript_approval(job: ReelsJob, *, processing: bool = False) -> None:
    """approve_transcript bilan bir xil: to'liq transkripsiyaga o'tkazadi."""
    job.holat = "processing" if processing else "pending"
    job.attempts = 0
    job.payload = {"step": "full_transcribe"}
    job.error_message = None
    if not processing:
        job.worker_id = None
        job.locked_until = None


def apply_commentary_approval(job: ReelsJob, *, processing: bool = False) -> bool:
    """commentary approve handler bilan bir xil: sharh renderiga o'tkazadi."""
    payload = dict(job.payload or {})
    if not payload.get("commentary"):
        return False
    payload["step"] = "render_commentary"
    job.payload = payload
    job.holat = "processing" if processing else "pending"
    job.attempts = 0
    job.error_message = None
    if not processing:
        job.worker_id = None
        job.locked_until = None
    return True


async def auto_advance_waiting_jobs(sessionmaker) -> int:
    """waiting_approval holatidagi vazifalarni avtomatik davom ettiradi."""
    advanced = 0
    async with sessionmaker() as session:
        jobs = (await session.scalars(
            select(ReelsJob).where(ReelsJob.holat == "waiting_approval")
        )).all()
        for job in jobs:
            if job.turi == "lavha":
                apply_transcript_approval(job)
                advanced += 1
            elif job.turi == "sharh" and apply_commentary_approval(job):
                advanced += 1
            else:
                log.warning("Avtomatik tasdiqlab bo'lmadi: vazifa %s turi %s", job.id, job.turi)
        await session.commit()
    if advanced:
        log.info("Avtomatik tasdiqlangan kutayotgan Reels vazifalari: %s", advanced)
    return advanced


async def _notify_admins(bot: Bot, admins: set[int], text: str, reply_markup=None) -> None:
    for admin_id in admins:
        try:
            await bot.send_message(admin_id, text, reply_markup=reply_markup)
        except Exception:
            log.exception("Adminga Reels xabari yuborilmadi: %s", admin_id)


async def _download_from_storage(client, storage_channel_id: int, message_id: int, path: Path) -> Path:
    message = await client.get_messages(storage_channel_id, ids=message_id)
    if message is None or not message.media:
        raise RuntimeError("Ombor kanalida kino videosi topilmadi.")
    result = await client.download_media(message, file=str(path))
    if not result:
        raise RuntimeError("Telegram'dan video yuklab olinmadi.")
    return Path(result)


def job_work_dir(job_id: int, kind: str) -> Path:
    path = Path("storage") / f"kino-{kind}-job-{job_id}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cleanup_job_work(job_id: int, kind: str, keep_source: bool = False) -> None:
    work = Path("storage") / f"kino-{kind}-job-{job_id}"
    if not work.exists():
        return
    source = work / "source.mp4"
    tts_cache = work / "tts-cache"
    scene_notes = work / "scene_notes.json"
    if keep_source and source.exists() and source.stat().st_size > 0:
        keep_names = {source.name, tts_cache.name, scene_notes.name}
        for child in work.iterdir():
            if child.name in keep_names or child.name.startswith(("shot-", "gap-")):
                continue
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink(missing_ok=True)
        return
    shutil.rmtree(work, ignore_errors=True)


def source_is_reusable(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 1024:
        return False
    try:
        return probe_duration(path) > 0
    except Exception:
        return False


async def ensure_job_source(client, storage_channel_id: int, message_id: int, work: Path) -> Path:
    source = work / "source.mp4"
    if source_is_reusable(source):
        log.info("Oldin yuklangan kino fayli qayta ishlatiladi: %s", source)
        return source
    source.unlink(missing_ok=True)
    return await _download_from_storage(client, storage_channel_id, message_id, source)


async def _deliver_clip_to_admins(
    job_id: int,
    sessionmaker,
    bot: Bot,
    admin_ids: set[int],
    clip_index: int,
    output: Path,
    caption: str,
) -> None:
    """Har bir lavha barcha adminlarga yetganini DB'da qayd etib boradi.

    Qisman muvaffaqiyat bo'lsa, keyingi urinishda avval olgan adminlarga
    videoni takror yubormaydi; faqat yetmagan adminlarga qayta urinadi.
    """
    recipients = sorted({int(admin_id) for admin_id in admin_ids})
    if not recipients:
        raise RuntimeError("Reels videolarini yuborish uchun ADMIN_IDS sozlanmagan.")

    async with sessionmaker() as session:
        job = await session.get(ReelsJob, job_id)
        if job is None:
            raise RuntimeError(f"Reels vazifasi topilmadi: {job_id}")
        payload = dict(job.payload or {})
        deliveries = dict(payload.get("deliveries") or {})
        clip_key = str(clip_index)
        delivered = {int(value) for value in deliveries.get(clip_key, [])}
        failures = []

        for admin_id in recipients:
            if admin_id in delivered:
                continue
            try:
                await bot.send_video(
                    admin_id,
                    FSInputFile(str(output)),
                    caption=caption,
                    supports_streaming=True,
                )
            except Exception as exc:
                log.exception("Tayyor Reels %s-adminga yuborilmadi: %s", clip_index, admin_id)
                failures.append(f"{admin_id}: {type(exc).__name__}: {exc}")
                continue

            delivered.add(admin_id)
            deliveries[clip_key] = sorted(delivered)
            payload["deliveries"] = deliveries
            job.payload = payload
            await session.commit()

        missing = sorted(set(recipients) - delivered)
        if missing:
            details = "; ".join(failures)
            raise RuntimeError(
                f"Reels {clip_index}-lavhasi barcha adminlarga yuborilmadi. "
                f"Yetmagan adminlar: {missing}. Xatolar: {details[:1200]}"
            )


async def _process_download(job_id: int, sessionmaker, client, settings, bot: Bot) -> None:
    async with sessionmaker() as session:
        job = await session.get(ReelsJob, job_id)
        movie = await session.get(Movie, job.movie_id)
        payload = dict(job.payload or {})
        url = payload.get("url") or movie.source_url
        code, title = movie.kod, movie.nom
        existing_message_id = movie.ombor_msg_id or 0
        poster_file_id = payload.get("poster_file_id")
    if existing_message_id:
        stored_message_id = existing_message_id
    else:
        storage_root = Path("storage")
        storage_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="kino-download-", dir=storage_root) as temp:
            video = await asyncio.to_thread(download_authorized_video, url, temp)
            sent = await client.send_file(
                settings.storage_channel_id, str(video),
                caption=f"Kino kodi: {code} — {title}",
                supports_streaming=True,
            )
            stored_message_id = sent.id
    async with sessionmaker() as session:
        movie = await session.get(Movie, job.movie_id)
        movie.ombor_msg_id = stored_message_id
        movie.source_url = None
        movie.holat = "faol"
        await session.commit()
    if settings.post_channel_id:
        async with sessionmaker() as session:
            movie = await session.get(Movie, job.movie_id)
            post_id = movie.post_msg_id
        if not post_id:
            try:
                me = await bot.get_me()
                caption = LINK_MOVIE_POST_CAPTION.format(title=html.quote(title), code=code)
                keyboard = movie_post_keyboard(me.username, code)
                if poster_file_id:
                    post = await bot.send_photo(settings.post_channel_id, poster_file_id, caption=caption, reply_markup=keyboard)
                else:
                    post = await bot.send_message(settings.post_channel_id, caption, reply_markup=keyboard)
                async with sessionmaker() as session:
                    movie = await session.get(Movie, job.movie_id)
                    movie.post_msg_id = post.message_id
                    await session.commit()
            except Exception:
                log.exception("Havoladan yuklangan kino kanalga post qilinmadi.")
                await _notify_admins(bot, settings.admins, texts.REELS_POST_FAILED)
    async with sessionmaker() as session:
        job = await session.get(ReelsJob, job_id)
        job.turi = "sharh"
        job.attempts = 0
        job.payload = {"step": "draft"}
        job.holat = "pending"
        job.worker_id = None
        job.locked_until = None
        await session.commit()
    await _notify_admins(bot, settings.admins, texts.REELS_JOB_DOWNLOADED.format(title=html.quote(title), code=code))


async def _process_reels(job_id: int, sessionmaker, client, settings, bot: Bot) -> None:
    async with sessionmaker() as session:
        job = await session.get(ReelsJob, job_id)
        movie = await session.get(Movie, job.movie_id)
        payload = dict(job.payload or {})
        step = payload.get("step", "transcribe")
        code, title, message_id = movie.kod, movie.nom, movie.ombor_msg_id
        transcript = await session.get(Transcript, movie.kod)
        segments = transcript.segments if step == "render" and transcript else None
    storage_root = Path("storage")
    storage_root.mkdir(parents=True, exist_ok=True)
    work = job_work_dir(job_id, "reels")
    keep_source = False
    try:
        video = await ensure_job_source(client, settings.storage_channel_id, message_id, work)
        if step in {"transcribe", "awaiting_transcript_approval"}:
            sample = await transcribe_to_uzbek(
                video, work, settings.groq_api_key, settings.deepseek_api_key,
                settings.deepseek_model, max_seconds=300,
                gemini_key=settings.gemini_api_key, gemini_model=settings.gemini_model,
            )
            async with sessionmaker() as session:
                transcript = await session.get(Transcript, code)
                if transcript is None:
                    session.add(Transcript(movie_id=code, segments=sample))
                else:
                    transcript.segments = sample
                job = await session.get(ReelsJob, job_id)
                if settings.reels_auto_approve:
                    apply_transcript_approval(job, processing=True)
                else:
                    job.holat = "waiting_approval"
                    job.attempts = 0
                    job.payload = {"step": "awaiting_transcript_approval"}
                    job.worker_id = None
                    job.locked_until = None
                await session.commit()
            if settings.reels_auto_approve:
                await _notify_admins(
                    bot, settings.admins,
                    texts.REELS_AUTO_PREPARING.format(title=html.quote(title)),
                )
                step = "full_transcribe"
            else:
                await _notify_admins(bot, settings.admins, _preview_text(sample), _approval_keyboard(job_id))
                return
        if step == "full_transcribe":
            segments = await transcribe_to_uzbek(
                video, work, settings.groq_api_key, settings.deepseek_api_key,
                settings.deepseek_model,
                gemini_key=settings.gemini_api_key, gemini_model=settings.gemini_model,
            )
            async with sessionmaker() as session:
                transcript = await session.get(Transcript, code)
                if transcript is None:
                    session.add(Transcript(movie_id=code, segments=segments))
                else:
                    transcript.segments = segments
                job = await session.get(ReelsJob, job_id)
                job.holat = "pending"
                job.attempts = 0
                job.payload = {"step": "render"}
                job.worker_id = None
                job.locked_until = None
                await session.commit()
            return
        if segments is None:
            raise RuntimeError(texts.REELS_TRANSCRIPT_MISSING)
        scenes, audio_points = await asyncio.gather(
            asyncio.to_thread(detect_scene_boundaries, video),
            asyncio.to_thread(detect_audio_activity, video),
        )
        duration = await asyncio.to_thread(probe_duration, video)
        clips = await asyncio.to_thread(
            choose_clips, segments, scenes, audio_points, duration,
            settings.deepseek_api_key, settings.deepseek_model,
        )
        for index, clip in enumerate(clips, 1):
            log.info(
                "Reels %s-lavha: %.1f–%.1f s. Sabab: %s",
                index, clip["boshi"], clip["oxiri"], clip.get("matn") or "Sabab yozilmagan",
            )
            output = work / f"reels-{index}.mp4"
            await asyncio.to_thread(render_clip, video, segments, clip, output, code)
            caption = texts.REELS_CLIP_CAPTION.format(
                title=html.quote(title), index=index, code=code,
                seconds=int(clip["oxiri"] - clip["boshi"]),
            )
            await _deliver_clip_to_admins(
                job_id, sessionmaker, bot, settings.admins, index, output, caption
            )
        async with sessionmaker() as session:
            job = await session.get(ReelsJob, job_id)
            job.holat = "completed"
            job.completed_at = datetime.now(timezone.utc)
            job.worker_id = None
            job.locked_until = None
            await session.commit()
        await _notify_admins(bot, settings.admins, texts.REELS_JOB_COMPLETED.format(title=html.quote(title), code=code))
    except Exception:
        keep_source = True
        raise
    finally:
        cleanup_job_work(job_id, "reels", keep_source=keep_source)


def _feedback_keyboard(job_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="👍 Yaxshi", callback_data=f"reels:quality:good:{job_id}"),
        InlineKeyboardButton(text="👎 Yomon", callback_data=f"reels:quality:bad:{job_id}"),
    ]])


async def _load_learning_text(sessionmaker, settings) -> str:
    async with sessionmaker() as session:
        rows = (await session.execute(
            select(ReelsQuality).order_by(ReelsQuality.created_at.desc()).limit(30)
        )).scalars().all()
        lesson = await session.get(ReelsLesson, 1)
    packed = [{
        "score": row.score,
        "notes": row.notes,
        "script": row.script,
        "owner_vote": row.owner_vote,
        "owner_comment": row.owner_comment,
    } for row in rows]
    good, bad = pick_learning_examples(packed)
    return inject_lessons("", lesson.lessons if lesson else "", good, bad)


async def _load_plot_synopsis(
    sessionmaker, movie_id: int, title: str, original_title: str = "", original_year: str = "",
) -> str:
    async with sessionmaker() as session:
        cached = await session.get(MoviePlotSynopsis, movie_id)
        if cached and cached.plot:
            return cached.plot
    from reels.wikipedia import fetch_plot_synopsis
    found = await asyncio.to_thread(
        fetch_plot_synopsis, original_title or title, original_year, None, original_title,
    )
    if not found:
        return ""
    async with sessionmaker() as session:
        session.add(MoviePlotSynopsis(
            movie_id=movie_id,
            lang=str(found.get("lang") or ""),
            page=str(found.get("page") or "")[:255],
            plot=str(found.get("plot") or ""),
        ))
        await session.commit()
    return str(found.get("plot") or "")


async def _load_movie_notes(sessionmaker, movie_id: int) -> list[dict]:
    async with sessionmaker() as session:
        cached = await session.get(MovieSceneNotes, movie_id)
        if cached and cached.notes:
            return list(cached.notes)
    return load_notes_file(movie_id)


async def _save_movie_notes(sessionmaker, movie_id: int, notes: list[dict]) -> None:
    if not notes:
        return
    save_notes_file(movie_id, notes)
    async with sessionmaker() as session:
        cached = await session.get(MovieSceneNotes, movie_id)
        if cached is None:
            session.add(MovieSceneNotes(movie_id=movie_id, notes=notes))
        else:
            cached.notes = notes
        await session.commit()


async def _refine_commentary_shots(video, commentary, work, settings, duration, notes=None, movie_id: int = 0) -> list[dict]:
    part = story_part_seconds(duration, settings.reels_story_part_minutes)
    try:
        from reels.detect import detect_shot_cuts_cached
        cuts = await asyncio.to_thread(detect_shot_cuts_cached, video, movie_id, work)
    except Exception:
        log.exception("Sahna kesish nuqtalari topilmadi; shotlar kesilmasdan qoladi.")
        cuts = []
    refined = []
    for item in commentary:
        shots = []
        for shot in item.get("shots") or []:
            shots.append({
                "boshi": float(shot.get("boshi", shot.get("start", 0.0))),
                "oxiri": float(shot.get("oxiri", shot.get("end", 0.0))),
                "start": float(shot.get("start", shot.get("boshi", 0.0))),
                "end": float(shot.get("end", shot.get("oxiri", 0.0))),
            })
        if cuts and shots:
            shots = snap_shots_to_cuts(shots, cuts, part)
        refined.append({**item, "shots": shots or item.get("shots") or []})
    refined = constrain_shot_plan(refined, part)
    if settings.gemini_api_key:
        refined = await asyncio.to_thread(
            verify_placed_shots, video, refined, work, settings.gemini_api_key,
            settings.gemini_model, part,
        )
        if cuts:
            snapped = []
            for item in refined:
                shots = snap_shots_to_cuts(item.get("shots") or [], cuts, part)
                snapped.append({**item, "shots": shots or item.get("shots") or []})
            refined = snapped
        refined = constrain_shot_plan(refined, part)
    from reels.hook import apply_visual_hook
    refined = apply_visual_hook(refined, notes or [], part)
    return refined


async def _store_quality_and_lessons(sessionmaker, settings, job_id, movie_id, output, work, commentary, pipeline) -> dict:
    script = " ".join(str(item.get("matn", "")) for item in commentary)
    try:
        reel_duration = await asyncio.to_thread(probe_duration, output)
    except Exception:
        reel_duration = 0.0
    qa = await asyncio.to_thread(
        rate_rendered_reel, output, script, work, settings.gemini_api_key,
        settings.gemini_model, settings.gemini_fallback_models, reel_duration,
    )
    payload = quality_payload(job_id, movie_id, qa.get("score"), str(qa.get("notes") or ""), script, pipeline)
    async with sessionmaker() as session:
        session.add(ReelsQuality(
            job_id=job_id,
            movie_id=movie_id,
            score=payload["score"],
            notes=payload["notes"],
            prompt_version=payload["prompt_version"],
            script=payload["script"],
            pipeline=pipeline,
        ))
        rows = (await session.execute(
            select(ReelsQuality).order_by(ReelsQuality.created_at.desc()).limit(20)
        )).scalars().all()
        packed = [{
            "score": row.score, "notes": row.notes, "owner_vote": row.owner_vote,
            "owner_comment": row.owner_comment,
        } for row in rows]
        lesson = await session.get(ReelsLesson, 1)
        previous = lesson.lessons if lesson else ""
        await session.commit()
    updated = await asyncio.to_thread(
        regenerate_lessons_text, previous, packed, settings.gemini_api_key,
        settings.gemini_model, settings.gemini_fallback_models,
    )
    if updated:
        async with sessionmaker() as session:
            lesson = await session.get(ReelsLesson, 1)
            if lesson is None:
                session.add(ReelsLesson(id=1, lessons=updated))
            else:
                lesson.lessons = updated
            await session.commit()
    return qa


async def _process_commentary(job_id: int, sessionmaker, client, settings, bot: Bot) -> None:
    async with sessionmaker() as session:
        job = await session.get(ReelsJob, job_id)
        if job is None:
            raise RuntimeError(f"Reels vazifasi topilmadi: {job_id}")
        movie = await session.get(Movie, job.movie_id)
        payload = dict(job.payload or {})
        step = payload.get("step", "draft")
        code, title, message_id = movie.kod, movie.nom, movie.ombor_msg_id
        original_title = movie.original_title or ""
        original_year = movie.original_year or ""
        transcript = await session.get(Transcript, code)

    storage_root = Path("storage")
    storage_root.mkdir(parents=True, exist_ok=True)
    work = job_work_dir(job_id, "commentary")
    keep_source = False
    try:
        video = await ensure_job_source(client, settings.storage_channel_id, message_id, work)
        duration = await asyncio.to_thread(probe_duration, video)

        if step in {"draft", "rewrite"}:
            commentary = None
            pipeline = "gemini-whole-movie"
            if settings.gemini_api_key:
                try:
                    cached_notes = await _load_movie_notes(sessionmaker, code)
                    learning = await _load_learning_text(sessionmaker, settings)
                    if not original_title and settings.gemini_api_key:
                        from reels.titles import identify_original_title
                        guessed, guessed_year, confidence = await asyncio.to_thread(
                            identify_original_title, title, cached_notes, list(transcript.segments or []) if transcript else [],
                            settings.gemini_api_key, settings.gemini_model, settings.gemini_fallback_models,
                        )
                        if guessed and confidence >= 0.55:
                            original_title, original_year = guessed, guessed_year
                            async with sessionmaker() as session:
                                movie_row = await session.get(Movie, code)
                                if movie_row is not None:
                                    movie_row.original_title = original_title
                                    movie_row.original_year = original_year or None
                                    await session.commit()
                    synopsis = await _load_plot_synopsis(
                        sessionmaker, code, title, original_title, original_year,
                    )
                    stored_segments = list(transcript.segments or []) if transcript else []
                    generated = await asyncio.to_thread(
                        generate_story_from_video,
                        video, work, duration, settings.gemini_api_key, settings.gemini_model,
                        str(payload.get("plot_context", "")),
                        settings.reels_story_part_minutes,
                        settings.deepseek_api_key, settings.deepseek_model,
                        settings.reels_deepseek_polish,
                        settings.gemini_fallback_models,
                        cached_notes,
                        learning,
                        settings.reels_min_words,
                        settings.reels_max_words,
                        settings.reels_chunk_minutes * 60.0,
                        synopsis,
                        stored_segments,
                    )
                    commentary, scene_notes, _summary, story_scores = generated
                    payload["story_scores"] = (story_scores or {}).get("winner") or {}
                    commentary = await _refine_commentary_shots(
                        video, commentary, work, settings, duration, scene_notes, code,
                    )
                    payload["scene_notes"] = scene_notes
                    payload["pipeline"] = pipeline
                    await _save_movie_notes(sessionmaker, code, scene_notes)
                except Exception:
                    log.exception("Gemini video sharhi ishlamadi; transkript va kadrlar zaxirasiga o'tiladi.")
                    commentary = None
                    pipeline = "transcript-keyframes"
            if commentary:
                async with sessionmaker() as session:
                    job = await session.get(ReelsJob, job_id)
                    job.payload = {
                        **payload,
                        "step": "awaiting_commentary_approval",
                        "commentary": commentary,
                        "pipeline": payload.get("pipeline", pipeline),
                    }
                    if settings.reels_auto_approve:
                        apply_commentary_approval(job, processing=True)
                    else:
                        job.holat = "waiting_approval"
                        job.attempts = 0
                        job.worker_id = None
                        job.locked_until = None
                        job.error_message = None
                    await session.commit()
                if settings.reels_auto_approve:
                    await _notify_admins(
                        bot, settings.admins,
                        texts.REELS_AUTO_PREPARING.format(title=html.quote(title)),
                    )
                    payload = {**payload, "step": "render_commentary", "commentary": commentary, "pipeline": payload.get("pipeline", pipeline)}
                    step = "render_commentary"
                else:
                    await _notify_admins(
                        bot, settings.admins, _commentary_preview(commentary, job_id),
                        _commentary_keyboard(job_id),
                    )
                    return
            if not commentary:
                stored_segments = list(transcript.segments or []) if transcript else []
                last_timestamp = float(stored_segments[-1].get("end", 0)) if stored_segments else 0.0
                # Old 5-minute approval preview is not a complete transcript; obtain the full movie text.
                needs_full_transcript = not stored_segments or last_timestamp < duration * 0.7
                if needs_full_transcript:
                    segments = await transcribe_to_uzbek(
                        video, work, settings.groq_api_key, settings.deepseek_api_key,
                        settings.deepseek_model,
                        gemini_key=settings.gemini_api_key, gemini_model=settings.gemini_model,
                    )
                    async with sessionmaker() as session:
                        transcript = await session.get(Transcript, code)
                        if transcript is None:
                            session.add(Transcript(movie_id=code, segments=segments))
                        else:
                            transcript.segments = segments
                        await session.commit()
                else:
                    segments = stored_segments
                scene_notes = load_cached_scene_notes(work, payload)
                if not scene_notes:
                    scene_notes = await asyncio.to_thread(
                        describe_movie_scenes, video, work, settings.gemini_api_key,
                        settings.gemini_model, duration, payload,
                    )
                if scene_notes:
                    payload["scene_notes"] = scene_notes
                    async with sessionmaker() as session:
                        job = await session.get(ReelsJob, job_id)
                        job.payload = {**payload, "scene_notes": scene_notes}
                        await session.commit()
                commentary = await asyncio.to_thread(
                    generate_commentary, segments, duration, settings.deepseek_api_key,
                    settings.deepseek_model, str(payload.get("plot_context", "")),
                    scene_notes, settings.reels_min_words, settings.reels_max_words,
                )
                commentary = await _refine_commentary_shots(
                    video, commentary, work, settings, duration, scene_notes, code,
                )
                payload["pipeline"] = "transcript-keyframes"
                async with sessionmaker() as session:
                    job = await session.get(ReelsJob, job_id)
                    job.payload = {
                        **payload,
                        "step": "awaiting_commentary_approval",
                        "commentary": commentary,
                        "scene_notes": scene_notes,
                        "pipeline": "transcript-keyframes",
                    }
                    if settings.reels_auto_approve:
                        apply_commentary_approval(job, processing=True)
                    else:
                        job.holat = "waiting_approval"
                        job.attempts = 0
                        job.worker_id = None
                        job.locked_until = None
                        job.error_message = None
                    await session.commit()
                if settings.reels_auto_approve:
                    await _notify_admins(
                        bot, settings.admins,
                        texts.REELS_AUTO_PREPARING.format(title=html.quote(title)),
                    )
                    payload = {**payload, "step": "render_commentary", "commentary": commentary, "pipeline": "transcript-keyframes"}
                    step = "render_commentary"
                else:
                    await _notify_admins(
                        bot, settings.admins, _commentary_preview(commentary, job_id),
                        _commentary_keyboard(job_id),
                    )
                    return

        if step != "render_commentary":
            raise RuntimeError(f"Noma'lum sharhli Reels bosqichi: {step}")
        commentary = payload.get("commentary") or []
        output = work / f"commentary-{code}.mp4"
        await render_commentary_video(
            video, commentary, output, code, work,
            scenes=payload.get("scene_notes") or [],
            crop_ratio=settings.reels_crop_ratio,
            subtitles=settings.reels_subtitles,
            tts_engine=settings.reels_tts_engine,
            gemini_key=settings.gemini_api_key,
            groq_key=settings.groq_api_key,
            tts_model=settings.gemini_tts_model,
            tts_fallback_model=settings.gemini_tts_fallback_model,
            tts_voice=settings.gemini_tts_voice,
            layout=settings.reels_layout,
            movie_title=title,
            original_audio_volume=settings.reels_original_audio_volume,
            bgm_volume=settings.reels_bgm_volume,
            bgm_enabled=str(settings.reels_bgm).strip().lower() not in {"0", "false", "off", "no"},
            hook_seconds=settings.reels_hook_seconds,
            watermark_removal=str(settings.reels_watermark_removal).strip().lower() not in {"0", "false", "off", "no"},
            movie_id=code,
        )
        qa_file = work / "render-qa.txt"
        render_qa = qa_file.read_text(encoding="utf-8").strip() if qa_file.exists() else ""
        voice_used = "noma'lum"
        voice_file = work / "tts-voice.txt"
        if voice_file.exists():
            voice_used = voice_file.read_text(encoding="utf-8").strip() or voice_used
        pipeline = str(payload.get("pipeline") or "noma'lum")
        qa = await _store_quality_and_lessons(
            sessionmaker, settings, job_id, code, output, work, commentary, pipeline,
        )
        score_text = "—" if qa.get("score") is None else f"{qa['score']:.1f}"
        from reels.hook import build_instagram_caption, first_sentence, render_cover_image
        hook = first_sentence(str((commentary[0] or {}).get("matn", ""))) if commentary else title
        shots = (commentary[0] or {}).get("shots") or [] if commentary else []
        if shots:
            cover_at = (float(shots[0].get("start", shots[0].get("boshi", 1.0))) + float(shots[0].get("end", shots[0].get("oxiri", 4.0)))) / 2.0
        else:
            cover_at = 8.0
        cover = work / f"cover-{code}.jpg"
        instagram_caption = build_instagram_caption(hook, title, code, title)
        try:
            await asyncio.to_thread(render_cover_image, video, cover, cover_at, hook, work)
        except Exception:
            log.exception("Reels muqovasi yaratilmadi.")
            cover = None
        caption = texts.REELS_COMMENTARY_CAPTION.format(
            title=html.quote(title), code=code, seconds=90,
        ) + f"\nYo'l: {html.quote(pipeline)}\nOvoz: {html.quote(voice_used)}\nQA: {score_text}"
        if render_qa:
            caption += f"\nRender QA: {html.quote(render_qa)}"
        winner = payload.get("story_scores") or {}
        if winner:
            caption += (
                f"\nSharh balli: {winner.get('score', '—')} "
                f"({winner.get('angle', '')})"
            )
        await _deliver_clip_to_admins(
            job_id, sessionmaker, bot, settings.admins, 3, output, caption
        )
        if cover is not None:
            for admin_id in sorted(settings.admins):
                try:
                    await bot.send_photo(
                        admin_id,
                        FSInputFile(str(cover)),
                        caption="Instagram muqovasi. Quyidagi izohni nusxa qiling.",
                    )
                except Exception:
                    log.exception("Muqova %s-adminga yuborilmadi.", admin_id)
        async with sessionmaker() as session:
            job = await session.get(ReelsJob, job_id)
            job.holat = "completed"
            job.completed_at = datetime.now(timezone.utc)
            job.worker_id = None
            job.locked_until = None
            job.payload = {**dict(job.payload or {}), "pipeline": pipeline, "qa_score": qa.get("score")}
            await session.commit()
        await _notify_admins(
            bot, settings.admins,
            texts.REELS_COMMENTARY_COMPLETED.format(title=html.quote(title), code=code)
            + f"\nYo'l: {pipeline}. Ovoz: {voice_used}. QA: {score_text}. Baholang:\n\n"
            + html.quote(instagram_caption),
            _feedback_keyboard(job_id),
        )
    except Exception:
        keep_source = True
        raise
    finally:
        cleanup_job_work(job_id, "commentary", keep_source=keep_source)


async def process_job(job_id: int, sessionmaker, client, settings, bot: Bot) -> None:
    async with sessionmaker() as session:
        job = await session.get(ReelsJob, job_id)
        kind = job.turi
    if kind == "yuklash":
        await _process_download(job_id, sessionmaker, client, settings, bot)
    elif kind == "lavha":
        async with sessionmaker() as session:
            job = await session.get(ReelsJob, job_id)
            job.turi = "sharh"
            job.payload = {"step": "draft"}
            await session.commit()
        await _process_commentary(job_id, sessionmaker, client, settings, bot)
    elif kind == "sharh":
        await _process_commentary(job_id, sessionmaker, client, settings, bot)
    else:
        raise RuntimeError(f"Noma'lum Reels vazifa turi: {kind}")


async def _heartbeat(sessionmaker, job_id: int, worker_id: str, lock_connection):
    while True:
        await asyncio.sleep(120)
        await extend_lease(sessionmaker, job_id, worker_id)
        await lock_connection.execute(text("SELECT 1"))


async def main():
    settings = get_settings()
    if not settings.api_id or not settings.api_hash:
        raise RuntimeError(texts.REELS_WORKER_CONFIG_ERROR)
    engine = create_engine(settings.db_url)
    sessionmaker = make_sessionmaker(settings.db_url, engine=engine)
    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    lock_connection = None
    client = None
    lock_acquired = False
    try:
        lock_connection = await engine.connect()
        lock_acquired = bool(await lock_connection.scalar(text("SELECT pg_try_advisory_lock(82910408)")))
        if not lock_acquired:
            raise RuntimeError(texts.REELS_WORKER_BUSY)
        Path("storage").mkdir(parents=True, exist_ok=True)
        client = await telethon_client(sessionmaker, settings)
        worker_id = socket.gethostname()
        log.info("Reels worker ishga tushdi: %s", worker_id)
        if settings.reels_auto_approve:
            await auto_advance_waiting_jobs(sessionmaker)
        while True:
            job_id = await claim_next_job(sessionmaker, worker_id)
            if job_id is None:
                await asyncio.sleep(5)
                await lock_connection.execute(text("SELECT 1"))
                continue
            heartbeat = asyncio.create_task(_heartbeat(sessionmaker, job_id, worker_id, lock_connection))
            try:
                await process_job(job_id, sessionmaker, client, settings, bot)
            except Exception as exc:
                log.exception("Reels vazifa xatosi: %s", job_id)
                final = await fail_or_retry(sessionmaker, job_id, str(exc))
                if final:
                    cleanup_job_work(job_id, "reels")
                    cleanup_job_work(job_id, "commentary")
                    await _notify_admins(
                        bot, settings.admins,
                        texts.REELS_JOB_FAILED.format(job_id=job_id, error=html.quote(str(exc)[:700])),
                    )
            finally:
                heartbeat.cancel()
                heartbeat_result = await asyncio.gather(heartbeat, return_exceptions=True)
                if heartbeat_result and isinstance(heartbeat_result[0], Exception):
                    raise heartbeat_result[0]
    finally:
        if client is not None:
            await client.disconnect()
        if lock_connection is not None:
            if lock_acquired:
                try:
                    await lock_connection.execute(text("SELECT pg_advisory_unlock(82910408)"))
                except Exception:
                    log.warning("Worker advisory lock avtomatik bo'shatiladi.")
            await lock_connection.close()
        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
