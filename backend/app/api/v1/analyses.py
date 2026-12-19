import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.api.v1.acts import JobAccepted
from app.core.errors import AppError, ErrorCode
from app.jobs import queue
from app.jobs.analysis import RUN_ANALYSIS_JOB
from app.models.issues import AnalysisRun, AnalysisStatus
from app.models.job import Job
from app.schemas.common import Page, PageParams

router = APIRouter(prefix="/analyses", tags=["analyses"])


class AnalysisOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    analysis_type: str
    status: AnalysisStatus
    job_id: uuid.UUID | None
    legal_as_of: date | None
    workflow_version: str | None
    parser_version: str | None
    corpus_version: str | None
    model_name: str | None
    estimated_cost: float
    stats: dict[str, Any]
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class AnalysisCreate(BaseModel):
    analysis_type: Literal["BROKEN_REFERENCE"] = "BROKEN_REFERENCE"
    legal_as_of: date | None = None


class AnalysisAccepted(JobAccepted):
    analysis_id: uuid.UUID


def _queue(db: DbSession, run: AnalysisRun) -> Job:
    job = queue.enqueue(db, RUN_ANALYSIS_JOB, {"analysis_run_id": str(run.id)}, max_attempts=1)
    run.job_id = job.id
    db.commit()
    return job


@router.get("", response_model=Page[AnalysisOut])
def list_analyses(
    _: CurrentUser, db: DbSession, params: Annotated[PageParams, Depends()]
) -> Page[AnalysisOut]:
    total = db.execute(select(func.count()).select_from(AnalysisRun)).scalar_one()
    rows = db.execute(
        select(AnalysisRun)
        .order_by(AnalysisRun.created_at.desc())
        .offset(params.offset)
        .limit(params.page_size)
    ).scalars()
    return Page[AnalysisOut](
        items=[AnalysisOut.model_validate(r) for r in rows],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


@router.post("", response_model=AnalysisAccepted, status_code=202)
def create_analysis(body: AnalysisCreate, _: CurrentUser, db: DbSession) -> AnalysisAccepted:
    """Queue an analysis. M2: BROKEN_REFERENCE by deterministic rules, no AI cost."""
    run = AnalysisRun(
        analysis_type=body.analysis_type,
        legal_as_of=body.legal_as_of or date.today(),
        parameters={"legal_as_of": (body.legal_as_of or date.today()).isoformat()},
        budget_limit_usd=0.0,
    )
    db.add(run)
    db.flush()
    job = _queue(db, run)
    return AnalysisAccepted(analysis_id=run.id, job_id=job.id, status=job.status)


@router.get("/{analysis_id}", response_model=AnalysisOut)
def get_analysis(analysis_id: uuid.UUID, _: CurrentUser, db: DbSession) -> AnalysisOut:
    run = db.get(AnalysisRun, analysis_id)
    if run is None:
        raise AppError(404, ErrorCode.NOT_FOUND, "Nie znaleziono analizy")
    return AnalysisOut.model_validate(run)


@router.post("/{analysis_id}/retry", response_model=AnalysisAccepted, status_code=202)
def retry_analysis(analysis_id: uuid.UUID, _: CurrentUser, db: DbSession) -> AnalysisAccepted:
    run = db.get(AnalysisRun, analysis_id)
    if run is None:
        raise AppError(404, ErrorCode.NOT_FOUND, "Nie znaleziono analizy")
    if run.status not in (AnalysisStatus.FAILED, AnalysisStatus.STOPPED_BUDGET):
        raise AppError(422, ErrorCode.VALIDATION_ERROR, "Ponowić można tylko nieudaną analizę")
    run.status = AnalysisStatus.QUEUED
    run.error_message = None
    job = _queue(db, run)
    return AnalysisAccepted(analysis_id=run.id, job_id=job.id, status=job.status)
