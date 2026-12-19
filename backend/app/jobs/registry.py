"""Registry of background job handlers. A handler receives the job payload and returns a result."""

from collections.abc import Callable
from typing import Any

JobHandler = Callable[[dict[str, Any]], dict[str, Any] | None]

_HANDLERS: dict[str, JobHandler] = {}


def job_handler(job_type: str) -> Callable[[JobHandler], JobHandler]:
    def register(func: JobHandler) -> JobHandler:
        if job_type in _HANDLERS:
            raise ValueError(f"job type already registered: {job_type}")
        _HANDLERS[job_type] = func
        return func

    return register


def get_handler(job_type: str) -> JobHandler | None:
    return _HANDLERS.get(job_type)


def registered_types() -> list[str]:
    return sorted(_HANDLERS)


@job_handler("noop")
def noop(payload: dict[str, Any]) -> dict[str, Any]:
    """Diagnostic job: echoes its payload. Used to check that the worker runs."""
    return {"echo": payload}


# Domain job handlers register themselves on import.
from app.jobs import analysis, corpus  # noqa: E402, F401
