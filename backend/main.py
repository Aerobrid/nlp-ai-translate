from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from backend.api.routes import translate, health, detect
from backend.api.limiter import limiter
from backend.db.database import engine
from backend.db.models import Base
import json
import logging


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
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict in production
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True
)

app.include_router(translate.router)
app.include_router(health.router)
app.include_router(detect.router)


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


@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Application shutting down...")
