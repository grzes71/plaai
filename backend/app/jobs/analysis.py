"""Background job: run an analysis (M2: BROKEN_REFERENCE by rules, no LLM)."""

import uuid
from typing import Any

from app.core.app_config import get_app_config
from app.db.session import get_sessionmaker
from app.jobs.registry import job_handler
from app.models.issues import AnalysisRun
from app.services.analysis import execute_run

RUN_ANALYSIS_JOB = "run_analysis"


@job_handler(RUN_ANALYSIS_JOB)
def run_analysis_job(payload: dict[str, Any]) -> dict[str, Any]:
    with get_sessionmaker()() as session:
        run = session.get(AnalysisRun, uuid.UUID(payload["analysis_run_id"]))
        if run is None:
            raise ValueError(f"analysis run not found: {payload['analysis_run_id']}")
        execute_run(session, run, get_app_config())
        return {"analysis_run_id": str(run.id), "status": run.status.value, "stats": run.stats}
