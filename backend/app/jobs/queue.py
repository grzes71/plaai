"""PostgreSQL-backed job queue (ADR-0004).

Workers claim jobs with SELECT ... FOR UPDATE SKIP LOCKED. A running job keeps a heartbeat;
jobs whose heartbeat is older than the lease are returned to the queue (or failed when they
have used all attempts), so a worker restart never loses a job.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.models.job import Job, JobStatus

DEFAULT_LEASE = timedelta(minutes=5)
RETRY_BASE_DELAY = timedelta(seconds=10)
RETRY_MAX_DELAY = timedelta(minutes=10)


def _now() -> datetime:
    return datetime.now(UTC)


def enqueue(
    session: Session, job_type: str, payload: dict[str, Any] | None = None, max_attempts: int = 3
) -> Job:
    job = Job(type=job_type, payload=payload or {}, max_attempts=max_attempts)
    session.add(job)
    session.commit()
    return job


def claim_next(session: Session) -> Job | None:
    """Atomically claim the oldest due job. Returns None when the queue is empty."""
    now = _now()
    stmt = (
        select(Job)
        .where(Job.status == JobStatus.QUEUED, Job.scheduled_at <= now)
        .order_by(Job.scheduled_at, Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    job = session.execute(stmt).scalar_one_or_none()
    if job is None:
        session.rollback()
        return None
    job.status = JobStatus.RUNNING
    job.attempts += 1
    job.started_at = now
    job.heartbeat_at = now
    job.error = None
    session.commit()
    return job


def heartbeat(session: Session, job_id: uuid.UUID) -> None:
    session.execute(update(Job).where(Job.id == job_id).values(heartbeat_at=_now()))
    session.commit()


def complete(session: Session, job: Job, result: dict[str, Any] | None) -> None:
    job.status = JobStatus.SUCCEEDED
    job.result = result
    job.finished_at = _now()
    session.commit()


def retry_delay(attempts: int) -> timedelta:
    exponent = min(max(attempts - 1, 0), 16)  # bounded so the multiplication cannot overflow
    return min(RETRY_BASE_DELAY * (2**exponent), RETRY_MAX_DELAY)


def fail(session: Session, job: Job, error: str) -> None:
    """Record a failure: retry with bounded backoff, or mark FAILED after max_attempts."""
    job.error = error[:10_000]
    if job.attempts >= job.max_attempts:
        job.status = JobStatus.FAILED
        job.finished_at = _now()
    else:
        job.status = JobStatus.QUEUED
        job.scheduled_at = _now() + retry_delay(job.attempts)
    session.commit()


def recover_stale(session: Session, lease: timedelta = DEFAULT_LEASE) -> int:
    """Return RUNNING jobs with an expired heartbeat to the queue. Returns the number recovered."""
    cutoff = _now() - lease
    stale = (
        session.execute(
            select(Job)
            .where(
                Job.status == JobStatus.RUNNING,
                or_(Job.heartbeat_at.is_(None), Job.heartbeat_at < cutoff),
            )
            .with_for_update(skip_locked=True)
        )
        .scalars()
        .all()
    )
    for job in stale:
        fail(session, job, "worker lease expired (worker stopped or crashed)")
    session.commit()
    return len(stale)
