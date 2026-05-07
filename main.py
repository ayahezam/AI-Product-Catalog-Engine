"""
ExportConnect Catalogue Module — FastAPI application entry point.
"""

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

# --- QUICK FIX FOR MODULES/CATALOGUE IMPORTS ---
sys.path.insert(0, str(Path(__file__).parent / "modules" / "catalogue"))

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
    title="ExportConnect — B2B Catalogue Generator",
    description=(
        "Transforms Algerian exporter data into professional, "
        "compliance-verified B2B product catalogues in PDF format."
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

# ── Register API routes ─────────────────────────────────────────────────
from modules.catalogue.api.routes.generation import router as generation_router
# from modules.catalogue.api.routes.company import router as company_router
from modules.nlp.api.routes import router as nlp_router

app.include_router(generation_router, prefix="/api/v1/catalogue", tags=["Catalogue"])
app.include_router(nlp_router, prefix="/api/v1/nlp", tags=["NLP"])


# ── Serve the frontend form ─────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def serve_form():
    """Serve the catalogue generation form."""
    form_path = Path(__file__).parent / "frontend" / "form.html"
    if form_path.exists():
        return HTMLResponse(content=form_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>ExportConnect AI Engine</h1><p>Frontend form not found.</p>")