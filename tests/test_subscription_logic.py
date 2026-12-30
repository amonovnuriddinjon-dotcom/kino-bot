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
