import asyncio
from types import SimpleNamespace

import pytest

from bot.services.payment_notifications import enqueue_payment_notifications, retry_delay


def test_payment_notification_outbox_creates_one_row_per_admin():
    class FakeSession:
        def __init__(self):
            self.rows = []
        def add(self, row):
            self.rows.append(row)

    from db.models import AdminPaymentNotification

    session = FakeSession()
    payment = SimpleNamespace(id=91)
    enqueue_payment_notifications(session, payment, {303, 101, 202})

    assert [row.admin_id for row in session.rows] == [101, 202, 303]
    assert all(isinstance(row, AdminPaymentNotification) for row in session.rows)
    assert all(row.payment_id == 91 for row in session.rows)


@pytest.mark.parametrize("attempts, expected", [(1, 5), (2, 10), (3, 20), (10, 3600), (20, 3600)])
def test_payment_notification_retry_delay_is_exponential_and_capped(attempts, expected):
    assert retry_delay(attempts) == expected


def test_supervisor_retries_after_background_task_crashes(monkeypatch):
    from bot.services.supervisor import supervise_loop

    calls = []
    sleeps = []

    async def broken_loop():
        calls.append("called")
        raise RuntimeError("temporary database error")

    async def stop_after_first_failure(delay):
        sleeps.append(delay)
        raise asyncio.CancelledError

    monkeypatch.setattr(asyncio, "sleep", stop_after_first_failure)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(supervise_loop("test-loop", broken_loop, initial_delay=3))

    assert calls == ["called"]
    assert sleeps == [3]


def test_broadcast_lock_helper_uses_postgres_session_lock():
    from bot.services.broadcasts import BROADCAST_LOCK_KEY, acquire_broadcast_lock

    class FakeConnection:
        async def scalar(self, statement, params):
            assert "pg_try_advisory_lock" in str(statement)
            assert params == {"key": BROADCAST_LOCK_KEY}
            return True

    assert asyncio.run(acquire_broadcast_lock(FakeConnection())) is True


def test_startup_check_reports_missing_admin_rights():
    from bot.services.startup_checks import check_channel_permissions

    class FakeBot:
        async def get_me(self):
            return SimpleNamespace(id=999)
        async def get_chat(self, chat_id):
            return SimpleNamespace(type="channel")
        async def get_chat_member(self, chat_id, user_id):
            return SimpleNamespace(status="member")
        async def send_message(self, chat_id, text):
            self.sent = (chat_id, text)

    settings = SimpleNamespace(post_channel_id=-1001, storage_channel_id=-1002, admins={101})
    bot = FakeBot()
    warnings = asyncio.run(check_channel_permissions(bot, settings))

    assert len(warnings) == 2
    assert "administratori emas" in warnings[0]
    assert bot.sent[0] == 101


def test_startup_check_accepts_admin_channels_with_post_permission():
    from bot.services.startup_checks import check_channel_permissions

    class FakeBot:
        async def get_me(self):
            return SimpleNamespace(id=999)
        async def get_chat(self, chat_id):
            return SimpleNamespace(type="channel")
        async def get_chat_member(self, chat_id, user_id):
            return SimpleNamespace(status="administrator", can_post_messages=True)

    settings = SimpleNamespace(post_channel_id=-1001, storage_channel_id=-1002, admins={101})
    assert asyncio.run(check_channel_permissions(FakeBot(), settings)) == []
