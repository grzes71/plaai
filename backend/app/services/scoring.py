"""Deterministic Priority Score, Confidence Score and TOP 10 rules (docs/SCORING.md)."""

from dataclasses import dataclass

from app.core.app_config import ScoringConfig
from app.models.issues import IssueStatus, LegalIssue

SUBSCORES = ("legal_impact", "scope", "rights", "ambiguity", "likelihood", "urgency")
TOP_STATUSES = {IssueStatus.CONFIRMED, IssueStatus.LIKELY}
REVIEW_EXCLUDED = {IssueStatus.REJECTED, IssueStatus.RESOLVED, IssueStatus.STALE}


def priority_score(scores: dict[str, float], config: ScoringConfig) -> float:
    weights = config.weights.model_dump()
    return round(sum(scores[k] * weights[k] for k in SUBSCORES) * 10, 1)


def priority_class(score: float) -> str:
    if score >= 85:
        return "P0"
    if score >= 70:
        return "P1"
    if score >= 40:
        return "P2"
    return "P3"


@dataclass(frozen=True)
class ConfidenceInputs:
    reviewer_outcome: str
    self_assessed: str | None = None
    rule_based: bool = False
    parse_degraded: bool = False
    partial: bool = False


def confidence_score(inputs: ConfidenceInputs, config: ScoringConfig) -> float:
    c = config.confidence
    value = c.base[inputs.reviewer_outcome]
    if inputs.self_assessed:
        value += c.adj_self_assessed[inputs.self_assessed]
    if inputs.rule_based:
        value += c.adj_rule_based
    if inputs.parse_degraded:
        value += c.adj_parse_degraded
    if inputs.partial:
        value += c.adj_partial
    return float(max(0, min(100, value)))


def is_top10_eligible(issue: LegalIssue, config: ScoringConfig) -> bool:
    return (
        issue.status in TOP_STATUSES
        and issue.confidence_score >= config.thresholds.top10_confidence
        and not issue.is_partial
    )


def is_review_section(issue: LegalIssue, config: ScoringConfig) -> bool:
    """'Wymaga weryfikacji': high priority, not eligible for TOP 10, still active."""
    return (
        issue.priority_score >= config.thresholds.review_priority
        and not is_top10_eligible(issue, config)
        and issue.status not in REVIEW_EXCLUDED
    )


def rank(issues: list[LegalIssue]) -> list[LegalIssue]:
    """Priority Score descending, ties broken by Confidence Score, then oldest first."""
    return sorted(
        issues, key=lambda i: (-i.priority_score, -i.confidence_score, i.first_detected_at)
    )


def top10(issues: list[LegalIssue], config: ScoringConfig) -> list[LegalIssue]:
    return rank([i for i in issues if is_top10_eligible(i, config)])[:10]


def needs_review(issues: list[LegalIssue], config: ScoringConfig) -> list[LegalIssue]:
    return rank([i for i in issues if is_review_section(i, config)])
