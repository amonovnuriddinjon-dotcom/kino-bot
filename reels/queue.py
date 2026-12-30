"""PostgreSQL asosidagi xavfsiz Reels navbati."""
from datetime import datetime, timedelta, timezone
from sqlalchemy import or_, select, update

from db.models import ReelsJob


LEASE_MINUTES = 10


async def claim_next_job(sessionmaker, worker_id: str) -> int | None:
    now = datetime.now(timezone.utc)
    async with sessionmaker() as session:
        query = (
            select(ReelsJob)
            .where(
                or_(
                    ReelsJob.holat == "pending",
                    (ReelsJob.holat == "processing") & (ReelsJob.locked_until < now),
                )
            )
            .order_by(ReelsJob.created_at, ReelsJob.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        job = await session.scalar(query)
        if job is None:
            return None
        job.holat = "processing"
        job.worker_id = worker_id
        job.locked_until = now + timedelta(minutes=LEASE_MINUTES)
        job.started_at = job.started_at or now
        await session.commit()
        return job.id


async def extend_lease(sessionmaker, job_id: int, worker_id: str) -> None:
    async with sessionmaker() as session:
        await session.execute(
            update(ReelsJob)
            .where(ReelsJob.id == job_id, ReelsJob.worker_id == worker_id, ReelsJob.holat == "processing")
            .values(locked_until=datetime.now(timezone.utc) + timedelta(minutes=LEASE_MINUTES))
        )
        await session.commit()


async def fail_or_retry(sessionmaker, job_id: int, error: str) -> bool:
    async with sessionmaker() as session:
        job = await session.get(ReelsJob, job_id)
        if job is None:
            return True
        job.attempts += 1
        job.error_message = error[:2000]
        job.worker_id = None
        job.locked_until = None
        if job.attempts >= 3:
            job.holat = "failed"
            await session.commit()
            return True
        job.holat = "pending"
        await session.commit()
        return False
