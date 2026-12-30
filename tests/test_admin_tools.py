from datetime import datetime, timezone
from urllib.parse import urlparse

import pytest

from bot.handlers.admin import money
from bot.services.backup import next_backup_time, pg_dump_arguments


def test_money_formatting():
    assert money(1234567) == "1 234 567 so'm"
    assert money(None) == "0 so'm"


def test_next_backup_time_is_tashkent_0030():
    now = datetime(2027, 1, 1, 18, 0, tzinfo=timezone.utc)
    assert next_backup_time(now) == datetime(2027, 1, 1, 19, 30, tzinfo=timezone.utc)


def test_next_backup_time_rolls_to_next_day_after_0030():
    now = datetime(2027, 1, 1, 20, 0, tzinfo=timezone.utc)
    assert next_backup_time(now) == datetime(2027, 1, 2, 19, 30, tzinfo=timezone.utc)


def test_pg_dump_keeps_password_out_of_command_arguments():
    args, env = pg_dump_arguments(
        "postgresql://backup-user:s%40cret@db.example.com:5433/kino?sslmode=require",
        "/tmp/kino.dump",
    )
    assert "backup-user" in args
    assert "s@cret" not in " ".join(args)
    assert env["PGPASSWORD"] == "s@cret"
    assert env["PGSSLMODE"] == "require"
    assert args[args.index("--port") + 1] == "5433"
    assert args[args.index("--dbname") + 1] == "kino"


def test_pg_dump_rejects_non_postgres_url():
    with pytest.raises(ValueError):
        pg_dump_arguments("sqlite:///kino.db", "/tmp/kino.dump")
