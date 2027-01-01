import pytest

from reels.download import validate_source_url
from reels.select_clips import validate_clips


def test_rejects_non_http_video_links():
    with pytest.raises(ValueError):
        validate_source_url("file:///etc/passwd")


def test_rejects_localhost_video_links():
    with pytest.raises(ValueError):
        validate_source_url("http://localhost/video.mp4")


def test_validates_two_clips_and_orders_them():
    clips = validate_clips([
        {"boshi": 80, "oxiri": 125, "matn": "Ikkinchi lavha"},
        {"boshi": 10, "oxiri": 50, "matn": "Birinchi lavha"},
    ], 200)
    assert len(clips) == 2
    assert clips[0]["boshi"] == 10


@pytest.mark.parametrize("clips", [
    [{"boshi": 0, "oxiri": 20}, {"boshi": 40, "oxiri": 80}],
    [{"boshi": 0, "oxiri": 50}],
    [{"boshi": -1, "oxiri": 40}, {"boshi": 50, "oxiri": 90}],
    [{"boshi": 0, "oxiri": 50}, {"boshi": 40, "oxiri": 90}],
])
def test_rejects_invalid_clip_sets(clips):
    with pytest.raises(ValueError):
        validate_clips(clips, 120)


def test_rejects_clips_in_opening_or_ending_credits():
    with pytest.raises(ValueError, match="ochilish yoki yakun"):
        validate_clips([
            {"boshi": 1, "oxiri": 40, "matn": "Ochilish"},
            {"boshi": 50, "oxiri": 90, "matn": "O'rta"},
        ], 200)
    with pytest.raises(ValueError, match="ochilish yoki yakun"):
        validate_clips([
            {"boshi": 20, "oxiri": 60, "matn": "O'rta"},
            {"boshi": 150, "oxiri": 195, "matn": "Yakun"},
        ], 200)


def _dialogue_segments():
    segments = []
    cursor = 8.0
    lines = [
        "Qahramon eshikni ochadi.",
        "Do'sti: Sen qayerda eding?",
        "Ular bir-biriga qaraydi.",
        "Portlash ovozi eshitiladi.",
        "Qahramon: Yugur!",
        "Ikkalasi zinadan tushadi.",
        "Do'sti kulib yuboradi.",
        "Qahramon jiddiy javob beradi.",
        "Ular mashinaga o'tirishadi.",
        "Quvg'in boshlanadi.",
        "Do'sti: Tezroq hayda!",
        "Mashina buriladi.",
        "Qahramon orqaga qaraydi.",
        "Xavf yaqinlashadi.",
        "Ular to'siqdan sakraydi.",
        "Do'sti yengil nafas oladi.",
    ]
    for line in lines:
        segments.append({"start": cursor, "end": cursor + 4.5, "text": line})
        cursor += 5.0
    return segments


def test_snap_clip_to_sentence_boundaries_adds_padding():
    from reels.select_clips import snap_clip_to_sentences

    segments = _dialogue_segments()
    start, end = snap_clip_to_sentences(9.2, 41.0, segments, 200)

    assert start == pytest.approx(7.7)
    assert end == pytest.approx(42.8)
    assert 30 <= end - start <= 60


def test_refine_clips_snaps_and_keeps_non_overlapping_dialogue():
    from reels.select_clips import refine_clips

    segments = _dialogue_segments()
    extra = []
    cursor = 100.0
    for index in range(12):
        extra.append({
            "start": cursor,
            "end": cursor + 4.0,
            "text": f"Ikkinchi sahna gapi {index + 1}: personajlar bahslashadi.",
        })
        cursor += 4.5
    clips = refine_clips(
        [
            {"boshi": 9.4, "oxiri": 41.2, "matn": "Quvg'in boshlanadi, hook kuchli."},
            {"boshi": 101.0, "oxiri": 140.0, "matn": "Bahs kulminatsiyaga chiqadi."},
        ],
        segments + extra,
        220,
    )

    assert clips[0]["boshi"] < 9.4
    assert clips[0]["oxiri"] > 41.2
    assert clips[0]["oxiri"] <= clips[1]["boshi"]
    assert "Quvg'in" in clips[0]["matn"]


def test_refine_clips_rejects_mostly_narration():
    from reels.select_clips import refine_clips

    segments = [
        {"start": 10 + index * 5, "end": 14 + index * 5, "text": "Hikoya qiluvchi voqeani tushuntiradi."}
        for index in range(10)
    ]
    with pytest.raises(ValueError, match="Yaroqli lavha qolmadi"):
        refine_clips(
            [
                {"boshi": 12, "oxiri": 48, "matn": "Rivoyat"},
                {"boshi": 60, "oxiri": 100, "matn": "Yana rivoyat"},
            ],
            segments,
            200,
        )


def _long_dialogue_segments(duration: float = 240.0) -> list[dict]:
    segments = []
    cursor = 8.0
    index = 1
    while cursor + 4.0 < duration - 10:
        segments.append({
            "start": cursor,
            "end": cursor + 4.0,
            "text": f"Personajlar {index}-gapda bahslashadi va harakat qiladi.",
        })
        cursor += 5.0
        index += 1
    return segments


@pytest.mark.parametrize("raw_clips", [
    [{"boshi": 20, "oxiri": 40, "matn": "Qisqa"}, {"boshi": 90, "oxiri": 110, "matn": "Yana qisqa"}],
    [{"boshi": 20, "oxiri": 95, "matn": "Uzun"}, {"boshi": 120, "oxiri": 195, "matn": "Yana uzun"}],
    [{"boshi": 15, "oxiri": 135, "matn": "Juda uzun"}, {"boshi": 140, "oxiri": 200, "matn": "O'rtacha uzun"}],
])
def test_salvage_normalizes_out_of_range_deepseek_clips(raw_clips):
    from reels.select_clips import salvage_clips

    clips = salvage_clips(raw_clips, _long_dialogue_segments(), 240)

    assert clips
    for clip in clips:
        length = clip["oxiri"] - clip["boshi"]
        assert 30 <= length <= 60
        assert clip["boshi"] >= 240 * 0.03
        assert clip["oxiri"] <= 240 * 0.92
    if len(clips) == 2:
        assert clips[0]["oxiri"] <= clips[1]["boshi"]


def test_choose_clips_accepts_out_of_range_deepseek_output(monkeypatch):
    import json

    from reels import select_clips

    class FakeMessage:
        content = json.dumps([
            {"boshi": 20, "oxiri": 40, "matn": "20 soniyalik taklif"},
            {"boshi": 100, "oxiri": 220, "matn": "120 soniyalik taklif"},
        ])

    class FakeChoice:
        message = FakeMessage()

    class FakeResponse:
        choices = [FakeChoice()]

    class FakeCompletions:
        def create(self, **kwargs):
            return FakeResponse()

    class FakeChat:
        completions = FakeCompletions()

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.chat = FakeChat()

    monkeypatch.setattr(select_clips, "OpenAI", FakeClient)
    clips = select_clips.choose_clips(
        _long_dialogue_segments(), [20.0, 80.0, 140.0], [25.0, 110.0, 150.0],
        240, "test-key",
    )

    assert clips
    for clip in clips:
        assert 30 <= clip["oxiri"] - clip["boshi"] <= 60


def test_choose_clips_retries_with_error_and_falls_back(monkeypatch):
    from reels import select_clips

    prompts = []

    class FakeMessage:
        content = "not-json"

    class FakeChoice:
        message = FakeMessage()

    class FakeResponse:
        choices = [FakeChoice()]

    class FakeCompletions:
        def create(self, **kwargs):
            prompts.append(kwargs["messages"][1]["content"])
            return FakeResponse()

    class FakeChat:
        completions = FakeCompletions()

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.chat = FakeChat()

    monkeypatch.setattr(select_clips, "OpenAI", FakeClient)
    clips = select_clips.choose_clips(
        _long_dialogue_segments(), [30.0, 90.0, 150.0], [40.0, 100.0, 160.0],
        240, "test-key",
    )

    assert len(prompts) == 3
    assert "Oldingi javob yaroqsiz edi" in prompts[1]
    assert "Ruxsat etilgan oraliq" in prompts[1]
    assert clips
    for clip in clips:
        assert 30 <= clip["oxiri"] - clip["boshi"] <= 60
        assert "Zaxira tanlov" in clip["matn"]


def test_telethon_session_is_encrypted_at_rest():
    from cryptography.fernet import InvalidToken
    from reels.worker import _decrypt_session, _encrypt_session

    plain = "test-telethon-string-session"
    encrypted = _encrypt_session(plain, "12345:bot-token-secret")
    assert encrypted != plain
    assert _decrypt_session(encrypted, "12345:bot-token-secret") == plain
    with pytest.raises(InvalidToken):
        _decrypt_session(encrypted, "different-bot-token")


def test_preview_segments_are_limited_to_300_seconds():
    from reels.transcribe import _limit_segments

    segments = [
        {"start": 10, "end": 12, "text": "Birinchi"},
        {"start": 298, "end": 305, "text": "Oxirgi"},
        {"start": 300, "end": 310, "text": "Limitdan tashqari"},
    ]
    limited = _limit_segments(segments, 300)

    assert limited == [
        {"start": 10, "end": 12, "text": "Birinchi"},
        {"start": 298, "end": 300, "text": "Oxirgi"},
    ]


@pytest.mark.parametrize(
    ("offset", "duration", "expected"),
    [(0, 300, 300), (250, 300, 50), (300, 300, 0)],
)
def test_preview_chunk_never_exceeds_effective_duration(offset, duration, expected):
    from reels.transcribe import _chunk_length

    assert _chunk_length(offset, duration) == expected


def test_preview_text_constants_use_real_newlines():
    from bot import texts

    assert "\\n" not in texts.ADD_MOVIE_SOURCE_PROMPT
    assert "\n" in texts.ADD_MOVIE_SOURCE_PROMPT
    assert "\\n" not in texts.REELS_CLIP_CAPTION
    assert texts.REELS_CLIP_CAPTION.count("\n") == 2


def test_link_movie_post_caption_uses_a_real_newline():
    from reels.worker import LINK_MOVIE_POST_CAPTION

    caption = LINK_MOVIE_POST_CAPTION.format(title="Sinov kino", code=42)

    assert "\\n" not in caption
    assert caption == "🎬 <b>Sinov kino</b>\n🔢 Kino kodi: <code>42</code>"


def test_reels_job_failed_message_uses_a_real_newline():
    from bot.texts import REELS_JOB_FAILED

    message = REELS_JOB_FAILED.format(job_id=7, error="Sinov xatosi")

    assert "\\n" not in message
    assert message == "❌ Reels vazifasi 7 3 marta urinishdan so'ng bajarilmadi.\nSinov xatosi"


def test_reels_delivery_retries_only_admins_who_did_not_receive_video(tmp_path):
    import asyncio

    from reels.worker import _deliver_clip_to_admins

    class FakeJob:
        payload = {"step": "render"}

    class FakeSession:
        def __init__(self, job):
            self.job = job

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def get(self, model, job_id):
            return self.job

        async def commit(self):
            return None

    class FakeSessionMaker:
        def __init__(self, job):
            self.job = job

        def __call__(self):
            return FakeSession(self.job)

    class FakeBot:
        def __init__(self):
            self.failures = {101}
            self.calls = []

        async def send_video(self, chat_id, video, caption, supports_streaming):
            self.calls.append(chat_id)
            if chat_id in self.failures:
                raise RuntimeError("Telegram vaqtincha ishlamadi")

    job = FakeJob()
    sessionmaker = FakeSessionMaker(job)
    bot = FakeBot()
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"test-video")

    with pytest.raises(RuntimeError, match="barcha adminlarga yuborilmadi"):
        asyncio.run(_deliver_clip_to_admins(
            7, sessionmaker, bot, {101, 202}, 1, video, "Sinov lavha"
        ))

    assert job.payload["deliveries"]["1"] == [202]
    bot.failures.clear()
    asyncio.run(_deliver_clip_to_admins(
        7, sessionmaker, bot, {101, 202}, 1, video, "Sinov lavha"
    ))

    assert bot.calls == [101, 202, 101]
    assert job.payload["deliveries"]["1"] == [101, 202]


def test_reels_delivery_requires_at_least_one_admin():
    import asyncio

    from reels.worker import _deliver_clip_to_admins

    with pytest.raises(RuntimeError, match="ADMIN_IDS"):
        asyncio.run(_deliver_clip_to_admins(
            7, None, None, set(), 1, None, "Sinov lavha"
        ))


def _valid_commentary_items():
    sentence = "Bu voqea qahramonning hayotini o'zgartiradi va keyingi qaroriga kuchli ta'sir ko'rsatadi, chunki u kutilmagan sinovga duch kelib, muhim tanlov qilishga majbur bo'ladi."
    return [
        {"boshi": index * 12, "oxiri": index * 12 + 8, "matn": sentence}
        for index in range(10)
    ]


def test_validates_commentary_script_and_keeps_timeline_order():
    from reels.script import validate_commentary

    items = validate_commentary(_valid_commentary_items(), 180)

    assert len(items) == 10
    assert items[0]["boshi"] == 0
    assert items[-1]["oxiri"] == 116


def test_repairs_commentary_outside_movie_duration():
    from reels.script import repair_commentary

    items = _valid_commentary_items()
    items[-1]["oxiri"] = 181
    repaired = repair_commentary(items, 180)

    assert repaired[-1]["oxiri"] <= 180
    assert all(2 <= item["oxiri"] - item["boshi"] <= 18 for item in repaired)


def test_repairs_overlapping_commentary_video_segments():
    from reels.script import repair_commentary

    items = _valid_commentary_items()
    items[1]["boshi"] = 5
    repaired = repair_commentary(items, 180)

    assert repaired[1]["boshi"] >= repaired[0]["oxiri"]
    assert len(repaired) >= 8


def test_repair_commentary_splits_long_and_merges_short_segments():
    from reels.script import repair_commentary

    sentence = "Bu voqea qahramonning hayotini o'zgartiradi va keyingi qaroriga kuchli ta'sir ko'rsatadi."
    items = [
        {"boshi": 0, "oxiri": 40, "matn": sentence + " " + sentence},
        {"boshi": 41, "oxiri": 41.5, "matn": sentence},
        {"boshi": 50, "oxiri": 58, "matn": sentence},
        {"boshi": 60, "oxiri": 68, "matn": sentence},
        {"boshi": 70, "oxiri": 78, "matn": sentence},
        {"boshi": 80, "oxiri": 88, "matn": sentence},
        {"boshi": 90, "oxiri": 98, "matn": sentence},
        {"boshi": 100, "oxiri": 108, "matn": sentence},
    ]
    repaired = repair_commentary(items, 180)

    assert 8 <= len(repaired) <= 24
    assert all(2 <= item["oxiri"] - item["boshi"] <= 18.05 for item in repaired)
    assert all(item["oxiri"] <= 180 for item in repaired)


def test_repair_commentary_expands_too_few_segments():
    from reels.script import repair_commentary

    sentence = "Bu voqea qahramonning hayotini o'zgartiradi va keyingi qaroriga kuchli ta'sir ko'rsatadi."
    items = [
        {"boshi": index * 20, "oxiri": index * 20 + 16, "matn": sentence}
        for index in range(4)
    ]
    repaired = repair_commentary(items, 180)

    assert len(repaired) >= 8
    assert all(2 <= item["oxiri"] - item["boshi"] <= 18.05 for item in repaired)


def test_new_movies_enqueue_commentary_by_default():
    from bot.handlers.movies import default_reels_job

    kind, payload = default_reels_job(False)
    assert kind == "sharh"
    assert payload == {"step": "draft"}
    link_kind, link_payload = default_reels_job(True, "https://example.com/v.mp4", "poster")
    assert link_kind == "yuklash"
    assert link_payload["url"] == "https://example.com/v.mp4"


def test_commentary_render_uses_720x1280_centered_frame():
    from reels.render_commentary import FRAME_HEIGHT, FRAME_WIDTH, build_commentary_filter, parse_crop_ratio

    graph = build_commentary_filter((1920, 804, 0, 138), parse_crop_ratio("4:3"), "letterbox")
    assert FRAME_WIDTH == 1080
    assert FRAME_HEIGHT == 1920
    assert "crop=1920:804:0:138" in graph
    assert "scale=1080:-2" in graph
    assert "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black" in graph
    crop_graph = build_commentary_filter(None, parse_crop_ratio("4:3"), "crop")
    assert "min(iw,ih*1.333333)" in crop_graph
    assert parse_crop_ratio("4:3") == pytest.approx(4 / 3)


def test_scene_sampling_caps_and_keeps_ends():
    from reels.vision import sample_scenes, scene_ranges

    ranges = scene_ranges([0, 10, 20, 30], 40)
    assert ranges[0] == (0.0, 10.0)
    assert ranges[-1][1] == 40
    sampled = sample_scenes([(float(i), float(i + 1)) for i in range(300)], 200)
    assert len(sampled) == 200
    assert sampled[0] == (0.0, 1.0)
    assert sampled[-1] == (299.0, 300.0)


def test_commentary_edit_changes_only_requested_segment():
    from reels.script import replace_commentary_segment

    items = _valid_commentary_items()
    replacement = "Yangi sharh matni qahramonning muhim qarorini aniq va sodda tushuntirib beradi."
    updated = replace_commentary_segment(items, 3, replacement)

    assert updated[2]["matn"] == replacement
    assert items[2]["matn"] != replacement
    assert updated[0] == items[0]


def test_commentary_edit_rejects_invalid_segment_number():
    from reels.script import replace_commentary_segment

    with pytest.raises(ValueError, match="Bunday sharh bo'lagi"):
        replace_commentary_segment(_valid_commentary_items(), 99, "Matn yetarli darajada uzun bo'lishi kerak.")


def test_commentary_voice_is_uzbek_sardor():
    from reels.tts import VOICE

    assert VOICE == "uz-UZ-SardorNeural"


def test_commentary_duration_bounds_accept_owner_reference_length():
    from reels.render_commentary import MAX_TOTAL_SECONDS, MIN_TOTAL_SECONDS

    assert MIN_TOTAL_SECONDS == 45.0
    assert MAX_TOTAL_SECONDS == 120.0
    assert MIN_TOTAL_SECONDS <= 105.7 <= MAX_TOTAL_SECONDS


def test_choose_kept_indices_drops_lowest_interest_middle_segments():
    from reels.render_commentary import choose_kept_indices

    items = [
        {"matn": "Hook juda muhim va uzunroq kirish gapi shu yerda.", "excitement": 9},
        {"matn": "Qisqa.", "excitement": 2},
        {"matn": "O'rtacha qiziq sahna haqida gap.", "excitement": 5},
        {"matn": "Yana bir o'rta sahna.", "excitement": 3},
        {"matn": "Cliffhanger va davomi botda.", "excitement": 8},
    ]
    durations = [20.0, 25.0, 30.0, 28.0, 22.0]
    kept = choose_kept_indices(items, durations, max_total=120)

    assert kept[0] == 0
    assert kept[-1] == 4
    assert 1 not in kept
    assert sum(durations[i] for i in kept) <= 120
    assert kept == [0, 2, 3, 4]


def test_choose_kept_indices_never_drops_hook_or_ending():
    from reels.render_commentary import choose_kept_indices

    items = [
        {"matn": "Hook"},
        {"matn": "Orta bir"},
        {"matn": "Orta ikki"},
        {"matn": "Oxiri"},
    ]
    durations = [40.0, 40.0, 40.0, 40.0]
    kept = choose_kept_indices(items, durations, max_total=90)

    assert kept[0] == 0
    assert kept[-1] == 3
    assert len(kept) == 2


def test_tts_cache_path_is_stable_for_same_text_and_rate(tmp_path):
    from reels.render_commentary import tts_cache_path

    first = tts_cache_path(tmp_path, "Salom dunyo", "+10%")
    second = tts_cache_path(tmp_path, "Salom dunyo", "+10%")
    other = tts_cache_path(tmp_path, "Salom dunyo", "+20%")

    assert first == second
    assert first != other
    assert first.parent.name == "tts-cache"


def test_cleanup_keeps_tts_cache_with_source(tmp_path, monkeypatch):
    from reels.worker import cleanup_job_work, job_work_dir

    monkeypatch.chdir(tmp_path)
    work = job_work_dir(9, "commentary")
    source = work / "source.mp4"
    source.write_bytes(b"x" * 2048)
    cache = work / "tts-cache"
    cache.mkdir()
    clip = cache / "abc.mp3"
    clip.write_bytes(b"voice")
    leftover = work / "voice-01.mp3"
    leftover.write_bytes(b"tmp")
    shot = work / "shot-01-01.mp4"
    shot.write_bytes(b"shot")
    notes = work / "scene_notes.json"
    notes.write_text("[]", encoding="utf-8")

    cleanup_job_work(9, "commentary", keep_source=True)

    assert source.exists()
    assert clip.exists()
    assert shot.exists()
    assert notes.exists()
    assert not leftover.exists()


def test_clip_filter_keeps_native_aspect_without_overlays():
    from reels.render import NATIVE_SCALE_FILTER, build_clip_filter

    graph = build_clip_filter()

    assert graph == f"[0:v]{NATIVE_SCALE_FILTER}[v]"
    assert "min(1920,iw)" in graph
    assert "min(1080,ih)" in graph
    assert "1080:1920" not in graph
    assert "force_original_aspect_ratio=increase" not in graph
    assert "subtitles" not in graph
    assert "drawtext" not in graph
    assert "boxblur" not in graph
    assert "overlay" not in graph
    assert "split=" not in graph


def test_clip_filter_applies_letterbox_crop_before_native_scale():
    from reels.render import NATIVE_SCALE_FILTER, build_clip_filter

    graph = build_clip_filter((1920, 804, 0, 138))

    assert graph == f"[0:v]crop=1920:804:0:138,{NATIVE_SCALE_FILTER}[v]"
    assert "crop=1080:1920" not in graph


def test_render_command_keeps_audio_encoding_and_stable_times():
    from pathlib import Path

    from reels.render import build_clip_filter, build_render_command

    graph = build_clip_filter((1920, 804, 0, 138))
    command = build_render_command(
        Path("/tmp/source.mp4"), 144.757, 37.50999999999999, graph, Path("/tmp/reels-1.mp4")
    )

    assert command[command.index("-ss") + 1] == "144.757"
    assert command[command.index("-t") + 1] == "37.510"
    assert command[command.index("-filter_complex") + 1] == graph
    assert command[command.index("-map") + 1] == "[v]"
    assert "0:a?" in command
    assert command[command.index("-c:v") + 1] == "libx264"
    assert command[command.index("-preset") + 1] == "veryfast"
    assert command[command.index("-crf") + 1] == "27"
    assert command[command.index("-maxrate") + 1] == "3M"
    assert command[command.index("-bufsize") + 1] == "6M"
    assert command[command.index("-pix_fmt") + 1] == "yuv420p"
    assert command[command.index("-c:a") + 1] == "aac"
    assert command[command.index("-b:a") + 1] == "128k"
    assert command[command.index("-movflags") + 1] == "+faststart"
    assert "subtitles" not in graph
    assert "drawtext" not in graph


SAMPLE_CROPDETECT = """
[Parsed_cropdetect_0 @ 0x1] x1:0 x2:1919 y1:138 y2:941 w:1920 h:804 x:0 y:138 crop=1920:804:0:138
[Parsed_cropdetect_0 @ 0x1] x1:0 x2:1919 y1:138 y2:941 w:1920 h:804 x:0 y:138 crop=1920:804:0:138
[Parsed_cropdetect_0 @ 0x1] x1:0 x2:1919 y1:136 y2:941 w:1920 h:806 x:0 y:136 crop=1920:806:0:136
"""


def test_parse_cropdetect_output_reads_crop_boxes():
    from reels.render import parse_cropdetect_output

    crops = parse_cropdetect_output(SAMPLE_CROPDETECT)

    assert crops == [(1920, 804, 0, 138), (1920, 804, 0, 138), (1920, 806, 0, 136)]
    assert parse_cropdetect_output("") == []
    assert parse_cropdetect_output(None) == []
    assert parse_cropdetect_output(b"no crop here") == []


def test_choose_crop_prefers_most_common_then_largest_area():
    from reels.render import choose_crop

    most_common = choose_crop(
        [(1920, 804, 0, 138), (1920, 804, 0, 138), (1920, 800, 0, 140)],
        1920,
        1080,
    )
    tied_largest = choose_crop(
        [(1920, 800, 0, 140), (1920, 804, 0, 138)],
        1920,
        1080,
    )

    assert most_common == (1920, 804, 0, 138)
    assert tied_largest == (1920, 804, 0, 138)


def test_choose_crop_rounds_to_even_and_falls_back_when_unreliable():
    from reels.render import choose_crop, round_even, sanitize_crop

    assert round_even(803) == 804
    assert round_even(137) == 136
    assert sanitize_crop((1919, 803, 1, 137), 1920, 1080) == (1920, 804, 0, 136)
    assert choose_crop([], 1920, 1080) is None
    assert choose_crop([(1920, 1080, 0, 0), (1918, 1078, 0, 0)], 1920, 1080) is None
    assert choose_crop([(640, 360, 100, 100)], 1920, 1080) is None
    assert choose_crop([(1920, 804, 0, 138)], 0, 1080) is None


def test_detect_letterbox_crop_falls_back_when_probe_or_ffmpeg_fails(monkeypatch):
    from pathlib import Path

    from reels.render import detect_letterbox_crop

    monkeypatch.setattr("reels.render.probe_video_size", lambda video: None)
    assert detect_letterbox_crop(Path("/tmp/missing.mp4"), 1.0, 30.0) is None

    monkeypatch.setattr("reels.render.probe_video_size", lambda video: (1920, 1080))
    monkeypatch.setattr("reels.render._cropdetect_sample", lambda *args, **kwargs: [])
    assert detect_letterbox_crop(Path("/tmp/source.mp4"), 1.0, 30.0) is None


def test_render_clip_uses_detected_crop_and_skips_srt(tmp_path, monkeypatch):
    from pathlib import Path

    from reels.render import render_clip

    commands = []

    def fake_run(command):
        commands.append(command)
        Path(command[-1]).write_bytes(b"rendered-clip")

    monkeypatch.setattr("reels.render.detect_letterbox_crop", lambda *args, **kwargs: (1920, 804, 0, 138))
    monkeypatch.setattr("reels.render.run_ffmpeg", fake_run)

    output = tmp_path / "reels-1.mp4"
    result = render_clip(
        tmp_path / "source.mp4",
        [{"start": 1.0, "end": 2.0, "text": "Salom"}],
        {"boshi": 10.0, "oxiri": 40.0},
        output,
        17,
    )

    graph = commands[0][commands[0].index("-filter_complex") + 1]
    assert result == output
    assert output.read_bytes() == b"rendered-clip"
    assert "crop=1920:804:0:138" in graph
    assert "min(1920,iw)" in graph
    assert "1080:1920" not in graph
    assert "subtitles" not in graph
    assert "drawtext" not in graph
    assert list(tmp_path.glob("*.srt")) == []


def _ffmpeg_available() -> bool:
    import shutil

    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


@pytest.mark.skipif(not _ffmpeg_available(), reason="ffmpeg/ffprobe kerak")
def test_render_clip_fills_frame_and_removes_baked_letterbox(tmp_path):
    import subprocess

    from reels.render import detect_letterbox_crop, parse_cropdetect_output, render_clip

    source = tmp_path / "letterbox.mp4"
    output = tmp_path / "reels-1.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=1920x804:rate=25:duration=4",
            "-f", "lavfi", "-i", "sine=frequency=880:duration=4",
            "-vf", "pad=1920:1080:0:138:black", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(source),
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )

    crop = detect_letterbox_crop(source, 0.2, 3.2)
    render_clip(source, [], {"boshi": 0.2, "oxiri": 3.4}, output, 11)

    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=p=0", str(output),
        ],
        check=True, capture_output=True, text=True,
    )
    detect = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-i", str(output),
            "-vf", "cropdetect=limit=24:round=2:reset=0", "-an", "-f", "null", "-",
        ],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    crops = parse_cropdetect_output(detect.stderr)

    assert crop == (1920, 804, 0, 138)
    assert probe.stdout.strip() == "1920,804"
    assert crops
    assert crops[-1] == (1920, 804, 0, 0)
    audio = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(output),
        ],
        check=True, capture_output=True, text=True,
    )
    assert audio.stdout.strip() == "audio"


def test_render_clip_falls_back_to_full_frame_when_cropdetect_fails(tmp_path, monkeypatch):
    from pathlib import Path

    from reels.render import render_clip

    commands = []

    def fake_run(command):
        commands.append(command)
        Path(command[-1]).write_bytes(b"rendered-clip")

    monkeypatch.setattr("reels.render.detect_letterbox_crop", lambda *args, **kwargs: None)
    monkeypatch.setattr("reels.render.run_ffmpeg", fake_run)

    render_clip(
        tmp_path / "source.mp4",
        [],
        {"boshi": 0.0, "oxiri": 32.0},
        tmp_path / "reels-1.mp4",
        3,
    )

    graph = commands[0][commands[0].index("-filter_complex") + 1]
    from reels.render import NATIVE_SCALE_FILTER

    assert graph == f"[0:v]{NATIVE_SCALE_FILTER}[v]"


def test_ffmpeg_failure_includes_stderr_tail(monkeypatch):
    from reels.render import run_ffmpeg

    class FakeResult:
        returncode = 234
        stderr = (
            b"[AVFilterGraph] No option name near ' 1:fontcolor=white'\n"
            b"Error parsing global options: Invalid argument\n"
        )

    monkeypatch.setattr("reels.render.subprocess.run", lambda *args, **kwargs: FakeResult())

    try:
        run_ffmpeg(["ffmpeg", "-version"])
        raise AssertionError("FFmpeg xatosi kutilgan edi")
    except RuntimeError as exc:
        message = str(exc)
        assert "234" in message
        assert "No option name near" in message
        assert "Invalid argument" in message


def test_failed_job_keeps_downloaded_source_for_retry(tmp_path, monkeypatch):
    from reels.worker import cleanup_job_work, job_work_dir

    monkeypatch.chdir(tmp_path)
    work = job_work_dir(7, "reels")
    source = work / "source.mp4"
    source.write_bytes(b"x" * 2048)
    leftover = work / "reels-1.mp4"
    leftover.write_bytes(b"clip")

    cleanup_job_work(7, "reels", keep_source=True)

    assert source.exists()
    assert not leftover.exists()

    cleanup_job_work(7, "reels")
    assert not work.exists()


def test_reusable_source_requires_readable_video(tmp_path, monkeypatch):
    from reels.worker import source_is_reusable

    missing = tmp_path / "missing.mp4"
    tiny = tmp_path / "tiny.mp4"
    tiny.write_bytes(b"abc")
    video = tmp_path / "source.mp4"
    video.write_bytes(b"x" * 2048)

    monkeypatch.setattr("reels.worker.probe_duration", lambda path: 12.5)

    assert source_is_reusable(missing) is False
    assert source_is_reusable(tiny) is False
    assert source_is_reusable(video) is True


class _FakeJob:
    def __init__(self, job_id, turi, holat, payload):
        self.id = job_id
        self.turi = turi
        self.holat = holat
        self.payload = payload
        self.attempts = 2
        self.error_message = "eski"
        self.worker_id = "worker-1"
        self.locked_until = "lock"


def test_apply_transcript_approval_matches_manual_handler():
    from reels.worker import apply_transcript_approval

    job = _FakeJob(4, "lavha", "waiting_approval", {"step": "awaiting_transcript_approval"})
    apply_transcript_approval(job)

    assert job.holat == "pending"
    assert job.attempts == 0
    assert job.payload == {"step": "full_transcribe"}
    assert job.error_message is None
    assert job.worker_id is None
    assert job.locked_until is None


def test_apply_commentary_approval_requires_script_and_sets_render_step():
    from reels.worker import apply_commentary_approval

    missing = _FakeJob(5, "sharh", "waiting_approval", {"step": "awaiting_commentary_approval"})
    ready = _FakeJob(
        6, "sharh", "waiting_approval",
        {"step": "awaiting_commentary_approval", "commentary": [{"matn": "Sharh"}]},
    )

    assert apply_commentary_approval(missing) is False
    assert missing.holat == "waiting_approval"
    assert apply_commentary_approval(ready) is True
    assert ready.holat == "pending"
    assert ready.attempts == 0
    assert ready.payload["step"] == "render_commentary"
    assert ready.payload["commentary"] == [{"matn": "Sharh"}]


def test_auto_advance_waiting_jobs_releases_stuck_approvals():
    import asyncio

    from reels.worker import auto_advance_waiting_jobs

    lavha = _FakeJob(7, "lavha", "waiting_approval", {"step": "awaiting_transcript_approval"})
    sharh = _FakeJob(
        8, "sharh", "waiting_approval",
        {"step": "awaiting_commentary_approval", "commentary": [{"matn": "Tayyor"}]},
    )
    broken = _FakeJob(9, "sharh", "waiting_approval", {"step": "awaiting_commentary_approval"})

    class FakeResult:
        def __init__(self, jobs):
            self._jobs = jobs

        def all(self):
            return self._jobs

    class FakeSession:
        def __init__(self, jobs):
            self.jobs = jobs
            self.committed = False

        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, traceback):
            return False

        async def scalars(self, query):
            return FakeResult(self.jobs)

        async def commit(self):
            self.committed = True

    session = FakeSession([lavha, sharh, broken])

    class FakeSessionMaker:
        def __call__(self):
            return session

    advanced = asyncio.run(auto_advance_waiting_jobs(FakeSessionMaker()))

    assert advanced == 2
    assert session.committed is True
    assert lavha.holat == "pending"
    assert lavha.payload == {"step": "full_transcribe"}
    assert sharh.holat == "pending"
    assert sharh.payload["step"] == "render_commentary"
    assert broken.holat == "waiting_approval"


def test_auto_preparing_status_is_one_line_without_transcript():
    from bot.texts import REELS_AUTO_PREPARING

    message = REELS_AUTO_PREPARING.format(title="Sinov kino")
    assert message == "🎬 <b>Sinov kino</b> — sharhli Reels tayyorlanmoqda"
    assert "\n" not in message
    assert "Tarjima" not in message


def test_pick_shots_matches_sentence_and_avoids_reuse():
    from reels.shots import HARD_MAX_SHOT, pick_shots_for_segment

    scenes = [
        {"id": 1, "start": 10.0, "end": 16.0, "description": "qahramon yuguradi va eshikni ochadi", "excitement": 8},
        {"id": 2, "start": 20.0, "end": 26.0, "description": "mashina portlaydi va olov chiqadi", "excitement": 9},
        {"id": 3, "start": 30.0, "end": 36.0, "description": "qahramon yugurib qochadi", "excitement": 7},
        {"id": 4, "start": 40.0, "end": 46.0, "description": "sokin xona va deraza", "excitement": 2},
    ]
    used: set[int] = set()
    first = pick_shots_for_segment(
        {"matn": "Qahramon yuguradi va eshikni ochadi.", "sahnalar": [{"id": 1}, {"id": 3}]},
        scenes, used, 5.0,
    )
    second = pick_shots_for_segment(
        {"matn": "Mashina portlaydi, olov chiqadi.", "sahnalar": [{"id": 2}]},
        scenes, used, 4.0,
    )

    assert 1 <= len(first) <= 4
    assert all(1.5 <= shot["oxiri"] - shot["boshi"] <= HARD_MAX_SHOT + 0.05 for shot in first + second)
    assert {shot["id"] for shot in first}.isdisjoint({shot["id"] for shot in second})
    assert first[0]["boshi"] <= first[-1]["boshi"]
    assert 1 in used and 2 in used


def test_subtitle_chunks_follow_word_boundaries():
    from reels.subtitles import chunk_words, words_from_boundaries

    boundaries = [
        {"text": "Qahramon", "start": 0.0, "end": 0.4},
        {"text": "eshikni", "start": 0.4, "end": 0.8},
        {"text": "ochadi", "start": 0.8, "end": 1.2},
        {"text": "va", "start": 1.2, "end": 1.4},
        {"text": "ichkariga", "start": 1.4, "end": 1.9},
        {"text": "kiradi", "start": 1.9, "end": 2.3},
        {"text": "Birdan", "start": 2.4, "end": 2.8},
        {"text": "chiroq", "start": 2.8, "end": 3.2},
        {"text": "o‘chadi", "start": 3.2, "end": 3.7},
    ]
    words = words_from_boundaries(boundaries, "fallback", 4.0)
    chunks = chunk_words(words)

    assert chunks[0]["text"].startswith("Qahramon")
    assert 3 <= len(chunks[0]["text"].split()) <= 6
    assert chunks[0]["start"] == 0.0
    assert chunks[0]["end"] == pytest.approx(2.3)
    assert chunks[-1]["text"].endswith("o‘chadi")
    assert chunks[-1]["end"] == pytest.approx(3.7)
    for left, right in zip(chunks, chunks[1:]):
        assert left["end"] <= right["start"] + 0.001


def test_uzbek_apostrophes_are_normalized_for_display():
    from reels.subtitles import normalize_uzbek_apostrophes

    assert normalize_uzbek_apostrophes("ko'ylakdagi bag`riga o‘zbek") == "ko‘ylakdagi bag‘riga o‘zbek"
    assert normalize_uzbek_apostrophes("san'at maʼno") == "san’at ma’no"


def test_story_validator_rejects_frame_captions_and_accepts_plot():
    from reels.script import validate_story_text

    bad = (
        "Qora ko'ylakdagi ayol bolani bag'riga bosmoqda. "
        "Ekranda josus yugurmoqda. Kadrda mashina ko'rinmoqda. "
        "Qizil kurtkali erkak eshikni ochmoqda."
    )
    with pytest.raises(ValueError, match="taqiqlangan|ko'rinish|-moqda"):
        validate_story_text(bad)

    good_sentences = [
        "Josus ta'tilda ham oilasini himoya qilishi kerak, chunki eski dushmanlari uni topib olgan.",
        "U xotiniga hech narsa demaydi, lekin xavf yaqinlashayotganini sezadi.",
        "Shu payt notanish odamlar uy atrofida paydo bo'ladi va Josus ularni kuzatadi.",
        "Xotini bolani olib chiqmoqchi bo'ladi, ammo yo'l to'silganini bilib qoladi.",
        "Natijada Josus yashirinish o'rniga dushmanga qarshi chiqishga majbur bo'ladi.",
        "U eski aloqalaridan yordam so'raydi, lekin kimdir uni sotib yuborgan bo'ladi.",
        "Keyin oila qochishga urinadi, biroq ta'qibchilar orqadan yetib keladi.",
        "Josus bolani qutqarish uchun o'zini xavfga qo'yadi va vaqt yutadi.",
        "Endi u dushmanning asosiy odamiga yetib boradi, lekin tuzoq ochiladi.",
        "Oxiri Josus tanlov oldida qoladi: oilasimi yoki o'z jonimi?",
    ]
    filler = " ".join(["Josus oilasini asrash uchun harakat qiladi"] * 8)
    story = " ".join(good_sentences) + " " + filler
    while len(story.split()) < 150:
        story += " Josus xavfni sezadi va oilasini himoya qiladi."
    words = story.split()
    if len(words) > 210:
        story = " ".join(words[:210])
    assert validate_story_text(story)


def test_fallback_shot_map_follows_timeline_and_dialogue():
    from reels.script import fallback_shot_map

    segments = [
        {"boshi": 0, "oxiri": 10, "matn": "Josus oilasini himoya qiladi."},
        {"boshi": 10, "oxiri": 20, "matn": "Dushman uyga yaqinlashadi."},
        {"boshi": 20, "oxiri": 30, "matn": "Natijada Josus qochishga majbur bo'ladi."},
    ]
    scenes = [
        {"id": 1, "start": 2.0, "end": 6.0, "description": "oilaviy uy"},
        {"id": 2, "start": 8.0, "end": 12.0, "description": "josus eshik oldida"},
        {"id": 3, "start": 18.0, "end": 22.0, "description": "notanish odamlar"},
        {"id": 4, "start": 24.0, "end": 28.0, "description": "dushman yaqinlashadi"},
        {"id": 5, "start": 34.0, "end": 38.0, "description": "qochish"},
        {"id": 6, "start": 40.0, "end": 44.0, "description": "mashina"},
    ]
    transcript = [
        {"start": 3.0, "end": 5.0, "text": "Josus oilasini himoya qiladi"},
        {"start": 19.0, "end": 21.0, "text": "Dushman uyga yaqinlashadi"},
        {"start": 35.0, "end": 37.0, "text": "Qochish kerak"},
    ]
    mapped = fallback_shot_map(segments, scenes, transcript, 45.0)
    ids = [shot["id"] for item in mapped for shot in item["sahnalar"]]
    starts = []
    by_id = {scene["id"]: scene["start"] for scene in scenes}
    for item in mapped:
        assert 1 <= len(item["sahnalar"]) <= 2
        starts.extend(by_id[shot["id"]] for shot in item["sahnalar"])
    assert len(ids) == len(set(ids))
    assert starts == sorted(starts)
    for item in mapped:
        for shot in item.get("shots") or []:
            assert 1.5 <= shot["end"] - shot["start"] <= 4.05


def test_subtitle_text_uses_narration_not_scene_description():
    from reels.subtitles import chunk_words, narration_subtitle_words

    narration = "Ayol bolani bag'riga bosadi."
    scene_description = "Qora ko'ylakdagi ayol bolani bag'riga bosmoqda"
    words = narration_subtitle_words(
        narration,
        [{"text": scene_description, "start": 0.0, "end": 1.5}],
        1.5,
    )
    chunks = chunk_words(words, min_words=1, max_words=6)
    joined = " ".join(chunk["text"] for chunk in chunks)
    assert "bag‘riga" in joined
    assert "bosadi" in joined
    assert "ko‘ylakdagi" not in joined
    assert scene_description not in joined


def test_ass_subtitles_render_special_characters(tmp_path):
    import shutil
    import subprocess

    from reels.subtitles import build_ass_filter, write_ass_file

    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg yo'q")

    chunks = [{
        "start": 0.0,
        "end": 0.9,
        "text": "Qora ko'ylakdagi: ayol, \"bola\" 50% bag\\riga",
    }]
    ass_path = write_ass_file(chunks, tmp_path / "commentary.ass")
    ass_text = ass_path.read_text(encoding="utf-8")
    assert "ko‘ylakdagi" in ass_text
    assert "50%" in ass_text
    assert r"\\" in ass_text or "bag" in ass_text
    filter_graph = build_ass_filter(ass_path)
    assert "ass=" in filter_graph
    assert "fontsdir=" in filter_graph
    assert "drawtext" not in filter_graph

    output = tmp_path / "subtitle-smoke.mp4"
    result = subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=1:r=25",
            "-vf", filter_graph, "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(output),
        ],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr[-1500:]
    assert output.exists() and output.stat().st_size > 1024


def test_story_part_seconds_uses_first_part_and_cap():
    from reels.story_part import story_part_seconds

    assert story_part_seconds(600, 40) == pytest.approx(210.0)
    assert story_part_seconds(90 * 60, 40) == pytest.approx(31.5 * 60)
    assert story_part_seconds(180 * 60, 40) == pytest.approx(40 * 60)
    assert story_part_seconds(120, 40) == pytest.approx(42.0)


def test_parse_gemini_story_repairs_timestamps_and_order():
    from reels.script import parse_gemini_story

    sentences = [
        "Josus ta'tilda ham oilasini himoya qilishi kerak, chunki eski dushmanlari uni topib olgan.",
        "U xotiniga hech narsa demaydi, lekin xavf yaqinlashayotganini sezadi.",
        "Shu payt notanish odamlar uy atrofida paydo bo'ladi va Josus ularni kuzatadi.",
        "Xotini bolani olib chiqmoqchi bo'ladi, ammo yo'l to'silganini bilib qoladi.",
        "Natijada Josus yashirinish o'rniga dushmanga qarshi chiqishga majbur bo'ladi.",
        "U eski aloqalaridan yordam so'raydi, lekin kimdir uni sotib yuborgan bo'ladi.",
        "Keyin oila qochishga urinadi, biroq ta'qibchilar orqadan yetib keladi.",
        "Josus bolani qutqarish uchun o'zini xavfga qo'yadi va vaqt yutadi.",
        "Endi u dushmanning asosiy odamiga yetib boradi, lekin tuzoq ochiladi.",
        "Oxiri Josus tanlov oldida qoladi: oilasimi yoki o'z jonimi?",
    ]
    story = []
    cursor = 0.0
    for index, text in enumerate(sentences):
        story.append({
            "text": text,
            "shots": [{"start": cursor - (4 if index == 3 else 0), "end": cursor + 1.2}],
        })
        cursor += 8.0
    filler = " Josus oilasini asrash uchun harakat qiladi."
    story[0]["text"] = story[0]["text"] + filler * 8
    items = parse_gemini_story({"story": story}, 120.0)

    assert 8 <= len(items) <= 20
    previous = -1.0
    for item in items:
        assert item["shots"]
        for shot in item["shots"]:
            assert 0 <= shot["start"] < shot["end"] <= 120
            assert 1.5 <= shot["end"] - shot["start"] <= 4.05
            assert shot["start"] + 0.01 >= previous - 8.0
            previous = shot["end"]
    assert items[0]["boshi"] <= items[-1]["oxiri"]


def test_fit_shots_extends_last_shot_instead_of_fast_cuts():
    from reels.shots import fit_shots_to_voice

    shots = [{"id": 1, "boshi": 10.0, "oxiri": 15.0}]
    fitted = fit_shots_to_voice(shots, 9.0, 100.0)
    assert len(fitted) == 1
    assert fitted[0]["boshi"] == 10.0
    assert fitted[0]["oxiri"] == pytest.approx(19.0)


