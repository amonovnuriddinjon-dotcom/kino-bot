from reels.picture import (
    build_delogo_filter,
    clip_needs_trim,
    median_crop,
    merge_boxes,
    parse_blackdetect,
)
from reels.subtitles import karaoke_ass_text, karaoke_groups, write_ass_file
from reels.titles import parse_addcommentary_args, parse_original_title


def test_median_crop_from_cropdetect_samples():
    crops = [
        (1920, 800, 0, 140),
        (1920, 804, 0, 138),
        (1920, 804, 0, 138),
        (1920, 804, 0, 138),
        (1918, 802, 0, 138),
    ]
    assert median_crop(crops) == (1920, 804, 0, 138)


def test_watermark_boxes_merge_and_delogo_filter():
    merged = merge_boxes([(10, 10, 40, 16), (46, 12, 30, 14), (800, 20, 50, 18)])
    assert len(merged) == 2
    graph = build_delogo_filter(merged, 1920, 1080)
    assert graph.count("delogo=") == 2
    assert "x=10" in graph


def test_hook_ass_ends_at_configured_seconds(tmp_path):
    chunks = [{
        "start": 0.0, "end": 7.5, "text": "Bu odam qotil",
        "words": [
            {"text": "Bu", "start": 0.0, "end": 0.4},
            {"text": "odam", "start": 0.4, "end": 0.9},
        ],
    }]
    path = write_ass_file(chunks, tmp_path / "hook.ass", hook_text="Bu odam qotil", hook_seconds=2.5, title_text="Tuzoq")
    text = path.read_text(encoding="utf-8")
    assert "Hook" in text
    assert "0:00:02.50" in text
    assert "0:00:07.50,Hook" not in text


def test_black_frame_trim_uses_blackdetect_output():
    stderr = "black_start:0 black_end:0.12 black_duration:0.12\nblack_start:3.90 black_end:4.00"
    assert parse_blackdetect(stderr)[0] == (0.0, 0.12)
    start, end = clip_needs_trim(stderr, 4.0)
    assert start >= 0.12
    assert end <= 3.90


def test_karaoke_ass_highlights_current_word():
    words = [
        {"text": "Bu", "start": 0.0, "end": 0.3},
        {"text": "odam", "start": 0.3, "end": 0.7},
        {"text": "qotil", "start": 0.7, "end": 1.1},
    ]
    groups = karaoke_groups(words, 2, 5)
    assert 1 <= len(groups) <= 2
    text = karaoke_ass_text(groups[0], 1)
    assert r"\c&H0000FFFF&" in text
    assert "odam" in text


def test_addcommentary_args_parse_original_title():
    code, title, year = parse_addcommentary_args("/addcommentary 11 Trap 2024")
    assert code == 11
    assert title == "Trap"
    assert year == "2024"
    parsed_title, parsed_year = parse_original_title("Original: Trap 2024")
    assert parsed_title == "Trap"
    assert parsed_year == "2024"
    caption_title, caption_year = parse_original_title("Tuzoq (Trap, 2024)")
    assert caption_title == "Trap"
    assert caption_year == "2024"
