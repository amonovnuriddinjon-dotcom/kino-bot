"""PostgreSQL bazasining kunlik pg_dump zaxirasi."""
import asyncio
import logging
import os
import tempfile
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import FSInputFile

from config import get_settings

log = logging.getLogger(__name__)
TZ = ZoneInfo("Asia/Tashkent")


def next_backup_time(now: datetime) -> datetime:
    """Keyingi zaxira vaqtini Toshkent vaqti bilan 00:30 ga belgilaydi."""
    local = now.astimezone(TZ)
    target = datetime.combine(local.date(), time(0, 30), tzinfo=TZ)
    if target <= local:
        target += timedelta(days=1)
    return target.astimezone(timezone.utc)


def pg_dump_arguments(database_url: str, output_path: str) -> tuple[list[str], dict[str, str]]:
    """DATABASE_URL dan maxfiy parolni argumentga chiqarmasdan pg_dump sozlaydi."""
    parsed = urlparse(database_url)
    if parsed.scheme not in {"postgres", "postgresql", "postgresql+asyncpg"}:
        raise ValueError("DATABASE_URL PostgreSQL manzili bo'lishi kerak")
    if not parsed.hostname or not parsed.path.lstrip("/"):
        raise ValueError("DATABASE_URL ichida host va baza nomi bo'lishi kerak")
    query = parse_qs(parsed.query)
    args = [
        "pg_dump", "--format=custom", "--no-owner", "--no-privileges",
        "--host", parsed.hostname,
        "--port", str(parsed.port or 5432),
        "--username", unquote(parsed.username or ""),
        "--dbname", unquote(parsed.path.lstrip("/")),
        "--file", output_path,
    ]
    env = os.environ.copy()
    env["PGPASSWORD"] = unquote(parsed.password or "")
    sslmode = query.get("sslmode", [None])[0]
    if sslmode:
        env["PGSSLMODE"] = sslmode
    return args, env


async def create_backup(database_url: str, output_path: str) -> Path:
    args, env = pg_dump_arguments(database_url, output_path)
    process = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env
    )
    _, stderr = await process.communicate()
    if process.returncode != 0:
        detail = stderr.decode("utf-8", errors="replace")[-1500:]
        raise RuntimeError(f"pg_dump xato bilan tugadi: {detail}")
    path = Path(output_path)
    if not path.exists() or path.stat().st_size == 0:
        raise RuntimeError("pg_dump bo'sh zaxira faylini yaratdi")
    return path


async def daily_backup_loop(bot: Bot) -> None:
    """Har kuni 00:30 da zaxira olib, faylni barcha adminlarga yuboradi."""
    settings = get_settings()
    while True:
        now = datetime.now(timezone.utc)
        target = next_backup_time(now)
        await asyncio.sleep(max(1, (target - now).total_seconds()))
        stamp = datetime.now(TZ).strftime("%Y%m%d-%H%M%S")
        filename = f"kino-bot-backup-{stamp}.dump"
        try:
            with tempfile.TemporaryDirectory(prefix="kino-backup-") as directory:
                path = Path(directory) / filename
                await create_backup(settings.database_url, str(path))
                for admin_id in settings.admins:
                    try:
                        await bot.send_document(
                            admin_id,
                            FSInputFile(path, filename=filename),
                            caption=f"🗄 <b>Kino bot bazasi zaxirasi</b>\nSana: {datetime.now(TZ):%d.%m.%Y %H:%M}",
                        )
                    except TelegramAPIError:
                        log.exception("Zaxira faylini adminga yuborib bo'lmadi: %s", admin_id)
        except asyncio.CancelledError:
            raise
        except Exception as error:
            log.exception("Kunlik baza zaxirasida xato")
            for admin_id in settings.admins:
                try:
                    await bot.send_message(admin_id, f"⚠️ Kunlik zaxira yaratilmadi: {str(error)[:700]}")
                except TelegramAPIError:
                    log.exception("Zaxira xabari adminga yuborilmadi: %s", admin_id)
