from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import routes_auth, routes_chat, routes_community, routes_documents, routes_health
from app.config import BASE_DIR, Settings, get_settings
from app.core.logging import configure_logging
from app.core.rate_limit import EphemeralRateLimiter
from app.db.session import dispose_db, get_session_factory, init_db
from app.seed.seed_data import seed_sample_circulars
from app.services.auth_service import bootstrap_staff_user
from app.services.chat_service import ChatService
from app.services.document_service import DocumentService
from app.services.embeddings import build_embedding_provider
from app.services.generator import build_answer_generator
from app.services.metrics_buffer import BufferedMetricsAggregator
from app.services.otp_service import ComplaintOTPService
from app.services.thumbnail_service import ThumbnailService
from app.services.vector_store import HybridVectorStore

logger = logging.getLogger(__name__)


def create_app(override_settings: Settings | None = None) -> FastAPI:
    settings = override_settings or get_settings()
    configure_logging(
        level=settings.log_level,
        json_mode=(settings.app_env == "production"),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.storage_dir.mkdir(parents=True, exist_ok=True)
        init_db(settings.database_url, create_tables=True)

        embedder = build_embedding_provider(settings)
        vector_store = HybridVectorStore()
        generator = build_answer_generator(settings)
        thumbnail_service = ThumbnailService(settings.storage_dir)
        metrics_buffer = BufferedMetricsAggregator(flush_interval_seconds=10.0)
        doc_service = DocumentService(
            settings=settings,
            embedder=embedder,
            vector_store=vector_store,
            thumbnail_service=thumbnail_service,
        )
        chat_service = ChatService(
            settings=settings,
            embedder=embedder,
            vector_store=vector_store,
            generator=generator,
            metrics_buffer=metrics_buffer,
        )

        app.state.settings = settings
        app.state.embedder = embedder
        app.state.vector_store = vector_store
        app.state.generator = generator
        app.state.thumbnail_service = thumbnail_service
        app.state.metrics_buffer = metrics_buffer
        app.state.document_service = doc_service
        app.state.chat_service = chat_service
        app.state.otp_service = ComplaintOTPService()
        app.state.rate_limiter = EphemeralRateLimiter()

        db = get_session_factory()()
        try:
            bootstrap_staff_user(db, settings)
            seed_sample_circulars(db, doc_service, settings)
            doc_service.refresh_kb_meta(db)
            loaded = vector_store.reload(db)
            logger.info(
                "Startup complete: env=%s embedder=%s generator=%s indexed_chunks=%d",
                settings.app_env,
                embedder.model_name,
                generator.provider_name,
                loaded,
            )
        finally:
            db.close()

        yield
        try:
            metrics_buffer.flush_with_factory(get_session_factory())
        except Exception:
            pass
        dispose_db()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "24/7 bilingual (English, Telugu, Tenglish) zero-PII student helpdesk and "
            "official circular knowledge base backend for Raghu Institute of Science & Technology."
        ),
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    # Security & privacy headers on every response
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["X-Privacy-Policy"] = "zero-pii-no-query-retention"
        if request.url.path.startswith("/api/") and "cache-control" not in {k.lower() for k in response.headers.keys()}:
            response.headers["Cache-Control"] = "no-store"
        return response

    # Global unhandled exception handler (never leak stack traces or PII)
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.error("Unhandled server error: %s", type(exc).__name__, exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal server error occurred. Please try again later."},
        )

    # Register API routers
    app.include_router(routes_health.router)
    app.include_router(routes_auth.router)
    app.include_router(routes_chat.router)
    app.include_router(routes_documents.router)
    app.include_router(routes_community.router)

    # Serve the wired Stitch web UI directly from FastAPI if present
    frontend_dir: Path = BASE_DIR / "frontend"
    if frontend_dir.exists():
        app.mount("/app", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

        @app.get("/", include_in_schema=False)
        def root_redirect():
            return RedirectResponse(url="/app/student-chat-desktop/index.html")
    else:
        @app.get("/", include_in_schema=False)
        def root_info():
            return {"service": settings.app_name, "docs": "/api/docs", "health": "/api/health"}

    return app


app = create_app()
