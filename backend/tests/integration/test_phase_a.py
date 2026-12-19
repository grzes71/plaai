"""M3 workflow with a fake AI backend (A-01, A-03, A-05..A-08). No real provider is called."""

import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.core.app_config import CorpusAct, get_app_config
from app.core.config import get_settings
from app.models.ai import AICall, TextEmbedding
from app.models.issues import (
    AnalysisArtifact,
    AnalysisRun,
    AnalysisStatus,
    IssueStatus,
    LegalIssue,
    LegalIssueReview,
)
from app.models.legal import LegalDefinition
from app.services import analysis
from app.services.analysis import execute_run
from app.services.budget import spent_by_run
from app.services.ingestion import sync_corpus
from app.workflows import phase_a
from tests.eli_fixtures import fixture_provider
from tests.fake_ai import FakeBackend
from tests.integration.test_analysis import STARTER_WITH_ALIASES
from tests.integration.test_ingestion import AS_OF

AI_ENV = {
    "AI_PROVIDER": "deepseek",
    "AI_API_KEY": "test-key",
    "AI_BASE_URL": "https://api.deepseek.com",
    "AI_MODEL": "deepseek-flash",
    "AI_REVIEWER_MODEL": "deepseek-v4-pro",
    "AI_EMBEDDING_PROVIDER": "openai",
    "AI_EMBEDDING_API_KEY": "test-key-2",
    "AI_EMBEDDING_MODEL": "text-embedding-3-small",
}
ALL_PHASE_A = [
    a.model_copy(update={"starter": False}) for a in get_app_config().corpus.acts if a.enabled
]


@pytest.fixture
def fake(monkeypatch):
    for key, value in AI_ENV.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    backend = FakeBackend()
    monkeypatch.setattr(analysis, "backend_factory", lambda config: backend)
    yield backend
    get_settings.cache_clear()


def synced(db, acts: list[CorpusAct] = STARTER_WITH_ALIASES):
    provider, _ = fixture_provider()
    asyncio.run(sync_corpus(db, provider, acts, AS_OF))


def run(db, analysis_type="PHASE_A", budget_limit=None):
    item = AnalysisRun(
        analysis_type=analysis_type, legal_as_of=AS_OF, budget_limit_usd=budget_limit
    )
    db.add(item)
    db.commit()
    return execute_run(db, item, get_app_config())


def count(db, model, *where):
    query = select(func.count()).select_from(model)
    for w in where:
        query = query.where(w)
    return db.execute(query).scalar_one()


def test_full_run_reviews_scores_and_records_cost(db, fake):
    synced(db)
    result = run(db, "BROKEN_REFERENCE")
    assert result.status is AnalysisStatus.SUCCEEDED, result.error_message
    assert result.stats["mode"] == "ai"
    n = result.stats["reference_candidates"]
    assert n >= 1
    assert fake.count("assess_reference") == n
    assert fake.count("legal_review") == n
    assert fake.count("priority_scoring") == n
    issue = db.execute(
        select(LegalIssue).where(
            LegalIssue.details["source_logical_id"].astext == "DU/1994/414:art-33:ust-5"
        )
    ).scalar_one()
    # Reviewer LIKELY -> LIKELY; partial text (ADR-0003) keeps it out of TOP 10
    assert issue.status is IssueStatus.LIKELY
    assert issue.is_partial
    assert issue.priority_score == 60.0  # all six sub-scores 6 from the Scoring Agent
    assert issue.score_rationales["scope"] == "Uzasadnienie oceny scope."
    # 65 (LIKELY) + 0 (MEDIUM) + 10 (rule) - 15 (partial)
    assert issue.confidence_score == 60.0
    reviews = {
        r.review_type: r
        for r in db.execute(
            select(LegalIssueReview).where(LegalIssueReview.legal_issue_id == issue.id)
        ).scalars()
    }
    assert set(reviews) == {"ASSESSMENT", "LEGAL_REVIEW"}
    assert reviews["LEGAL_REVIEW"].model_name == "deepseek/deepseek-v4-pro"
    assert reviews["LEGAL_REVIEW"].details["cited_evidence"]
    assert issue.proposed_solution == "Poprawić odesłanie."
    # ledger: provider, model, prompt version, tokens and cost of every call
    calls = db.execute(select(AICall).where(AICall.kind == "CHAT")).scalars().all()
    assert {c.model for c in calls} == {"deepseek-flash", "deepseek-v4-pro"}
    assert all(c.cost_usd > 0 and c.input_tokens > 0 and c.prompt_version for c in calls)
    assert result.estimated_cost == pytest.approx(spent_by_run(db, result.id))
    assert result.estimated_cost > 0
    # embeddings were computed once per content hash
    assert count(db, TextEmbedding) > 2500
    assert result.token_usage["legal_review"]["calls"] == n


def test_second_run_on_unchanged_provisions_costs_nothing(db, fake):
    synced(db)
    first = run(db, "BROKEN_REFERENCE")
    calls_before, embedded_before = len(fake.chats), fake.embedded
    second = run(db, "BROKEN_REFERENCE")
    assert second.status is AnalysisStatus.SUCCEEDED
    assert len(fake.chats) == calls_before and fake.embedded == embedded_before
    assert spent_by_run(db, second.id) == 0.0
    assert first.estimated_cost > 0 and second.estimated_cost == 0.0
    cached = count(db, AICall, AICall.analysis_run_id == second.id, AICall.cached.is_(True))
    assert cached == 3 * first.stats["reference_candidates"]


def test_worker_refuses_to_start_when_estimate_exceeds_budget(db, fake, no_embeddings):
    synced(db)
    result = run(db, "BROKEN_REFERENCE", budget_limit=0.0005)
    assert result.status is AnalysisStatus.STOPPED_BUDGET
    assert result.error_message.startswith("BUDGET_EXCEEDED")
    assert fake.count("assess_reference") == 0  # no paid chat call
    # rule candidates are stored even though no model call happened
    assert count(db, LegalIssue) == result.stats["reference_candidates"]


@pytest.fixture
def no_embeddings(fake, monkeypatch):
    """Chat calls only, so a tiny run limit is reached by the first model answer."""
    monkeypatch.delenv("AI_EMBEDDING_MODEL")
    get_settings.cache_clear()


@pytest.fixture
def no_estimate(monkeypatch):
    monkeypatch.setattr(phase_a, "_uncached_estimate", lambda *a: phase_a.RunEstimate())


def test_budget_stop_during_the_run_keeps_results(db, fake, no_embeddings, no_estimate):
    synced(db)
    result = run(db, "BROKEN_REFERENCE", budget_limit=0.0005)
    assert result.status is AnalysisStatus.STOPPED_BUDGET
    assert "per-run limit" in result.error_message
    assert 1 <= len(fake.chats) < 3 * result.stats["reference_candidates"]
    assert count(db, LegalIssue) == result.stats["reference_candidates"]
    # issues not reviewed because of the stop wait for a human
    assert IssueStatus.NEEDS_HUMAN_REVIEW in {
        i.status for i in db.execute(select(LegalIssue)).scalars()
    }


def test_api_refuses_analysis_above_remaining_budget(logged_in, db, fake):
    synced(db)
    estimate = logged_in.get("/api/v1/analyses/estimate?analysis_type=PHASE_A").json()
    assert estimate["ai_configured"] is True and estimate["estimated_cost_usd"] > 0
    db.add(
        AICall(
            kind="CHAT",
            node_name="manual",
            provider="deepseek",
            model="deepseek-flash",
            input_hash="x" * 64,
            status="OK",
            cost_usd=9.999,
            created_at=datetime.now(UTC),
        )
    )
    db.commit()
    response = logged_in.post("/api/v1/analyses", json={"analysis_type": "PHASE_A"})
    assert response.status_code == 409
    body = response.json()["error"]
    assert body["code"] == "BUDGET_EXCEEDED"
    assert body["details"]["estimated_cost_usd"] > body["details"]["month_remaining_usd"]
    budget = logged_in.get("/api/v1/budget").json()
    assert budget["spent_usd"] == pytest.approx(9.999)
    assert budget["chat_model"] == "deepseek-flash" and budget["ai_configured"] is True


def test_invalid_answer_is_retried_once_then_a_node_error(db, fake):
    synced(db)
    fake.handlers["assess_reference"] = lambda s, u: "to nie jest JSON"
    result = run(db, "BROKEN_REFERENCE")
    assert result.status is AnalysisStatus.SUCCEEDED
    n = result.stats["reference_candidates"]
    assert fake.count("assess_reference") == 2 * n  # one retry each
    assert count(db, AICall, AICall.status == "INVALID") == 2 * n
    assert {e["node"] for e in result.stats["errors"]} == {"assess_reference"}
    # candidates continue without an assessment and are still reviewed
    assert fake.count("legal_review") == n


def test_confirmed_without_verified_quote_is_downgraded(db, fake):
    synced(db)

    def confirmed_bad_quote(system, user):
        answer = fake_review(system, user)
        answer["outcome"] = "CONFIRMED"
        answer["cited_evidence"][0]["quoted_text"] = "tekst, którego nie ma w przepisie"
        return answer

    from tests.fake_ai import legal_review as fake_review

    fake.handlers["legal_review"] = confirmed_bad_quote
    run(db, "BROKEN_REFERENCE")
    reviews = (
        db.execute(select(LegalIssueReview).where(LegalIssueReview.review_type == "LEGAL_REVIEW"))
        .scalars()
        .all()
    )
    assert reviews and all(r.conclusion == "NEEDS_HUMAN_REVIEW" for r in reviews)
    assert all("CONFIRMED" in r.details["note"] for r in reviews)
    statuses = {i.status for i in db.execute(select(LegalIssue)).scalars()}
    assert statuses == {IssueStatus.NEEDS_HUMAN_REVIEW}


def test_not_broken_assessment_rejects_the_candidate(db, fake):
    synced(db)

    def not_broken(system, user):
        from tests.fake_ai import assess_reference

        return {**assess_reference(system, user), "verdict": "NOT_BROKEN"}

    fake.handlers["assess_reference"] = not_broken
    run(db, "BROKEN_REFERENCE")
    assert fake.count("legal_review") == 0
    statuses = {i.status for i in db.execute(select(LegalIssue)).scalars()}
    assert statuses == {IssueStatus.REJECTED}


def test_definition_analysis_on_six_acts(db, fake):
    synced(db, ALL_PHASE_A)
    result = run(db, "DEFINITION_INCONSISTENCY")
    assert result.status is AnalysisStatus.SUCCEEDED, result.error_message
    per_act = result.stats["definitions"]
    assert len(per_act) == 6 and per_act["DU/2003/717"] >= 35
    assert count(db, LegalDefinition) == sum(per_act.values())
    pairs = db.execute(
        select(AnalysisArtifact.output_json).where(
            AnalysisArtifact.node_name == "select_definition_pairs"
        )
    ).scalar_one()
    by_ids = {(p["a"], p["b"]) for p in pairs}
    # "działka budowlana" in gospodarka nieruchomościami and planowanie przestrzenne
    assert ("DU/1997/741:art-4:pkt-3a", "DU/2003/717:art-2:pkt-12") in by_ids
    # identical definitions after normalisation are never sent to the model
    sent = [u for k, u in fake.chats if k == "analyze_definition"]
    assert len(sent) == len(pairs)
    issues = (
        db.execute(select(LegalIssue).where(LegalIssue.issue_type == "DEFINITION_INCONSISTENCY"))
        .scalars()
        .all()
    )
    assert len(issues) == len(pairs)
    issue = next(i for i in issues if i.details["source_logical_id"] == "DU/1997/741:art-4:pkt-3a")
    assert issue.details["scope_comparison"]["overlap"] == "PARTIALLY_OVERLAPPING"
    assert {e.role for e in issue.evidence} == {"SOURCE", "COMPARED"}


def test_definition_quote_not_found_rejects_candidate(db, fake):
    synced(db, ALL_PHASE_A)

    def bad_quote(system, user):
        from tests.fake_ai import analyze_definition

        answer = analyze_definition(system, user)
        answer["quotes"] = [
            {
                "logical_provision_id": "DU/2003/717:art-2:pkt-12",
                "quoted_text": "zmyślony fragment definicji",
                "role": "COMPARED",
            }
        ]
        return answer

    fake.handlers["analyze_definition"] = bad_quote
    run(db, "DEFINITION_INCONSISTENCY")
    assert count(db, LegalIssue) == 0


def test_definition_branch_error_keeps_reference_results(db, fake, monkeypatch):
    synced(db)

    def broken(*args, **kwargs):
        raise RuntimeError("definitions exploded")

    monkeypatch.setattr(phase_a, "extract_definitions", broken)
    result = run(db, "PHASE_A")
    assert result.status is AnalysisStatus.SUCCEEDED
    assert "definitions exploded" in result.error_message
    assert count(db, LegalIssue, LegalIssue.issue_type == "BROKEN_REFERENCE") >= 1


def test_model_without_price_fails_with_clear_message(db, fake, monkeypatch):
    monkeypatch.setenv("AI_MODEL", "deepseek-unknown")
    get_settings.cache_clear()
    synced(db)
    with pytest.raises(Exception, match="no price for deepseek/deepseek-unknown"):
        run(db, "BROKEN_REFERENCE")


def test_retry_of_a_stopped_run_reuses_paid_results(db, fake, no_embeddings, no_estimate):
    synced(db)
    stopped = run(db, "BROKEN_REFERENCE", budget_limit=0.0005)
    assert stopped.status is AnalysisStatus.STOPPED_BUDGET
    paid_calls = count(db, AICall, AICall.kind == "CHAT", AICall.cached.is_(False))
    stopped.budget_limit_usd = None
    db.commit()
    again = execute_run(db, stopped, get_app_config())
    assert again.status is AnalysisStatus.SUCCEEDED, again.error_message
    # calls paid before the stop come from the cache
    assert count(db, AICall, AICall.cached.is_(True), AICall.analysis_run_id == again.id) >= 1
    assert count(db, AICall, AICall.kind == "CHAT", AICall.cached.is_(False)) > paid_calls


def test_golden_evaluation_of_a_full_run(db, fake):
    """A-10: every golden case refers to provisions of the corpus; evaluation reads the run."""
    from app.services import evaluation

    synced(db, ALL_PHASE_A)
    result = run(db, "PHASE_A")
    assert result.status is AnalysisStatus.SUCCEEDED, result.error_message
    issues = evaluation.load_run_issues(db, result.id)
    report = evaluation.evaluate(evaluation.load_golden(), issues, evaluation.run_summary(result))
    by_id = {c.id: c for c in report.cases}
    # rule-detected broken reference and the known definition pair reach the model
    assert by_id["GD-0001"].predicted != "NOT_FOUND"
    assert by_id["GD-0015"].predicted != "NOT_FOUND"
    # correct references are never candidates
    assert all(by_id[f"GD-{n:04d}"].predicted == "NOT_FOUND" for n in range(7, 15))
    assert report.golden["cases"] == len(report.cases)
    assert report.run["id"] == str(result.id)
