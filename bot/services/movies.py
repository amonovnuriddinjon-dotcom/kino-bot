from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Movie


def parse_movie_code(value: str) -> int | None:
    """Faqat butun son kodni qabul qiladi; 007 qiymati 7 ga teng."""
    value = value.strip()
    if not value.isdecimal():
        return None
    return int(value)


async def find_movie(session: AsyncSession, code: int) -> Movie | None:
    result = await session.execute(
        select(Movie).where(Movie.kod == code, Movie.holat == "faol")
    )
    return result.scalar_one_or_none()
