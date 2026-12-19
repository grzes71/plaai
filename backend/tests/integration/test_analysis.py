import asyncio
from datetime import date

from sqlalchemy import func, select

from app.core.app_config import get_app_config
from app.models.issues import (
    AnalysisRun,
    AnalysisStatus,
    IssueStatus,
    IssueStatusHistory,
    LegalIssue,
    QuoteStatus,
)
from app.models.legal import LegalProvision, LegalReference, ResolutionStatus
from app.services.analysis import execute_run, verify_quote
from app.services.ingestion import sync_corpus
from tests.eli_fixtures import fixture_provider
from tests.integration.test_ingestion import AS_OF, STARTER

STARTER_WITH_ALIASES = [
    a.model_copy(
        update={
            "aliases": next(c.aliases for c in get_app_config().corpus.acts if c.eli_id == a.eli_id)
        }
    )
    for a in STARTER
]


def synced(db):
    provider, _ = fixture_provider()
    asyncio.run(sync_corpus(db, provider, STARTER_WITH_ALIASES, AS_OF))


def analyse(db):
    run = AnalysisRun(analysis_type="BROKEN_REFERENCE", legal_as_of=AS_OF)
    db.add(run)
    db.commit()
    return execute_run(db, run, get_app_config())


def count(db, model):
    return db.execute(select(func.count()).select_from(model)).scalar_one()


def test_sync_parses_versions(db):
    synced(db)
    assert count(db, LegalProvision) > 4000
    art = (
        db.execute(
            select(LegalProvision).where(
                LegalProvision.logical_provision_id == "DU/1994/414:art-5a"
            )
        )
        .scalars()
        .all()
    )
    assert len(art) == 1  # only in the 2024 consolidated text, not in the 1994 original


def test_analysis_finds_broken_references_without_duplicates(db):
    synced(db)
    run = analyse(db)
    assert run.status is AnalysisStatus.SUCCEEDED
    assert run.stats["references"]["RESOLVED"] > 1200  # unit headings ("§ 1.") are not counted
    issues = db.execute(select(LegalIssue)).scalars().all()
    by_source = {i.details["source_logical_id"]: i for i in issues}
    # ust. 2³ in art. 33 ust. 5 of the 2024 text points to a paragraph that does not exist
    issue = by_source["DU/1994/414:art-33:ust-5"]
    assert issue.details["target_logical_id"] == "DU/1994/414:art-33:ust-23"
    assert issue.status is IssueStatus.NEEDS_HUMAN_REVIEW
    assert issue.is_partial is True
    assert issue.priority_score == 44.0 and issue.priority_class == "P2"
    assert issue.confidence_score == 25.0
    assert all(e.quote_status is QuoteStatus.VERIFIED for e in issue.evidence)
    assert issue.evidence[0].quoted_text in by_source_text(db, issue)
    first = len(issues)
    assert 1 <= first <= 10  # precision first: few candidates from rules

    analyse(db)
    db.expire_all()
    assert count(db, LegalIssue) == first
    refs_after_second = count(db, LegalReference)
    assert refs_after_second > 0
    history = (
        db.execute(select(IssueStatusHistory).where(IssueStatusHistory.legal_issue_id == issue.id))
        .scalars()
        .all()
    )
    assert [h.new_status for h in history] == [IssueStatus.NEW, IssueStatus.NEEDS_HUMAN_REVIEW]


def by_source_text(db, issue):
    return db.get(LegalProvision, issue.evidence[0].legal_provision_id).original_text


def test_references_are_stored_with_targets(db):
    synced(db)
    analyse(db)
    resolved = (
        db.execute(
            select(LegalReference).where(
                LegalReference.resolution_status == ResolutionStatus.RESOLVED,
                LegalReference.target_logical_id == "DU/1960/168:art-49",
            )
        )
        .scalars()
        .all()
    )
    assert resolved, "Prawo budowlane art. 5a refers to art. 49 KPA"
    assert all(r.target_provision_id is not None for r in resolved)


def test_rejected_by_user_stays_rejected_and_patch_keeps_history(logged_in, db):
    synced(db)
    analyse(db)
    issue = db.execute(select(LegalIssue).limit(1)).scalar_one()
    response = logged_in.patch(
        f"/api/v1/issues/{issue.id}", json={"status": "REJECTED", "reason": "Odesłanie poprawne"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "REJECTED"
    analyse(db)
    db.expire_all()
    assert db.get(LegalIssue, issue.id).status is IssueStatus.REJECTED
    history = logged_in.get(f"/api/v1/issues/{issue.id}/history").json()
    assert history[-1]["changed_by"] == "USER"
    assert history[-1]["change_reason"] == "Odesłanie poprawne"
    bad = logged_in.patch(f"/api/v1/issues/{issue.id}", json={"status": "STALE", "reason": "x x"})
    assert bad.status_code == 422


def test_issue_not_detected_again_becomes_stale(db):
    synced(db)
    analyse(db)
    issue = db.execute(select(LegalIssue).limit(1)).scalar_one()
    issue.fingerprint = "0" * 64  # simulate a problem from an earlier rule version
    db.commit()
    analyse(db)
    db.expire_all()
    assert db.get(LegalIssue, issue.id).status is IssueStatus.STALE


def test_api_end_to_end(logged_in, db):
    synced(db)
    response = logged_in.post("/api/v1/analyses", json={})
    assert response.status_code == 202
    run = db.get(AnalysisRun, response.json()["analysis_id"])
    execute_run(db, run, get_app_config())
    assert logged_in.get(f"/api/v1/analyses/{run.id}").json()["status"] == "SUCCEEDED"
    issues = logged_in.get("/api/v1/issues", params={"issue_type": "BROKEN_REFERENCE"}).json()
    assert issues["total"] >= 1
    issue_id = issues["items"][0]["id"]
    detail = logged_in.get(f"/api/v1/issues/{issue_id}").json()
    assert detail["details"]["resolution_status"] in ("TARGET_MISSING", "TARGET_REPEALED")
    evidence = logged_in.get(f"/api/v1/issues/{issue_id}/evidence").json()
    assert evidence[0]["act_id"] and evidence[0]["quote_status"] == "VERIFIED"
    structure = logged_in.get(f"/api/v1/acts/{evidence[0]['act_id']}/structure").json()
    ids = {p["logical_provision_id"] for p in structure["provisions"]}
    assert evidence[0]["logical_provision_id"] in ids
    assert logged_in.get("/api/v1/issues/top").json() == []  # nothing reviewed yet in M2
    dash = logged_in.get("/api/v1/dashboard/top-issues").json()
    assert dash["top10"] == []
    summary = logged_in.get("/api/v1/dashboard/summary").json()
    assert summary["acts"] == 2 and summary["issues_total"] == issues["total"]
    page = logged_in.get(
        f"/api/v1/acts/{evidence[0]['act_id']}/provisions", params={"page_size": 5}
    )
    assert page.json()["total"] == len(structure["provisions"]) and len(page.json()["items"]) == 5


def test_verify_quote():
    assert verify_quote("o  których mowa – w", "a o których mowa - w b") is QuoteStatus.VERIFIED
    assert verify_quote("nie ma", "tekst") is QuoteStatus.NOT_FOUND


def test_as_of_is_recorded(db):
    synced(db)
    run = analyse(db)
    assert run.legal_as_of == date(2026, 12, 19)
    assert run.workflow_version and run.parser_version
