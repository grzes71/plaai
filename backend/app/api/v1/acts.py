import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.core.errors import AppError, ErrorCode
from app.jobs import queue
from app.jobs.corpus import SYNC_CORPUS_JOB
from app.models.job import JobStatus
from app.models.legal import (
    InForce,
    IngestionStatus,
    LegalAct,
    LegalActVersion,
    LegalProvision,
    LegalReference,
    ParseQuality,
    ReferenceType,
    ResolutionStatus,
    TextKind,
)
from app.schemas.common import Page, PageParams
from app.services.analysis import analysed_version

router = APIRouter(prefix="/acts", tags=["acts"])


class ActVersionOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    version_identifier: str
    text_kind: TextKind
    source_eli: str
    valid_from: date | None
    valid_until: date | None
    publication_date: date | None
    source_url: str
    content_hash: str
    ingestion_status: IngestionStatus
    parse_quality: ParseQuality | None
    is_current: bool
    fetched_at: datetime


class ActOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    eli_identifier: str
    title: str
    short_title: str | None
    act_type: str | None
    journal_year: int
    journal_position: int
    in_force: InForce
    source_status: str | None
    corpus_priority: int | None
    domain: str | None
    promulgation_date: date | None
    effective_from: date | None
    effective_until: date | None
    source_url: str
    version_selection: dict[str, Any] | None = None
    versions: list[ActVersionOut]
    updated_at: datetime

    @classmethod
    def build(cls, act: LegalAct) -> "ActOut":
        out = cls.model_validate(act)
        out.version_selection = (act.source_metadata or {}).get("version_selection")
        return out


class SyncRequest(BaseModel):
    scope: Literal["starter", "enabled"] = "starter"
    legal_as_of: date | None = None


class JobAccepted(BaseModel):
    job_id: uuid.UUID
    status: JobStatus
    estimated_cost_usd: float = 0.0


@router.get("", response_model=Page[ActOut])
def list_acts(
    _: CurrentUser, db: DbSession, params: Annotated[PageParams, Depends()]
) -> Page[ActOut]:
    total = db.execute(select(func.count()).select_from(LegalAct)).scalar_one()
    rows = (
        db.execute(
            select(LegalAct)
            .order_by(LegalAct.corpus_priority, LegalAct.title)
            .offset(params.offset)
            .limit(params.page_size)
        )
        .scalars()
        .all()
    )
    return Page[ActOut](
        items=[ActOut.build(r) for r in rows],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


@router.post("/sync", response_model=JobAccepted, status_code=202)
def sync_acts(body: SyncRequest, _: CurrentUser, db: DbSession) -> JobAccepted:
    """Queue synchronisation of the corpus from the Sejm ELI API. No AI cost."""
    payload: dict[str, Any] = {"scope": body.scope}
    if body.legal_as_of:
        payload["legal_as_of"] = body.legal_as_of.isoformat()
    job = queue.enqueue(db, SYNC_CORPUS_JOB, payload, max_attempts=2)
    return JobAccepted(job_id=job.id, status=job.status)


@router.get("/{act_id}", response_model=ActOut)
def get_act(act_id: uuid.UUID, _: CurrentUser, db: DbSession) -> ActOut:
    act = db.get(LegalAct, act_id)
    if act is None:
        raise AppError(404, ErrorCode.NOT_FOUND, "Nie znaleziono aktu")
    return ActOut.build(act)


@router.get("/{act_id}/versions", response_model=list[ActVersionOut])
def list_versions(act_id: uuid.UUID, _: CurrentUser, db: DbSession) -> list[ActVersionOut]:
    if db.get(LegalAct, act_id) is None:
        raise AppError(404, ErrorCode.NOT_FOUND, "Nie znaleziono aktu")
    rows = db.execute(
        select(LegalActVersion)
        .where(LegalActVersion.legal_act_id == act_id)
        .order_by(LegalActVersion.created_at)
    ).scalars()
    return [ActVersionOut.model_validate(r) for r in rows]


class ReferenceOut(BaseModel):
    reference_text: str
    target_logical_id: str | None
    target_act_id: uuid.UUID | None
    reference_type: ReferenceType
    resolution_status: ResolutionStatus


class ProvisionOut(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    logical_provision_id: str
    parent_id: uuid.UUID | None
    provision_type: str
    number: str | None
    ordinal: int
    original_text: str
    is_repealed: bool
    references: list[ReferenceOut] = []


class StructureOut(BaseModel):
    act: ActOut
    version: ActVersionOut | None
    parse_report: dict[str, Any] | None
    provisions: list[ProvisionOut]


def _version_for(
    db: DbSession, act: LegalAct, version_id: uuid.UUID | None
) -> LegalActVersion | None:
    if version_id is not None:
        version = db.get(LegalActVersion, version_id)
        if version is None or version.legal_act_id != act.id:
            raise AppError(404, ErrorCode.NOT_FOUND, "Nie znaleziono wersji aktu")
        return version
    return analysed_version(db, act)


def _provisions(
    db: DbSession, version: LegalActVersion, offset: int = 0, limit: int | None = None
) -> list[ProvisionOut]:
    query = (
        select(LegalProvision)
        .where(LegalProvision.legal_act_version_id == version.id)
        .order_by(LegalProvision.ordinal)
        .offset(offset)
    )
    if limit is not None:
        query = query.limit(limit)
    rows = list(db.execute(query).scalars())
    refs: dict[uuid.UUID, list[ReferenceOut]] = {}
    for ref in db.execute(
        select(LegalReference).where(LegalReference.source_provision_id.in_([r.id for r in rows]))
    ).scalars():
        refs.setdefault(ref.source_provision_id, []).append(
            ReferenceOut(
                reference_text=ref.reference_text,
                target_logical_id=ref.target_logical_id,
                target_act_id=ref.target_act_id,
                reference_type=ref.reference_type,
                resolution_status=ref.resolution_status,
            )
        )
    out = []
    for row in rows:
        item = ProvisionOut.model_validate(row)
        item.references = refs.get(row.id, [])
        out.append(item)
    return out


@router.get("/{act_id}/provisions", response_model=Page[ProvisionOut])
def list_provisions(
    act_id: uuid.UUID,
    _: CurrentUser,
    db: DbSession,
    params: Annotated[PageParams, Depends()],
    version_id: uuid.UUID | None = None,
) -> Page[ProvisionOut]:
    act = db.get(LegalAct, act_id)
    if act is None:
        raise AppError(404, ErrorCode.NOT_FOUND, "Nie znaleziono aktu")
    version = _version_for(db, act, version_id)
    if version is None:
        return Page[ProvisionOut](items=[], page=params.page, page_size=params.page_size, total=0)
    total = db.execute(
        select(func.count()).where(LegalProvision.legal_act_version_id == version.id)
    ).scalar_one()
    return Page[ProvisionOut](
        items=_provisions(db, version, params.offset, params.page_size),
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


@router.get("/{act_id}/structure", response_model=StructureOut)
def act_structure(
    act_id: uuid.UUID, _: CurrentUser, db: DbSession, version_id: uuid.UUID | None = None
) -> StructureOut:
    """All provisions of the analysed (or given) version with their references, for the act view."""
    act = db.get(LegalAct, act_id)
    if act is None:
        raise AppError(404, ErrorCode.NOT_FOUND, "Nie znaleziono aktu")
    version = _version_for(db, act, version_id)
    return StructureOut(
        act=ActOut.build(act),
        version=ActVersionOut.model_validate(version) if version else None,
        parse_report=version.parse_report if version else None,
        provisions=_provisions(db, version) if version else [],
    )
