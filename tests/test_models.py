from db.base import Base
from db import models  # noqa: F401


def test_phase_two_tables_are_registered():
    assert set(Base.metadata.tables) == {"users", "settings", "channels", "movies"}


def test_users_table_has_telegram_id_primary_key():
    users = Base.metadata.tables["users"]
    assert users.primary_key.columns.keys() == ["telegram_id"]


def test_settings_table_has_key_primary_key():
    settings = Base.metadata.tables["settings"]
    assert settings.primary_key.columns.keys() == ["key"]


def test_channels_chat_id_is_unique():
    channels = Base.metadata.tables["channels"]
    assert channels.c.chat_id.unique is True


def test_movies_code_is_primary_key():
    movies = Base.metadata.tables["movies"]
    assert movies.primary_key.columns.keys() == ["kod"]
