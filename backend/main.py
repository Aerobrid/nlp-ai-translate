from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from backend.api.routes import translate, health, detect, config
from backend.api.limiter import limiter
from backend.db.database import engine
from backend.db.models import Base
from backend.services.translation_service import translation_service
from backend.monitoring.metrics import active_models
import json
import logging
import os
from typing import cast
import asyncio


class UTF8JSONResponse(JSONResponse):
    """JSONResponse that always declares charset=utf-8 so clients decode correctly."""
    media_type = "application/json; charset=utf-8"

    def render(self, content) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=False,
            indent=None,
            separators=(",", ":"),
        ).encode("utf-8")


logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

logger.info("Creating database tables...")
Base.metadata.create_all(bind=engine)
logger.info("Database tables created successfully")

app = FastAPI(
    title="ML Translation API",
    description="Production-ready machine translation system with MLOps",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    default_response_class=UTF8JSONResponse,
)

# Rate limiter — returns 429 Too Many Requests on limit exceeded
app.state.limiter = limiter


def rate_limit_exceeded_handler(request, exc):
    return _rate_limit_exceeded_handler(request, cast(RateLimitExceeded, exc))


app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

# CORS configuration — allow local web apps and Chrome extension origins
allowed_origins = os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
allowed_origins = [origin.strip() for origin in allowed_origins]

allow_origin_regex = None
if os.getenv("CORS_ALLOW_EXTENSION_ORIGINS", "true").lower() == "true":
    allow_origin_regex = r"^chrome-extension://.*$"

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=allow_origin_regex,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    allow_credentials=False
)

app.include_router(translate.router)
app.include_router(health.router)
app.include_router(detect.router)
app.include_router(config.router)


@app.get("/")
async def root():
    return {
        "message": "ML Translation API v1.0",
        "docs": "/docs",
        "health": "/health",
        "metrics": "/metrics"
    }


@app.on_event("startup")
async def startup_event():
    logger.info("Application starting up...")
    logger.info("API documentation available at /docs")
    
    # Pre-warm common language pair models to eliminate 8-12s cold start for most users
    # This runs in background without blocking startup
    logger.info("Pre-warming common translation models (this may take 1-2 minutes)...")
    common_pairs = ["en-es", "es-en", "en-fr", "fr-en"]
    
    async def warm_models():
        """Warm up models in background using thread pool to avoid blocking."""
        loaded_count = 0
        for pair in common_pairs:
            try:
                # Use run_in_executor to avoid blocking the event loop during model loading
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, translation_service.load_model, pair)
                loaded_count += 1
                logger.info(f"Pre-warmed model: {pair}")
            except Exception as e:
                logger.warning(f"Failed to pre-warm model {pair}: {e}")
        
        active_models.set(loaded_count)
        logger.info(f"Model pre-warming complete: {loaded_count}/{len(common_pairs)} models loaded")
    
    # Schedule warm-up as background task (non-blocking)
    asyncio.create_task(warm_models())

    # Clean up old database records periodically (e.g. daily, keeping last N days)
    async def run_db_cleanup():
        db_retention_days = int(os.getenv("DB_RETENTION_DAYS", "30"))
        if db_retention_days <= 0:
            logger.info("DB retention is disabled or set to <= 0. Skipping cleanup.")
            return

        logger.info(f"Database cleanup worker started (Retention: {db_retention_days} days)")
        # Wait a small bit after startup to avoid slowing down immediate API readiness
        await asyncio.sleep(10)
        while True:
            try:
                from datetime import datetime, timedelta
                from backend.db.database import get_db_sync
                from backend.db.models import Translation, Feedback
                
                db = get_db_sync()
                try:
                    cutoff_date = datetime.utcnow() - timedelta(days=db_retention_days)
                    # Clean up old translations
                    deleted_trans = db.query(Translation).filter(Translation.created_at < cutoff_date).delete()
                    # Clean up old feedback
                    deleted_feedback = db.query(Feedback).filter(Feedback.created_at < cutoff_date).delete()
                    
                    db.commit()
                    if deleted_trans > 0 or deleted_feedback > 0:
                        logger.info(
                            f"Database cleanup: removed {deleted_trans} old translations and "
                            f"{deleted_feedback} old feedback records older than {cutoff_date}"
                        )
                finally:
                    db.close()
            except Exception as e:
                logger.error(f"Error in DB cleanup task: {e}")
            
            # Sleep for 24 hours
            await asyncio.sleep(86400)

    # Schedule DB cleanup as background task (non-blocking)
    asyncio.create_task(run_db_cleanup())



@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Application shutting down...")

# Environment configuration reference
# CORS_ALLOWED_ORIGINS="https://your-extension-domain.com,https://api.example.com" 
# DATABASE_URL="postgresql://user:pass@host:5432/db"
# REDIS_URL="redis://redis:6379"
