"""Corpus ingestion: act metadata, versions, text and hash (D-03, ADR-0003).

Version selection (ADR-0003, refined by the API check in ADR-0001):
- the ORIGINAL text (base act `text.html`) is always fetched;
- the CONSOLIDATED text is the newest consolidated text promulgated on or before `legal_as_of`
  that has HTML. Newer consolidated texts without HTML are skipped and recorded, and so are
  amendments the source lists after the chosen text. Either makes analyses of the act partial.
"""

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.app_config import CorpusAct
from app.core.logging import get_logger
from app.integrations.legal_sources.base import ActMetadata, ActText
from app.integrations.legal_sources.sejm_eli import (
    AMENDMENTS_AFTER_CONSOLIDATED_KEY,
    SejmEliProvider,
    split_eli,
)
from app.models.legal import (
    InForce,
    IngestionStatus,
    LegalAct,
    LegalActVersion,
    TextKind,
)
from app.services.provisions import needs_parsing, store_parse

log = get_logger("ingestion")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace(" ", "T"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _in_force(value: Any) -> InForce:
    try:
        return InForce(value)
    except ValueError:
        return InForce.UNKNOWN


@dataclass
class VersionSelection:
    consolidated: ActMetadata | None
    skipped_without_html: list[str] = field(default_factory=list)
    amendments_after: list[dict[str, Any]] = field(default_factory=list)

    @property
    def partial(self) -> bool:
        return bool(self.skipped_without_html or self.amendments_after)

    def as_json(self) -> dict[str, Any]:
        return {
            "consolidated": self.consolidated.eli if self.consolidated else None,
            "skipped_without_html": self.skipped_without_html,
            "amendments_after": self.amendments_after,
            "partial": self.partial,
        }


def select_consolidated(versions: list[ActMetadata], legal_as_of: date) -> VersionSelection:
    """Pick the newest consolidated text with HTML promulgated on or before `legal_as_of`."""
    candidates = [
        v for v in versions if (_date(v.raw.get("promulgation")) or date.max) <= legal_as_of
    ]
    candidates.sort(key=lambda v: v.raw.get("promulgation") or "", reverse=True)
    skipped: list[str] = []
    for version in candidates:
        if version.raw.get("textHTML"):
            amendments = [
                ref
                for ref in version.raw.get("references", {}).get(
                    AMENDMENTS_AFTER_CONSOLIDATED_KEY, []
                )
                if (_date(ref.get("date")) or date.min) <= legal_as_of
            ]
            return VersionSelection(version, skipped, amendments)
        skipped.append(version.eli)
    return VersionSelection(None, skipped, [])


@dataclass
class SyncResult:
    eli: str
    act_id: str
    created_versions: list[str] = field(default_factory=list)
    unchanged_versions: list[str] = field(default_factory=list)
    parsed_versions: list[dict[str, str]] = field(default_factory=list)
    selection: dict[str, Any] = field(default_factory=dict)


def upsert_act(session: Session, meta: ActMetadata, corpus_act: CorpusAct) -> LegalAct:
    raw = meta.raw
    publisher, year, position = split_eli(meta.eli)
    act = session.execute(
        select(LegalAct).where(LegalAct.eli_identifier == meta.eli)
    ).scalar_one_or_none()
    if act is None:
        act = LegalAct(eli_identifier=meta.eli, journal_year=year, journal_position=position)
        session.add(act)
    act.title = raw.get("title") or corpus_act.short_name
    act.short_title = corpus_act.short_name
    act.act_type = raw.get("type")
    act.journal_number = raw.get("volume") or None
    act.in_force = _in_force(raw.get("inForce"))
    act.source_status = raw.get("status")
    act.source_change_date = _datetime(raw.get("changeDate"))
    act.corpus_priority = corpus_act.priority
    act.domain = corpus_act.domain
    act.promulgation_date = _date(raw.get("promulgation"))
    act.effective_from = _date(raw.get("entryIntoForce")) or _date(raw.get("validFrom"))
    act.effective_until = _date(raw.get("repealDate"))
    act.source_url = meta.url
    return act


def store_version(
    session: Session,
    act: LegalAct,
    text: ActText,
    kind: TextKind,
    meta: ActMetadata,
    result: SyncResult,
) -> LegalActVersion:
    """Store a fetched text. Same content = no-op; new content = new version, old one kept."""
    content = text.html or ""
    digest = sha256(content)
    existing = session.execute(
        select(LegalActVersion).where(
            LegalActVersion.legal_act_id == act.id,
            LegalActVersion.source_eli == text.eli,
            LegalActVersion.content_hash == digest,
        )
    ).scalar_one_or_none()
    session.execute(
        update(LegalActVersion)
        .where(LegalActVersion.legal_act_id == act.id, LegalActVersion.text_kind == kind)
        .values(is_current=False)
    )
    if existing is not None:
        existing.is_current = True
        result.unchanged_versions.append(existing.version_identifier)
        return existing
    raw = meta.raw
    if kind is TextKind.ORIGINAL:
        valid_from = _date(raw.get("entryIntoForce")) or _date(raw.get("validFrom"))
    else:
        # A consolidated text states the law as of its announcement; the source gives no end date.
        valid_from = _date(raw.get("promulgation"))
    version = LegalActVersion(
        legal_act_id=act.id,
        version_identifier=f"{kind.value}:{text.eli}:{digest[:12]}",
        text_kind=kind,
        source_eli=text.eli,
        valid_from=valid_from,
        valid_until=None,
        publication_date=_date(raw.get("promulgation")),
        source_url=text.url,
        content_hash=digest,
        raw_content=content,
        ingestion_status=(IngestionStatus.FETCHED if text.html else IngestionStatus.NO_HTML_TEXT),
        is_current=True,
    )
    session.add(version)
    session.flush()
    result.created_versions.append(version.version_identifier)
    return version


async def sync_act(
    session: Session,
    provider: SejmEliProvider,
    corpus_act: CorpusAct,
    legal_as_of: date,
) -> SyncResult:
    assert corpus_act.eli_id, "only acts with a verified eli_id are synced"
    meta = await provider.get_act_metadata(corpus_act.eli_id)
    act = upsert_act(session, meta, corpus_act)
    session.flush()
    result = SyncResult(eli=meta.eli, act_id=str(act.id))

    original = await provider.get_act_text(meta.eli)
    stored = [store_version(session, act, original, TextKind.ORIGINAL, meta, result)]

    versions = await provider.get_act_versions(meta.eli)
    selection = select_consolidated(versions, legal_as_of)
    if selection.consolidated is not None:
        text = await provider.get_act_text(meta.eli, version=selection.consolidated.eli)
        stored.append(
            store_version(session, act, text, TextKind.CONSOLIDATED, selection.consolidated, result)
        )
    for version in stored:
        if needs_parsing(version):
            struct = await provider.get_act_struct(version.source_eli)
            parsed = store_parse(session, version, meta.eli, struct)
            result.parsed_versions.append(
                {"version": version.version_identifier, "quality": parsed.quality}
            )
    result.selection = selection.as_json() | {"legal_as_of": legal_as_of.isoformat()}
    act.source_metadata = {
        "raw": meta.raw,
        "version_selection": result.selection,
        # consolidated text ELI -> base act ELI, used to resolve links in other acts' HTML
        "consolidated_elis": [v.eli for v in versions],
    }
    session.commit()
    log.info(
        "ingestion.act_synced",
        eli=meta.eli,
        created=len(result.created_versions),
        unchanged=len(result.unchanged_versions),
        partial=selection.partial,
    )
    return result


async def sync_corpus(
    session: Session,
    provider: SejmEliProvider,
    acts: list[CorpusAct],
    legal_as_of: date,
) -> list[SyncResult]:
    return [await sync_act(session, provider, act, legal_as_of) for act in acts]
