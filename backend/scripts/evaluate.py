"""Evaluate an analysis run against the Golden Dataset (backend/tests/golden).

Start the analysis first (UI: Analizy, or POST /api/v1/analyses); it uses the AI budget.
Evaluation itself only reads the database.

Usage (inside the backend container, or with DATABASE_URL set):
    python scripts/evaluate.py                    # latest finished run
    python scripts/evaluate.py --run <uuid>       # a given run
    python scripts/evaluate.py --approved-only    # only cases approved by the owner
    python scripts/evaluate.py --stability <uuid> <uuid>   # priority stability of two runs (A-08)

Each evaluation is saved to tests/golden/results/<date>-<run>.json and compared with the newest
earlier result.
"""

import argparse
import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.db.session import get_sessionmaker  # noqa: E402
from app.models.issues import AnalysisRun, AnalysisStatus  # noqa: E402
from app.services import evaluation  # noqa: E402

RESULTS = evaluation.GOLDEN_DIR / "results"


def pick_run(session, run_id: str | None) -> AnalysisRun:  # type: ignore[no-untyped-def]
    if run_id:
        run = session.get(AnalysisRun, uuid.UUID(run_id))
        if run is None:
            raise SystemExit(f"Nie ma uruchomienia {run_id}")
        return run
    run = session.scalars(
        select(AnalysisRun)
        .where(AnalysisRun.status.in_([AnalysisStatus.SUCCEEDED, AnalysisStatus.STOPPED_BUDGET]))
        .order_by(AnalysisRun.finished_at.desc().nulls_last())
        .limit(1)
    ).first()
    if run is None:
        raise SystemExit("Brak zakończonych uruchomień analizy.")
    return run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run")
    parser.add_argument("--approved-only", action="store_true")
    parser.add_argument("--stability", nargs=2, metavar=("RUN_A", "RUN_B"))
    parser.add_argument("--no-save", action="store_true")
    parser.add_argument("--results-dir", type=Path, default=RESULTS)
    args = parser.parse_args()

    with get_sessionmaker()() as session:
        if args.stability:
            a, b = (evaluation.load_run_issues(session, uuid.UUID(r)) for r in args.stability)
            print(json.dumps(evaluation.stability(a, b), ensure_ascii=False, indent=2))
            return 0

        run = pick_run(session, args.run)
        cases = evaluation.load_golden(approved_only=args.approved_only)
        if not cases:
            raise SystemExit("Golden Dataset jest pusty (lub brak zatwierdzonych przypadków).")
        report = evaluation.evaluate(
            cases, evaluation.load_run_issues(session, run.id), evaluation.run_summary(run)
        ).as_dict()

    results: Path = args.results_dir
    previous_files = sorted(results.glob("*.json")) if results.is_dir() else []
    if previous_files:
        previous = json.loads(previous_files[-1].read_text(encoding="utf-8"))
        report["compared_with"] = previous_files[-1].name
        report["delta"] = evaluation.compare(report, previous)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not args.no_save:
        results.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
        target = results / f"{stamp}-{str(run.id)[:8]}.json"
        target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nZapisano: {target}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
