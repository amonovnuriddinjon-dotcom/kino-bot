"""Xavfsiz PostgreSQL backup/restore sinovi.

Manba bazasi o'zgartirilmaydi. Tiklash faqat nomi kino_restore_ bilan
boshlanadigan alohida, oldindan yaratilgan maqsad bazaga bajariladi.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse


def _connection(database_url: str) -> tuple[list[str], dict[str, str], str]:
    parsed = urlparse(database_url)
    if parsed.scheme not in {"postgres", "postgresql", "postgresql+asyncpg"}:
        raise ValueError("Faqat PostgreSQL DATABASE_URL ishlatiladi")
    database = unquote(parsed.path.lstrip("/"))
    if not parsed.hostname or not database:
        raise ValueError("DATABASE_URL host va baza nomini o'z ichiga olishi kerak")
    args = [
        "--host", parsed.hostname,
        "--port", str(parsed.port or 5432),
        "--username", unquote(parsed.username or ""),
        "--dbname", database,
    ]
    env = os.environ.copy()
    env["PGPASSWORD"] = unquote(parsed.password or "")
    sslmode = parse_qs(parsed.query).get("sslmode", [None])[0]
    if sslmode:
        env["PGSSLMODE"] = sslmode
    return args, env, database


def _run(args: list[str], env: dict[str, str]) -> str:
    result = subprocess.run(args, env=env, capture_output=True, text=True, check=False)
    if result.returncode:
        detail = (result.stderr or result.stdout)[-2500:]
        raise RuntimeError(f"{Path(args[0]).name} bajarilmadi: {detail}")
    return result.stdout


def _psql_value(connection_args: list[str], env: dict[str, str], sql: str) -> str:
    return _run(["psql", "-X", "-A", "-t", *connection_args, "-c", sql], env).strip()


def run_restore_drill(source_url: str, target_url: str, marker_key: str, marker_value: str) -> dict[str, str]:
    source_args, source_env, source_db = _connection(source_url)
    target_args, target_env, target_db = _connection(target_url)

    if not target_db.startswith("kino_restore_"):
        raise ValueError("Xavfsizlik uchun maqsad baza nomi kino_restore_ bilan boshlanishi shart")
    if source_db == target_db and source_args[:4] == target_args[:4]:
        raise ValueError("Manba va tiklash bazasi bir xil bo'lishi mumkin emas")
    if not marker_key.replace("_", "").isalnum() or not marker_value.replace("_", "").isalnum():
        raise ValueError("Tekshiruv belgisi faqat harf, raqam va pastki chiziqdan iborat bo'lsin")

    with tempfile.TemporaryDirectory(prefix="kino-restore-drill-") as temp_dir:
        dump_path = str(Path(temp_dir) / "restore-check.dump")
        dump_args = [
            "pg_dump", "--format=custom", "--no-owner", "--no-privileges",
            *source_args, "--file", dump_path,
        ]
        _run(dump_args, source_env)
        if not Path(dump_path).is_file() or Path(dump_path).stat().st_size == 0:
            raise RuntimeError("Zaxira fayli bo'sh yoki yaratilmagan")

        _run(["pg_restore", "--list", dump_path], source_env)
        _run([
            "pg_restore", "--exit-on-error", "--clean", "--if-exists",
            "--no-owner", "--no-privileges", *target_args,
            dump_path,
        ], target_env)

    table_query = (
        "SELECT count(*) FROM information_schema.tables "
        "WHERE table_schema='public' AND table_type='BASE TABLE'"
    )
    source_tables = _psql_value(source_args, source_env, table_query)
    target_tables = _psql_value(target_args, target_env, table_query)
    if not source_tables or source_tables != target_tables:
        raise RuntimeError(f"Jadvallar soni mos emas: manba={source_tables}, tiklangan={target_tables}")

    source_version = _psql_value(
        source_args, source_env, "SELECT version_num FROM alembic_version LIMIT 1"
    )
    target_version = _psql_value(
        target_args, target_env, "SELECT version_num FROM alembic_version LIMIT 1"
    )
    if not source_version or source_version != target_version:
        raise RuntimeError("Tiklangan bazadagi Alembic versiyasi manba bilan mos emas")

    marker_sql = (
        "SELECT value FROM settings WHERE key = "
        f"'{marker_key}'"
    )
    restored_marker = _psql_value(target_args, target_env, marker_sql)
    if restored_marker != marker_value:
        raise RuntimeError("Nazorat ma'lumoti zaxiradan tiklanmadi")

    return {
        "source_database": source_db,
        "restore_database": target_db,
        "tables": target_tables,
        "alembic_version": target_version,
        "data_marker": restored_marker,
        "result": "SUCCESS",
    }


def main() -> int:
    source = os.getenv("SOURCE_DATABASE_URL", "").strip()
    target = os.getenv("RESTORE_DATABASE_URL", "").strip()
    marker_key = os.getenv("RESTORE_DRILL_MARKER_KEY", "phase10_restore_probe")
    marker_value = os.getenv("RESTORE_DRILL_MARKER_VALUE", "verified")
    if not source or not target:
        print("SOURCE_DATABASE_URL va RESTORE_DATABASE_URL talab qilinadi.", file=sys.stderr)
        return 2
    try:
        result = run_restore_drill(source, target, marker_key, marker_value)
    except Exception as exc:
        print(f"RESTORE DRILL FAILED: {exc}", file=sys.stderr)
        return 1
    for key, value in result.items():
        print(f"{key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
