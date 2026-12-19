"""Phase A analysis workflow (docs/AGENT_DESIGN.md, "Workflow"), M3.

Nodes, in order:

    load_snapshot -> embed_corpus -> reference branch (select -> assess)
                                  -> definition branch (extract -> embed_terms -> select -> assess)
    -> merge -> evidence_validation -> deduplicate -> legal_review -> priority_scoring
    -> score_and_classify + persist

The two analysis branches are independent: an error in one is recorded and the other keeps
its results. Every node stores an AnalysisArtifact with its output and the node's duration and
token usage go to `run.stats["nodes"]`. Without an AI provider in .env the workflow runs the
deterministic rules only (M2 behaviour): no model is called and nothing is spent.

The workflow is plain Python rather than LangGraph (ADR-0009): it runs in one worker process
with one database session, and nodes have the same contract (input, output, artifact).
"""

import hashlib
import json
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import delete, insert, select
from sqlalchemy import text as sql
from sqlalchemy.orm import Session

from app.agents.prompts import Prompt, load_prompt
from app.agents.schemas import (
    DefinitionAssessment,
    IssueCandidate,
    ProvisionRef,
    Quote,
    ReferenceAssessment,
    ReviewResult,
    ScoringResult,
)
from app.core.app_config import AppConfig
from app.core.config import AIEndpoint, Settings
from app.core.logging import get_logger
from app.integrations.ai.client import AIBackend
from app.models.issues import (
    AnalysisArtifact,
    AnalysisRun,
    ChangedBy,
    IssueStatus,
    IssueStatusHistory,
    LegalIssue,
    LegalIssueAct,
    LegalIssueEvidence,
    LegalIssueReview,
    LegalIssueRun,
    QuoteStatus,
)
from app.models.legal import (
    LegalAct,
    LegalActVersion,
    LegalDefinition,
    LegalProvision,
    LegalReference,
    ParseQuality,
    ResolutionStatus,
)
from app.services import analysis as rules
from app.services.ai import AIConfigError, AIService, NodeError, price_for
from app.services.budget import BudgetGuard, BudgetStop
from app.services.definitions import ProvisionNode, extract_definitions, similar_lemmas
from app.services.estimate import RunEstimate, estimate_cost
from app.services.references import resolve_unit
from app.services.scoring import (
    SUBSCORES,
    ConfidenceInputs,
    confidence_score,
    priority_class,
    priority_score,
)
from app.services.search import (
    embeddable,
    ensure_vector_index,
    hybrid_search,
    query_hash,
    similar_term_pairs,
    term_hash,
)

log = get_logger("workflow")

WORKFLOW_VERSION = "phase-a-1"
BROKEN_REFERENCE = "BROKEN_REFERENCE"
DEFINITION_INCONSISTENCY = "DEFINITION_INCONSISTENCY"
PHASE_A = "PHASE_A"
ANALYSIS_TYPES = (PHASE_A, BROKEN_REFERENCE, DEFINITION_INCONSISTENCY)
RULES = {
    ResolutionStatus.TARGET_MISSING: (1, "jednostka docelowa nie istnieje w analizowanej wersji"),
    ResolutionStatus.TARGET_REPEALED: (2, "jednostka docelowa jest uchylona"),
}
PARTIAL_NOTE = (
    "Uwaga: analizowany tekst jednolity może nie uwzględniać nowelizacji po jego ogłoszeniu "
    "(analiza częściowa, ADR-0003)."
)


# --- data passed between nodes ---------------------------------------------------------------


@dataclass
class Snapshot:
    acts: list[LegalAct]
    versions: dict[str, LegalActVersion | None]
    provisions: dict[str, dict[str, LegalProvision]]  # eli -> logical id -> provision
    by_id: dict[uuid.UUID, LegalProvision]
    children: dict[uuid.UUID, list[LegalProvision]]
    partial_by_eli: dict[str, bool]

    @property
    def acts_by_eli(self) -> dict[str, LegalAct]:
        return {a.eli_identifier: a for a in self.acts}

    @property
    def version_ids(self) -> list[uuid.UUID]:
        return [v.id for v in self.versions.values() if v is not None]

    def eli_of(self, logical_id: str) -> str:
        return logical_id.split(":", 1)[0]

    def find(self, logical_id: str) -> LegalProvision | None:
        return self.provisions.get(self.eli_of(logical_id), {}).get(logical_id)

    def version_of(self, provision: LegalProvision) -> LegalActVersion | None:
        for version in self.versions.values():
            if version is not None and version.id == provision.legal_act_version_id:
                return version
        return None

    def act_of(self, provision: LegalProvision) -> LegalAct | None:
        version = self.version_of(provision)
        return next((a for a in self.acts if version and a.id == version.legal_act_id), None)


@dataclass
class EvidenceDraft:
    provision: LegalProvision
    version: LegalActVersion
    role: str
    evidence_type: str
    quote: str
    explanation: str

    @property
    def status(self) -> QuoteStatus:
        return rules.verify_quote(self.quote, self.provision.original_text)


@dataclass
class WorkItem:
    candidate: IssueCandidate
    fingerprint: str
    evidence: list[EvidenceDraft]
    acts: set[uuid.UUID]
    partial: bool
    degraded: bool
    rule_based: bool
    artifact_id: uuid.UUID | None = None
    assessment: dict[str, Any] | None = None
    assessment_prompt: str | None = None
    rejected_reason: str | None = None  # assessment found no problem
    review: ReviewResult | None = None
    review_note: str | None = None
    scores: ScoringResult | None = None
    prepared: dict[str, str] | None = None  # variables of the assessment prompt


@dataclass
class Context:
    session: Session
    config: AppConfig
    settings: Settings
    run: AnalysisRun
    legal_as_of: date
    ai: AIService | None
    stats: dict[str, Any] = field(default_factory=dict)
    stopped: str | None = None  # budget stop reason
    snapshot: Snapshot | None = None

    @property
    def snap(self) -> Snapshot:
        assert self.snapshot is not None
        return self.snapshot

    @property
    def embeddings(self) -> AIEndpoint | None:
        endpoint = self.settings.embedding_model
        return endpoint if self.ai is not None and endpoint.is_configured else None

    def prompt(self, name: str) -> Prompt:
        return load_prompt(getattr(self.config.analysis.prompts, name))


# --- helpers -----------------------------------------------------------------------------------


@contextmanager
def node(ctx: Context, name: str) -> Iterator[dict[str, Any]]:
    """Time a node and store its counters in run.stats["nodes"][name]."""
    info: dict[str, Any] = {}
    started = time.monotonic()
    try:
        yield info
    finally:
        info["duration_ms"] = int((time.monotonic() - started) * 1000)
        if ctx.ai is not None and name in ctx.ai.usage:
            info["ai"] = ctx.ai.usage[name].as_json()
        ctx.stats.setdefault("nodes", {})[name] = info


def artifact(
    ctx: Context, node_name: str, artifact_type: str, output: Any, input_hash: str | None = None
) -> AnalysisArtifact:
    item = AnalysisArtifact(
        analysis_run_id=ctx.run.id,
        node_name=node_name,
        artifact_type=artifact_type,
        input_hash=input_hash,
        output_json=output,
    )
    ctx.session.add(item)
    ctx.session.flush()
    return item


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def describe_provision(ctx: Context, p: LegalProvision) -> str:
    act = ctx.snap.act_of(p)
    name = (act.short_title or act.title) if act else ""
    text = clip(p.original_text, ctx.config.analysis.search.max_provision_chars)
    return f"[{p.logical_provision_id}] ({name}) {text}"


def ancestors_text(ctx: Context, p: LegalProvision) -> str:
    chain: list[str] = []
    current = ctx.snap.by_id.get(p.parent_id) if p.parent_id else None
    while current is not None and current.provision_type != "ACT":
        chain.append(f"[{current.logical_provision_id}] {clip(current.original_text, 600)}")
        current = ctx.snap.by_id.get(current.parent_id) if current.parent_id else None
    return "\n".join(reversed(chain)) or "(brak)"


def query_vector(ctx: Context, query: str, node_name: str) -> list[float] | None:
    endpoint = ctx.embeddings
    if endpoint is None or ctx.ai is None:
        return None
    digest = query_hash(query)
    return ctx.ai.embed(f"{node_name}_query", endpoint, {digest: query}).get(digest)


def related(
    ctx: Context,
    query: str,
    node_name: str,
    exclude: set[uuid.UUID],
    version_ids: list[uuid.UUID] | None = None,
) -> str:
    limit = ctx.config.analysis.search.context_provisions
    endpoint = ctx.embeddings
    hits = hybrid_search(
        ctx.session,
        query,
        version_ids or ctx.snap.version_ids,
        limit=limit,
        query_vector=query_vector(ctx, query, node_name),
        model_key=endpoint.price_key if endpoint else None,
        exclude=exclude,
    )
    lines = [describe_provision(ctx, ctx.snap.by_id[h.provision_id]) for h in hits]
    return "\n\n".join(lines) or "(brak)"


def verify_quotes(ctx: Context, quotes: list[Quote]) -> tuple[list[Quote], list[Quote]]:
    """Split model quotes into verified ones and ones not found in the snapshot texts."""
    ok, bad = [], []
    for q in quotes:
        p = ctx.snap.find(q.logical_provision_id)
        if p is not None and rules.verify_quote(q.quoted_text, p.original_text) is (
            QuoteStatus.VERIFIED
        ):
            ok.append(q)
        else:
            bad.append(q)
    return ok, bad


def draft_from_quote(ctx: Context, q: Quote, evidence_type: str) -> EvidenceDraft | None:
    p = ctx.snap.find(q.logical_provision_id)
    version = ctx.snap.version_of(p) if p else None
    if p is None or version is None:
        return None
    return EvidenceDraft(p, version, q.role, evidence_type, q.quoted_text, q.explanation or "")


def call_model(
    ctx: Context,
    node_name: str,
    endpoint: AIEndpoint,
    prompt: Prompt,
    variables: dict[str, str],
    schema: type[Any],
) -> Any:
    """chat_json, translating a budget stop into ctx.stopped. Returns None when stopped."""
    assert ctx.ai is not None
    if ctx.stopped:
        return None
    try:
        return ctx.ai.chat_json(node_name, endpoint, prompt, variables, schema)
    except BudgetStop as exc:
        ctx.stopped = str(exc)
        return None


def record_error(ctx: Context, node_name: str, exc: Exception) -> None:
    ctx.stats.setdefault("errors", []).append({"node": node_name, "error": str(exc)[:1000]})
    log.warning("workflow.node_error", node=node_name, error=str(exc))


# --- load snapshot ---------------------------------------------------------------------------


def load_snapshot(ctx: Context) -> None:
    with node(ctx, "load_snapshot") as info:
        session = ctx.session
        acts = list(session.execute(select(LegalAct).order_by(LegalAct.eli_identifier)).scalars())
        versions = {a.eli_identifier: rules.analysed_version(session, a) for a in acts}
        provisions: dict[str, dict[str, LegalProvision]] = {}
        by_id: dict[uuid.UUID, LegalProvision] = {}
        children: dict[uuid.UUID, list[LegalProvision]] = {}
        for eli, version in versions.items():
            if version is None:
                continue
            found = session.execute(
                select(LegalProvision)
                .where(LegalProvision.legal_act_version_id == version.id)
                .order_by(LegalProvision.ordinal)
            ).scalars()
            units: dict[str, LegalProvision] = {}
            for p in found:
                units[p.logical_provision_id] = p
                by_id[p.id] = p
                if p.parent_id:
                    children.setdefault(p.parent_id, []).append(p)
            provisions[eli] = units
        partial = {
            a.eli_identifier: bool(
                (a.source_metadata or {}).get("version_selection", {}).get("partial")
            )
            for a in acts
        }
        ctx.snapshot = Snapshot(acts, versions, provisions, by_id, children, partial)
        info.update(
            acts=len(acts),
            versions={e: (v.source_eli if v else None) for e, v in versions.items()},
            provisions=len(by_id),
        )


def embed_corpus(ctx: Context) -> None:
    endpoint = ctx.embeddings
    if endpoint is None or ctx.ai is None:
        return
    with node(ctx, "embed_corpus") as info:
        texts = {
            p.content_hash: p.original_text[:8000] for p in ctx.snap.by_id.values() if embeddable(p)
        }
        try:
            vectors = ctx.ai.embed("embed_corpus", endpoint, texts)
        except BudgetStop as exc:
            ctx.stopped = str(exc)
            return
        dims = {len(v) for v in vectors.values()}
        with ctx.ai.ledger() as own:  # DDL in its own transaction: no lock held by the run
            for dim in dims:
                ensure_vector_index(own, dim)
            own.commit()
        with ctx.ai.ledger() as own:
            # fresh statistics, or the search join plans for an empty table (seconds per query)
            own.execute(sql("ANALYZE text_embedding"))
            own.execute(sql("ANALYZE legal_provision"))
            own.commit()
        info.update(texts=len(texts), dims=sorted(dims))
        ctx.run.parameters = {**(ctx.run.parameters or {}), "embedding_model": endpoint.price_key}


# --- reference branch (A-03) ----------------------------------------------------------------


def select_references(ctx: Context) -> list[WorkItem]:
    """Deterministic rules 1–2 (D-07): resolve references, store them, pick candidates."""
    snap = ctx.snap
    with node(ctx, "reference_rules") as info:
        repealed_maps = {
            eli: {lid: p.is_repealed for lid, p in units.items()}
            for eli, units in snap.provisions.items()
        }
        corpus = rules.corpus_refs(snap.acts, ctx.config)
        counts: dict[str, int] = {}
        candidates: list[rules.Candidate] = []
        for act in snap.acts:
            version = snap.versions[act.eli_identifier]
            if version is None:
                ctx.stats.setdefault("skipped_acts", []).append(act.eli_identifier)
                continue
            units = snap.provisions[act.eli_identifier]
            ctx.session.execute(
                delete(LegalReference).where(
                    LegalReference.source_provision_id.in_([p.id for p in units.values()])
                )
            )
            rows: list[dict[str, Any]] = []
            for unit in units.values():
                if unit.is_repealed or unit.provision_type in {"ACT", "ANNEX"}:
                    continue
                for item in resolve_unit(
                    unit.original_text,
                    unit.logical_provision_id,
                    act.eli_identifier,
                    corpus,
                    repealed_maps,
                ):
                    counts[item.status.value] = counts.get(item.status.value, 0) + 1
                    target = (
                        snap.provisions.get(item.target_eli or "", {}).get(item.target_logical_id)
                        if item.target_logical_id
                        else None
                    )
                    target_act = snap.acts_by_eli.get(item.target_eli or "")
                    rows.append(
                        {
                            "id": uuid.uuid4(),
                            "source_provision_id": unit.id,
                            "target_act_id": target_act.id if target_act else None,
                            "target_provision_id": target.id if target else None,
                            "target_logical_id": item.target_logical_id,
                            "reference_text": item.reference.text,
                            "reference_type": item.reference_type,
                            "resolution_status": item.status,
                            "start_offset": unit.start_offset + item.reference.start,
                            "end_offset": unit.start_offset + item.reference.end,
                            "valid_from": version.valid_from,
                        }
                    )
                    if item.status in RULES:
                        target_eli = item.target_eli or act.eli_identifier
                        candidates.append(
                            rules.Candidate(
                                source=unit,
                                version=version,
                                act=act,
                                resolved=item,
                                target=target,
                                target_version=snap.versions.get(target_eli),
                                partial=snap.partial_by_eli[act.eli_identifier]
                                or snap.partial_by_eli.get(target_eli, False),
                            )
                        )
            if rows:
                ctx.session.execute(insert(LegalReference), rows)
        ctx.stats["references"] = counts
        saved = artifact(ctx, "reference_rules", "candidates", [c.as_json() for c in candidates])
        info.update(candidates=len(candidates))
        ctx.stats["reference_candidates"] = len(candidates)
    return [_reference_item(c, saved.id) for c in candidates]


def _reference_item(c: rules.Candidate, artifact_id: uuid.UUID) -> WorkItem:
    title, description = rules.describe(c)
    rule_no, _ = RULES[c.resolved.status]
    evidence = [
        EvidenceDraft(e_prov, e_ver, role, etype, quote, expl)
        for e_prov, e_ver, role, etype, quote, expl in rules.evidence_parts(c)
    ]
    degraded = c.version.parse_quality is ParseQuality.DEGRADED or (
        c.target_version is not None and c.target_version.parse_quality is ParseQuality.DEGRADED
    )
    acts = {c.act.id}
    if c.target_version is not None:
        acts.add(c.target_version.legal_act_id)
    candidate = IssueCandidate(
        issue_type=BROKEN_REFERENCE,
        title=title,
        summary=description,
        provisions=[
            ProvisionRef(
                logical_provision_id=e.provision.logical_provision_id,
                legal_act_version_id=str(e.version.id),
                quoted_text=e.quote,
                role=e.role,  # type: ignore[arg-type]
            )
            for e in evidence
        ],
        details={
            "reference_text": c.resolved.reference.text,
            "resolution_status": c.resolved.status.value,
            "source_logical_id": c.source.logical_provision_id,
            "target_logical_id": c.target_id,
            "target_eli": c.resolved.target_eli,
            "target_description": _target_description(c),
            "detection_rule": rule_no,
            "note": c.resolved.note,
            "parse_degraded": degraded,
        },
    )
    return WorkItem(
        candidate=candidate,
        fingerprint=rules.fingerprint(
            BROKEN_REFERENCE, [c.source.logical_provision_id, c.target_id]
        ),
        evidence=evidence,
        acts=acts,
        partial=c.partial,
        degraded=degraded,
        rule_based=True,
        artifact_id=artifact_id,
    )


def _target_description(c: rules.Candidate) -> str:
    target = c.target_id.split(":", 1)[1] if ":" in c.target_id else c.target_id
    act = c.resolved.target_eli or c.act.eli_identifier
    return f"jednostka {target} aktu {act}"


def _missing_target_text(ctx: Context, target_id: str) -> str:
    """Nearest existing ancestor of a missing unit, and its sub-units."""
    parts = target_id.split(":")
    while len(parts) > 1:
        parts = parts[:-1]
        found = ctx.snap.find(":".join(parts))
        if found is not None:
            kids = [
                k.logical_provision_id.split(":")[-1] for k in ctx.snap.children.get(found.id, [])
            ]
            return (
                f"Jednostka {target_id} nie istnieje. Najbliższa istniejąca jednostka nadrzędna:\n"
                f"{describe_provision(ctx, found)}\n"
                f"Jej jednostki podrzędne: {', '.join(kids) or '(brak)'}"
            )
    return f"Jednostka {target_id} nie istnieje, a aktu docelowego nie ma w analizowanym korpusie."


def prepare_reference(ctx: Context, item: WorkItem) -> dict[str, str]:
    d = item.candidate.details
    source = item.evidence[0].provision
    target_id = d["target_logical_id"]
    target = ctx.snap.find(target_id) if target_id else None
    rule_no = d["detection_rule"]
    query = f"{d['reference_text']} {source.original_text[:400]}"
    versions = [item.evidence[0].version.id] + [
        v.id
        for e, v in ctx.snap.versions.items()
        if v is not None
        and e == (d.get("target_eli") or "")
        and v.id != item.evidence[0].version.id
    ]
    return {
        "legal_as_of": ctx.legal_as_of.isoformat(),
        "partial_note": PARTIAL_NOTE if item.partial else "",
        "detection_rule": str(rule_no),
        "rule_description": next(desc for n, desc in RULES.values() if n == rule_no),
        "reference_text": d["reference_text"],
        "target_description": d["target_description"],
        "source_id": source.logical_provision_id,
        "source_text": source.original_text,
        "source_context": ancestors_text(ctx, source),
        "target_text": describe_provision(ctx, target)
        if target is not None
        else _missing_target_text(ctx, target_id),
        "related_provisions": related(ctx, query, "assess_reference", {source.id}, versions),
    }


def assess_references(ctx: Context, items: list[WorkItem]) -> list[WorkItem]:
    if ctx.ai is None:
        return items
    prompt = ctx.prompt("assess_reference")
    endpoint = ctx.settings.chat_model
    kept: list[WorkItem] = []
    with node(ctx, "assess_reference") as info:
        outputs: list[dict[str, Any]] = []
        for item in items:
            if item.prepared is None:
                kept.append(item)
                continue
            try:
                result: ReferenceAssessment | None = call_model(
                    ctx, "assess_reference", endpoint, prompt, item.prepared, ReferenceAssessment
                )
            except NodeError as exc:
                record_error(ctx, "assess_reference", exc)
                kept.append(item)  # stays a rule-based candidate without assessment
                continue
            if result is None:  # budget stop
                kept.append(item)
                continue
            ok, bad = verify_quotes(ctx, result.explained_by)
            outputs.append({"fingerprint": item.fingerprint, **result.model_dump(mode="json")})
            if bad:
                outputs[-1]["rejected"] = "QUOTE_NOT_FOUND"
                continue
            item.assessment = result.model_dump(mode="json")
            item.assessment_prompt = prompt.version
            c = item.candidate
            c.details["rule_description"] = c.summary
            c.summary = result.summary
            c.reasoning = result.reasoning
            c.counter_arguments = result.counter_arguments
            c.potential_consequence = result.potential_consequence
            c.self_assessed_confidence = result.self_assessed_confidence
            c.details["assessment_verdict"] = result.verdict
            for q in ok:
                draft = draft_from_quote(ctx, q, "TRANSITIONAL_PROVISION")
                if draft is not None:
                    item.evidence.append(draft)
            if result.verdict == "NOT_BROKEN":
                item.rejected_reason = result.reasoning
            kept.append(item)
        artifact(ctx, "assess_reference", "assessments", outputs)
        info.update(assessed=len(outputs), kept=len(kept))
    return kept


# --- definition branch (A-04, A-06) -----------------------------------------------------------


@dataclass
class DefinitionPair:
    a: LegalDefinition
    b: LegalDefinition
    reason: str
    similarity: float | None = None
    prepared: dict[str, str] | None = None


def extract_corpus_definitions(ctx: Context) -> list[LegalDefinition]:
    snap = ctx.snap
    out: list[LegalDefinition] = []
    with node(ctx, "extract_definitions") as info:
        per_act: dict[str, int] = {}
        for act in snap.acts:
            version = snap.versions[act.eli_identifier]
            if version is None:
                continue
            units = list(snap.provisions[act.eli_identifier].values())
            nodes = [
                ProvisionNode(
                    key=str(p.id),
                    logical_provision_id=p.logical_provision_id,
                    provision_type=p.provision_type,
                    original_text=p.original_text,
                    is_repealed=p.is_repealed,
                    parent=str(p.parent_id) if p.parent_id else None,
                )
                for p in units
            ]
            found = extract_definitions(nodes)
            ctx.session.execute(
                delete(LegalDefinition).where(LegalDefinition.legal_act_version_id == version.id)
            )
            for d in found:
                row = LegalDefinition(
                    legal_act_version_id=version.id,
                    source_provision_id=uuid.UUID(d.provision_key),
                    logical_provision_id=d.logical_provision_id,
                    defined_term=d.defined_term,
                    term_lemma=d.term_lemma,
                    definition_text=d.definition_text,
                    normalized_definition=d.normalized_definition,
                    content_hash=d.content_hash,
                    definition_kind=d.definition_kind,
                    scope_type=d.scope_type,
                    scope_description=d.scope_description,
                    scope_act_id=act.id,
                    scope_provision_ids=list(d.scope_provision_ids),
                    refers_to_other_act=d.refers_to_other_act,
                    valid_from=version.valid_from,
                )
                ctx.session.add(row)
                out.append(row)
            per_act[act.eli_identifier] = len(found)
        ctx.session.flush()
        info.update(definitions=per_act)
        ctx.stats["definitions"] = per_act
    return out


def select_definition_pairs(
    ctx: Context, definitions: list[LegalDefinition]
) -> list[DefinitionPair]:
    """Candidates: same lemma, near-identical multi-word lemma or similar term embeddings,
    from different acts; identical texts after normalisation are skipped (never sent to LLM)."""
    options = ctx.config.analysis.definitions
    act_of = {d.id: d.scope_act_id for d in definitions}
    pairs: dict[tuple[uuid.UUID, uuid.UUID], DefinitionPair] = {}
    identical = 0

    def add(a: LegalDefinition, b: LegalDefinition, reason: str, sim: float | None = None) -> None:
        nonlocal identical
        if act_of[a.id] == act_of[b.id]:
            return
        if a.normalized_definition == b.normalized_definition:
            identical += 1
            return
        key = tuple(sorted((a.id, b.id)))
        if key not in pairs:
            first, second = sorted((a, b), key=lambda d: d.logical_provision_id)
            pairs[key] = DefinitionPair(first, second, reason, sim)  # type: ignore[index]

    with node(ctx, "select_definition_pairs") as info:
        for i, a in enumerate(definitions):
            for b in definitions[i + 1 :]:
                if a.term_lemma == b.term_lemma:
                    add(a, b, f"ten sam termin (forma podstawowa: „{a.term_lemma}”)")
                elif similar_lemmas(a.term_lemma, b.term_lemma):
                    add(a, b, f"podobne terminy („{a.term_lemma}” i „{b.term_lemma}”)")
        endpoint = ctx.embeddings
        if endpoint is not None and ctx.ai is not None and not ctx.stopped:
            by_hash: dict[str, list[LegalDefinition]] = {}
            for d in definitions:
                by_hash.setdefault(term_hash(d.term_lemma), []).append(d)
            try:
                ctx.ai.embed(
                    "embed_terms", endpoint, {h: ds[0].term_lemma for h, ds in by_hash.items()}
                )
                similar = similar_term_pairs(
                    ctx.session,
                    list(by_hash),
                    endpoint.price_key,
                    options.term_similarity_threshold,
                )
            except BudgetStop as exc:
                ctx.stopped = str(exc)
                similar = []
            for ha, hb, sim in similar:
                for a in by_hash[ha]:
                    for b in by_hash[hb]:
                        add(a, b, f"podobne terminy (podobieństwo {sim:.2f})", sim)
        ordered = sorted(
            pairs.values(),
            key=lambda p: (
                p.similarity is not None,
                -(p.similarity or 0),
                p.a.logical_provision_id,
            ),
        )
        selected = ordered[: options.max_pairs]
        artifact(
            ctx,
            "select_definition_pairs",
            "candidates",
            [
                {"a": p.a.logical_provision_id, "b": p.b.logical_provision_id, "reason": p.reason}
                for p in selected
            ],
        )
        info.update(pairs=len(pairs), selected=len(selected), identical_skipped=identical)
        ctx.stats["definition_pairs"] = len(selected)
    return selected


def _scope_text(d: LegalDefinition) -> str:
    labels = {
        "ACT": "cała ustawa",
        "CHAPTER": "rozdział",
        "DIVISION": "dział",
        "SUBCHAPTER": "oddział",
        "PROVISIONS": "wskazane przepisy",
        "OTHER_ACTS": "przepisy odrębnych ustaw",
        "ACT_AND_OTHER_ACTS": "ustawa i przepisy odrębne",
        "UNKNOWN": "nieustalony",
    }
    text = f"{labels.get(d.scope_type, d.scope_type)} („{d.scope_description}”)"
    if d.scope_provision_ids:
        text += f", jednostki: {', '.join(d.scope_provision_ids[:20])}"
    return text


def prepare_definition(ctx: Context, pair: DefinitionPair) -> dict[str, str]:
    a_p, b_p = (
        ctx.snap.by_id[pair.a.source_provision_id],
        ctx.snap.by_id[pair.b.source_provision_id],
    )
    a_act, b_act = ctx.snap.act_of(a_p), ctx.snap.act_of(b_p)
    partial = any(ctx.snap.partial_by_eli.get(a.eli_identifier, False) for a in (a_act, b_act) if a)
    limit = ctx.config.analysis.search.max_provision_chars
    query = f"{pair.a.defined_term} {pair.b.defined_term}"
    return {
        "legal_as_of": ctx.legal_as_of.isoformat(),
        "partial_note": PARTIAL_NOTE if partial else "",
        "a_id": pair.a.logical_provision_id,
        "a_act": (a_act.short_title or a_act.title) if a_act else "",
        "a_term": pair.a.defined_term,
        "a_scope": _scope_text(pair.a),
        "a_text": clip(pair.a.definition_text, limit),
        "b_id": pair.b.logical_provision_id,
        "b_act": (b_act.short_title or b_act.title) if b_act else "",
        "b_term": pair.b.defined_term,
        "b_scope": _scope_text(pair.b),
        "b_text": clip(pair.b.definition_text, limit),
        "pair_reason": pair.reason,
        "related_provisions": related(ctx, query, "analyze_definition", {a_p.id, b_p.id}),
    }


def assess_definitions(ctx: Context, pairs: list[DefinitionPair]) -> list[WorkItem]:
    if ctx.ai is None:
        ctx.stats["definition_note"] = "provider AI nieskonfigurowany: pary bez oceny modelu"
        return []
    prompt = ctx.prompt("analyze_definition")
    endpoint = ctx.settings.chat_model
    items: list[WorkItem] = []
    with node(ctx, "analyze_definition") as info:
        saved = artifact(ctx, "analyze_definition", "assessments", [])
        outputs: list[dict[str, Any]] = []
        for pair in pairs:
            if pair.prepared is None:
                continue
            try:
                result: DefinitionAssessment | None = call_model(
                    ctx, "analyze_definition", endpoint, prompt, pair.prepared, DefinitionAssessment
                )
            except NodeError as exc:
                record_error(ctx, "analyze_definition", exc)
                continue
            if result is None:
                break
            out = {
                "a": pair.a.logical_provision_id,
                "b": pair.b.logical_provision_id,
                **result.model_dump(mode="json"),
            }
            outputs.append(out)
            if not result.inconsistent:
                continue
            ok, bad = verify_quotes(ctx, result.quotes)
            if bad:
                out["rejected"] = "QUOTE_NOT_FOUND"
                continue
            items.append(_definition_item(ctx, pair, result, ok, prompt.version, saved.id))
        saved.output_json = outputs
        info.update(assessed=len(outputs), inconsistent=len(items))
    return items


def _definition_item(
    ctx: Context,
    pair: DefinitionPair,
    result: DefinitionAssessment,
    quotes: list[Quote],
    prompt_version: str,
    artifact_id: uuid.UUID,
) -> WorkItem:
    evidence: list[EvidenceDraft] = []
    acts: set[uuid.UUID] = set()
    partial = degraded = False
    for role, d in (("SOURCE", pair.a), ("COMPARED", pair.b)):
        p = ctx.snap.by_id[d.source_provision_id]
        version = ctx.snap.version_of(p)
        assert version is not None
        acts.add(version.legal_act_id)
        act = ctx.snap.act_of(p)
        partial = partial or bool(act and ctx.snap.partial_by_eli.get(act.eli_identifier))
        degraded = degraded or version.parse_quality is ParseQuality.DEGRADED
        evidence.append(
            EvidenceDraft(
                p,
                version,
                role,
                "DEFINITION",
                p.original_text,
                f"Definicja terminu „{d.defined_term}” ({_scope_text(d)}).",
            )
        )
    candidate = IssueCandidate(
        issue_type=DEFINITION_INCONSISTENCY,
        title=result.title,
        summary=result.summary,
        provisions=[
            ProvisionRef(
                logical_provision_id=e.provision.logical_provision_id,
                legal_act_version_id=str(e.version.id),
                quoted_text=e.quote,
                role=e.role,  # type: ignore[arg-type]
            )
            for e in evidence
        ],
        reasoning=result.reasoning,
        counter_arguments=result.counter_arguments,
        potential_consequence=result.potential_consequence,
        self_assessed_confidence=result.self_assessed_confidence,
        details={
            "term": pair.a.defined_term,
            "compared_term": pair.b.defined_term,
            "term_lemma": pair.a.term_lemma,
            "pair_reason": pair.reason,
            "differences": result.differences,
            "scope_comparison": result.scope_comparison.model_dump(),
            "quotes": [q.model_dump() for q in quotes],
            "source_logical_id": pair.a.logical_provision_id,
            "compared_logical_id": pair.b.logical_provision_id,
            "parse_degraded": degraded,
        },
    )
    return WorkItem(
        candidate=candidate,
        fingerprint=rules.fingerprint(
            DEFINITION_INCONSISTENCY, [pair.a.logical_provision_id, pair.b.logical_provision_id]
        ),
        evidence=evidence,
        acts=acts,
        partial=partial,
        degraded=degraded,
        rule_based=False,
        artifact_id=artifact_id,
        assessment=result.model_dump(mode="json"),
        assessment_prompt=prompt_version,
    )


# --- merge, evidence validation, dedupe ------------------------------------------------------


def validate_and_dedupe(ctx: Context, items: list[WorkItem]) -> list[WorkItem]:
    with node(ctx, "evidence_validation") as info:
        valid, rejected = [], []
        for item in items:
            if all(e.status is QuoteStatus.VERIFIED for e in item.evidence):
                valid.append(item)
            else:
                rejected.append({"fingerprint": item.fingerprint, "reason": "QUOTE_NOT_FOUND"})
        artifact(ctx, "evidence_validation", "rejected", rejected)
        info.update(valid=len(valid), rejected=len(rejected))
    with node(ctx, "deduplicate") as info:
        seen: dict[str, WorkItem] = {}
        for item in valid:
            seen.setdefault(item.fingerprint, item)
        info.update(unique=len(seen), duplicates=len(valid) - len(seen))
    return list(seen.values())


# --- Legal Reviewer (A-07) --------------------------------------------------------------------


def _evidence_block(ctx: Context, item: WorkItem) -> str:
    blocks = []
    for e in item.evidence:
        blocks.append(
            f"{e.role}: {describe_provision(ctx, e.provision)}\n"
            f"Kontekst: {ancestors_text(ctx, e.provision)}\n"
            f"Znaczenie: {e.explanation}"
        )
    return "\n\n".join(blocks)


def _definitions_block(ctx: Context, item: WorkItem) -> str:
    texts = " ".join(e.provision.normalized_text for e in item.evidence)
    version_ids = {e.version.id for e in item.evidence}
    rows = ctx.session.execute(
        select(LegalDefinition).where(LegalDefinition.legal_act_version_id.in_(version_ids))
    ).scalars()
    found = [
        f"[{d.logical_provision_id}] „{d.defined_term}”: {clip(d.definition_text, 500)}"
        for d in rows
        if d.defined_term.lower() in texts
    ]
    return "\n".join(found[:8]) or "(brak)"


def review(ctx: Context, items: list[WorkItem]) -> None:
    if ctx.ai is None:
        return
    prompt = ctx.prompt("legal_review")
    endpoint = ctx.settings.reviewer_model
    with node(ctx, "legal_review") as info:
        outputs = []
        for item in items:
            if item.rejected_reason is not None or ctx.stopped:
                continue
            c = item.candidate
            query = f"{c.title} {c.summary} {c.details.get('reference_text', '')}"
            try:
                variables = {
                    "legal_as_of": ctx.legal_as_of.isoformat(),
                    "partial_note": PARTIAL_NOTE if item.partial else "",
                    "issue_type": c.issue_type,
                    "title": c.title,
                    "summary": c.summary,
                    "reasoning": c.reasoning or c.summary,
                    "counter_arguments": "\n".join(f"- {a}" for a in c.counter_arguments)
                    or "(brak)",
                    "evidence": _evidence_block(ctx, item),
                    "related_provisions": related(
                        ctx, query, "legal_review", {e.provision.id for e in item.evidence}
                    ),
                    "definitions": _definitions_block(ctx, item),
                }
                result: ReviewResult | None = call_model(
                    ctx, "legal_review", endpoint, prompt, variables, ReviewResult
                )
            except BudgetStop as exc:
                ctx.stopped = str(exc)
                break
            except NodeError as exc:
                record_error(ctx, "legal_review", exc)
                continue
            if result is None:
                break
            ok, bad = verify_quotes(ctx, result.cited_evidence)
            note = None
            if bad:
                note = (
                    f"Pominięto {len(bad)} cytat(y) Reviewera, których nie ma w tekście przepisu."
                )
            result.cited_evidence = ok
            if result.outcome == "CONFIRMED" and not ok:
                # A-07: CONFIRMED needs at least one verified quote from the Reviewer.
                result.outcome = "NEEDS_HUMAN_REVIEW"
                note = (note + " " if note else "") + (
                    "Wynik CONFIRMED zmieniono na NEEDS_HUMAN_REVIEW: brak zweryfikowanego cytatu."
                )
            item.review, item.review_note = result, note
            outputs.append(
                {"fingerprint": item.fingerprint, "note": note, **result.model_dump(mode="json")}
            )
        artifact(ctx, "legal_review", "reviews", outputs)
        info.update(reviewed=len(outputs))


# --- Priority Scoring Agent (A-08) -----------------------------------------------------------


def rubrics_text(config: AppConfig) -> str:
    lines = []
    for key, rubric in config.scoring.rubrics.items():
        anchors = "; ".join(f"{k}: {v}" for k, v in sorted(rubric.anchors.items()))
        lines.append(f"- {key} ({rubric.name}): {anchors}")
    return "\n".join(lines)


def score(ctx: Context, items: list[WorkItem]) -> None:
    if ctx.ai is None:
        return
    prompt = ctx.prompt("priority_scoring")
    endpoint = ctx.settings.chat_model
    rubrics = rubrics_text(ctx.config)
    with node(ctx, "priority_scoring") as info:
        outputs = []
        for item in items:
            if item.review is None or item.review.outcome == "REJECTED" or ctx.stopped:
                continue
            c = item.candidate
            acts = ", ".join(
                sorted(a.short_title or a.title for a in ctx.snap.acts if a.id in item.acts)
            )
            variables = {
                "rubrics": rubrics,
                "issue_type": c.issue_type,
                "title": c.title,
                "summary": c.summary,
                "review_outcome": item.review.outcome,
                "review_reasoning": item.review.reasoning,
                "acts": acts,
                "evidence": "\n".join(describe_provision(ctx, e.provision) for e in item.evidence),
            }
            try:
                result: ScoringResult | None = call_model(
                    ctx, "priority_scoring", endpoint, prompt, variables, ScoringResult
                )
            except NodeError as exc:
                record_error(ctx, "priority_scoring", exc)
                continue
            if result is None:
                break
            item.scores = result
            outputs.append({"fingerprint": item.fingerprint, **result.model_dump(mode="json")})
        artifact(ctx, "priority_scoring", "scores", outputs)
        info.update(scored=len(outputs))


# --- score & classify, persist ---------------------------------------------------------------

REVIEW_STATUS = {
    "CONFIRMED": IssueStatus.CONFIRMED,
    "LIKELY": IssueStatus.LIKELY,
    "PLAUSIBLE": IssueStatus.NEEDS_HUMAN_REVIEW,
    "UNCONFIRMED": IssueStatus.NEEDS_HUMAN_REVIEW,
    "NEEDS_HUMAN_REVIEW": IssueStatus.NEEDS_HUMAN_REVIEW,
    "REJECTED": IssueStatus.REJECTED,
}


def outcome_of(item: WorkItem) -> str:
    if item.rejected_reason is not None:
        return "REJECTED"
    return item.review.outcome if item.review else "UNCONFIRMED"


def status_for(item: WorkItem) -> tuple[IssueStatus, str, ChangedBy]:
    """docs/SCORING.md, "Mapowanie wyników Reviewera"."""
    if item.rejected_reason is not None:
        return IssueStatus.REJECTED, "Ocena modelu: odesłanie nie jest błędne", ChangedBy.REVIEWER
    if item.review is None:
        return (
            IssueStatus.NEEDS_HUMAN_REVIEW,
            "Wynik Reviewera UNCONFIRMED (brak weryfikacji przez Legal Reviewera)",
            ChangedBy.SYSTEM,
        )
    outcome = item.review.outcome
    status = REVIEW_STATUS[outcome]
    if status is IssueStatus.CONFIRMED and (
        item.partial
        or item.degraded
        or any(e.status is not QuoteStatus.VERIFIED for e in item.evidence)
    ):
        status = IssueStatus.LIKELY
    return status, f"Wynik Legal Reviewera: {outcome}", ChangedBy.REVIEWER


def persist(ctx: Context, items: list[WorkItem], complete_types: set[str]) -> dict[str, int]:
    session, config = ctx.session, ctx.config
    now = datetime.now(UTC)
    created = updated = 0
    seen: set[str] = set()
    with node(ctx, "persist") as info:
        for item in items:
            c = item.candidate
            seen.add(item.fingerprint)
            if item.scores is not None:
                scores = {k: float(getattr(item.scores, k).score) for k in SUBSCORES}
                rationales = {k: getattr(item.scores, k).rationale for k in SUBSCORES}
            else:
                rule = config.scoring.rule_scores[c.issue_type]
                scores = {k: float(getattr(rule, k)) for k in SUBSCORES}
                rationales = {k: rule.rationale for k in SUBSCORES}
            priority = priority_score(scores, config.scoring)
            outcome = outcome_of(item)
            confidence = confidence_score(
                ConfidenceInputs(
                    reviewer_outcome=outcome,
                    self_assessed=c.self_assessed_confidence,
                    rule_based=item.rule_based,
                    parse_degraded=item.degraded,
                    partial=item.partial,
                ),
                config.scoring,
            )
            issue = session.execute(
                select(LegalIssue).where(LegalIssue.fingerprint == item.fingerprint)
            ).scalar_one_or_none()
            new = issue is None
            if issue is None:
                issue = LegalIssue(
                    fingerprint=item.fingerprint,
                    issue_type=c.issue_type,
                    status=IssueStatus.NEW,
                    first_detected_at=now,
                    detected_at=now,
                )
                session.add(issue)
                created += 1
            else:
                updated += 1
            issue.title = c.title
            issue.description = c.summary
            issue.priority_score = priority
            issue.priority_class = priority_class(priority)
            issue.confidence_score = confidence
            for k in SUBSCORES:
                setattr(issue, f"{k}_score", scores[k])
            issue.score_rationales = rationales
            issue.is_partial = item.partial
            issue.legal_as_of = ctx.legal_as_of
            issue.last_detected_at = now
            issue.details = {
                **c.details,
                "reasoning": c.reasoning,
                "counter_arguments": c.counter_arguments,
                "potential_consequence": c.potential_consequence,
                "self_assessed_confidence": c.self_assessed_confidence,
                "reviewer_outcome": outcome,
                "workflow_version": WORKFLOW_VERSION,
            }
            if item.review is not None:
                issue.reviewer_summary = item.review.reasoning
                issue.proposed_solution = item.review.proposed_solution or None
            elif item.rejected_reason is not None:
                issue.reviewer_summary = item.rejected_reason
            else:
                issue.reviewer_summary = (
                    "Wykryte regułą, bez weryfikacji przez Legal Reviewera. Wymaga oceny człowieka."
                )
            issue.evidence = [
                LegalIssueEvidence(
                    legal_provision_id=e.provision.id,
                    logical_provision_id=e.provision.logical_provision_id,
                    legal_act_version_id=e.version.id,
                    role=e.role,
                    evidence_type=e.evidence_type,
                    quoted_text=e.quote,
                    quote_status=e.status,
                    content_hash=e.provision.content_hash,
                    explanation=e.explanation,
                    source_url=e.version.source_url,
                )
                for e in item.evidence
            ]
            session.flush()
            if new:
                session.add(
                    IssueStatusHistory(
                        legal_issue_id=issue.id,
                        old_status=None,
                        new_status=IssueStatus.NEW,
                        change_reason=f"Kandydat {c.issue_type} wykryty w analizie",
                        changed_by=ChangedBy.SYSTEM,
                    )
                )
                for act_id in item.acts:
                    session.add(LegalIssueAct(legal_issue_id=issue.id, legal_act_id=act_id))
            _add_reviews(ctx, issue, item)
            status, reason, by = status_for(item)
            if not issue.status_set_by_user:
                rules.set_status(session, issue, status, reason, by)
                if status in (IssueStatus.CONFIRMED, IssueStatus.LIKELY):
                    issue.verified_at = now
            session.merge(  # merge: a retried run links the same issue again
                LegalIssueRun(
                    legal_issue_id=issue.id,
                    analysis_run_id=ctx.run.id,
                    candidate_artifact_id=item.artifact_id,
                )
            )
        stale = resolved = 0
        for issue_type in complete_types:
            s, r = _mark_not_detected(ctx, issue_type, seen)
            stale, resolved = stale + s, resolved + r
        info.update(created=created, updated=updated, stale=stale, resolved=resolved)
    return {
        "issues_created": created,
        "issues_updated": updated,
        "stale": stale,
        "resolved": resolved,
    }


def _add_reviews(ctx: Context, issue: LegalIssue, item: WorkItem) -> None:
    session, c = ctx.session, item.candidate
    if item.assessment is not None:
        verdict = item.assessment.get("verdict") or (
            "INCONSISTENT" if item.assessment.get("inconsistent") else "CONSISTENT"
        )
        session.add(
            LegalIssueReview(
                legal_issue_id=issue.id,
                analysis_run_id=ctx.run.id,
                review_type="ASSESSMENT",
                conclusion=str(verdict),
                reasoning=c.reasoning,
                supporting_arguments=[c.summary],
                opposing_arguments=c.counter_arguments,
                model_name=ctx.settings.chat_model.price_key,
                prompt_version=item.assessment_prompt,
                details=item.assessment,
            )
        )
    if item.review is not None:
        session.add(
            LegalIssueReview(
                legal_issue_id=issue.id,
                analysis_run_id=ctx.run.id,
                review_type="LEGAL_REVIEW",
                conclusion=item.review.outcome,
                reasoning=item.review.reasoning,
                supporting_arguments=item.review.supporting_arguments,
                opposing_arguments=item.review.opposing_arguments,
                model_name=ctx.settings.reviewer_model.price_key,
                prompt_version=ctx.config.analysis.prompts.legal_review,
                details={**item.review.model_dump(mode="json"), "note": item.review_note},
            )
        )
    elif item.assessment is None:
        session.add(
            LegalIssueReview(
                legal_issue_id=issue.id,
                analysis_run_id=ctx.run.id,
                review_type="RULE",
                conclusion="UNCONFIRMED",
                reasoning="Brak weryfikacji przez Legal Reviewera; wynik reguły deterministycznej.",
                supporting_arguments=[c.summary],
                opposing_arguments=[
                    "Odesłanie może być prawidłowe, jeżeli uzasadniają je przepisy przejściowe.",
                    "Analizowany tekst może nie uwzględniać późniejszych nowelizacji."
                    if item.partial
                    else "Parser lub ekstrakcja odesłań mogły błędnie odczytać odesłanie.",
                ],
            )
        )


def _mark_not_detected(ctx: Context, issue_type: str, seen: set[str]) -> tuple[int, int]:
    stale = resolved = 0
    previous = ctx.session.execute(
        select(LegalIssue).where(
            LegalIssue.issue_type == issue_type,
            LegalIssue.fingerprint.not_in(seen) if seen else LegalIssue.id.is_not(None),
            LegalIssue.status.not_in([IssueStatus.STALE, IssueStatus.RESOLVED]),
        )
    ).scalars()
    for issue in previous:
        if issue.status_set_by_user and issue.status is IssueStatus.REJECTED:
            continue
        changed = rules.source_changed(ctx.session, issue)
        rules.set_status(
            ctx.session,
            issue,
            IssueStatus.RESOLVED if changed else IssueStatus.STALE,
            "Problem nie został ponownie wykryty"
            + (" po zmianie przepisu" if changed else " (przepisy bez zmian)"),
            ChangedBy.SYSTEM,
        )
        if changed:
            resolved += 1
        else:
            stale += 1
    return stale, resolved


# --- run ---------------------------------------------------------------------------------------


def prompt_set_version(prompts: dict[str, str]) -> str:
    """Short id of the set of prompt versions (the full set is in run.parameters)."""
    digest = hashlib.sha256(json.dumps(prompts, sort_keys=True).encode()).hexdigest()
    return f"set-{digest[:12]}"


def check_models(config: AppConfig, settings: Settings) -> None:
    """Every model in use needs a price (ADR-0006); raises AIConfigError otherwise."""
    price_for(settings.chat_model, config)
    price_for(settings.reviewer_model, config)
    if settings.embedding_model.is_configured:
        price_for(settings.embedding_model, config)


def _prepare(ctx: Context, items: list[WorkItem], pairs: list[DefinitionPair]) -> None:
    """Build assessment prompts (needs search context) before the budget check."""
    with node(ctx, "prepare_prompts") as info:
        for item in items:
            if ctx.stopped:
                break
            try:
                item.prepared = prepare_reference(ctx, item)
            except BudgetStop as exc:
                ctx.stopped = str(exc)
        for pair in pairs:
            if ctx.stopped:
                break
            try:
                pair.prepared = prepare_definition(ctx, pair)
            except BudgetStop as exc:
                ctx.stopped = str(exc)
        info.update(references=len(items), definition_pairs=len(pairs))


def _uncached_estimate(
    ctx: Context, items: list[WorkItem], pairs: list[DefinitionPair]
) -> RunEstimate:
    assert ctx.ai is not None
    ref_prompt, def_prompt = ctx.prompt("assess_reference"), ctx.prompt("analyze_definition")
    endpoint = ctx.settings.chat_model
    uncached_refs = sum(
        1 for i in items if i.prepared and not ctx.ai.is_cached(endpoint, ref_prompt, i.prepared)
    )
    uncached_pairs = sum(
        1 for p in pairs if p.prepared and not ctx.ai.is_cached(endpoint, def_prompt, p.prepared)
    )
    return estimate_cost(
        ctx.session,
        ctx.config,
        ctx.settings,
        reference_candidates=uncached_refs,
        definition_pairs=uncached_pairs,
        include_embeddings=False,
    )


def run_phase_a(
    session: Session,
    run: AnalysisRun,
    config: AppConfig,
    settings: Settings,
    backend: AIBackend | None,
    ledger: Callable[[], Session],
) -> dict[str, Any]:
    """Run the workflow; returns stats. Sets ctx.stopped on a budget stop."""
    legal_as_of = run.legal_as_of or date.today()
    ai: AIService | None = None
    if backend is not None and settings.chat_model.is_configured:
        check_models(config, settings)
        guard = BudgetGuard.for_run(session, config.analysis.budget, run.budget_limit_usd)
        ai = AIService(session, ledger, config, backend, guard, run.id)
    ctx = Context(session, config, settings, run, legal_as_of, ai)
    ctx.stats["mode"] = "ai" if ai else "rules_only"
    run.model_name = settings.chat_model.price_key if ai else None
    prompts = config.analysis.prompts.model_dump()
    run.prompt_version = prompt_set_version(prompts) if ai else None
    if ai:
        run.parameters = {
            **(run.parameters or {}),
            "chat_model": settings.chat_model.price_key,
            "reviewer_model": settings.reviewer_model.price_key,
            "prompts": prompts,
        }

    load_snapshot(ctx)
    embed_corpus(ctx)
    want_refs = run.analysis_type in (PHASE_A, BROKEN_REFERENCE)
    want_defs = run.analysis_type in (PHASE_A, DEFINITION_INCONSISTENCY)
    complete: set[str] = set()
    ref_items: list[WorkItem] = []
    pairs: list[DefinitionPair] = []
    ref_ok = def_ok = False

    if want_refs:
        try:
            ref_items = select_references(ctx)
            ref_ok = True
        except Exception as exc:  # noqa: BLE001 - one branch must not lose the other
            session.rollback()
            record_error(ctx, "reference_rules", exc)
    if want_defs:
        try:
            pairs = select_definition_pairs(ctx, extract_corpus_definitions(ctx))
            def_ok = True
        except Exception as exc:  # noqa: BLE001
            record_error(ctx, "definitions", exc)

    if ai is not None and not ctx.stopped:
        _prepare(ctx, ref_items, pairs)
        estimate = _uncached_estimate(ctx, ref_items, pairs)
        ctx.stats["estimate"] = estimate.as_json()
        if estimate.total_usd > ai.budget.remaining:
            ctx.stopped = (
                f"BUDGET_EXCEEDED: szacunek {estimate.total_usd:.4f} USD przekracza pozostały "
                f"budżet {ai.budget.remaining:.4f} USD"
            )

    items: list[WorkItem] = []
    if ref_ok:
        try:
            items += assess_references(ctx, ref_items)
        except Exception as exc:  # noqa: BLE001
            record_error(ctx, "assess_reference", exc)
            items += ref_items
            ref_ok = False
    if def_ok:
        try:
            items += assess_definitions(ctx, pairs)
        except Exception as exc:  # noqa: BLE001
            record_error(ctx, "analyze_definition", exc)
            def_ok = False

    items = validate_and_dedupe(ctx, items)
    try:
        review(ctx, items)
    except Exception as exc:  # noqa: BLE001 - keep candidates unreviewed
        record_error(ctx, "legal_review", exc)
    try:
        score(ctx, items)
    except Exception as exc:  # noqa: BLE001 - fall back to rule scores
        record_error(ctx, "priority_scoring", exc)

    if not ctx.stopped:
        if ref_ok:
            complete.add(BROKEN_REFERENCE)
        if def_ok and ai is not None:
            complete.add(DEFINITION_INCONSISTENCY)
    ctx.stats.update(persist(ctx, items, complete))
    ctx.stats["candidates"] = len(items)
    if ai is not None:
        ctx.stats["cost_usd"] = round(ai.budget.run_spent, 6)
        run.token_usage = {k: v.as_json() for k, v in ai.usage.items()}
        run.estimated_cost = ai.budget.run_spent
    if ctx.stopped:
        ctx.stats["stopped"] = ctx.stopped
    return ctx.stats


__all__ = ["ANALYSIS_TYPES", "AIConfigError", "WORKFLOW_VERSION", "run_phase_a"]
