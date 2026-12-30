from bot.services.paid_channels import (
    CHANNEL_DAYS, CHANNEL_PRICE, PAID_CHANNEL_SLOTS, RESERVATION_MINUTES, has_free_slot,
)

def test_paid_channel_tariff():
    assert CHANNEL_PRICE == 40_000
    assert CHANNEL_DAYS == 14

def test_exactly_six_paid_places_are_available():
    assert PAID_CHANNEL_SLOTS == 6
    assert has_free_slot(0, 5)
    assert has_free_slot(3, 2)
    assert not has_free_slot(6, 0)
    assert not has_free_slot(4, 2)
    assert not has_free_slot(0, 6)

def test_reservation_is_thirty_minutes():
    assert RESERVATION_MINUTES == 30

def test_negative_slot_counts_are_rejected():
    assert not has_free_slot(-1, 0)
    assert not has_free_slot(0, -1)
