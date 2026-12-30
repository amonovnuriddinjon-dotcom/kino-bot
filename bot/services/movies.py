from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from db.models import Movie, Series

def parse_movie_code(value: str) -> int | None:
    value = value.strip()
    return int(value) if value.isdecimal() else None

async def find_movie(session: AsyncSession, code: int) -> Movie | None:
    result = await session.execute(select(Movie).where(Movie.kod == code, Movie.holat == "faol"))
    return result.scalar_one_or_none()

async def get_next_episode(session: AsyncSession, movie: Movie) -> Movie | None:
    if movie.series_id is None or movie.qism is None:
        return None
    result = await session.execute(select(Movie).where(
        Movie.series_id == movie.series_id, Movie.qism == movie.qism + 1,
        Movie.holat == "faol").limit(1))
    return result.scalar_one_or_none()

async def get_or_create_series(session: AsyncSession, name: str) -> Series:
    result = await session.execute(select(Series).where(Series.nom == name))
    series = result.scalar_one_or_none()
    if series:
        return series
    series = Series(nom=name)
    session.add(series)
    await session.flush()
    return series
