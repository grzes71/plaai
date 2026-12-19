"""AI budget: monthly and per-run limits, spending from the ai_call ledger (A-01).

docs/AGENT_DESIGN.md, "Budżet LLM": before a run the cost is estimated and a run whose
estimate exceeds the remaining budget does not start (BUDGET_EXCEEDED). During a run, once the
per-run or monthly limit is reached, the current call finishes and the workflow stops with
STOPPED_BUDGET, keeping the results it has.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.app_config import Budget
from app.models.ai import AICall


class BudgetStop(Exception):
    """The per-run or monthly limit was reached during a run."""


def month_start(now: datetime | None = None) -> datetime:
    now = now or datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def spent_this_month(session: Session, now: datetime | None = None) -> float:
    total = session.execute(
        select(func.coalesce(func.sum(AICall.cost_usd), 0.0)).where(
            AICall.created_at >= month_start(now)
        )
    ).scalar_one()
    return float(total)


def spent_by_run(session: Session, run_id: uuid.UUID) -> float:
    total = session.execute(
        select(func.coalesce(func.sum(AICall.cost_usd), 0.0)).where(
            AICall.analysis_run_id == run_id
        )
    ).scalar_one()
    return float(total)


@dataclass
class BudgetGuard:
    """Tracks spending of one run against the run and monthly limits."""

    limits: Budget
    month_spent_at_start: float
    run_limit_usd: float
    run_spent: float = 0.0

    @classmethod
    def for_run(cls, session: Session, limits: Budget, run_limit: float | None) -> "BudgetGuard":
        limit = limits.per_run_usd if run_limit is None else min(run_limit, limits.per_run_usd)
        return cls(limits, spent_this_month(session), limit)

    @property
    def month_remaining(self) -> float:
        return max(0.0, self.limits.monthly_usd - self.month_spent_at_start - self.run_spent)

    @property
    def run_remaining(self) -> float:
        return max(0.0, self.run_limit_usd - self.run_spent)

    @property
    def remaining(self) -> float:
        return min(self.month_remaining, self.run_remaining)

    def check(self) -> None:
        """Raise BudgetStop before a new paid call when a limit is already reached."""
        if self.run_remaining <= 0:
            raise BudgetStop(f"per-run limit {self.run_limit_usd:.2f} USD reached")
        if self.month_remaining <= 0:
            raise BudgetStop(f"monthly limit {self.limits.monthly_usd:.2f} USD reached")

    def charge(self, cost: float) -> None:
        self.run_spent += cost
