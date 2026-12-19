"""Analysis helpers shared by the workflow (D-06..D-08) and the worker entry point.

The analysed version of an act is its current CONSOLIDATED text, else ORIGINAL, never a FAILED
parse. Rule candidates for BROKEN_REFERENCE are references with TARGET_MISSING or
TARGET_REPEALED; the workflow itself is in app/workflows/phase_a.py.
"""

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.app_config import AppConfig
from app.core.logging import get_logger
from app.models.issues import (
    AnalysisRun,
    AnalysisStatus,
    ChangedBy,
    IssueStatus,
    IssueStatusHistory,
    LegalIssue,
    QuoteStatus,
)
from app.models.legal import (
    LegalAct,
    LegalActVersion,
    LegalProvision,
    ParseQuality,
    ResolutionStatus,
    TextKind,
)
from app.services.parser import PARSER_VERSION
from app.services.references import CorpusActRef, ResolvedReference

if TYPE_CHECKING:
    from app.integrations.ai.client import AIBackend

log = get_logger("analysis")

BROKEN_REFERENCE = "BROKEN_REFERENCE"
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


def describe(c: Candidate) -> tuple[str, str]:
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


EvidencePart = tuple[LegalProvision, LegalActVersion, str, str, str, str]


def evidence_parts(c: Candidate) -> list[EvidencePart]:
    """(provision, version, role, evidence type, quote, explanation) of a rule candidate."""
    text = c.source.original_text
    quote = _clause(text, c.resolved.reference.start, c.resolved.reference.end)
    items: list[EvidencePart] = [
        (c.source, c.version, "SOURCE", "SOURCE_PROVISION", quote, "Przepis zawierający odesłanie.")
    ]
    if c.target is not None and c.target_version is not None:
        items.append(
            (
                c.target,
                c.target_version,
                "REFERENCE_TARGET",
                "REFERENCE",
                c.target.original_text,
                "Jednostka docelowa odesłania w analizowanej wersji (uchylona).",
            )
        )
    return items


def source_changed(session: Session, issue: LegalIssue) -> bool:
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


def set_status(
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
    """Run an analysis in the worker (M3: Phase A workflow, app/workflows/phase_a.py)."""
    from app.core.config import get_settings
    from app.db.session import get_sessionmaker
    from app.workflows.phase_a import ANALYSIS_TYPES, WORKFLOW_VERSION, run_phase_a

    settings = get_settings()
    backend = backend_factory(config) if settings.chat_model.is_configured else None
    run.status = AnalysisStatus.RUNNING
    run.started_at = datetime.now(UTC)
    run.workflow_version = WORKFLOW_VERSION
    run.parser_version = PARSER_VERSION
    run.corpus_version = str(config.corpus.version)
    run.error_message = None
    session.commit()
    try:
        if run.analysis_type not in ANALYSIS_TYPES:
            raise ValueError(f"unknown analysis type: {run.analysis_type}")
        stats = run_phase_a(session, run, config, settings, backend, get_sessionmaker())
        run.stats = stats
        if stats.get("stopped"):
            run.status = AnalysisStatus.STOPPED_BUDGET
            run.error_message = stats["stopped"]
        else:
            run.status = AnalysisStatus.SUCCEEDED
            if stats.get("errors"):
                run.error_message = "; ".join(
                    f"{e['node']}: {e['error']}" for e in stats["errors"]
                )[:4000]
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


def _default_backend(config: AppConfig) -> "AIBackend":
    from app.integrations.ai.client import OpenAICompatibleBackend

    return OpenAICompatibleBackend(timeout_seconds=config.analysis.ai.request_timeout_seconds)


# Replaced in tests with a fake backend; production uses the OpenAI-compatible API.
backend_factory: Callable[[AppConfig], "AIBackend"] = _default_backend
