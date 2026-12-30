from db.base import Base
from db import models  # noqa: F401


def test_phase_three_tables_are_registered():
    assert set(Base.metadata.tables) == {"users", "settings", "channels", "movies", "series"}


def test_users_and_settings_primary_keys():
    assert Base.metadata.tables["users"].primary_key.columns.keys() == ["telegram_id"]
    assert Base.metadata.tables["settings"].primary_key.columns.keys() == ["key"]


def test_channels_chat_id_is_unique():
    assert Base.metadata.tables["channels"].c.chat_id.unique is True


def test_movie_fields_for_post_series_and_rights():
    movies = Base.metadata.tables["movies"]
    assert {"kod", "post_msg_id", "series_id", "qism", "huquq_holati"} <= set(movies.c.keys())
    assert movies.primary_key.columns.keys() == ["kod"]


def test_movie_series_foreign_key_is_set_null():
    movies = Base.metadata.tables["movies"]
    fk = next(iter(movies.c.series_id.foreign_keys))
    assert fk.target_fullname == "series.id"
    assert fk.ondelete == "SET NULL"


def test_series_name_is_unique():
    assert Base.metadata.tables["series"].c.nom.unique is True
