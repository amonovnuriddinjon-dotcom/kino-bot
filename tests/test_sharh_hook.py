from reels.hook import (
    MAX_HOOK_WORDS,
    apply_visual_hook,
    build_instagram_caption,
    clamp_hook,
    first_sentence,
    hook_word_count,
    pick_best_hook,
    replace_first_sentence,
    select_visual_hook_shot,
    wrap_hook_lines,
)


def test_hook_is_clamped_to_twelve_words():
    long_hook = "Bu odam bitta xato tufayli oilasini ishini uyini va butun hayotini yoqotdi va endi qochadi"
    hook = clamp_hook(long_hook)
    assert hook_word_count(hook) <= MAX_HOOK_WORDS
    story = replace_first_sentence(
        "Josus uyga kirdi va xavfni sezdi. Keyin u yashirindi.",
        "Bu odam bitta xato tufayli hamma narsani yo'qotdi...",
    )
    assert hook_word_count(first_sentence(story)) <= MAX_HOOK_WORDS
    assert first_sentence(story).startswith("Bu odam")


def test_best_hook_prefers_question_or_stakes():
    chosen = pick_best_hook([
        "Bugun biz film haqida gaplashamiz.",
        "Bu odam bitta xato tufayli hamma narsani yo'qotdi...",
        "Nima uchun u oilasini yashirdi?",
    ])
    assert "film haqida" not in chosen.lower()
    assert hook_word_count(chosen) <= MAX_HOOK_WORDS


def test_visual_hook_avoids_movie_opening():
    notes = [
        {"start": 1.0, "end": 5.0, "visual_quality": 9, "excitement": 9, "emotion": "calm", "what": "ochilish"},
        {"start": 40.0, "end": 48.0, "visual_quality": 9, "excitement": 9, "emotion": "fear", "what": "quvish va xavf"},
        {"start": 80.0, "end": 86.0, "visual_quality": 3, "excitement": 3, "emotion": "calm", "what": "titr"},
    ]
    shot = select_visual_hook_shot(notes, 120.0)
    assert shot["start"] >= 8.0
    assert 3.0 <= shot["end"] - shot["start"] <= 7.05
    items = apply_visual_hook(
        [{"matn": "Nima uchun u qochdi?", "shots": [{"start": 0.5, "end": 4.0}]}],
        notes,
        120.0,
    )
    assert items[0]["shots"][0]["start"] >= 8.0


def test_instagram_caption_has_required_parts_and_hashtags():
    caption = build_instagram_caption(
        "Bu odam bitta xato tufayli hamma narsani yo'qotdi...",
        "Josus oilasini himoya qilishga majbur bo'ladi.",
        17,
        "Sinov kino",
    )
    assert "Kino kodi: 17" in caption
    assert "@amonov_kino_bot" in caption
    assert "Izohda yozing" in caption
    tags = [part for part in caption.split() if part.startswith("#")]
    assert 6 <= len(tags) <= 10
    assert "?" in caption.splitlines()[0]


def test_hook_overlay_wraps_to_three_lines():
    lines = wrap_hook_lines("Bu odam bitta xato tufayli hamma narsani yoqotdi")
    assert 1 <= len(lines) <= 3
