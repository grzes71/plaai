"""Cost estimate of an analysis run (A-01, A-02).

Calls per candidate: one assessment (assess_reference or analyze_definition), one Legal Review
and one Priority Scoring. Average tokens per call come from the ai_call history of the node,
or from config/analysis.yaml `estimates.tokens` while there is no history. Embeddings: corpus
provisions without an embedding for the current model, tokens estimated from text length.
Before a run (API) the estimate is an upper bound: it does not know which inputs are cached.
"""

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.app_config import AppConfig
from app.core.config import AIEndpoint, Settings
from app.models.ai import AICall
from app.models.legal import LegalActVersion, LegalDefinition, LegalReference, ResolutionStatus
from app.services.ai import AIConfigError, cost_usd, price_for

CHAT_NODES = ("assess_reference", "analyze_definition", "legal_review", "priority_scoring")


@dataclass
class RunEstimate:
    total_usd: float = 0.0
    breakdown: dict[str, dict[str, Any]] = field(default_factory=dict)
    reference_candidates: int = 0
    definition_pairs: int = 0
    ai_configured: bool = False
    error: str | None = None

    def add(
        self,
        name: str,
        calls: int,
        endpoint: AIEndpoint,
        tokens: tuple[float, float],
        config: AppConfig,
    ) -> None:
        price = price_for(endpoint, config)
        cost = calls * cost_usd(price, int(tokens[0]), int(tokens[1]))
        part = self.breakdown.setdefault(
            name, {"calls": 0, "cost_usd": 0.0, "model": endpoint.price_key}
        )
        part["calls"] += calls
        part["cost_usd"] = round(part["cost_usd"] + cost, 6)
        part["avg_tokens"] = {"input": int(tokens[0]), "output": int(tokens[1])}
        self.total_usd += cost

    def as_json(self) -> dict[str, Any]:
        return {
            "total_usd": round(self.total_usd, 6),
            "breakdown": self.breakdown,
            "reference_candidates": self.reference_candidates,
            "definition_pairs": self.definition_pairs,
            "ai_configured": self.ai_configured,
            "error": self.error,
        }


def average_tokens(session: Session, node_name: str, config: AppConfig) -> tuple[float, float]:
    row = session.execute(
        select(func.avg(AICall.input_tokens), func.avg(AICall.output_tokens)).where(
            AICall.node_name == node_name,
            AICall.kind == "CHAT",
            AICall.cached.is_(False),
            AICall.status == "OK",
        )
    ).first()
    if row and row[0] is not None:
        return float(row[0]), float(row[1] or 0)
    default = config.analysis.estimates.tokens.get(node_name)
    return (float(default.input), float(default.output)) if default else (3000.0, 800.0)


def expected_reference_candidates(session: Session, config: AppConfig) -> int:
    total_refs = session.execute(select(func.count()).select_from(LegalReference)).scalar_one()
    if not total_refs:
        return config.analysis.estimates.default_reference_candidates
    return int(
        session.execute(
            select(func.count())
            .select_from(LegalReference)
            .where(
                LegalReference.resolution_status.in_(
                    [ResolutionStatus.TARGET_MISSING, ResolutionStatus.TARGET_REPEALED]
                )
            )
        ).scalar_one()
    )


def expected_definition_pairs(session: Session, config: AppConfig) -> int:
    cap = config.analysis.definitions.max_pairs
    if not session.execute(select(func.count()).select_from(LegalDefinition)).scalar_one():
        return min(cap, config.analysis.estimates.default_definition_pairs)
    same_lemma = session.execute(
        text(
            "SELECT count(*) FROM legal_definition a JOIN legal_definition b "
            "ON a.term_lemma = b.term_lemma AND a.id < b.id AND a.scope_act_id <> b.scope_act_id "
            "AND a.normalized_definition <> b.normalized_definition"
        )
    ).scalar_one()
    # pairs found by term embeddings are not known before the run: keep a margin
    return min(cap, int(same_lemma * 1.5) + 5)


def embedding_tokens(session: Session, config: AppConfig, model_key: str) -> int:
    chars = session.execute(
        text(
            "SELECT coalesce(sum(least(length(p.original_text), 8000)), 0) "
            "FROM legal_provision p JOIN legal_act_version v ON v.id = p.legal_act_version_id "
            "WHERE v.is_current AND NOT p.is_repealed AND p.provision_type NOT IN "
            "('ACT','BOOK','PART','TITLE','DIVISION','CHAPTER','SUBCHAPTER') "
            "AND NOT EXISTS (SELECT 1 FROM text_embedding e WHERE e.model_key = :mk "
            "AND e.content_hash = p.content_hash)"
        ),
        {"mk": model_key},
    ).scalar_one()
    return int(chars / config.analysis.estimates.chars_per_token)


def estimate_cost(
    session: Session,
    config: AppConfig,
    settings: Settings,
    *,
    reference_candidates: int | None = None,
    definition_pairs: int | None = None,
    analysis_type: str = "PHASE_A",
    include_embeddings: bool = True,
) -> RunEstimate:
    est = RunEstimate()
    chat, reviewer, embedding = (
        settings.chat_model,
        settings.reviewer_model,
        settings.embedding_model,
    )
    if not chat.is_configured:
        return est  # rules only: no cost
    est.ai_configured = True
    refs = defs = 0
    if analysis_type in ("PHASE_A", "BROKEN_REFERENCE"):
        refs = (
            expected_reference_candidates(session, config)
            if reference_candidates is None
            else reference_candidates
        )
    if analysis_type in ("PHASE_A", "DEFINITION_INCONSISTENCY"):
        defs = (
            expected_definition_pairs(session, config)
            if definition_pairs is None
            else definition_pairs
        )
    est.reference_candidates, est.definition_pairs = refs, defs
    try:
        tokens = {n: average_tokens(session, n, config) for n in CHAT_NODES}
        est.add("assess_reference", refs, chat, tokens["assess_reference"], config)
        est.add("analyze_definition", defs, chat, tokens["analyze_definition"], config)
        # upper bound: every candidate reaches the Reviewer and the Scoring Agent
        est.add("legal_review", refs + defs, reviewer, tokens["legal_review"], config)
        est.add("priority_scoring", refs + defs, chat, tokens["priority_scoring"], config)
        if include_embeddings and embedding.is_configured:
            n = embedding_tokens(session, config, embedding.price_key)
            est.add("embed_corpus", 1 if n else 0, embedding, (n, 0), config)
    except AIConfigError as exc:
        est.error = str(exc)
    return est


def has_current_versions(session: Session) -> bool:
    return bool(
        session.execute(
            select(func.count()).select_from(LegalActVersion).where(LegalActVersion.is_current)
        ).scalar_one()
    )
