"""
ExportConnect Catalogue Module — FastAPI application entry point.
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path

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


from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from modules.catalogue.api.limiter import limiter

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

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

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
from modules.catalogue.api.routes.health import router as health_router
from modules.catalogue.api.routes.generation import router as generation_router
from modules.catalogue.api.routes.products import router as products_router

app.include_router(health_router, prefix="/api/v1")
app.include_router(generation_router, prefix="/api/v1")
app.include_router(products_router, prefix="/api/v1")


# ── Serve the frontend form ─────────────────────────────────────────────
@app.get("/", response_class=HTMLResponse)
async def serve_form():
    """Serve the catalogue generation form."""
    form_path = Path(__file__).parent / "templates" / "form.html"
    if form_path.exists():
        return HTMLResponse(content=form_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>ExportConnect Catalogue Generator</h1><p>Form template not found.</p>")