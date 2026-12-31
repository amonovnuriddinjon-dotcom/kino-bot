from datetime import datetime, timedelta, timezone
from bot.services.subscriptions import PLANS

def test_subscription_prices_and_durations():
    assert PLANS["week"][1] == 20_000
    assert PLANS["week"][2] == timedelta(days=7)
    assert PLANS["month"][1] == 30_000
    assert PLANS["month"][2] == timedelta(days=30)

def test_subscription_extension_uses_later_of_now_or_old_expiry():
    now = datetime(2026, 12, 30, tzinfo=timezone.utc)
    expired = now - timedelta(days=2)
    active_expiry = now + timedelta(days=3)
    assert max(now, expired) + PLANS["week"][2] == now + timedelta(days=7)
    assert max(now, active_expiry) + PLANS["month"][2] == now + timedelta(days=33)

def test_unknown_plan_is_not_configured():
    assert "year" not in PLANS


def test_grant_subscription_locks_user_row_before_reading_active_subscription():
    import asyncio
    from types import SimpleNamespace

    from bot.services.subscriptions import grant_subscription

    class FakeResult:
        def scalar_one_or_none(self):
            return None

    class FakeSession:
        def __init__(self):
            self.statements = []
            self.added = []

        async def execute(self, statement):
            self.statements.append(str(statement))
            return FakeResult()

        def add(self, row):
            self.added.append(row)

    session = FakeSession()
    now = datetime(2026, 12, 31, tzinfo=timezone.utc)
    subscription = asyncio.run(grant_subscription(session, 12345, "week", now))

    assert len(session.statements) == 2
    assert "FROM users" in session.statements[0]
    assert "FOR UPDATE" in session.statements[0]
    assert "FROM subscriptions" in session.statements[1]
    assert "FOR UPDATE" in session.statements[1]
    assert subscription.user_id == 12345
    assert subscription.boshlanish == now
    assert subscription.tugash == now + timedelta(days=7)
    assert session.added == [subscription]
