"""
ExportConnect AI Engine — Unified FastAPI application entry point.
Modules: Catalogue Generation, Translation (NLP), Vision/Extraction.
"""

import os
import sys
from contextlib import asynccontextmanager
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables from .env file into os.environ
load_dotenv(Path(__file__).parent / ".env", override=True)



import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse

from config import get_settings, ConfigurationError

# ── Configure structlog ─────────────────────────────────────────────────
structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.StackInfoRenderer(),
        structlog.dev.set_exc_info,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
    wrapper_class=structlog.make_filtering_bound_logger(0),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)

# OpenTelemetry / ChromaDB (RAG) — fail fast with a clear log on broken Anaconda stacks
try:
    from opentelemetry.context import _ON_EMIT_RECURSION_COUNT_KEY  # noqa: F401
except ImportError as _otel_exc:
    logger.error(
        "opentelemetry_incompatible_at_startup",
        error=str(_otel_exc),
        fix_cmd=(
            "pip install 'opentelemetry-api==1.41.1' 'opentelemetry-sdk==1.41.1' "
            "'opentelemetry-semantic-conventions==0.62b1'"
        ),
    )

# ── Validate config at import time ──────────────────────────────────────
try:
    settings = get_settings()
except ConfigurationError as e:
    print(f"FATAL: {e}")
    raise SystemExit(1) from e


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan — startup and shutdown events."""
    # Startup
    logger.info("app_starting", version=settings.APP_VERSION, debug=settings.DEBUG)

    # Create required directories
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.OUTPUT_DIR).mkdir(parents=True, exist_ok=True)

    # Create static directory if needed
    static_dir = Path(__file__).parent / "static"
    static_dir.mkdir(exist_ok=True)

    # Initialize database tables (dev convenience)
    from database import init_db
    await init_db()

    logger.info("app_started")
    yield

    # Shutdown
    from database import close_db
    await close_db()
    logger.info("app_stopped")


# ── Create FastAPI app ──────────────────────────────────────────────────
app = FastAPI(
    title="ExportConnect AI Engine",
    description=(
        "Unified B2B export platform: image extraction, translation, "
        "and professional multilingual catalogue generation for Algerian exporters."
    ),
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

# ── CORS Middleware ─────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Mount static files ──────────────────────────────────────────────────
static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# ── Register API routes ─────────────────────────────────────────────────────
from modules.catalogue.api.routes.generation import router as generation_router
from modules.catalogue.api.routes.patch import router as patch_router
from modules.catalogue.api.routes.products import router as products_router
from modules.catalogue.api.routes.health import router as health_router
# from modules.catalogue.api.routes.company import router as company_router
from modules.catalogue.api.routes.extraction import router as extraction_router
from modules.nlp.api.routes import router as nlp_router
from modules.vision.api.routes import router as vision_router
from core.auth.routes import router as auth_router

app.include_router(generation_router, prefix="/api/v1/catalogue", tags=["Catalogue"])
app.include_router(patch_router,      prefix="/api/v1/catalogue", tags=["Catalogue"])
app.include_router(products_router,   prefix="/api/v1/catalogue", tags=["Catalogue"])
app.include_router(health_router,     prefix="/api/v1",           tags=["Health"])
app.include_router(auth_router,       prefix="/api/v1/auth",      tags=["Auth"])
app.include_router(extraction_router, prefix="/api/v1/catalogue", tags=["Catalogue"])
app.include_router(nlp_router,        prefix="/api/v1/nlp",       tags=["NLP"])
app.include_router(vision_router,     prefix="/api/v1/vision",    tags=["Vision"])


# ── Serve frontends ─────────────────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def serve_catalogue_ui():
    """Full B2B catalogue generator (company → product → uploads → generate)."""
    path = Path(__file__).parent / "frontend" / "form.html"
    if path.exists():
        return HTMLResponse(content=path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>ExportConnect AI Engine</h1><p>frontend/form.html not found.</p>")


@app.get("/extract", response_class=HTMLResponse)
async def serve_extraction_ui():
    """Classic image pipeline UI (OCR → regex → rules → Gemini → structured JSON)."""
    path = Path(__file__).parent / "frontend" / "extract.html"
    if path.exists():
        return HTMLResponse(content=path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<p>frontend/extract.html not found.</p>")


@app.get("/ui/pipeline", response_class=HTMLResponse)
async def serve_unified_pipeline_ui():
    """Unified Tailwind flow (extraction + catalogue in one page); optional / dev."""
    path = Path(__file__).parent / "frontend" / "index.html"
    if path.exists():
        return HTMLResponse(content=path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<p>frontend/index.html not found.</p>")