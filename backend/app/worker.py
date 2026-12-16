"""Background worker: python -m app.worker"""

import signal
import threading
import traceback
from pathlib import Path

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import get_sessionmaker
from app.jobs import queue
from app.jobs.registry import get_handler

POLL_INTERVAL_SECONDS = 2.0
HEARTBEAT_INTERVAL_SECONDS = 30.0
# Touched on every loop iteration; the container healthcheck checks its age.
ALIVE_FILE = Path("/tmp/plaai-worker.alive")  # noqa: S108

log = get_logger("worker")


class Worker:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._sessionmaker = get_sessionmaker()

    def stop(self, *_: object) -> None:
        log.info("worker.stopping")
        self._stop.set()

    def run_once(self) -> bool:
        """Process at most one job. Returns True when a job was processed."""
        with self._sessionmaker() as session:
            job = queue.claim_next(session)
            if job is None:
                return False
            log.info("job.started", job_id=str(job.id), type=job.type, attempt=job.attempts)
            handler = get_handler(job.type)
            if handler is None:
                job.max_attempts = job.attempts
                queue.fail(session, job, f"unknown job type: {job.type}")
                log.error("job.unknown_type", job_id=str(job.id), type=job.type)
                return True
            beat = self._start_heartbeat(job.id)
            try:
                result = handler(dict(job.payload))
            except Exception as exc:  # noqa: BLE001 - every failure is recorded on the job
                queue.fail(session, job, f"{exc}\n{traceback.format_exc()}")
                log.exception("job.failed", job_id=str(job.id), type=job.type)
            else:
                queue.complete(session, job, result)
                log.info("job.succeeded", job_id=str(job.id), type=job.type)
            finally:
                beat.set()
            return True

    def _start_heartbeat(self, job_id) -> threading.Event:
        done = threading.Event()

        def beat() -> None:
            while not done.wait(HEARTBEAT_INTERVAL_SECONDS):
                with self._sessionmaker() as session:
                    queue.heartbeat(session, job_id)

        threading.Thread(target=beat, daemon=True).start()
        return done

    def run_forever(self) -> None:
        log.info("worker.started")
        while not self._stop.is_set():
            ALIVE_FILE.touch()
            with self._sessionmaker() as session:
                recovered = queue.recover_stale(session)
                if recovered:
                    log.warning("jobs.recovered", count=recovered)
            if not self.run_once():
                self._stop.wait(POLL_INTERVAL_SECONDS)
        log.info("worker.stopped")


def main() -> None:
    configure_logging(get_settings().log_level)
    worker = Worker()
    signal.signal(signal.SIGTERM, worker.stop)
    signal.signal(signal.SIGINT, worker.stop)
    worker.run_forever()


if __name__ == "__main__":
    main()
