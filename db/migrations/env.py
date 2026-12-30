import asyncio

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine

from config import get_settings
from db.base import Base
from db import models  # noqa: F401  (jadvallar ro'yxatga olinadi)


def do_run(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run():
    engine = create_async_engine(get_settings().db_url)
    async with engine.connect() as connection:
        await connection.run_sync(do_run)
    await engine.dispose()


asyncio.run(run())
