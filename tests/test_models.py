from db.base import Base
from db import models  # noqa: F401


def test_phase_one_tables_are_registered():
    assert set(Base.metadata.tables) == {"users", "settings"}


def test_users_table_has_telegram_id_primary_key():
    users = Base.metadata.tables["users"]
    assert users.primary_key.columns.keys() == ["telegram_id"]


def test_settings_table_has_key_primary_key():
    settings = Base.metadata.tables["settings"]
    assert settings.primary_key.columns.keys() == ["key"]
