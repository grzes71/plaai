"""Analysis runs and legislative issues (docs/DATA_MODEL.md, docs/SCORING.md)."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, native_enum=False, length=32)


class AnalysisStatus(enum.StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    STOPPED_BUDGET = "STOPPED_BUDGET"


class IssueStatus(enum.StrEnum):
    NEW = "NEW"
    UNDER_REVIEW = "UNDER_REVIEW"
    CONFIRMED = "CONFIRMED"
    LIKELY = "LIKELY"
    NEEDS_HUMAN_REVIEW = "NEEDS_HUMAN_REVIEW"
    REJECTED = "REJECTED"
    RESOLVED = "RESOLVED"
    STALE = "STALE"


class ChangedBy(enum.StrEnum):
    USER = "USER"
    REVIEWER = "REVIEWER"
    SYSTEM = "SYSTEM"


class QuoteStatus(enum.StrEnum):
    VERIFIED = "VERIFIED"
    NOT_FOUND = "NOT_FOUND"


class AnalysisRun(Base):
    __tablename__ = "analysis_run"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    analysis_type: Mapped[str] = mapped_column(String(64))
    status: Mapped[AnalysisStatus] = mapped_column(
        _enum(AnalysisStatus, "analysis_status"), default=AnalysisStatus.QUEUED
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("job.id", ondelete="SET NULL"))
    model_name: Mapped[str | None] = mapped_column(String(128))
    model_version: Mapped[str | None] = mapped_column(String(64))
    prompt_version: Mapped[str | None] = mapped_column(String(64))
    corpus_version: Mapped[str | None] = mapped_column(String(32))
    workflow_version: Mapped[str | None] = mapped_column(String(32))
    parser_version: Mapped[str | None] = mapped_column(String(32))
    legal_as_of: Mapped[date | None] = mapped_column(Date)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    budget_limit_usd: Mapped[float | None] = mapped_column(Float)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_usage: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0.0)
    stats: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AnalysisArtifact(Base):
    __tablename__ = "analysis_artifact"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_run.id", ondelete="CASCADE"), index=True
    )
    node_name: Mapped[str] = mapped_column(String(64))
    artifact_type: Mapped[str] = mapped_column(String(64))
    input_hash: Mapped[str | None] = mapped_column(String(64))
    output_json: Mapped[Any] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LegalIssue(Base):
    __tablename__ = "legal_issue"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    issue_type: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[IssueStatus] = mapped_column(_enum(IssueStatus, "issue_status"), index=True)
    status_set_by_user: Mapped[bool] = mapped_column(Boolean, default=False)
    priority_score: Mapped[float] = mapped_column(Float)
    priority_class: Mapped[str] = mapped_column(String(2))
    confidence_score: Mapped[float] = mapped_column(Float)
    legal_impact_score: Mapped[float] = mapped_column(Float)
    scope_score: Mapped[float] = mapped_column(Float)
    rights_score: Mapped[float] = mapped_column(Float)
    ambiguity_score: Mapped[float] = mapped_column(Float)
    likelihood_score: Mapped[float] = mapped_column(Float)
    urgency_score: Mapped[float] = mapped_column(Float)
    score_rationales: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    is_partial: Mapped[bool] = mapped_column(Boolean, default=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    legal_as_of: Mapped[date | None] = mapped_column(Date)
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    proposed_solution: Mapped[str | None] = mapped_column(Text)
    reviewer_summary: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    evidence: Mapped[list["LegalIssueEvidence"]] = relationship(
        cascade="all, delete-orphan", order_by="LegalIssueEvidence.created_at"
    )


class LegalIssueEvidence(Base):
    __tablename__ = "legal_issue_evidence"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    legal_issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_issue.id", ondelete="CASCADE"), index=True
    )
    legal_provision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("legal_provision.id", ondelete="SET NULL")
    )
    logical_provision_id: Mapped[str] = mapped_column(String(255))
    legal_act_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("legal_act_version.id", ondelete="SET NULL")
    )
    role: Mapped[str] = mapped_column(String(32))
    evidence_type: Mapped[str] = mapped_column(String(32))
    quoted_text: Mapped[str] = mapped_column(Text)
    quote_status: Mapped[QuoteStatus] = mapped_column(_enum(QuoteStatus, "quote_status"))
    content_hash: Mapped[str | None] = mapped_column(String(64))
    explanation: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    relevance_score: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LegalIssueReview(Base):
    __tablename__ = "legal_issue_review"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    legal_issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_issue.id", ondelete="CASCADE"), index=True
    )
    analysis_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analysis_run.id", ondelete="SET NULL")
    )
    review_type: Mapped[str] = mapped_column(String(32))
    conclusion: Mapped[str] = mapped_column(String(32))
    reasoning: Mapped[str] = mapped_column(Text)
    supporting_arguments: Mapped[list[str]] = mapped_column(JSONB, default=list)
    opposing_arguments: Mapped[list[str]] = mapped_column(JSONB, default=list)
    model_name: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str | None] = mapped_column(String(64))
    # full validated model output (e.g. Legal Reviewer: cited evidence, further verification)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IssueStatusHistory(Base):
    __tablename__ = "issue_status_history"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    legal_issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_issue.id", ondelete="CASCADE"), index=True
    )
    old_status: Mapped[IssueStatus | None] = mapped_column(_enum(IssueStatus, "issue_status"))
    new_status: Mapped[IssueStatus] = mapped_column(_enum(IssueStatus, "issue_status"))
    change_reason: Mapped[str] = mapped_column(Text)
    changed_by: Mapped[ChangedBy] = mapped_column(_enum(ChangedBy, "changed_by"))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LegalIssueAct(Base):
    __tablename__ = "legal_issue_act"

    legal_issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_issue.id", ondelete="CASCADE"), primary_key=True
    )
    legal_act_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_act.id", ondelete="CASCADE"), primary_key=True
    )


class LegalIssueRun(Base):
    __tablename__ = "legal_issue_run"

    legal_issue_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_issue.id", ondelete="CASCADE"), primary_key=True
    )
    analysis_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_run.id", ondelete="CASCADE"), primary_key=True
    )
    candidate_artifact_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analysis_artifact.id", ondelete="SET NULL")
    )
