from fastapi import APIRouter, HTTPException, Request, Depends
from pydantic import BaseModel, validator, Field
from typing import Optional, List
import hashlib
import uuid
from sqlalchemy.orm import Session

from backend.services.translation_service import translation_service
from backend.services.cache_service import cache_service
from backend.db.database import get_db
from backend.db.models import Translation, Feedback
from backend.monitoring.metrics import (
    translation_requests_total,
    translation_latency,
    cache_hits_total,
    cache_misses_total
)
from backend.api.limiter import limiter
import time

router = APIRouter(prefix="/v1", tags=["translation"])

_SUPPORTED_LANGS = ["en", "es", "fr", "de", "zh", "ja"]
_LANG_NORMALIZE = {"zh-cn": "zh", "zh-tw": "zh"}


class TranslateRequest(BaseModel):
    text: str = Field(..., description="Text to translate")
    source_lang: str = Field(
        default="auto",
        description='Source language code (en/es/fr/de/zh/ja) or "auto" to detect automatically',
    )
    target_lang: str = Field(..., description="Target language code")

    @validator("text")
    def validate_text(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError("Text cannot be empty")
        if len(v) > 5000:
            raise ValueError("Text too long (max 5000 characters)")
        return v.strip()

    @validator("source_lang")
    def validate_source_lang(cls, v, values):
        if v == "auto":
            # Auto-detect — resolve to a concrete language code before processing.
            # Falls back to "en" if detection fails or the detected lang is unsupported.
            try:
                from langdetect import detect, DetectorFactory
                DetectorFactory.seed = 0  # deterministic output
                text = values.get("text", "")
                if text:
                    raw = detect(text)
                    detected = _LANG_NORMALIZE.get(raw, raw)
                    if detected in _SUPPORTED_LANGS:
                        return detected
            except Exception:
                pass
            return "en"
        if v not in _SUPPORTED_LANGS:
            raise ValueError(f"source_lang must be one of {_SUPPORTED_LANGS} or 'auto'")
        return v

    @validator("target_lang")
    def validate_target_lang(cls, v, values):
        if v not in _SUPPORTED_LANGS:
            raise ValueError(f"target_lang must be one of {_SUPPORTED_LANGS}")
        if values.get("source_lang") == v:
            raise ValueError("source_lang and target_lang must be different")
        return v


class BatchTranslateRequest(BaseModel):
    texts: List[str] = Field(..., description="List of texts to translate")
    source_lang: str = Field(default="en", description="Source language code")
    target_lang: str = Field(..., description="Target language code")

    @validator("texts")
    def validate_texts(cls, v):
        if not v:
            raise ValueError("Texts list cannot be empty")
        if len(v) > 100:
            raise ValueError("Max 100 texts per batch")
        for text in v:
            if len(text) > 5000:
                raise ValueError("Individual text too long (max 5000 characters)")
        return v


class FeedbackRequest(BaseModel):
    translation_id: str = Field(..., description="UUID of translation")
    rating: int = Field(..., ge=1, le=5, description="Rating 1-5")
    comment: Optional[str] = Field(None, description="Optional comment")


@router.post("/translate")
@limiter.limit("30/minute")
async def translate(
    http_request: Request,
    request: TranslateRequest,
    db: Session = Depends(get_db),
):
    """
    Translate text from source to target language.

    - `source_lang="auto"` detects the language automatically.
    - Results cached in Redis for 1 hour — repeated requests return in ~5ms.
    - Rate limited to 30 requests per minute per IP.
    """
    start_time = time.time()

    cached_result = cache_service.get(
        request.text, request.source_lang, request.target_lang
    )

    if cached_result:
        cached_result["cached"] = True
        cache_hits_total.inc()
        translation_requests_total.labels(
            source_lang=request.source_lang,
            target_lang=request.target_lang,
            status="success_cached",
        ).inc()
        return cached_result

    cache_misses_total.inc()

    try:
        result = translation_service.translate(
            text=request.text,
            source_lang=request.source_lang,
            target_lang=request.target_lang,
        )
        result["cached"] = False

        translation_latency.labels(
            source_lang=request.source_lang,
            target_lang=request.target_lang,
        ).observe(time.time() - start_time)

        cache_service.set(
            request.text,
            request.source_lang,
            request.target_lang,
            result,
        )

        # Pre-save request_id to avoid post-commit ORM lazy-load (SQLAlchemy 2.0)
        request_id = str(uuid.uuid4())

        translation_record = Translation(
            request_id=request_id,
            input_text=request.text,
            translated_text=result["translation"],
            source_lang=request.source_lang,
            target_lang=request.target_lang,
            model_version=result["model_version"],
            latency_ms=result["latency_ms"],
            cached=False,
            char_count=result["char_count"],
            ip_hash=hashlib.sha256(
                (http_request.client.host if http_request.client else "unknown").encode()
            ).hexdigest(),
        )
        db.add(translation_record)
        db.commit()

        result["request_id"] = request_id

        translation_requests_total.labels(
            source_lang=request.source_lang,
            target_lang=request.target_lang,
            status="success",
        ).inc()

        return result

    except Exception as e:
        translation_requests_total.labels(
            source_lang=request.source_lang,
            target_lang=request.target_lang,
            status="error",
        ).inc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/batch_translate")
@limiter.limit("10/minute")
async def batch_translate(
    http_request: Request,
    request: BatchTranslateRequest,
):
    """
    Translate multiple texts in one request.
    Rate limited to 10 requests per minute per IP.
    """
    try:
        translations, total_latency = translation_service.batch_translate(
            texts=request.texts,
            source_lang=request.source_lang,
            target_lang=request.target_lang,
        )
        count = len(translations)
        return {
            "translations": translations,
            "count": count,
            "total_latency_ms": total_latency,
            "avg_latency_ms": total_latency // count if count else 0,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/languages")
async def get_languages():
    """Get list of supported language codes."""
    return {"languages": translation_service.get_available_languages()}


@router.get("/language-pairs")
async def get_language_pairs():
    """Get supported language pairs with underlying model info."""
    return {"pairs": translation_service.get_available_pairs()}


@router.post("/feedback")
async def submit_feedback(
    request: FeedbackRequest,
    db: Session = Depends(get_db),
):
    """Submit quality feedback — used for drift monitoring and fine-tuning data collection."""
    try:
        feedback = Feedback(
            translation_id=uuid.UUID(request.translation_id),
            rating=request.rating,
            comment=request.comment,
        )
        db.add(feedback)
        db.commit()
        return {"status": "success", "message": "Feedback recorded"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
