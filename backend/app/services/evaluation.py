"""Golden Dataset evaluation of an analysis run (A-10, docs/QUALITY.md).

The run itself is started as usual (UI or API) and uses the AI budget; evaluation only reads
the database, so it costs nothing and can be repeated.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.issues import (
    AnalysisRun,
    ChangedBy,
    IssueStatus,
    IssueStatusHistory,
    LegalIssue,
    LegalIssueEvidence,
    LegalIssueRun,
    QuoteStatus,
)

GOLDEN_DIR = Path(__file__).resolve().parents[2] / "tests" / "golden"
CRITERIA = (
    "legal_impact_score",
    "scope_score",
    "rights_score",
    "ambiguity_score",
    "likelihood_score",
    "urgency_score",
    "confidence_score",
)
REPORTED = {IssueStatus.CONFIRMED, IssueStatus.LIKELY, IssueStatus.NEEDS_HUMAN_REVIEW}


@dataclass
class GoldenCase:
    id: str
    issue_type: str
    expected: str  # POSITIVE | NEGATIVE
    provisions: list[str]
    status: str = "PROPOSED"  # PROPOSED | APPROVED
    reviewed_by: str | None = None

    @property
    def approved(self) -> bool:
        return self.status == "APPROVED" and bool(self.reviewed_by)


@dataclass
class RunIssue:
    fingerprint: str
    issue_type: str
    status: IssueStatus
    priority_score: float
    provisions: set[str]
    quotes_total: int = 0
    quotes_verified: int = 0
    scores: dict[str, float] = field(default_factory=dict)


@dataclass
class CaseResult:
    id: str
    issue_type: str
    expected: str
    predicted: str  # REPORTED | CONFIRMED | REJECTED | NOT_FOUND
    status: str | None
    correct: bool


@dataclass
class Metrics:
    tp: int = 0
    fp: int = 0
    tn: int = 0
    fn: int = 0

    def add(self, expected_positive: bool, predicted_positive: bool) -> None:
        if expected_positive and predicted_positive:
            self.tp += 1
        elif expected_positive:
            self.fn += 1
        elif predicted_positive:
            self.fp += 1
        else:
            self.tn += 1

    def summary(self) -> dict[str, Any]:
        def ratio(a: int, b: int) -> float | None:
            return round(a / b, 3) if b else None

        precision = ratio(self.tp, self.tp + self.fp)
        recall = ratio(self.tp, self.tp + self.fn)
        f1 = (
            round(2 * precision * recall / (precision + recall), 3)
            if precision and recall
            else None
        )
        return {
            **asdict(self),
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "false_positive_rate": ratio(self.fp, self.fp + self.tn),
        }


@dataclass
class EvaluationReport:
    run: dict[str, Any]
    cases: list[CaseResult]
    reported: dict[str, Any]
    confirmed: dict[str, Any]
    by_type: dict[str, dict[str, Any]]
    quote_correctness: float | None
    unlabelled_reported: int
    golden: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_golden(directory: Path = GOLDEN_DIR, approved_only: bool = False) -> list[GoldenCase]:
    cases: list[GoldenCase] = []
    for path in sorted(directory.glob("GD-*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        case = GoldenCase(
            id=data["id"],
            issue_type=data["issue_type"],
            expected=data["expected"],
            provisions=list(data["provisions"]),
            status=data.get("status", "PROPOSED"),
            reviewed_by=data.get("reviewed_by"),
        )
        if case.expected not in ("POSITIVE", "NEGATIVE"):
            raise ValueError(f"{path.name}: expected must be POSITIVE or NEGATIVE")
        if not approved_only or case.approved:
            cases.append(case)
    return cases


def system_status(session: Session, issue: LegalIssue) -> IssueStatus:
    """The status the system gave, ignoring later manual changes."""
    if not issue.status_set_by_user:
        return issue.status
    last = session.execute(
        select(IssueStatusHistory.new_status)
        .where(
            IssueStatusHistory.legal_issue_id == issue.id,
            IssueStatusHistory.changed_by != ChangedBy.USER,
        )
        .order_by(IssueStatusHistory.changed_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    return last or issue.status


def load_run_issues(session: Session, run_id: uuid.UUID) -> list[RunIssue]:
    issues = session.scalars(
        select(LegalIssue)
        .join(LegalIssueRun, LegalIssueRun.legal_issue_id == LegalIssue.id)
        .where(LegalIssueRun.analysis_run_id == run_id)
    ).all()
    out: list[RunIssue] = []
    for issue in issues:
        evidence = session.scalars(
            select(LegalIssueEvidence).where(LegalIssueEvidence.legal_issue_id == issue.id)
        ).all()
        out.append(
            RunIssue(
                fingerprint=issue.fingerprint,
                issue_type=issue.issue_type,
                status=system_status(session, issue),
                priority_score=issue.priority_score,
                provisions={e.logical_provision_id for e in evidence},
                quotes_total=len(evidence),
                quotes_verified=sum(e.quote_status is QuoteStatus.VERIFIED for e in evidence),
                scores={c: float(getattr(issue, c)) for c in CRITERIA},
            )
        )
    return out


def match(case: GoldenCase, issues: list[RunIssue]) -> RunIssue | None:
    """An issue of the same type whose evidence covers all provisions of the case.

    When several match, the most "positive" one counts (a reported duplicate is still a report).
    """
    found = [
        i
        for i in issues
        if i.issue_type == case.issue_type and set(case.provisions) <= i.provisions
    ]
    if not found:
        return None
    return max(found, key=lambda i: (i.status in REPORTED, i.status is IssueStatus.CONFIRMED))


def evaluate(
    cases: list[GoldenCase], issues: list[RunIssue], run: dict[str, Any] | None = None
) -> EvaluationReport:
    reported, confirmed = Metrics(), Metrics()
    by_type: dict[str, Metrics] = {}
    results: list[CaseResult] = []
    matched: set[str] = set()
    for case in cases:
        issue = match(case, issues)
        expected_positive = case.expected == "POSITIVE"
        if issue is None:
            predicted, status = "NOT_FOUND", None
        else:
            matched.add(issue.fingerprint)
            status = issue.status.value
            if issue.status is IssueStatus.CONFIRMED:
                predicted = "CONFIRMED"
            elif issue.status in REPORTED:
                predicted = "REPORTED"
            else:
                predicted = "REJECTED"
        is_reported = predicted in ("REPORTED", "CONFIRMED")
        reported.add(expected_positive, is_reported)
        confirmed.add(expected_positive, predicted == "CONFIRMED")
        by_type.setdefault(case.issue_type, Metrics()).add(expected_positive, is_reported)
        results.append(
            CaseResult(
                case.id,
                case.issue_type,
                case.expected,
                predicted,
                status,
                correct=is_reported == expected_positive,
            )
        )
    reported_issues = [i for i in issues if i.status in REPORTED]
    quotes = sum(i.quotes_total for i in reported_issues)
    return EvaluationReport(
        run=run or {},
        cases=results,
        reported=reported.summary(),
        confirmed=confirmed.summary(),
        by_type={t: m.summary() for t, m in sorted(by_type.items())},
        quote_correctness=(
            round(sum(i.quotes_verified for i in reported_issues) / quotes, 3) if quotes else None
        ),
        unlabelled_reported=sum(i.fingerprint not in matched for i in reported_issues),
        golden={
            "cases": len(cases),
            "approved": sum(c.approved for c in cases),
            "positive": sum(c.expected == "POSITIVE" for c in cases),
            "negative": sum(c.expected == "NEGATIVE" for c in cases),
        },
    )


def run_summary(run: AnalysisRun) -> dict[str, Any]:
    return {
        "id": str(run.id),
        "analysis_type": run.analysis_type,
        "status": run.status.value,
        "model_name": run.model_name,
        "prompt_version": run.prompt_version,
        "workflow_version": run.workflow_version,
        "parser_version": run.parser_version,
        "corpus_version": run.corpus_version,
        "estimated_cost_usd": run.estimated_cost,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def stability(a: list[RunIssue], b: list[RunIssue]) -> dict[str, Any]:
    """Score differences between two runs over the same corpus (A-08: at most 1 point in each
    criterion). Priority Score is reported too, on its 0-100 scale."""
    by_fp = {i.fingerprint: i for i in b}
    common = [(i, by_fp[i.fingerprint]) for i in a if i.fingerprint in by_fp]
    rows: list[dict[str, Any]] = []
    for x, y in common:
        criteria = {
            c: round(abs(x.scores[c] - y.scores[c]), 2)
            for c in CRITERIA
            if c in x.scores and c in y.scores
        }
        rows.append(
            {
                "fingerprint": x.fingerprint,
                "max_criterion_diff": max(criteria.values(), default=0.0),
                "criteria": criteria,
                "priority_diff": round(abs(x.priority_score - y.priority_score), 2),
                "status_a": x.status.value,
                "status_b": y.status.value,
            }
        )
    rows.sort(key=lambda r: -r["max_criterion_diff"])
    return {
        "common_issues": len(common),
        "only_in_a": len(a) - len(common),
        "only_in_b": len(b) - len(common),
        "max_criterion_diff": rows[0]["max_criterion_diff"] if rows else None,
        "max_priority_diff": max((r["priority_diff"] for r in rows), default=None),
        "within_1_point": all(r["max_criterion_diff"] <= 1.0 for r in rows),
        "status_changes": sum(r["status_a"] != r["status_b"] for r in rows),
        "largest": rows[:10],
    }


def compare(current: dict[str, Any], previous: dict[str, Any]) -> dict[str, Any]:
    """Metric deltas against an earlier evaluation result (regression check)."""
    out: dict[str, Any] = {}
    for group in ("reported", "confirmed"):
        for key in ("precision", "recall", "f1", "false_positive_rate"):
            now, before = current[group].get(key), previous.get(group, {}).get(key)
            if now is not None and before is not None:
                out[f"{group}.{key}"] = round(now - before, 3)
    changed = {c["id"]: c["predicted"] for c in previous.get("cases", [])}
    out["changed_cases"] = [
        {"id": c["id"], "before": changed.get(c["id"]), "now": c["predicted"]}
        for c in current["cases"]
        if changed.get(c["id"]) not in (None, c["predicted"])
    ]
    return out
