from db.base import Base
from db import models  # noqa: F401

def test_all_tables_are_registered():
    assert set(Base.metadata.tables) == {"users", "settings", "channels", "movies", "series", "subscriptions", "payments", "channel_requests", "ads", "broadcasts", "transcripts", "reels_jobs", "worker_sessions", "admin_payment_notifications", "movie_scene_notes", "reels_quality", "reels_lessons", "movie_plot_synopsis"}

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

def test_paid_channel_model_fields():
    channels = Base.metadata.tables["channels"]
    assert {"owner_id", "boshlanish", "tugash", "eslatma_yuborilgan"} <= set(channels.c.keys())
    requests = Base.metadata.tables["channel_requests"]
    assert {"user_id", "chat_id", "nom", "havola", "holat", "reserved_until", "created_at"} <= set(requests.c.keys())
    fk = next(iter(requests.c.user_id.foreign_keys))
    assert fk.target_fullname == "users.telegram_id"
    assert fk.ondelete == "CASCADE"


def test_reels_models_and_movie_source_fields():
    movies = Base.metadata.tables["movies"]
    assert "source_url" in movies.c
    assert {"original_title", "original_year"} <= set(movies.c.keys())
    jobs = Base.metadata.tables["reels_jobs"]
    assert {"movie_id", "turi", "holat", "payload", "attempts", "worker_id", "locked_until"} <= set(jobs.c.keys())
    fk = next(iter(jobs.c.movie_id.foreign_keys))
    assert fk.target_fullname == "movies.kod"
    transcripts = Base.metadata.tables["transcripts"]
    assert {"movie_id", "segments", "created_at"} <= set(transcripts.c.keys())
    sessions = Base.metadata.tables["worker_sessions"]
    assert {"id", "session_string", "updated_at"} <= set(sessions.c.keys())


def test_payment_notification_outbox_model():
    notifications = Base.metadata.tables["admin_payment_notifications"]
    assert {"payment_id", "admin_id", "holat", "attempts", "next_attempt_at", "locked_until", "last_error", "sent_at"} <= set(notifications.c.keys())
    fk = next(iter(notifications.c.payment_id.foreign_keys))
    assert fk.target_fullname == "payments.id"
    assert fk.ondelete == "CASCADE"
    assert any(constraint.name == "uq_payment_notification_admin" for constraint in notifications.constraints)


def test_reels_quality_tables():
    quality = Base.metadata.tables["reels_quality"]
    assert {"job_id", "movie_id", "score", "notes", "prompt_version", "created_at", "owner_vote", "owner_comment"} <= set(quality.c.keys())
    notes = Base.metadata.tables["movie_scene_notes"]
    assert {"movie_id", "notes"} <= set(notes.c.keys())
    lessons = Base.metadata.tables["reels_lessons"]
    assert {"id", "lessons"} <= set(lessons.c.keys())
