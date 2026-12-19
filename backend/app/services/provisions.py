"""Parse a stored act version into LegalProvision rows (D-04, D-05)."""

import uuid
from typing import Any

from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from app.models.legal import (
    IngestionStatus,
    LegalActVersion,
    LegalProvision,
    ParseQuality,
)
from app.services.parser import PARSER_VERSION, ParseResult, parse_act_html


def needs_parsing(version: LegalActVersion) -> bool:
    return bool(version.raw_content) and version.parser_version != PARSER_VERSION


def store_parse(
    session: Session, version: LegalActVersion, eli: str, struct: list[dict[str, Any]] | None
) -> ParseResult:
    """(Re)parse `version` and replace its provisions. `eli` is the base act ELI."""
    result = parse_act_html(version.raw_content, eli, struct)
    session.execute(delete(LegalProvision).where(LegalProvision.legal_act_version_id == version.id))
    ids = [uuid.uuid4() for _ in result.units]
    rows = [
        {
            "id": ids[i],
            "legal_act_version_id": version.id,
            "logical_provision_id": u.logical_provision_id,
            "parent_id": ids[u.parent_index] if u.parent_index is not None else None,
            "provision_type": u.provision_type,
            "number": u.number,
            "ordinal": u.ordinal,
            "original_text": u.original_text,
            "normalized_text": u.normalized_text,
            "content_hash": u.content_hash,
            "start_offset": u.start_offset,
            "end_offset": u.end_offset,
            "is_repealed": u.is_repealed,
        }
        for i, u in enumerate(result.units)
    ]
    if rows:
        session.execute(insert(LegalProvision), rows)
    version.parser_version = PARSER_VERSION
    version.parse_quality = ParseQuality(result.quality)
    version.parse_report = result.report
    version.ingestion_status = (
        IngestionStatus.PARSED if result.quality != "FAILED" else IngestionStatus.FAILED
    )
    session.flush()
    return result
