from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import get_current_user, get_session_signer
from app.api.v1.router import api_router
from app.core.app_config import get_app_config
from app.core.config import get_settings
from app.core.errors import ErrorCode, error_body, install_error_handlers
from app.core.logging import configure_logging, get_logger
from app.db.session import get_engine

log = get_logger("app")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    get_app_config()  # fail fast on invalid config/*.yaml
    get_session_signer()  # fail fast on missing SESSION_SECRET
    log.info("app.started", env=settings.app_env)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="PLAAI API",
        version="0.1.0",
        lifespan=lifespan,
        # In production the docs are served only to a logged-in user (see below).
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    install_error_handlers(app)
    app.include_router(api_router)

    if settings.is_production:

        @app.get("/openapi.json", include_in_schema=False, dependencies=[Depends(get_current_user)])
        def openapi_json() -> JSONResponse:
            return JSONResponse(app.openapi())

        @app.get("/docs", include_in_schema=False, dependencies=[Depends(get_current_user)])
        def docs():
            return get_swagger_ui_html(openapi_url="/openapi.json", title="PLAAI API")

    @app.get("/health", tags=["system"])
    def health() -> JSONResponse:
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001 - any database failure means unhealthy
            log.warning("health.database_unavailable")
            return JSONResponse(
                status_code=503,
                content=error_body(ErrorCode.SERVICE_UNAVAILABLE, "Baza danych niedostępna"),
            )
        return JSONResponse({"status": "ok"})

    return app


app = create_app()
