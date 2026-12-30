from datetime import datetime, timedelta, timezone

from bot.services.broadcasts import GAP, schedule_slots

NOW = datetime(2027, 1, 1, 0, 0, tzinfo=timezone.utc)  # Toshkentda 05:00


def test_fourteen_slots_over_seven_days():
    slots = schedule_slots(NOW, [])
    assert len(slots) == 14
    assert slots[0] == datetime(2027, 1, 1, 5, 0, tzinfo=timezone.utc)
    assert slots[1] == datetime(2027, 1, 1, 15, 0, tzinfo=timezone.utc)
    assert slots[-1] - slots[0] == timedelta(days=6, hours=10)


def test_busy_time_is_shifted_by_gap():
    first = schedule_slots(NOW, [])[0]
    assert schedule_slots(NOW, [first])[0] == first + GAP
    assert schedule_slots(NOW, [first, first + GAP])[0] == first + 2 * GAP


def test_all_new_slots_keep_twenty_minute_gap_from_each_other_and_existing():
    taken = [
        datetime(2027, 1, 1, 5, 0, tzinfo=timezone.utc),
        datetime(2027, 1, 2, 15, 20, tzinfo=timezone.utc),
    ]
    slots = schedule_slots(NOW, taken)
    assert len(slots) == 14
    for index, slot in enumerate(slots):
        assert all(abs(slot - reserved) >= GAP for reserved in taken)
        assert all(abs(slot - previous) >= GAP for previous in slots[:index])
