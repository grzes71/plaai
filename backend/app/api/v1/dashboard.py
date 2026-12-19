from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.api.v1.analyses import AnalysisOut
from app.api.v1.issues import IssueOut, issue_list
from app.core.app_config import get_app_config
from app.models.issues import AnalysisRun, IssueStatus, LegalIssue
from app.models.legal import LegalAct
from app.services import scoring

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

ACTIVE = [
    s
    for s in IssueStatus
    if s not in (IssueStatus.REJECTED, IssueStatus.RESOLVED, IssueStatus.STALE)
]


class TopIssuesOut(BaseModel):
    top10: list[IssueOut]
    needs_review: list[IssueOut]
    review_priority_threshold: float
    top10_confidence_threshold: float


class SummaryOut(BaseModel):
    acts: int
    issues_total: int
    issues_active: int
    by_status: dict[str, int]
    by_type: dict[str, int]
    by_priority: dict[str, int]
    last_analysis: AnalysisOut | None


@router.get("/top-issues", response_model=TopIssuesOut)
def top_issues(_: CurrentUser, db: DbSession) -> TopIssuesOut:
    config = get_app_config().scoring
    issues = list(db.execute(select(LegalIssue)).scalars())
    return TopIssuesOut(
        top10=issue_list(db, scoring.top10(issues, config)),
        needs_review=issue_list(db, scoring.needs_review(issues, config)[:20]),
        review_priority_threshold=config.thresholds.review_priority,
        top10_confidence_threshold=config.thresholds.top10_confidence,
    )


def _group(db: DbSession, column) -> dict[str, int]:  # type: ignore[no-untyped-def]
    rows = db.execute(select(column, func.count()).group_by(column)).all()
    return {str(k.value if hasattr(k, "value") else k): n for k, n in rows}


@router.get("/summary", response_model=SummaryOut)
def summary(_: CurrentUser, db: DbSession) -> SummaryOut:
    last = db.execute(
        select(AnalysisRun).order_by(AnalysisRun.created_at.desc()).limit(1)
    ).scalar_one_or_none()
    by_status = _group(db, LegalIssue.status)
    return SummaryOut(
        acts=db.execute(select(func.count()).select_from(LegalAct)).scalar_one(),
        issues_total=sum(by_status.values()),
        issues_active=sum(n for s, n in by_status.items() if IssueStatus(s) in ACTIVE),
        by_status=by_status,
        by_type=_group(db, LegalIssue.issue_type),
        by_priority=_group(db, LegalIssue.priority_class),
        last_analysis=AnalysisOut.model_validate(last) if last else None,
    )
