import random

import pytest

from reels.llm import backoff_seconds, parse_model_list
from reels.quality import apply_owner_feedback, inject_lessons, pick_learning_examples
from reels.script import repair_story_length, story_word_count
from reels.shots import constrain_shot_plan
from reels.story_part import chunk_windows


def test_backoff_uses_retry_after_and_jitter_bounds():
    assert backoff_seconds(0, "3") == 3.0
    rng = random.Random(1)
    delay = backoff_seconds(0, None, rng)
    assert 2.0 <= delay <= 2.5
    later = backoff_seconds(4, None, random.Random(2))
    assert 32.0 <= later <= 40.0
    assert backoff_seconds(8, None, random.Random(3)) <= 60.0


def test_parse_model_list_keeps_primary_then_fallbacks():
    assert parse_model_list("gemini-3.5-flash-lite", "gemini-2.5-flash-lite, gemini-2.0-flash") == [
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash-lite",
        "gemini-2.0-flash",
    ]


def test_word_range_repair_expands_and_trims_without_failing():
    short = "Josus oilasini himoya qiladi."
    long = " ".join(["Josus oilasini himoya qiladi"] * 80)

    def rewriter(action, text):
        if action == "expand":
            return text + " " + " ".join(["chunki xavf yaqinlashadi"] * 20)
        return " ".join(text.split()[:120])

    expanded = repair_story_length(short, rewriter, 90, 230)
    trimmed = repair_story_length(long, rewriter, 90, 230)
    assert 90 <= story_word_count(expanded) <= 230
    assert 90 <= story_word_count(trimmed) <= 230

    stuck = repair_story_length(short, lambda action, text: text, 90, 230, attempts=2)
    assert stuck == short


def test_shot_plan_constraints_cover_tts_without_overlap():
    items = [
        {"matn": "Birinchi gap.", "shots": [{"start": 1.0, "end": 2.0}]},
        {"matn": "Ikkinchi gap.", "shots": [{"start": 2.5, "end": 12.0}]},
        {"matn": "Uchinchi gap.", "shots": [{"start": 4.0, "end": 8.0}]},
    ]
    planned = constrain_shot_plan(items, 40.0, [8.0, 4.0, 3.5])
    previous = -0.01
    for index, item in enumerate(planned):
        shots = item["shots"]
        assert 1 <= len(shots) <= 4
        covered = 0.0
        for shot in shots:
            duration = shot["end"] - shot["start"]
            assert 0 <= shot["start"] < shot["end"] <= 40.0
            assert duration >= 1.5 - 0.01
            assert shot["start"] + 0.001 >= previous
            previous = shot["end"]
            covered += duration
        needed = [8.0, 4.0, 3.5][index]
        assert covered + 0.05 >= min(needed, 40.0 - shots[0]["start"])


def test_feedback_storage_and_lessons_injection():
    record = apply_owner_feedback({"job_id": 10, "score": 6}, "bad", "Hook kuchsiz")
    assert record["owner_vote"] == -1
    assert record["owner_comment"] == "Hook kuchsiz"
    good = apply_owner_feedback(record, "good")
    assert good["owner_vote"] == 1

    rows = [
        {"script": "Yaxshi hikoya matni", "score": 9, "owner_vote": 1, "notes": "zo'r"},
        {"script": "Yomon hikoya matni", "score": 4, "owner_vote": -1, "notes": "kadr tavsifi"},
    ]
    good_examples, bad_examples = pick_learning_examples(rows)
    prompt = inject_lessons("Asosiy prompt", "- Hook kuchli bo'lsin", good_examples, bad_examples)
    assert "Yaxshi namunalar" in prompt
    assert "Yaxshi hikoya matni" in prompt
    assert "kadr tavsifi" in prompt
    assert "Hook kuchli bo'lsin" in prompt


def test_chunk_windows_cover_whole_movie():
    windows = chunk_windows(30 * 60, 12 * 60)
    assert windows[0] == (0.0, 720.0)
    assert windows[-1][1] == 1800.0
    assert windows[1][0] == windows[0][1]
