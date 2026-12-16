import threading
from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.db.session import get_sessionmaker
from app.jobs import queue
from app.models.job import Job, JobStatus
from app.worker import Worker


def test_noop_job_runs_in_worker(logged_in) -> None:
    response = logged_in.post("/api/v1/jobs", json={"type": "noop", "payload": {"x": 1}})
    assert response.status_code == 202
    job_id = response.json()["id"]
    assert response.json()["status"] == "QUEUED"

    assert Worker().run_once() is True

    job = logged_in.get(f"/api/v1/jobs/{job_id}").json()
    assert job["status"] == "SUCCEEDED"
    assert job["result"] == {"echo": {"x": 1}}

    listing = logged_in.get("/api/v1/jobs?page=1&page_size=10").json()
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == job_id


def test_unknown_job_type_is_rejected(logged_in) -> None:
    response = logged_in.post("/api/v1/jobs", json={"type": "does-not-exist"})
    assert response.status_code == 422
    assert "noop" in response.json()["error"]["details"]["allowed"]


def test_missing_job_returns_404(logged_in) -> None:
    response = logged_in.get("/api/v1/jobs/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


def test_two_workers_never_claim_the_same_job(db) -> None:
    for i in range(20):
        queue.enqueue(db, "noop", {"i": i})

    claimed: list[str] = []
    lock = threading.Lock()
    barrier = threading.Barrier(4)

    def claim_all() -> None:
        barrier.wait()
        while True:
            with get_sessionmaker()() as session:
                job = queue.claim_next(session)
                if job is None:
                    return
                with lock:
                    claimed.append(str(job.id))

    threads = [threading.Thread(target=claim_all) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(claimed) == 20
    assert len(set(claimed)) == 20


def test_job_of_crashed_worker_returns_to_queue(db) -> None:
    job = queue.enqueue(db, "noop", {})
    claimed = queue.claim_next(db)
    assert claimed is not None and claimed.id == job.id

    # Simulate a worker that died: its heartbeat stops and the lease expires.
    db.execute(
        update(Job)
        .where(Job.id == job.id)
        .values(heartbeat_at=datetime.now(UTC) - timedelta(minutes=10))
    )
    db.commit()

    assert queue.recover_stale(db) == 1
    db.refresh(job)
    assert job.status == JobStatus.QUEUED
    assert "lease expired" in (job.error or "")

    # It becomes due after the retry delay and is processed by the next worker.
    db.execute(update(Job).where(Job.id == job.id).values(scheduled_at=datetime.now(UTC)))
    db.commit()
    assert Worker().run_once() is True
    db.refresh(job)
    assert job.status == JobStatus.SUCCEEDED
    assert job.attempts == 2


def test_failing_job_is_retried_then_failed(db, monkeypatch) -> None:
    from app.jobs import registry

    def boom(_payload):
        raise RuntimeError("boom")

    monkeypatch.setitem(registry._HANDLERS, "boom", boom)
    job = queue.enqueue(db, "boom", {}, max_attempts=2)

    assert Worker().run_once() is True
    db.refresh(job)
    assert job.status == JobStatus.QUEUED
    assert job.scheduled_at > datetime.now(UTC)

    db.execute(update(Job).where(Job.id == job.id).values(scheduled_at=datetime.now(UTC)))
    db.commit()
    assert Worker().run_once() is True
    db.refresh(job)
    assert job.status == JobStatus.FAILED
    assert "boom" in (job.error or "")
