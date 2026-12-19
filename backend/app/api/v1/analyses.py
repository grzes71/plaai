import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.api.v1.acts import JobAccepted
from app.core.app_config import get_app_config
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.jobs import queue
from app.jobs.analysis import RUN_ANALYSIS_JOB
from app.models.issues import AnalysisRun, AnalysisStatus
from app.models.job import Job
from app.schemas.common import Page, PageParams
from app.services.budget import spent_this_month
from app.services.estimate import estimate_cost

AnalysisType = Literal["PHASE_A", "BROKEN_REFERENCE", "DEFINITION_INCONSISTENCY"]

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
    prompt_version: str | None
    parameters: dict[str, Any]
    token_usage: dict[str, Any]
    estimated_cost: float
    stats: dict[str, Any]
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class AnalysisCreate(BaseModel):
    analysis_type: AnalysisType = "PHASE_A"
    legal_as_of: date | None = None


class AnalysisAccepted(JobAccepted):
    analysis_id: uuid.UUID
    estimated_cost_usd: float = 0.0


class EstimateOut(BaseModel):
    analysis_type: str
    ai_configured: bool
    estimated_cost_usd: float
    month_spent_usd: float
    month_remaining_usd: float
    per_run_limit_usd: float
    allowed: bool
    reference_candidates: int
    definition_pairs: int
    breakdown: dict[str, dict[str, Any]]
    error: str | None
    note: str


def estimate(db: DbSession, analysis_type: str) -> EstimateOut:
    config = get_app_config()
    est = estimate_cost(db, config, get_settings(), analysis_type=analysis_type)
    budget = config.analysis.budget
    spent = spent_this_month(db)
    remaining = max(0.0, budget.monthly_usd - spent)
    total = round(est.total_usd, 4)
    return EstimateOut(
        analysis_type=analysis_type,
        ai_configured=est.ai_configured,
        estimated_cost_usd=total,
        month_spent_usd=round(spent, 4),
        month_remaining_usd=round(remaining, 4),
        per_run_limit_usd=budget.per_run_usd,
        allowed=est.error is None and total <= min(remaining, budget.per_run_usd),
        reference_candidates=est.reference_candidates,
        definition_pairs=est.definition_pairs,
        breakdown=est.breakdown,
        error=est.error,
        note=(
            "Górny szacunek: zakłada, że każdy kandydat trafi do Reviewera i oceny priorytetu, "
            "i nie uwzględnia wyników w cache."
            if est.ai_configured
            else "Provider AI nie jest skonfigurowany: działają tylko reguły, bez kosztu."
        ),
    )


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


@router.get("/estimate", response_model=EstimateOut)
def estimate_analysis(
    _: CurrentUser, db: DbSession, analysis_type: AnalysisType = "PHASE_A"
) -> EstimateOut:
    """Estimated AI cost of an analysis before it starts (upper bound, no cache)."""
    return estimate(db, analysis_type)


@router.post("", response_model=AnalysisAccepted, status_code=202)
def create_analysis(body: AnalysisCreate, _: CurrentUser, db: DbSession) -> AnalysisAccepted:
    """Queue an analysis. 409 BUDGET_EXCEEDED when its estimate exceeds the budget left."""
    est = estimate(db, body.analysis_type)
    if est.error:
        raise AppError(422, ErrorCode.VALIDATION_ERROR, est.error)
    if not est.allowed:
        raise AppError(
            409,
            ErrorCode.BUDGET_EXCEEDED,
            "Szacowany koszt analizy przekracza pozostały budżet AI",
            est.model_dump(),
        )
    legal_as_of = body.legal_as_of or date.today()
    run = AnalysisRun(
        analysis_type=body.analysis_type,
        legal_as_of=legal_as_of,
        parameters={
            "legal_as_of": legal_as_of.isoformat(),
            "estimate_usd": est.estimated_cost_usd,
        },
        budget_limit_usd=get_app_config().analysis.budget.per_run_usd if est.ai_configured else 0.0,
    )
    db.add(run)
    db.flush()
    job = _queue(db, run)
    return AnalysisAccepted(
        analysis_id=run.id,
        job_id=job.id,
        status=job.status,
        estimated_cost_usd=est.estimated_cost_usd,
    )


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
