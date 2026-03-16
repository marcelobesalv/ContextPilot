"""ContextPilot FastAPI application — API root and middleware configuration."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from contextpilot import __version__
from contextpilot.api.models import init_db
from contextpilot.api.routes import files as files_router
from contextpilot.api.routes import scans as scans_router
from contextpilot.api.routes import settings as settings_router

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lifespan (startup / shutdown)
# ---------------------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Application lifespan handler — initialise DB on startup.

    Args:
        app: The FastAPI application instance.

    Yields:
        Control to the running application.
    """
    logger.info("ContextPilot API v%s starting …", __version__)
    init_db()
    yield
    logger.info("ContextPilot API shutting down.")


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------


def create_app() -> FastAPI:
    """Create and configure the FastAPI application.

    Returns:
        Fully configured :class:`fastapi.FastAPI` instance.
    """
    application = FastAPI(
        title="ContextPilot API",
        description=(
            "REST API for ContextPilot — manage repository scans, file relevance scores, "
            "and user settings for AI-powered context bundle generation."
        ),
        version=__version__,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    # ── CORS ─────────────────────────────────────────────────────────────
    allowed_origins = os.environ.get(
        "CONTEXTPILOT_CORS_ORIGINS",
        "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173",
    ).split(",")

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in allowed_origins],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── API routers ───────────────────────────────────────────────────────
    application.include_router(scans_router.router, prefix="/api/scans", tags=["Scans"])
    application.include_router(files_router.router, prefix="/api/files", tags=["Files"])
    application.include_router(settings_router.router, prefix="/api/settings", tags=["Settings"])

    # ── Static web UI (optional — only when the build exists) ────────────
    web_build = Path(__file__).parent.parent.parent / "web" / "dist"
    if web_build.exists():
        application.mount("/assets", StaticFiles(directory=web_build / "assets"), name="assets")

        @application.get("/{full_path:path}", include_in_schema=False)
        async def spa_fallback(full_path: str) -> HTMLResponse:
            """Serve the React SPA for all non-API routes."""
            index = (web_build / "index.html").read_text(encoding="utf-8")
            return HTMLResponse(content=index)

    # ── Health endpoint ───────────────────────────────────────────────────
    @application.get("/api/health", tags=["Meta"], summary="Health check")
    async def health() -> dict:
        """Return API status and version information."""
        return {"status": "ok", "version": __version__}

    return application


app = create_app()
