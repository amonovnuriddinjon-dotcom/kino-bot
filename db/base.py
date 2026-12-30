from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Barcha SQLAlchemy modellari uchun asosiy sinf."""


def create_engine(url: str) -> AsyncEngine:
    """PostgreSQL uchun asinxron engine yaratadi."""
    return create_async_engine(url, pool_pre_ping=True)


def make_sessionmaker(url: str, engine: AsyncEngine | None = None):
    """Baza sessiyalarini yaratish fabrikasi."""
    database_engine = engine or create_engine(url)
    return async_sessionmaker(database_engine, expire_on_commit=False)
