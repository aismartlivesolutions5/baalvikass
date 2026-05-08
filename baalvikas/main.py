from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
import sys

from config import Config

# API routers
from app.api import screening, children, users, followups

# New routers for hackathon problems C + D and infant assessment (Problem A)
try:
    from app.api import cdpo
    CDPO_ENABLED = True
except ImportError as e:
    logger.warning(f"CDPO router not available: {e}")
    CDPO_ENABLED = False

try:
    from app.api import infant_assessment
    INFANT_ENABLED = True
except ImportError as e:
    logger.warning(f"Infant assessment router not available: {e}")
    INFANT_ENABLED = False

try:
    from app.api import activity_plan
    ACTIVITY_PLAN_ENABLED = True
except ImportError as e:
    logger.warning(f"Activity plan router not available: {e}")
    ACTIVITY_PLAN_ENABLED = False

try:
    from app.api import icds_sync
    ICDS_ENABLED = True
except ImportError as e:
    logger.warning(f"ICDS sync router not available: {e}")
    ICDS_ENABLED = False

from app.services.ml_prediction import get_ml_service

# ── Logger ───────────────────────────────────────────────────────────────────

logger.remove()
logger.add(
    sys.stdout,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
    level="INFO" if not Config.DEBUG_MODE else "DEBUG"
)

# ── App ──────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Baal Vikas API",
    description="AI-powered early childhood developmental screening — Andhra Pradesh",
    version="3.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ──────────────────────────────────────────────────────────────────

app.include_router(screening.router,       prefix="/api/screening",  tags=["Screening"])
app.include_router(children.router,        prefix="/api/children",   tags=["Children"])
app.include_router(users.router,           prefix="/api/users",      tags=["Users"])
app.include_router(followups.router,       prefix="/api/followups",  tags=["Follow-ups"])

if CDPO_ENABLED:
    app.include_router(cdpo.router,        prefix="/api/cdpo",       tags=["CDPO Analytics"])

if INFANT_ENABLED:
    app.include_router(infant_assessment.router,
                                           prefix="/api/screening",  tags=["Infant Assessment"])

if ACTIVITY_PLAN_ENABLED:
    app.include_router(activity_plan.router,
                                           prefix="/api/children",   tags=["Activity Plan"])

if ICDS_ENABLED:
    app.include_router(icds_sync.router,   prefix="/api/icds",       tags=["ICDS Sync"])

# ── Events ───────────────────────────────────────────────────────────────────

@app.on_event("startup")
async def startup_event():
    logger.info("=" * 60)
    logger.info("🚀 Baal Vikas API v3.0.0 Starting...")
    logger.info("=" * 60)

    try:
        Config.validate()
        logger.info("✅ Configuration validated")
    except ValueError as e:
        logger.error(f"❌ Config error: {e}")
        raise

    Config.ensure_directories()

    try:
        from app.utils.file_utils import schedule_cleanup_task
        schedule_cleanup_task()
        logger.info("✅ Cleanup task scheduled")
    except Exception as e:
        logger.warning(f"Cleanup task failed to start: {e}")

    try:
        ml_service = get_ml_service()
        if ml_service.model_loaded:
            logger.info("✅ ML model preloaded")
        else:
            logger.warning("⚠️  ML model unavailable — using rule-based fallback")
    except Exception as e:
        logger.warning(f"⚠️  ML preload failed: {e}")

    logger.info(f"📡 CDPO router: {'enabled' if CDPO_ENABLED else 'disabled'}")
    logger.info(f"👶 Infant assessment: {'enabled' if INFANT_ENABLED else 'disabled'}")
    logger.info(f"🏛️  ICDS sync: {'enabled' if ICDS_ENABLED else 'disabled'}")
    logger.info("=" * 60)
    logger.info("✨ API Ready!  →  http://localhost:8000/docs")
    logger.info("=" * 60)


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("🛑 Baal Vikas API shutting down...")
    try:
        from app.utils.file_utils import FileUtils
        FileUtils.cleanup_directory(Config.TEMP_DIR, max_age_hours=0)
        FileUtils.cleanup_directory(Config.UPLOAD_DIR, max_age_hours=0)
    except Exception:
        pass
    logger.info("👋 Goodbye!")


# ── Root ─────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "message": "Baal Vikas Screening API",
        "version": "3.0.0",
        "status":  "healthy",
        "docs":    "/docs",
        "endpoints": {
            "screening":        "/api/screening",
            "children":         "/api/children",
            "users":            "/api/users",
            "followups":        "/api/followups",
            "cdpo_analytics":   "/api/cdpo" if CDPO_ENABLED else "disabled",
            "infant_assessment":"/api/screening/infant-assess" if INFANT_ENABLED else "disabled",
        }
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "service": "baal-vikas-api", "version": "3.0.0"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=Config.API_HOST,
        port=Config.API_PORT,
        reload=Config.DEBUG_MODE,
        log_level="info",
    )