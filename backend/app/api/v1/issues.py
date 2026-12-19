import uuid
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.core.app_config import get_app_config
from app.core.errors import AppError, ErrorCode
from app.models.issues import (
    ChangedBy,
    IssueStatus,
    IssueStatusHistory,
    LegalIssue,
    LegalIssueAct,
    LegalIssueEvidence,
    LegalIssueReview,
    QuoteStatus,
)
from app.models.legal import LegalAct, LegalActVersion
from app.schemas.common import Page, PageParams
from app.services import scoring

router = APIRouter(prefix="/issues", tags=["issues"])


class ActRef(BaseModel):
    id: uuid.UUID
    eli_identifier: str
    short_title: str | None


class IssueOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    title: str
    description: str
    issue_type: str
    status: IssueStatus
    priority_score: float
    priority_class: str
    confidence_score: float
    is_partial: bool
    legal_as_of: date | None
    first_detected_at: datetime
    last_detected_at: datetime
    acts: list[ActRef] = []


class IssueDetailOut(IssueOut):
    legal_impact_score: float
    scope_score: float
    rights_score: float
    ambiguity_score: float
    likelihood_score: float
    urgency_score: float
    score_rationales: dict[str, Any]
    details: dict[str, Any]
    reviewer_summary: str | None
    proposed_solution: str | None
    status_set_by_user: bool


class EvidenceOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    role: str
    evidence_type: str
    logical_provision_id: str
    legal_provision_id: uuid.UUID | None
    legal_act_version_id: uuid.UUID | None
    act_id: uuid.UUID | None = None
    version_identifier: str | None = None
    version_valid_from: date | None = None
    quoted_text: str
    quote_status: QuoteStatus
    explanation: str
    source_url: str | None


class ReviewOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    review_type: str
    conclusion: str
    reasoning: str
    supporting_arguments: list[str]
    opposing_arguments: list[str]
    model_name: str | None
    prompt_version: str | None
    details: dict[str, Any]
    created_at: datetime


class HistoryOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    old_status: IssueStatus | None
    new_status: IssueStatus
    change_reason: str
    changed_by: ChangedBy
    changed_at: datetime


class IssuePatch(BaseModel):
    status: IssueStatus
    reason: str = Field(min_length=3, max_length=2000)


USER_STATUSES = {
    IssueStatus.CONFIRMED,
    IssueStatus.LIKELY,
    IssueStatus.NEEDS_HUMAN_REVIEW,
    IssueStatus.REJECTED,
}


def _acts(db: DbSession, issue_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[ActRef]]:
    rows = db.execute(
        select(LegalIssueAct.legal_issue_id, LegalAct)
        .join(LegalAct, LegalAct.id == LegalIssueAct.legal_act_id)
        .where(LegalIssueAct.legal_issue_id.in_(issue_ids))
    ).all()
    out: dict[uuid.UUID, list[ActRef]] = {}
    for issue_id, act in rows:
        out.setdefault(issue_id, []).append(
            ActRef(id=act.id, eli_identifier=act.eli_identifier, short_title=act.short_title)
        )
    return out


def issue_list(db: DbSession, issues: list[LegalIssue]) -> list[IssueOut]:
    acts = _acts(db, [i.id for i in issues])
    out = []
    for issue in issues:
        item = IssueOut.model_validate(issue)
        item.acts = acts.get(issue.id, [])
        out.append(item)
    return out


def _get(db: DbSession, issue_id: uuid.UUID) -> LegalIssue:
    issue = db.get(LegalIssue, issue_id)
    if issue is None:
        raise AppError(404, ErrorCode.NOT_FOUND, "Nie znaleziono problemu")
    return issue


@router.get("", response_model=Page[IssueOut])
def list_issues(
    _: CurrentUser,
    db: DbSession,
    params: Annotated[PageParams, Depends()],
    issue_type: str | None = None,
    status: Annotated[list[IssueStatus] | None, Query()] = None,
    priority_class: str | None = None,
    act_id: uuid.UUID | None = None,
) -> Page[IssueOut]:
    query = select(LegalIssue)
    if issue_type:
        query = query.where(LegalIssue.issue_type == issue_type)
    if status:
        query = query.where(LegalIssue.status.in_(status))
    if priority_class:
        query = query.where(LegalIssue.priority_class == priority_class)
    if act_id:
        query = query.where(
            LegalIssue.id.in_(
                select(LegalIssueAct.legal_issue_id).where(LegalIssueAct.legal_act_id == act_id)
            )
        )
    total = db.execute(select(func.count()).select_from(query.subquery())).scalar_one()
    rows = list(
        db.execute(
            query.order_by(
                LegalIssue.priority_score.desc(),
                LegalIssue.confidence_score.desc(),
                LegalIssue.first_detected_at,
            )
            .offset(params.offset)
            .limit(params.page_size)
        ).scalars()
    )
    return Page[IssueOut](
        items=issue_list(db, rows), page=params.page, page_size=params.page_size, total=total
    )


@router.get("/top", response_model=list[IssueOut])
def top_issues(_: CurrentUser, db: DbSession) -> list[IssueOut]:
    issues = list(db.execute(select(LegalIssue)).scalars())
    return issue_list(db, scoring.top10(issues, get_app_config().scoring))


@router.get("/{issue_id}", response_model=IssueDetailOut)
def get_issue(issue_id: uuid.UUID, _: CurrentUser, db: DbSession) -> IssueDetailOut:
    issue = _get(db, issue_id)
    out = IssueDetailOut.model_validate(issue)
    out.acts = _acts(db, [issue.id]).get(issue.id, [])
    return out


@router.patch("/{issue_id}", response_model=IssueDetailOut)
def patch_issue(
    issue_id: uuid.UUID, body: IssuePatch, _: CurrentUser, db: DbSession
) -> IssueDetailOut:
    issue = _get(db, issue_id)
    if body.status not in USER_STATUSES:
        raise AppError(
            422,
            ErrorCode.VALIDATION_ERROR,
            "Ten status nadaje system",
            {"allowed": sorted(USER_STATUSES)},
        )
    if body.status is IssueStatus.CONFIRMED:
        quotes = db.execute(
            select(LegalIssueEvidence.quote_status).where(
                LegalIssueEvidence.legal_issue_id == issue.id
            )
        ).scalars()
        if any(q is QuoteStatus.NOT_FOUND for q in quotes):
            raise AppError(
                422, ErrorCode.VALIDATION_ERROR, "Nie można potwierdzić: cytat niezweryfikowany"
            )
    if issue.status != body.status:
        db.add(
            IssueStatusHistory(
                legal_issue_id=issue.id,
                old_status=issue.status,
                new_status=body.status,
                change_reason=body.reason,
                changed_by=ChangedBy.USER,
            )
        )
        issue.status = body.status
        issue.status_set_by_user = True
        if body.status in (IssueStatus.CONFIRMED, IssueStatus.LIKELY):
            issue.verified_at = func.now()
        db.commit()
        db.refresh(issue)
    return get_issue(issue.id, _, db)


@router.get("/{issue_id}/evidence", response_model=list[EvidenceOut])
def issue_evidence(issue_id: uuid.UUID, _: CurrentUser, db: DbSession) -> list[EvidenceOut]:
    issue = _get(db, issue_id)
    out = []
    for ev in issue.evidence:
        item = EvidenceOut.model_validate(ev)
        if ev.legal_act_version_id:
            version = db.get(LegalActVersion, ev.legal_act_version_id)
            if version is not None:
                item.act_id = version.legal_act_id
                item.version_identifier = version.version_identifier
                item.version_valid_from = version.valid_from
        out.append(item)
    return out


@router.get("/{issue_id}/reviews", response_model=list[ReviewOut])
def issue_reviews(issue_id: uuid.UUID, _: CurrentUser, db: DbSession) -> list[ReviewOut]:
    _get(db, issue_id)
    rows = db.execute(
        select(LegalIssueReview)
        .where(LegalIssueReview.legal_issue_id == issue_id)
        .order_by(LegalIssueReview.created_at.desc())
    ).scalars()
    return [ReviewOut.model_validate(r) for r in rows]


@router.get("/{issue_id}/history", response_model=list[HistoryOut])
def issue_history(issue_id: uuid.UUID, _: CurrentUser, db: DbSession) -> list[HistoryOut]:
    _get(db, issue_id)
    rows = db.execute(
        select(IssueStatusHistory)
        .where(IssueStatusHistory.legal_issue_id == issue_id)
        .order_by(IssueStatusHistory.changed_at, IssueStatusHistory.id)
    ).scalars()
    return [HistoryOut.model_validate(r) for r in rows]
