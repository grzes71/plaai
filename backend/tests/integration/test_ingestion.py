import asyncio
from datetime import date

import httpx2
from sqlalchemy import func, select

from app.core.app_config import CorpusAct
from app.jobs.corpus import SYNC_CORPUS_JOB, acts_for_scope
from app.models.job import Job
from app.models.legal import LegalAct, LegalActVersion, TextKind
from app.services.ingestion import sync_corpus
from tests.eli_fixtures import fixture_provider, read_fixture

AS_OF = date(2026, 12, 19)
STARTER = [
    CorpusAct(short_name="Prawo budowlane", eli_id="DU/1994/414", enabled=True, priority=1),
    CorpusAct(
        short_name="Kodeks postępowania administracyjnego",
        eli_id="DU/1960/168",
        enabled=True,
        priority=1,
    ),
]


def sync(db, override=None):
    provider, _ = fixture_provider(override)
    return asyncio.run(sync_corpus(db, provider, STARTER, AS_OF))


def count(db, model):
    return db.execute(select(func.count()).select_from(model)).scalar_one()


def test_manifest_starter_acts_are_the_two_m2_acts():
    assert {a.eli_id for a in acts_for_scope("starter")} == {"DU/1994/414", "DU/1960/168"}
    assert len(acts_for_scope("enabled")) == 6


def test_sync_stores_acts_and_versions(db):
    results = sync(db)
    assert count(db, LegalAct) == 2
    pb = db.execute(select(LegalAct).where(LegalAct.eli_identifier == "DU/1994/414")).scalar_one()
    assert pb.title == "Ustawa z dnia 7 lipca 1994 r. - Prawo budowlane."
    assert pb.journal_year == 1994 and pb.journal_position == 414
    assert pb.source_metadata["version_selection"]["consolidated"] == "DU/2024/725"
    assert pb.source_metadata["version_selection"]["partial"] is True
    kinds = {v.text_kind: v for v in pb.versions}
    assert set(kinds) == {TextKind.ORIGINAL, TextKind.CONSOLIDATED}
    consolidated = kinds[TextKind.CONSOLIDATED]
    assert consolidated.source_eli == "DU/2024/725"
    assert consolidated.publication_date == date(2024, 5, 14)
    assert len(consolidated.content_hash) == 64
    assert all(len(r.created_versions) == 2 for r in results)


def test_second_sync_creates_no_duplicates(db):
    sync(db)
    results = sync(db)
    assert count(db, LegalAct) == 2
    assert count(db, LegalActVersion) == 4
    assert all(r.created_versions == [] for r in results)


def test_changed_source_text_creates_new_version_and_keeps_old(db):
    sync(db)
    original = read_fixture("acts/DU/2024/725/text.html").decode()

    def changed(request: httpx2.Request):
        if request.url.path.endswith("DU/2024/725/text.html"):
            return httpx2.Response(200, text=original.replace("Art.", "Art. ", 1))
        return None

    sync(db, changed)
    db.expire_all()
    rows = (
        db.execute(select(LegalActVersion).where(LegalActVersion.source_eli == "DU/2024/725"))
        .scalars()
        .all()
    )
    assert len(rows) == 2
    assert len({r.content_hash for r in rows}) == 2
    assert sorted(r.is_current for r in rows) == [False, True]
    assert all(r.raw_content for r in rows)


def test_acts_api(logged_in, db):
    sync(db)
    response = logged_in.get("/api/v1/acts")
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert all(len(a["versions"]) == 2 for a in body["items"])
    act_id = body["items"][0]["id"]
    assert logged_in.get(f"/api/v1/acts/{act_id}").status_code == 200
    assert len(logged_in.get(f"/api/v1/acts/{act_id}/versions").json()) == 2


def test_sync_endpoint_queues_job(logged_in, db):
    response = logged_in.post("/api/v1/acts/sync", json={})
    assert response.status_code == 202
    assert response.json()["status"] == "QUEUED"
    job = db.execute(select(Job)).scalar_one()
    assert job.type == SYNC_CORPUS_JOB
    assert job.payload == {"scope": "starter"}


def test_acts_require_login(client):
    assert client.get("/api/v1/acts").status_code == 401
