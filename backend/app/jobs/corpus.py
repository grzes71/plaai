"""Background job: synchronise the legal corpus from the Sejm ELI API (D-03)."""

import asyncio
from datetime import date
from typing import Any

from app.core.app_config import CorpusAct, get_app_config
from app.db.session import get_sessionmaker
from app.integrations.legal_sources.sejm_eli import SejmEliProvider
from app.jobs.registry import job_handler
from app.services.ingestion import sync_corpus

SYNC_CORPUS_JOB = "sync_corpus"
SCOPES = ("starter", "enabled")


def acts_for_scope(scope: str) -> list[CorpusAct]:
    acts = [a for a in get_app_config().corpus.acts if a.enabled and a.eli_id]
    if scope == "starter":
        acts = [a for a in acts if a.starter]
    return acts


async def _run(acts: list[CorpusAct], legal_as_of: date) -> list[dict[str, Any]]:
    provider = SejmEliProvider()
    try:
        with get_sessionmaker()() as session:
            results = await sync_corpus(session, provider, acts, legal_as_of)
    finally:
        await provider.aclose()
    return [r.__dict__ for r in results]


@job_handler(SYNC_CORPUS_JOB)
def sync_corpus_job(payload: dict[str, Any]) -> dict[str, Any]:
    scope = payload.get("scope", "starter")
    if scope not in SCOPES:
        raise ValueError(f"unknown scope: {scope}")
    legal_as_of = date.fromisoformat(payload.get("legal_as_of") or date.today().isoformat())
    acts = acts_for_scope(scope)
    return {"legal_as_of": legal_as_of.isoformat(), "acts": asyncio.run(_run(acts, legal_as_of))}
