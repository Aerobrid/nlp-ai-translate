from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool
import os
from dotenv import load_dotenv
import logging

load_dotenv()
logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:password@localhost:5432/translation_db")

# Production-grade connection pooling for high-concurrency Chrome extension usage
# pool_size: Base connections kept in pool
# max_overflow: Extra connections allowed beyond pool_size (temp overflow)
# pool_pre_ping: Test connections before use (prevents "connection closed" errors)
# pool_recycle: Recycle connections after 1 hour (prevents idle timeouts)
connect_args = {}
if "sqlite" in DATABASE_URL:
    connect_args = {"check_same_thread": False}
else:
    connect_args = {"connect_timeout": 10}

engine = create_engine(
    DATABASE_URL,
    pool_size=20,
    max_overflow=10,
    pool_pre_ping=True,
    pool_recycle=3600,
    connect_args=connect_args,
)

# Log pool status for monitoring
@event.listens_for(engine, "connect")
def receive_connect(dbapi_conn, connection_record):
    logger.debug(f"Database connection established: pool_size={engine.pool.size()}")

@event.listens_for(engine, "close")
def receive_close(dbapi_conn, connection_record):
    logger.debug("Database connection returned to pool")

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    """Get database session. Thread-safe via SQLAlchemy ThreadLocalRegistry."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_db_sync() -> Session:
    """Get database session for synchronous/background tasks.
    Use this instead of get_db() for background tasks to avoid async context issues.
    """
    db = SessionLocal()
    return db
