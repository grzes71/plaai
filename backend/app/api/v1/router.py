from fastapi import APIRouter

from app.api.v1 import acts, analyses, auth, budget, dashboard, issues, jobs

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(jobs.router)
api_router.include_router(acts.router)
api_router.include_router(analyses.router)
api_router.include_router(issues.router)
api_router.include_router(dashboard.router)
api_router.include_router(budget.router)
