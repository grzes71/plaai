from datetime import UTC, datetime, timedelta

import pytest

from app.core.app_config import get_app_config
from app.models.issues import IssueStatus, LegalIssue
from app.services.scoring import (
    ConfidenceInputs,
    confidence_score,
    is_review_section,
    needs_review,
    priority_class,
    priority_score,
    top10,
)

CONFIG = get_app_config().scoring
T0 = datetime(2026, 12, 1, tzinfo=UTC)


def issue(priority, confidence, status=IssueStatus.CONFIRMED, partial=False, age=0):
    return LegalIssue(
        priority_score=priority,
        confidence_score=confidence,
        status=status,
        is_partial=partial,
        first_detected_at=T0 + timedelta(minutes=age),
    )


def test_priority_formula():
    scores = dict(legal_impact=10, scope=10, rights=10, ambiguity=10, likelihood=10, urgency=10)
    assert priority_score(scores, CONFIG) == 100.0
    rule = CONFIG.rule_scores["BROKEN_REFERENCE"]
    m2 = {k: getattr(rule, k) for k in scores}
    assert priority_score(m2, CONFIG) == 44.0


@pytest.mark.parametrize(
    ("score", "cls"),
    [
        (100, "P0"),
        (85, "P0"),
        (84.9, "P1"),
        (70, "P1"),
        (69.9, "P2"),
        (40, "P2"),
        (39.9, "P3"),
        (0, "P3"),
    ],
)
def test_priority_classes(score, cls):
    assert priority_class(score) == cls


def test_confidence_for_m2_rule_candidates():
    assert confidence_score(ConfidenceInputs("UNCONFIRMED", rule_based=True), CONFIG) == 40
    assert (
        confidence_score(ConfidenceInputs("UNCONFIRMED", rule_based=True, partial=True), CONFIG)
        == 25
    )
    assert (
        confidence_score(
            ConfidenceInputs("REJECTED", rule_based=False, partial=True, parse_degraded=True),
            CONFIG,
        )
        == 0
    )
    assert (
        confidence_score(
            ConfidenceInputs("CONFIRMED", self_assessed="HIGH", rule_based=True), CONFIG
        )
        == 95
    )


def test_top10_rules_thresholds_and_ties():
    items = [
        issue(80, 70, age=2),
        issue(80, 90, age=3),  # same priority, higher confidence first
        issue(80, 70, age=1),  # same priority and confidence, older first
        issue(95, 59),  # below confidence threshold
        issue(95, 60, status=IssueStatus.NEEDS_HUMAN_REVIEW),  # wrong status
        issue(95, 99, partial=True),  # partial
        issue(50, 60, status=IssueStatus.LIKELY),
    ]
    ranked = top10(items, CONFIG)
    assert [(i.priority_score, i.confidence_score) for i in ranked] == [
        (80, 90),
        (80, 70),
        (80, 70),
        (50, 60),
    ]
    assert ranked[1].first_detected_at < ranked[2].first_detected_at


def test_top10_limits_to_ten():
    assert len(top10([issue(50 + n, 80) for n in range(15)], CONFIG)) == 10


def test_review_section():
    assert is_review_section(issue(70, 10, status=IssueStatus.NEEDS_HUMAN_REVIEW), CONFIG)
    assert not is_review_section(issue(69.9, 10, status=IssueStatus.NEEDS_HUMAN_REVIEW), CONFIG)
    assert not is_review_section(issue(90, 90), CONFIG)  # in TOP 10
    assert not is_review_section(issue(90, 10, status=IssueStatus.REJECTED), CONFIG)
    assert not is_review_section(issue(90, 10, status=IssueStatus.STALE), CONFIG)
    assert is_review_section(issue(90, 90, partial=True), CONFIG)
    ordered = needs_review(
        [issue(75, 10, status=IssueStatus.NEW), issue(90, 10, status=IssueStatus.NEW)], CONFIG
    )
    assert [i.priority_score for i in ordered] == [90, 75]
