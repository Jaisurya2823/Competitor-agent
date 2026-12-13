"""api/main.py — FastAPI app. All heavy imports are lazy."""
from __future__ import annotations
import os
from contextlib import asynccontextmanager
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.config import settings

log = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("app.starting", env=settings.environment,
             llm=settings.effective_llm_provider,
             vector_store="pinecone" if settings.has_vector_store else "in-memory")

    # LangSmith
    if settings.langchain_tracing_v2 and settings.langchain_api_key:
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_API_KEY"]    = settings.langchain_api_key
        os.environ["LANGCHAIN_PROJECT"]    = settings.langchain_project

    # Sentry
    if settings.sentry_dsn:
        try:
            import sentry_sdk
            sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.environment,
                            traces_sample_rate=0.1)
        except ImportError:
            pass

    # DB tables — retry up to 5 times (DB may be slow to start)
    for attempt in range(5):
        try:
            from memory.database import create_tables
            await create_tables()
            log.info("database.ready")
            break
        except Exception as exc:
            if attempt == 4:
                log.error("database.failed_after_retries", error=str(exc))
            else:
                import asyncio
                await asyncio.sleep(3)

    log.info("app.ready", docs="http://localhost:8000/docs")
    yield
    log.info("app.shutdown")


def create_app() -> FastAPI:
    app = FastAPI(
        title="Competitor Analysis Agent",
        version="1.0.0",
        description="Production multi-agent competitor intelligence API",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    try:
        from api.middleware import setup_middleware
        setup_middleware(app)
    except Exception:
        pass

    # Routers — imported here to avoid circular imports
    from api.routers import analysis, reports, health
    app.include_router(analysis.router, prefix="/api/v1", tags=["Analysis"])
    app.include_router(reports.router,  prefix="/api/v1", tags=["Reports"])
    app.include_router(health.router,   tags=["Health"])

    # Frontend — served from the same origin, so no CORS or URL setup needed
    try:
        from pathlib import Path
        from fastapi.staticfiles import StaticFiles
        from fastapi.responses import RedirectResponse
        ui_dir = Path(__file__).resolve().parent.parent / "frontend"
        if ui_dir.exists():
            app.mount("/ui", StaticFiles(directory=str(ui_dir), html=True), name="ui")

            @app.get("/", include_in_schema=False)
            async def _root():
                return RedirectResponse(url="/ui/")
    except Exception as exc:
        log.warning("frontend.mount_failed", error=str(exc))

    # Prometheus metrics
    try:
        from prometheus_client import make_asgi_app
        app.mount("/metrics", make_asgi_app())
    except Exception:
        pass

    return app


app = create_app()
