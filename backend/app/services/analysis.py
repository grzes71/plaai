"""BROKEN_REFERENCE analysis without LLM (D-06, D-07, D-08).

Steps for every corpus act: take its analysed version (current CONSOLIDATED text, else
ORIGINAL; never a FAILED parse), extract and resolve references, store them as
LegalReference, turn TARGET_MISSING / TARGET_REPEALED into candidates and upsert them as
issues by fingerprint. In M2 there is no Legal Reviewer: the review outcome is UNCONFIRMED and
the subscores are constants from config/scoring.yaml.
"""

import hashlib
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.core.app_config import AppConfig
from app.core.logging import get_logger
from app.models.issues import (
    AnalysisArtifact,
    AnalysisRun,
    AnalysisStatus,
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
    LegalProvision,
    LegalReference,
    ParseQuality,
    ResolutionStatus,
    TextKind,
)
from app.services.parser import PARSER_VERSION
from app.services.references import CorpusActRef, ResolvedReference, resolve_unit
from app.services.scoring import (
    SUBSCORES,
    ConfidenceInputs,
    confidence_score,
    priority_class,
    priority_score,
)

log = get_logger("analysis")

BROKEN_REFERENCE = "BROKEN_REFERENCE"
WORKFLOW_VERSION = "m2-rules-1"
DATE_IN_TITLE_RE = re.compile(r"z dnia \d{1,2} \w+ \d{4}\s*r\.")
QUOTE_NORMALIZE = str.maketrans({"–": "-", "—": "-", "„": '"', "”": '"', "“": '"', "\xa0": " "})


def normalize_quote(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(QUOTE_NORMALIZE)).strip()


def verify_quote(quote: str, original_text: str) -> QuoteStatus:
    """VERIFIED when the normalised quote is an exact substring of the provision's text."""
    ok = bool(quote) and normalize_quote(quote) in normalize_quote(original_text)
    return QuoteStatus.VERIFIED if ok else QuoteStatus.NOT_FOUND


def analysed_version(session: Session, act: LegalAct) -> LegalActVersion | None:
    versions = session.execute(
        select(LegalActVersion).where(
            LegalActVersion.legal_act_id == act.id,
            LegalActVersion.is_current.is_(True),
            LegalActVersion.parse_quality.in_([ParseQuality.OK, ParseQuality.DEGRADED]),
        )
    ).scalars()
    by_kind = {v.text_kind: v for v in versions}
    return by_kind.get(TextKind.CONSOLIDATED) or by_kind.get(TextKind.ORIGINAL)


def corpus_refs(acts: list[LegalAct], config: AppConfig) -> list[CorpusActRef]:
    aliases = {a.eli_id: a.aliases for a in config.corpus.acts if a.eli_id}
    refs = []
    for act in acts:
        match = DATE_IN_TITLE_RE.search(act.title.replace("\xa0", " "))
        refs.append(
            CorpusActRef(
                eli=act.eli_identifier,
                date_phrase=match.group() if match else None,
                aliases=aliases.get(act.eli_identifier, []),
            )
        )
    return refs


def _clause(text: str, start: int, end: int) -> str:
    """The clause around a reference (between ';' / ':' / unit start), as an exact substring."""
    left = max(text.rfind(";", 0, start), text.rfind(":", 0, start)) + 1
    right_candidates = [i for i in (text.find(";", end), text.find(":", end)) if i >= 0]
    right = min(right_candidates) + 1 if right_candidates else len(text)
    return text[left:right].strip()


def fingerprint(issue_type: str, logical_ids: list[str]) -> str:
    return hashlib.sha256((issue_type + "|" + "|".join(sorted(logical_ids))).encode()).hexdigest()


@dataclass
class Candidate:
    source: LegalProvision
    version: LegalActVersion
    act: LegalAct
    resolved: ResolvedReference
    target: LegalProvision | None
    target_version: LegalActVersion | None
    partial: bool
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def target_id(self) -> str:
        return self.resolved.target_logical_id or ""

    def as_json(self) -> dict[str, Any]:
        return {
            "issue_type": BROKEN_REFERENCE,
            "source": self.source.logical_provision_id,
            "target": self.target_id,
            "status": self.resolved.status.value,
            "reference_text": self.resolved.reference.text,
        }


def _describe(c: Candidate) -> tuple[str, str]:
    ref = c.resolved.reference.text
    source = c.source.logical_provision_id.split(":", 1)[1]
    target = c.target_id.split(":", 1)[1] if ":" in c.target_id else c.target_id
    other_act = c.resolved.target_eli != c.act.eli_identifier
    where = f" w akcie {c.resolved.target_eli}" if other_act else ""
    if c.resolved.status is ResolutionStatus.TARGET_REPEALED:
        title = f"Odesłanie do uchylonego przepisu ({source} → {target})"
        description = (
            f"Przepis {source} ({c.act.short_title or c.act.title}) odsyła ({ref!r}) do jednostki "
            f"{target}{where}, która w analizowanej wersji jest uchylona. Odesłanie może być "
            "nieaktualne, chyba że uzasadniają je przepisy przejściowe lub reguły intertemporalne."
        )
    else:
        title = f"Odesłanie do nieistniejącej jednostki ({source} → {target})"
        description = (
            f"Przepis {source} ({c.act.short_title or c.act.title}) odsyła ({ref!r}) do jednostki "
            f"{target}{where}, której nie ma w analizowanej wersji aktu. Może to być błąd "
            "odesłania albo skutek nowelizacji po dacie analizowanego tekstu."
        )
    return title, description


def run_broken_reference(
    session: Session, run: AnalysisRun, config: AppConfig, legal_as_of: date
) -> dict[str, Any]:
    acts = list(session.execute(select(LegalAct).order_by(LegalAct.eli_identifier)).scalars())
    versions = {act.eli_identifier: analysed_version(session, act) for act in acts}
    provisions: dict[str, dict[str, LegalProvision]] = {}
    for eli, version in versions.items():
        if version is not None:
            found = session.execute(
                select(LegalProvision).where(LegalProvision.legal_act_version_id == version.id)
            ).scalars()
            provisions[eli] = {p.logical_provision_id: p for p in found}
    repealed_maps = {
        eli: {lid: p.is_repealed for lid, p in units.items()} for eli, units in provisions.items()
    }
    corpus = corpus_refs(acts, config)
    acts_by_eli = {a.eli_identifier: a for a in acts}
    partial_by_eli = {
        a.eli_identifier: bool(
            (a.source_metadata or {}).get("version_selection", {}).get("partial")
        )
        for a in acts
    }
    stats: dict[str, Any] = {"acts": len(acts), "references": {}, "skipped_acts": []}
    candidates: list[Candidate] = []

    for act in acts:
        version = versions[act.eli_identifier]
        if version is None:
            stats["skipped_acts"].append(act.eli_identifier)
            continue
        units = provisions[act.eli_identifier]
        unit_ids = [p.id for p in units.values()]
        session.execute(
            delete(LegalReference).where(LegalReference.source_provision_id.in_(unit_ids))
        )
        partial = partial_by_eli[act.eli_identifier]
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
                key = item.status.value
                stats["references"][key] = stats["references"].get(key, 0) + 1
                target = (
                    provisions.get(item.target_eli or "", {}).get(item.target_logical_id or "")
                    if item.target_logical_id
                    else None
                )
                target_act = acts_by_eli.get(item.target_eli or "")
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
                if item.status in (
                    ResolutionStatus.TARGET_MISSING,
                    ResolutionStatus.TARGET_REPEALED,
                ):
                    target_eli = item.target_eli or act.eli_identifier
                    candidates.append(
                        Candidate(
                            source=unit,
                            version=version,
                            act=act,
                            resolved=item,
                            target=target,
                            target_version=versions.get(target_eli),
                            partial=partial or partial_by_eli.get(target_eli, False),
                        )
                    )
        if rows:
            session.execute(insert(LegalReference), rows)

    artifact = AnalysisArtifact(
        analysis_run_id=run.id,
        node_name="reference_rules",
        artifact_type="candidates",
        output_json=[c.as_json() for c in candidates],
    )
    session.add(artifact)
    session.flush()
    stats["candidates"] = len(candidates)
    stats.update(_upsert_issues(session, run, artifact, candidates, config, legal_as_of))
    return stats


def _upsert_issues(
    session: Session,
    run: AnalysisRun,
    artifact: AnalysisArtifact,
    candidates: list[Candidate],
    config: AppConfig,
    legal_as_of: date,
) -> dict[str, int]:
    now = datetime.now(UTC)
    rule = config.scoring.rule_scores[BROKEN_REFERENCE]
    scores = {k: getattr(rule, k) for k in SUBSCORES}
    priority = priority_score(scores, config.scoring)
    seen: set[str] = set()
    created = updated = 0

    for c in candidates:
        fp = fingerprint(BROKEN_REFERENCE, [c.source.logical_provision_id, c.target_id])
        if fp in seen:
            continue
        seen.add(fp)
        degraded = c.version.parse_quality is ParseQuality.DEGRADED or (
            c.target_version is not None and c.target_version.parse_quality is ParseQuality.DEGRADED
        )
        evidence = _evidence(c)
        quotes_ok = all(e.quote_status is QuoteStatus.VERIFIED for e in evidence)
        confidence = (
            confidence_score(
                ConfidenceInputs(
                    reviewer_outcome="UNCONFIRMED",
                    rule_based=True,
                    parse_degraded=degraded,
                    partial=c.partial,
                ),
                config.scoring,
            )
            if quotes_ok
            else 0.0
        )
        title, description = _describe(c)
        issue = session.execute(
            select(LegalIssue).where(LegalIssue.fingerprint == fp)
        ).scalar_one_or_none()
        if issue is None:
            issue = LegalIssue(
                fingerprint=fp,
                issue_type=BROKEN_REFERENCE,
                status=IssueStatus.NEW,
                first_detected_at=now,
                detected_at=now,
            )
            session.add(issue)
            created += 1
            new = True
        else:
            updated += 1
            new = False
        issue.title = title
        issue.description = description
        issue.priority_score = priority
        issue.priority_class = priority_class(priority)
        issue.confidence_score = confidence
        for k in SUBSCORES:
            setattr(issue, f"{k}_score", scores[k])
        issue.score_rationales = {k: rule.rationale for k in SUBSCORES}
        issue.is_partial = c.partial
        issue.legal_as_of = legal_as_of
        issue.last_detected_at = now
        issue.details = {
            "reference_text": c.resolved.reference.text,
            "resolution_status": c.resolved.status.value,
            "source_logical_id": c.source.logical_provision_id,
            "target_logical_id": c.target_id,
            "target_eli": c.resolved.target_eli,
            "note": c.resolved.note,
            "parse_degraded": degraded,
        }
        issue.reviewer_summary = (
            "Wykryte regułą, bez weryfikacji przez Legal Reviewera (M2). Wymaga oceny człowieka."
        )
        issue.evidence = evidence
        session.flush()
        if new:
            session.add(
                IssueStatusHistory(
                    legal_issue_id=issue.id,
                    old_status=None,
                    new_status=IssueStatus.NEW,
                    change_reason="Kandydat wykryty regułą BROKEN_REFERENCE",
                    changed_by=ChangedBy.SYSTEM,
                )
            )
            acts = {c.act.id}
            if c.target_version is not None:
                acts.add(c.target_version.legal_act_id)
            for act_id in acts:
                session.add(LegalIssueAct(legal_issue_id=issue.id, legal_act_id=act_id))
        session.add(
            LegalIssueReview(
                legal_issue_id=issue.id,
                analysis_run_id=run.id,
                review_type="RULE",
                conclusion="UNCONFIRMED",
                reasoning=(
                    "Brak weryfikacji przez Legal Reviewera w M2; wynik reguły deterministycznej."
                ),
                supporting_arguments=[description],
                opposing_arguments=[
                    "Odesłanie może być prawidłowe, jeżeli uzasadniają je przepisy przejściowe.",
                    "Analizowany tekst może nie uwzględniać późniejszych nowelizacji."
                    if c.partial
                    else "Parser lub ekstrakcja odesłań mogły błędnie odczytać odesłanie.",
                ],
            )
        )
        if not issue.status_set_by_user and issue.status in (
            IssueStatus.NEW,
            IssueStatus.STALE,
            IssueStatus.RESOLVED,
        ):
            _set_status(
                session,
                issue,
                IssueStatus.NEEDS_HUMAN_REVIEW,
                "Wynik Reviewera UNCONFIRMED (M2: brak Reviewera)",
                ChangedBy.SYSTEM,
            )
        session.add(
            LegalIssueRun(
                legal_issue_id=issue.id, analysis_run_id=run.id, candidate_artifact_id=artifact.id
            )
        )

    stale = resolved = 0
    previous = session.execute(
        select(LegalIssue).where(
            LegalIssue.issue_type == BROKEN_REFERENCE,
            LegalIssue.fingerprint.not_in(seen) if seen else LegalIssue.id.is_not(None),
            LegalIssue.status.not_in([IssueStatus.STALE, IssueStatus.RESOLVED]),
        )
    ).scalars()
    for issue in previous:
        if issue.status_set_by_user and issue.status is IssueStatus.REJECTED:
            continue
        changed = _source_changed(session, issue)
        new_status = IssueStatus.RESOLVED if changed else IssueStatus.STALE
        _set_status(
            session,
            issue,
            new_status,
            "Problem nie został ponownie wykryty"
            + (" po zmianie przepisu" if changed else " (przepisy bez zmian)"),
            ChangedBy.SYSTEM,
        )
        if changed:
            resolved += 1
        else:
            stale += 1
    return {
        "issues_created": created,
        "issues_updated": updated,
        "stale": stale,
        "resolved": resolved,
    }


def _evidence(c: Candidate) -> list[LegalIssueEvidence]:
    text = c.source.original_text
    quote = _clause(text, c.resolved.reference.start, c.resolved.reference.end)
    items = [
        LegalIssueEvidence(
            legal_provision_id=c.source.id,
            logical_provision_id=c.source.logical_provision_id,
            legal_act_version_id=c.version.id,
            role="SOURCE",
            evidence_type="SOURCE_PROVISION",
            quoted_text=quote,
            quote_status=verify_quote(quote, text),
            content_hash=c.source.content_hash,
            explanation="Przepis zawierający odesłanie.",
            source_url=c.version.source_url,
        )
    ]
    if c.target is not None and c.target_version is not None:
        items.append(
            LegalIssueEvidence(
                legal_provision_id=c.target.id,
                logical_provision_id=c.target.logical_provision_id,
                legal_act_version_id=c.target_version.id,
                role="REFERENCE_TARGET",
                evidence_type="REFERENCE",
                quoted_text=c.target.original_text,
                quote_status=verify_quote(c.target.original_text, c.target.original_text),
                content_hash=c.target.content_hash,
                explanation="Jednostka docelowa odesłania w analizowanej wersji (uchylona).",
                source_url=c.target_version.source_url,
            )
        )
    return items


def _source_changed(session: Session, issue: LegalIssue) -> bool:
    """True when a SOURCE provision's current text differs from the one in the evidence."""
    for ev in issue.evidence:
        if ev.role != "SOURCE" or not ev.content_hash:
            continue
        current = session.execute(
            select(LegalProvision.content_hash)
            .join(LegalActVersion, LegalActVersion.id == LegalProvision.legal_act_version_id)
            .where(
                LegalProvision.logical_provision_id == ev.logical_provision_id,
                LegalActVersion.is_current.is_(True),
                LegalActVersion.text_kind == TextKind.CONSOLIDATED,
            )
        ).first()
        if current is None or current[0] != ev.content_hash:
            return True
    return False


def _set_status(
    session: Session, issue: LegalIssue, status: IssueStatus, reason: str, by: ChangedBy
) -> None:
    if issue.status == status:
        return
    session.add(
        IssueStatusHistory(
            legal_issue_id=issue.id,
            old_status=issue.status,
            new_status=status,
            change_reason=reason,
            changed_by=by,
        )
    )
    issue.status = status


def execute_run(session: Session, run: AnalysisRun, config: AppConfig) -> AnalysisRun:
    run.status = AnalysisStatus.RUNNING
    run.started_at = datetime.now(UTC)
    run.workflow_version = WORKFLOW_VERSION
    run.parser_version = PARSER_VERSION
    run.corpus_version = str(config.corpus.version)
    session.commit()
    legal_as_of = run.legal_as_of or date.today()
    try:
        if run.analysis_type != BROKEN_REFERENCE:
            raise ValueError(f"analysis type not available in M2: {run.analysis_type}")
        run.stats = run_broken_reference(session, run, config, legal_as_of)
        run.status = AnalysisStatus.SUCCEEDED
    except Exception as exc:
        session.rollback()
        run.status = AnalysisStatus.FAILED
        run.error_message = str(exc)
        raise
    finally:
        run.finished_at = datetime.now(UTC)
        session.commit()
        log.info("analysis.finished", run_id=str(run.id), status=run.status, stats=run.stats)
    return run
