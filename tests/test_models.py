from db.base import Base
from db import models  # noqa: F401

def test_phase_four_tables_are_registered():
    assert set(Base.metadata.tables) == {"users", "settings", "channels", "movies", "series", "subscriptions", "payments"}

def test_payment_fields_and_foreign_key():
    payments = Base.metadata.tables["payments"]
    assert {"user_id", "turi", "summa", "chek_file_id", "holat", "admin_id", "hal_qilingan"} <= set(payments.c.keys())
    fk = next(iter(payments.c.user_id.foreign_keys))
    assert fk.target_fullname == "users.telegram_id"
    assert fk.ondelete == "CASCADE"

def test_subscription_fields_and_foreign_key():
    subscriptions = Base.metadata.tables["subscriptions"]
    assert {"user_id", "turi", "boshlanish", "tugash", "eslatma_yuborilgan"} <= set(subscriptions.c.keys())
    fk = next(iter(subscriptions.c.user_id.foreign_keys))
    assert fk.target_fullname == "users.telegram_id"
