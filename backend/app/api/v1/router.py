from fastapi import APIRouter

from app.api.v1 import acts, auth, jobs

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(jobs.router)
api_router.include_router(acts.router)
