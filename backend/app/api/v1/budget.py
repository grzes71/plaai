"""AI budget: limit, spending this month, cost of recent runs (A-01)."""

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession
from app.core.app_config import get_app_config
from app.core.config import get_settings
from app.models.ai import AICall
from app.models.issues import AnalysisRun
from app.services.budget import month_start

router = APIRouter(prefix="/budget", tags=["budget"])


class ModelSpend(BaseModel):
    provider: str
    model: str
    calls: int
    cached_calls: int
    cost_usd: float


class RunCost(BaseModel):
    id: str
    analysis_type: str
    status: str
    cost_usd: float
    created_at: datetime


class BudgetOut(BaseModel):
    month_start: datetime
    monthly_limit_usd: float
    per_run_limit_usd: float
    spent_usd: float
    remaining_usd: float
    used_ratio: float
    calls: int
    cached_calls: int
    by_model: list[ModelSpend]
    recent_runs: list[RunCost]
    ai_configured: bool
    provider: str
    chat_model: str
    reviewer_model: str
    embedding_model: str


@router.get("", response_model=BudgetOut)
def get_budget(_: CurrentUser, db: DbSession) -> BudgetOut:
    config, settings = get_app_config(), get_settings()
    since = month_start()
    rows = db.execute(
        select(
            AICall.provider,
            AICall.model,
            func.count(),
            func.count().filter(AICall.cached.is_(True)),
            func.coalesce(func.sum(AICall.cost_usd), 0.0),
        )
        .where(AICall.created_at >= since)
        .group_by(AICall.provider, AICall.model)
        .order_by(AICall.provider, AICall.model)
    ).all()
    by_model = [
        ModelSpend(provider=p, model=m, calls=n, cached_calls=c, cost_usd=round(float(s), 6))
        for p, m, n, c, s in rows
    ]
    spent = sum(m.cost_usd for m in by_model)
    limit = config.analysis.budget.monthly_usd
    runs = db.execute(
        select(AnalysisRun).order_by(AnalysisRun.created_at.desc()).limit(5)
    ).scalars()
    chat = settings.chat_model
    embedding = settings.embedding_model
    return BudgetOut(
        month_start=since,
        monthly_limit_usd=limit,
        per_run_limit_usd=config.analysis.budget.per_run_usd,
        spent_usd=round(spent, 6),
        remaining_usd=round(max(0.0, limit - spent), 6),
        used_ratio=round(min(1.0, spent / limit), 4) if limit else 0.0,
        calls=sum(m.calls for m in by_model),
        cached_calls=sum(m.cached_calls for m in by_model),
        by_model=by_model,
        recent_runs=[
            RunCost(
                id=str(r.id),
                analysis_type=r.analysis_type,
                status=r.status.value,
                cost_usd=round(r.estimated_cost or 0.0, 6),
                created_at=r.created_at,
            )
            for r in runs
        ],
        ai_configured=chat.is_configured,
        provider=chat.provider,
        chat_model=chat.model,
        reviewer_model=settings.reviewer_model.model,
        embedding_model=embedding.price_key if embedding.is_configured else "",
    )
