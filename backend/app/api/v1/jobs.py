import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.core.errors import AppError, ErrorCode
from app.jobs import queue
from app.jobs.registry import registered_types
from app.models.job import Job, JobStatus
from app.schemas.common import Page, PageParams

router = APIRouter(prefix="/jobs", tags=["jobs"])


class JobOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    type: str
    status: JobStatus
    attempts: int
    max_attempts: int
    payload: dict[str, Any]
    result: dict[str, Any] | None
    error: str | None
    scheduled_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class JobCreate(BaseModel):
    type: str = Field(min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


@router.get("", response_model=Page[JobOut])
def list_jobs(
    _: CurrentUser, db: DbSession, params: Annotated[PageParams, Depends()]
) -> Page[JobOut]:
    total = db.execute(select(func.count()).select_from(Job)).scalar_one()
    rows = (
        db.execute(
            select(Job)
            .order_by(Job.created_at.desc())
            .offset(params.offset)
            .limit(params.page_size)
        )
        .scalars()
        .all()
    )
    return Page[JobOut](
        items=[JobOut.model_validate(r) for r in rows],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


@router.post("", response_model=JobOut, status_code=202)
def create_job(body: JobCreate, _: CurrentUser, db: DbSession) -> JobOut:
    """Queue a diagnostic job. Domain jobs (sync, analysis) are queued by their own endpoints."""
    if body.type not in registered_types():
        raise AppError(
            422,
            ErrorCode.VALIDATION_ERROR,
            f"Nieznany typ zadania: {body.type}",
            {"allowed": registered_types()},
        )
    return JobOut.model_validate(queue.enqueue(db, body.type, body.payload))


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: uuid.UUID, _: CurrentUser, db: DbSession) -> JobOut:
    job = db.get(Job, job_id)
    if job is None:
        raise AppError(404, ErrorCode.NOT_FOUND, "Zadanie nie istnieje")
    return JobOut.model_validate(job)
