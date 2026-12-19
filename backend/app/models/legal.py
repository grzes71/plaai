"""Legal corpus entities: acts, act versions, provisions and references (docs/DATA_MODEL.md)."""

import enum
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _enum(cls: type[enum.Enum], name: str) -> Enum:
    return Enum(cls, name=name, native_enum=False, length=32)


class InForce(enum.StrEnum):
    IN_FORCE = "IN_FORCE"
    NOT_IN_FORCE = "NOT_IN_FORCE"
    UNKNOWN = "UNKNOWN"


class TextKind(enum.StrEnum):
    ORIGINAL = "ORIGINAL"
    CONSOLIDATED = "CONSOLIDATED"
    UNIFIED = "UNIFIED"


class IngestionStatus(enum.StrEnum):
    FETCHED = "FETCHED"
    PARSED = "PARSED"
    NO_HTML_TEXT = "NO_HTML_TEXT"
    FAILED = "FAILED"


class ParseQuality(enum.StrEnum):
    OK = "OK"
    DEGRADED = "DEGRADED"
    FAILED = "FAILED"


class ReferenceType(enum.StrEnum):
    INTERNAL = "INTERNAL"
    EXTERNAL = "EXTERNAL"
    DYNAMIC = "DYNAMIC"
    STATIC = "STATIC"
    BLANKET = "BLANKET"
    DELEGATION = "DELEGATION"


class ResolutionStatus(enum.StrEnum):
    RESOLVED = "RESOLVED"
    TARGET_MISSING = "TARGET_MISSING"
    TARGET_REPEALED = "TARGET_REPEALED"
    ACT_OUTSIDE_CORPUS = "ACT_OUTSIDE_CORPUS"
    UNRESOLVED = "UNRESOLVED"


class LegalAct(Base):
    __tablename__ = "legal_act"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    eli_identifier: Mapped[str] = mapped_column(String(64), unique=True)
    title: Mapped[str] = mapped_column(Text)
    short_title: Mapped[str | None] = mapped_column(String(255))
    act_type: Mapped[str | None] = mapped_column(String(64))
    journal_number: Mapped[int | None] = mapped_column(Integer)
    journal_year: Mapped[int] = mapped_column(Integer)
    journal_position: Mapped[int] = mapped_column(Integer)
    in_force: Mapped[InForce] = mapped_column(_enum(InForce, "in_force"), default=InForce.UNKNOWN)
    source_status: Mapped[str | None] = mapped_column(String(128))
    source_change_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    corpus_priority: Mapped[int | None] = mapped_column(Integer)
    domain: Mapped[str | None] = mapped_column(String(128))
    promulgation_date: Mapped[date | None] = mapped_column(Date)
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_until: Mapped[date | None] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text)
    source_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    versions: Mapped[list["LegalActVersion"]] = relationship(
        back_populates="act", order_by="LegalActVersion.created_at"
    )


class LegalActVersion(Base):
    __tablename__ = "legal_act_version"
    __table_args__ = (UniqueConstraint("legal_act_id", "source_eli", "content_hash"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    legal_act_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_act.id", ondelete="CASCADE"), index=True
    )
    version_identifier: Mapped[str] = mapped_column(String(128))
    text_kind: Mapped[TextKind] = mapped_column(_enum(TextKind, "text_kind"))
    source_eli: Mapped[str] = mapped_column(String(64))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    publication_date: Mapped[date | None] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    raw_content: Mapped[str] = mapped_column(Text)
    parser_version: Mapped[str | None] = mapped_column(String(32))
    ingestion_status: Mapped[IngestionStatus] = mapped_column(
        _enum(IngestionStatus, "ingestion_status"), default=IngestionStatus.FETCHED
    )
    parse_quality: Mapped[ParseQuality | None] = mapped_column(_enum(ParseQuality, "parse_quality"))
    parse_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    act: Mapped[LegalAct] = relationship(back_populates="versions")


class LegalProvision(Base):
    __tablename__ = "legal_provision"
    __table_args__ = (UniqueConstraint("legal_act_version_id", "logical_provision_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    legal_act_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_act_version.id", ondelete="CASCADE"), index=True
    )
    logical_provision_id: Mapped[str] = mapped_column(String(255), index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("legal_provision.id", ondelete="CASCADE")
    )
    provision_type: Mapped[str] = mapped_column(String(32))
    number: Mapped[str | None] = mapped_column(String(32))
    ordinal: Mapped[int] = mapped_column(Integer)
    original_text: Mapped[str] = mapped_column(Text)
    normalized_text: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    start_offset: Mapped[int] = mapped_column(Integer)
    end_offset: Mapped[int] = mapped_column(Integer)
    is_repealed: Mapped[bool] = mapped_column(Boolean, default=False)


class LegalReference(Base):
    __tablename__ = "legal_reference"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_provision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_provision.id", ondelete="CASCADE"), index=True
    )
    target_act_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("legal_act.id", ondelete="SET NULL")
    )
    target_provision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("legal_provision.id", ondelete="SET NULL")
    )
    target_logical_id: Mapped[str | None] = mapped_column(String(255))
    reference_text: Mapped[str] = mapped_column(Text)
    reference_type: Mapped[ReferenceType] = mapped_column(_enum(ReferenceType, "reference_type"))
    resolution_status: Mapped[ResolutionStatus] = mapped_column(
        _enum(ResolutionStatus, "resolution_status")
    )
    start_offset: Mapped[int | None] = mapped_column(Integer)
    end_offset: Mapped[int | None] = mapped_column(Integer)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)


class LegalDefinition(Base):
    """Legal definition found in a provision of an analysed act version (A-04)."""

    __tablename__ = "legal_definition"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    legal_act_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_act_version.id", ondelete="CASCADE"), index=True
    )
    source_provision_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("legal_provision.id", ondelete="CASCADE")
    )
    logical_provision_id: Mapped[str] = mapped_column(String(255))
    defined_term: Mapped[str] = mapped_column(Text)
    term_lemma: Mapped[str] = mapped_column(String(255), index=True)
    definition_text: Mapped[str] = mapped_column(Text)
    normalized_definition: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    definition_kind: Mapped[str] = mapped_column(String(32))  # GLOSSARY | INLINE
    scope_type: Mapped[str] = mapped_column(String(32))  # ACT | DIVISION | CHAPTER | ...
    scope_description: Mapped[str] = mapped_column(Text)
    scope_act_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("legal_act.id", ondelete="CASCADE")
    )
    scope_provision_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    refers_to_other_act: Mapped[bool] = mapped_column(Boolean, default=False)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
