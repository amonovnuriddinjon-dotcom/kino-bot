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
        {"boshi": 5, "oxiri": 50, "matn": "Birinchi lavha"},
    ], 200)
    assert len(clips) == 2
    assert clips[0]["boshi"] == 5


@pytest.mark.parametrize("clips", [
    [{"boshi": 0, "oxiri": 20}, {"boshi": 40, "oxiri": 80}],
    [{"boshi": 0, "oxiri": 50}],
    [{"boshi": -1, "oxiri": 40}, {"boshi": 50, "oxiri": 90}],
    [{"boshi": 0, "oxiri": 50}, {"boshi": 40, "oxiri": 90}],
])
def test_rejects_invalid_clip_sets(clips):
    with pytest.raises(ValueError):
        validate_clips(clips, 120)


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


def test_rejects_commentary_outside_movie_duration():
    from reels.script import validate_commentary

    items = _valid_commentary_items()
    items[-1]["oxiri"] = 181
    with pytest.raises(ValueError, match="video chegarasidan"):
        validate_commentary(items, 180)


def test_rejects_overlapping_commentary_video_segments():
    from reels.script import validate_commentary

    items = _valid_commentary_items()
    items[1]["boshi"] = 5
    with pytest.raises(ValueError, match="ustma-ust"):
        validate_commentary(items, 180)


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
