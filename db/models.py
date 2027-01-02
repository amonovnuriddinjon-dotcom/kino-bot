from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, JSON, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from db.base import Base

class User(Base):
    __tablename__ = "users"
    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    username: Mapped[str | None] = mapped_column(String(64))
    ism: Mapped[str] = mapped_column(String(255))
    faol: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(255))

class Channel(Base):
    __tablename__ = "channels"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)
    nom: Mapped[str] = mapped_column(String(255), nullable=False)
    havola: Mapped[str] = mapped_column(String(512), nullable=False)
    tartib: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    doimiy: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    holat: Mapped[str] = mapped_column(String(32), default="faol", nullable=False)
    owner_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    boshlanish: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tugash: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    eslatma_yuborilgan: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

class Series(Base):
    __tablename__ = "series"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    movies: Mapped[list["Movie"]] = relationship(back_populates="series")

class Movie(Base):
    __tablename__ = "movies"
    kod: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(String(255), nullable=False)
    original_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    original_year: Mapped[str | None] = mapped_column(String(8), nullable=True)
    ombor_msg_id: Mapped[int] = mapped_column(Integer, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    post_msg_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    series_id: Mapped[int | None] = mapped_column(ForeignKey("series.id", ondelete="SET NULL"), nullable=True)
    qism: Mapped[int | None] = mapped_column(Integer, nullable=True)
    huquq_holati: Mapped[str] = mapped_column(String(32), nullable=False, default="own_content")
    holat: Mapped[str] = mapped_column(String(32), default="faol", nullable=False)
    sorov_soni: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    series: Mapped[Series | None] = relationship(back_populates="movies")

class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True)
    turi: Mapped[str] = mapped_column(String(16), nullable=False)
    boshlanish: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    tugash: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    eslatma_yuborilgan: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True)
    turi: Mapped[str] = mapped_column(String(16), nullable=False)
    ref_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    summa: Mapped[int] = mapped_column(Integer, nullable=False)
    chek_file_id: Mapped[str] = mapped_column(String(512), nullable=False)
    chek_turi: Mapped[str] = mapped_column(String(16), default="photo", nullable=False)
    holat: Mapped[str] = mapped_column(String(24), default="kutilmoqda", nullable=False, index=True)
    admin_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    rad_sababi: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    hal_qilingan: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ChannelRequest(Base):
    __tablename__ = "channel_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id", ondelete="CASCADE"), nullable=False, index=True)
    chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    nom: Mapped[str] = mapped_column(String(255), nullable=False)
    havola: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    holat: Mapped[str] = mapped_column(String(24), nullable=False, default="band", index=True)
    reserved_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Ad(Base):
    __tablename__ = "ads"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.telegram_id", ondelete="CASCADE"), nullable=False, index=True)
    ombor_msg_id: Mapped[int] = mapped_column(Integer, nullable=False)
    holat: Mapped[str] = mapped_column(String(24), nullable=False, default="kutilmoqda")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Broadcast(Base):
    __tablename__ = "broadcasts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    turi: Mapped[str] = mapped_column(String(16), nullable=False)
    ad_id: Mapped[int | None] = mapped_column(ForeignKey("ads.id", ondelete="CASCADE"), nullable=True, index=True)
    ombor_msg_id: Mapped[int] = mapped_column(Integer, nullable=False)
    vaqt: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    holat: Mapped[str] = mapped_column(String(24), nullable=False, default="kutilmoqda", index=True)
    last_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    yetdi: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    yetmadi: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    boshlandi: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Transcript(Base):
    __tablename__ = "transcripts"
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.kod", ondelete="CASCADE"), primary_key=True)
    segments: Mapped[list] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReelsJob(Base):
    __tablename__ = "reels_jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.kod", ondelete="CASCADE"), nullable=False, index=True)
    turi: Mapped[str] = mapped_column(String(24), nullable=False)
    holat: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", index=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WorkerSession(Base):
    __tablename__ = "worker_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_string: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class MoviePlotSynopsis(Base):
    __tablename__ = "movie_plot_synopsis"
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.kod", ondelete="CASCADE"), primary_key=True)
    lang: Mapped[str] = mapped_column(String(8), nullable=False, default="")
    page: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    plot: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class MovieSceneNotes(Base):
    __tablename__ = "movie_scene_notes"
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.kod", ondelete="CASCADE"), primary_key=True)
    notes: Mapped[list] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ReelsQuality(Base):
    __tablename__ = "reels_quality"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("reels_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    movie_id: Mapped[int] = mapped_column(ForeignKey("movies.kod", ondelete="CASCADE"), nullable=False, index=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(64), nullable=False, default="whole-movie-v1")
    script: Mapped[str | None] = mapped_column(Text, nullable=True)
    pipeline: Mapped[str | None] = mapped_column(String(64), nullable=True)
    owner_vote: Mapped[int | None] = mapped_column(Integer, nullable=True)
    owner_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ReelsLesson(Base):
    __tablename__ = "reels_lessons"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lessons: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class AdminPaymentNotification(Base):
    __tablename__ = "admin_payment_notifications"
    __table_args__ = (UniqueConstraint("payment_id", "admin_id", name="uq_payment_notification_admin"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id", ondelete="CASCADE"), nullable=False, index=True)
    admin_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    holat: Mapped[str] = mapped_column(String(16), nullable=False, default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
