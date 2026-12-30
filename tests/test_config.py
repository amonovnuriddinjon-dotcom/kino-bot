from config import Settings


def make(**kw):
    return Settings(_env_file=None, bot_token="x", **kw)


def test_admins():
    assert make(database_url="x", admin_ids="1, 2,").admins == {1, 2}


def test_db_url():
    s = make(database_url="postgresql://u:p@h:5432/d")
    assert s.db_url == "postgresql+asyncpg://u:p@h:5432/d"
