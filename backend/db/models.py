from sqlalchemy import Column, String, Integer, Boolean, DateTime, Text, JSON, Float
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.dialects.postgresql import UUID
import uuid
from datetime import datetime

Base = declarative_base()

class Translation(Base):
    """Store all translation requests for analytics and future improvements."""
    __tablename__ = "translations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    request_id = Column(String(50), unique=True, nullable=False, index=True)
    input_text = Column(Text, nullable=False)
    translated_text = Column(Text, nullable=False)
    source_lang = Column(String(10), nullable=False, index=True)
    target_lang = Column(String(10), nullable=False, index=True)
    model_version = Column(String(50), nullable=False)
    latency_ms = Column(Integer)
    cached = Column(Boolean, default=False)
    char_count = Column(Integer)
    user_id = Column(String(50), index=True)
    ip_hash = Column(String(64))
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

class Feedback(Base):
    """User feedback on translation quality."""
    __tablename__ = "feedback"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    translation_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    rating = Column(Integer)  # 1-5
    comment = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

class ModelRegistry(Base):
    """Track model versions and their performance."""
    __tablename__ = "model_registry"

    id = Column(Integer, primary_key=True)
    model_name = Column(String(100), nullable=False)
    version = Column(String(20), nullable=False)
    lang_pair = Column(String(10), nullable=False)
    model_path = Column(Text)
    metrics = Column(JSON)  # {"bleu": 0.45, "latency_p95": 120}
    deployed_at = Column(DateTime)
    is_active = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
