from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from backend.services.cache_service import cache_service
from backend.db.database import get_db, engine
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from fastapi.responses import Response
from backend.monitoring.metrics import database_connection_pool_usage

router = APIRouter(tags=["health"])

@router.get("/health")
async def health_check(db: Session = Depends(get_db)):
    """System health check."""

    # Check cache
    cache_stats = cache_service.get_stats()
    cache_connected = cache_stats["connected"]

    # Check database
    try:
        db.execute(text("SELECT 1"))
        db_connected = True
    except Exception:
        db_connected = False

    # Calculate cache hit rate
    hits = cache_stats["keyspace_hits"]
    misses = cache_stats["keyspace_misses"]
    total = hits + misses
    hit_rate = hits / total if total > 0 else 0

    status = "healthy" if (cache_connected or not cache_stats) and db_connected else "degraded"

    return {
        "status": status,
        "database": {
            "connected": db_connected
        },
        "cache": {
            "connected": cache_connected,
            "hit_rate": round(hit_rate, 3),
            "total_keys": cache_stats["total_keys"]
        }
    }

@router.get("/metrics")
async def get_metrics():
    """Prometheus metrics endpoint."""
    if hasattr(engine, "pool"):
        try:
            checkedout = engine.pool.checkedout()
            size = engine.pool.size()
            if size > 0:
                database_connection_pool_usage.set(checkedout / size)
        except Exception:
            pass
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )
