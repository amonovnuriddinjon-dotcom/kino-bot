from reels.select_clips import pick_best, split_transcript


def test_transcript_is_split_without_losing_the_end():
    segments = [{"start": i * 5.0, "end": i * 5.0 + 4, "text": "gap " * 20} for i in range(100, 900)]
    chunks = split_transcript(segments, 7200.0)
    assert len(chunks) > 1
    assert chunks[0][0]["start"] == 500.0
    assert chunks[-1][-1]["end"] == 4499.0


def test_best_scored_non_overlapping_clips_win():
    rows = [
        (3.0, {"boshi": 10.0, "oxiri": 50.0}),
        (9.0, {"boshi": 900.0, "oxiri": 940.0}),
        (8.0, {"boshi": 920.0, "oxiri": 960.0}),
        (7.0, {"boshi": 400.0, "oxiri": 440.0}),
    ]
    assert [clip["boshi"] for clip in pick_best(rows)] == [400.0, 900.0]
