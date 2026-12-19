from pathlib import Path

import pytest

from app.models.issues import IssueStatus
from app.services.evaluation import (
    GoldenCase,
    RunIssue,
    compare,
    evaluate,
    load_golden,
    stability,
)

BR, DI = "BROKEN_REFERENCE", "DEFINITION_INCONSISTENCY"


def issue(fp, provisions, status, issue_type=BR, score=50.0, verified=1, total=1, scores=None):
    return RunIssue(fp, issue_type, status, score, set(provisions), total, verified, scores or {})


def case(cid, expected, provisions, issue_type=BR):
    return GoldenCase(cid, issue_type, expected, provisions)


def test_golden_dataset_is_valid():
    cases = load_golden()
    assert 20 <= len(cases) <= 30
    assert sum(c.expected == "NEGATIVE" for c in cases) * 3 >= len(cases)
    assert len({c.id for c in cases}) == len(cases)
    assert {c.issue_type for c in cases} == {BR, DI}
    for c in cases:
        assert c.provisions and all(p.startswith("DU/") for p in c.provisions)
        if c.issue_type == DI:
            assert len(c.provisions) == 2


def test_approved_only_filters_unreviewed(tmp_path: Path):
    (tmp_path / "GD-0001.yaml").write_text(
        "id: GD-0001\nissue_type: BROKEN_REFERENCE\nexpected: POSITIVE\n"
        "provisions: [DU/1/1:art-1]\nstatus: APPROVED\nreviewed_by: owner\n"
    )
    (tmp_path / "GD-0002.yaml").write_text(
        "id: GD-0002\nissue_type: BROKEN_REFERENCE\nexpected: NEGATIVE\n"
        "provisions: [DU/1/1:art-2]\nstatus: PROPOSED\nreviewed_by: null\n"
    )
    assert [c.id for c in load_golden(tmp_path)] == ["GD-0001", "GD-0002"]
    assert [c.id for c in load_golden(tmp_path, approved_only=True)] == ["GD-0001"]


def test_metrics():
    cases = [
        case("P1", "POSITIVE", ["A:art-1"]),  # reported -> TP
        case("P2", "POSITIVE", ["A:art-2"]),  # not found -> FN
        case("N1", "NEGATIVE", ["A:art-3"]),  # rejected -> TN
        case("N2", "NEGATIVE", ["A:art-4"]),  # reported -> FP
        case("D1", "POSITIVE", ["A:art-5", "B:art-1"], DI),  # confirmed -> TP
    ]
    issues = [
        issue("f1", ["A:art-1", "A:art-9"], IssueStatus.LIKELY),
        issue("f3", ["A:art-3"], IssueStatus.REJECTED),
        issue("f4", ["A:art-4"], IssueStatus.NEEDS_HUMAN_REVIEW, verified=0),
        issue("f5", ["A:art-5", "B:art-1"], IssueStatus.CONFIRMED, DI),
        issue("x", ["C:art-1"], IssueStatus.LIKELY),  # not in the golden dataset
        issue("y", ["A:art-5"], IssueStatus.LIKELY, DI),  # only one side: no match
    ]
    report = evaluate(cases, issues)
    assert (report.reported["tp"], report.reported["fp"]) == (2, 1)
    assert (report.reported["tn"], report.reported["fn"]) == (1, 1)
    assert report.reported["precision"] == pytest.approx(0.667)
    assert report.reported["recall"] == pytest.approx(0.667)
    assert report.reported["false_positive_rate"] == 0.5
    assert report.confirmed["tp"] == 1 and report.confirmed["precision"] == 1.0
    assert report.by_type[DI]["tp"] == 1
    assert [c.predicted for c in report.cases] == [
        "REPORTED",
        "NOT_FOUND",
        "REJECTED",
        "REPORTED",
        "CONFIRMED",
    ]
    assert report.quote_correctness == 0.8  # 4 of 5 quotes of reported issues verified
    assert report.unlabelled_reported == 2


def test_compare_and_stability():
    cases = [case("P1", "POSITIVE", ["A:art-1"])]
    now = evaluate(cases, [issue("f1", ["A:art-1"], IssueStatus.LIKELY)]).as_dict()
    before = evaluate(cases, []).as_dict()
    delta = compare(now, before)
    assert delta["changed_cases"] == [{"id": "P1", "before": "NOT_FOUND", "now": "REPORTED"}]

    a = [
        issue("f1", [], IssueStatus.LIKELY, score=50.0, scores={"scope_score": 6.0}),
        issue("f2", [], IssueStatus.LIKELY),
    ]
    b = [issue("f1", [], IssueStatus.LIKELY, score=51.5, scores={"scope_score": 7.0})]
    s = stability(a, b)
    assert s["common_issues"] == 1 and s["only_in_a"] == 1
    assert s["max_priority_diff"] == 1.5
    assert s["max_criterion_diff"] == 1.0 and s["within_1_point"] is True
    b[0].scores["scope_score"] = 8.0
    assert stability(a, b)["within_1_point"] is False
