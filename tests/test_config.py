import pytest
from pydantic import ValidationError

from config import Settings


def make_settings(**overrides):
    values = {
        "bot_token": "test-token",
        "database_url": "postgresql://user:pass@localhost:5432/kino",
        "admin_ids": "123456, 789012",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_admin_ids_are_parsed_and_normalized():
    settings = make_settings(admin_ids="123456, 789012,")
    assert settings.admins == {123456, 789012}
    assert settings.admin_ids == "123456,789012"


def test_empty_admin_list_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(admin_ids=" , ")


def test_non_numeric_admin_id_is_rejected():
    with pytest.raises(ValidationError):
        make_settings(admin_ids="123456,admin")


def test_postgresql_url_is_converted_for_asyncpg():
    settings = make_settings(database_url="postgresql://user:pass@db:5432/kino")
    assert settings.db_url == "postgresql+asyncpg://user:pass@db:5432/kino"


def test_legacy_postgres_url_is_converted_for_asyncpg():
    settings = make_settings(database_url="postgres://user:pass@db:5432/kino")
    assert settings.db_url == "postgresql+asyncpg://user:pass@db:5432/kino"


def test_already_async_database_url_is_not_changed():
    url = "postgresql+asyncpg://user:pass@db:5432/kino"
    assert make_settings(database_url=url).db_url == url


def test_reels_auto_approve_defaults_to_true():
    assert make_settings().reels_auto_approve is True


def test_reels_auto_approve_can_be_disabled():
    assert make_settings(reels_auto_approve="false").reels_auto_approve is False
    assert make_settings(reels_auto_approve="0").reels_auto_approve is False
    assert make_settings(reels_auto_approve="true").reels_auto_approve is True


def test_reels_subtitle_and_crop_defaults():
    settings = make_settings()
    assert settings.reels_subtitles is True
    assert settings.reels_crop_ratio == "4:3"
    assert make_settings(reels_subtitles="false").reels_subtitles is False
    assert settings.reels_story_part_minutes == 40
    assert settings.reels_deepseek_polish is True
    assert make_settings(reels_deepseek_polish="false").reels_deepseek_polish is False
    assert settings.reels_min_words == 90
    assert settings.reels_max_words == 230
    assert "gemini-2.0-flash" in settings.gemini_fallback_models
    assert settings.reels_tts_engine == "gemini"
    assert settings.gemini_tts_voice == "Charon"
    assert settings.gemini_tts_model == "gemini-3.8-flash-tts"
    assert settings.reels_layout == "letterbox"
    assert settings.reels_original_audio_volume == 0.05
    assert settings.reels_bgm_volume == 0.12
    assert settings.reels_bgm == "on"
