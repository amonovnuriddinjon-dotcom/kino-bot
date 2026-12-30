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
