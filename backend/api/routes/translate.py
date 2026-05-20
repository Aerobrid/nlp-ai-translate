from fastapi import APIRouter, HTTPException, Request, Depends, BackgroundTasks
from pydantic import BaseModel, validator, Field
from typing import Optional, List, Dict, Any
import hashlib
import uuid
import re
import asyncio
from sqlalchemy.orm import Session
import logging

from backend.services.translation_service import translation_service
from backend.services.cache_service import cache_service
from backend.db.database import get_db, get_db_sync
from backend.db.models import Translation, Feedback
from backend.monitoring.metrics import (
    translation_requests_total,
    translation_latency,
    cache_hits_total,
    cache_misses_total,
    background_task_duration,
    request_dedup_hits
)
from backend.api.limiter import limiter
import time
import base64
import io
from PIL import Image
import pytesseract

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1", tags=["translation"])

_SUPPORTED_LANGS = ["en", "es", "fr", "de", "zh", "ja"]
_LANG_NORMALIZE = {"zh-cn": "zh", "zh-tw": "zh"}
_HAS_JAPANESE_KANA = re.compile(r"[\u3040-\u30ff]")
_HAS_CJK_UNIFIED = re.compile(r"[\u4e00-\u9fff]")

# Request deduplication: prevents simultaneous identical requests from executing multiple times
# Thread-safe via asyncio.Lock (GIL ensures dict access is atomic in CPython)
_request_dedup_cache: Dict[str, asyncio.Future] = {}
_dedup_lock = asyncio.Lock()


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
            return v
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


class OCRTranslateRequest(BaseModel):
    image: str = Field(..., description="Base64 encoded image (with or without data:image/... prefix)")
    source_lang: str = Field(
        default="auto",
        description='Source language code (en/es/fr/de/zh/ja) or "auto" to detect automatically',
    )
    target_lang: str = Field(..., description="Target language code")

    @validator("image")
    def validate_image(cls, v):
        if not v or len(v.strip()) == 0:
            raise ValueError("Image data cannot be empty")
        return v.strip()

    @validator("source_lang")
    def validate_source_lang(cls, v, values):
        if v == "auto":
            return v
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


def _log_translation_to_db_sync(translation_record: Translation) -> None:
    """Log translation to database synchronously (for use in background task).
    
    This runs in a thread pool executor, so we use get_db_sync() to avoid
    async context issues. Each background task gets its own DB connection.
    """
    task_start = time.time()
    db = None
    try:
        db = get_db_sync()
        db.add(translation_record)
        db.commit()
        elapsed_ms = (time.time() - task_start) * 1000
        background_task_duration.observe(elapsed_ms / 1000)
        logger.debug(f"Translation logged to DB in {elapsed_ms:.1f}ms")
    except Exception as e:
        logger.error(f"Failed to log translation to database: {e}")
        if db:
            db.rollback()
    finally:
        if db:
            db.close()


def _log_batch_translations_to_db_sync(translation_records: List[Translation]) -> None:
    """Log batch translations to database synchronously (for use in background task)."""
    if not translation_records:
        return
    task_start = time.time()
    db = None
    try:
        db = get_db_sync()
        db.add_all(translation_records)
        db.commit()
        elapsed_ms = (time.time() - task_start) * 1000
        background_task_duration.observe(elapsed_ms / 1000)
        logger.debug(f"Logged {len(translation_records)} batch translations to DB in {elapsed_ms:.1f}ms")
    except Exception as e:
        logger.error(f"Failed to log batch translations to database: {e}")
        if db:
            db.rollback()
    finally:
        if db:
            db.close()


def _resolve_source_lang(text: str, source_lang: str) -> str:
    """Resolve 'auto' source language to a supported concrete code.
    
    Optimized for Chrome extension usage: fast script detection first,
    only uses langdetect as fallback for ambiguous cases.
    """
    if source_lang != "auto":
        return source_lang

    sample = text[:1200]

    # Fast script heuristics: more reliable than langdetect on short CJK snippets.
    # These are nearly instant (regex-based, no ML).
    if _HAS_JAPANESE_KANA.search(sample):
        return "ja"
    if _HAS_CJK_UNIFIED.search(sample):
        return "zh"

    # Fallback to statistical detection for ambiguous cases
    try:
        from langdetect import detect, DetectorFactory
        DetectorFactory.seed = 0  # deterministic output
        raw = detect(sample)
        detected = _LANG_NORMALIZE.get(raw, raw)
        if detected in _SUPPORTED_LANGS:
            return detected
    except Exception:
        pass

    return "en"


async def _check_cache_all_langs(
    text: str, target_lang: str
) -> Optional[Dict[str, Any]]:
    """
    Optimized cache lookup for auto-detect: tries all possible source languages.
    
    Why: If source_lang="auto" and we have cache hits in multiple source languages,
    return the first match instead of detecting language. Saves 5-50ms per request.
    
    Returns cached translation with source_lang populated, or None.
    """
    # Try to find ANY cached translation for this text
    for src in _SUPPORTED_LANGS:
        cached = cache_service.get(text, src, target_lang)
        if cached:
            # Mark as coming from cache lookup
            cached["source_lang_detected_from_cache"] = True
            if "source_lang" not in cached:
                cached["source_lang"] = src
            if "target_lang" not in cached:
                cached["target_lang"] = target_lang
            if "model_version" not in cached:
                cached["model_version"] = "unknown"
            return cached
    return None


@router.post("/translate")
@limiter.limit("30/minute")
async def translate(
    request: Request,
    body: TranslateRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Translate text from source to target language.

    Performance optimizations for Chrome extension:
    - Cache hits return in ~2-5ms, cache miss translation in ~1-3s
    - Database writes happen in background (non-blocking)
    - Request deduplication prevents simultaneous identical requests
    - Language detection only runs if no cache hit
    - Whitespace-normalized cache keys for better hit rate
    - Request timeout: 10 seconds max
    - Rate limited: 30 requests per minute per IP
    """
    start_time = time.time()
    request_timeout = 10.0  # Max 10 seconds per request
    
    # Create deduplication key: includes text (normalized), source, and target
    normalized_text = " ".join(body.text.split())
    dedup_key = f"{normalized_text}:{body.source_lang}:{body.target_lang}"
    
    # Request deduplication: if identical request already in-flight, wait for it
    async with _dedup_lock:
        if dedup_key in _request_dedup_cache:
            existing_future = _request_dedup_cache[dedup_key]
            logger.debug(f"Request deduplicated: {dedup_key[:50]}...")
            request_dedup_hits.inc()
            try:
                result = await asyncio.wait_for(existing_future, timeout=request_timeout)
                return result
            except asyncio.TimeoutError:
                raise HTTPException(status_code=504, detail="Request timeout (deduplicated)")
        else:
            future: asyncio.Future = asyncio.Future()
            _request_dedup_cache[dedup_key] = future
    
    try:
        async def execute_translation():
            # Optimized cache lookup for auto-detect: check all languages first
            if body.source_lang == "auto":
                cached_result = await _check_cache_all_langs(body.text, body.target_lang)
                if cached_result:
                    cached_latency_ms = int((time.time() - start_time) * 1000)
                    cached_result["cached"] = True
                    cached_result["original_latency_ms"] = cached_result.get("latency_ms")
                    cached_result["latency_ms"] = max(1, cached_latency_ms)
                    # Robust fallback
                    if "source_lang" not in cached_result:
                        cached_result["source_lang"] = cached_result.get("source_lang", "unknown")
                    if "target_lang" not in cached_result:
                        cached_result["target_lang"] = body.target_lang
                    if "model_version" not in cached_result:
                        cached_result["model_version"] = "unknown"
                    cache_hits_total.inc()
                    translation_requests_total.labels(
                        source_lang=cached_result.get("source_lang", "unknown"),
                        target_lang=body.target_lang,
                        status="success_cached",
                    ).inc()
                    return cached_result
                
                resolved_source_lang = _resolve_source_lang(body.text, body.source_lang)
            else:
                resolved_source_lang = body.source_lang
                cached_result = cache_service.get(
                    body.text, resolved_source_lang, body.target_lang
                )
                if cached_result:
                    cached_latency_ms = int((time.time() - start_time) * 1000)
                    cached_result["cached"] = True
                    cached_result["original_latency_ms"] = cached_result.get("latency_ms")
                    cached_result["latency_ms"] = max(1, cached_latency_ms)
                    # Robust fallback
                    if "source_lang" not in cached_result:
                        cached_result["source_lang"] = resolved_source_lang
                    if "target_lang" not in cached_result:
                        cached_result["target_lang"] = body.target_lang
                    if "model_version" not in cached_result:
                        cached_result["model_version"] = "unknown"
                    cache_hits_total.inc()
                    translation_requests_total.labels(
                        source_lang=resolved_source_lang,
                        target_lang=body.target_lang,
                        status="success_cached",
                    ).inc()
                    return cached_result
            
            cache_misses_total.inc()
            
            # Run translation in thread pool (non-blocking)
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                translation_service.translate,
                body.text,
                resolved_source_lang,
                body.target_lang,
            )
            
            result["cached"] = False
            translation_latency.labels(
                source_lang=resolved_source_lang,
                target_lang=body.target_lang,
            ).observe(time.time() - start_time)

            cache_service.set(
                body.text,
                resolved_source_lang,
                body.target_lang,
                result,
            )

            request_id = str(uuid.uuid4())
            translation_record = Translation(
                request_id=request_id,
                input_text=body.text,
                translated_text=result["translation"],
                source_lang=resolved_source_lang,
                target_lang=body.target_lang,
                model_version=result["model_version"],
                latency_ms=result["latency_ms"],
                cached=False,
                char_count=result["char_count"],
                ip_hash=hashlib.sha256(
                    (request.client.host if request.client else "unknown").encode()
                ).hexdigest(),
            )
            
            # Log to database in background (non-blocking)
            background_tasks.add_task(_log_translation_to_db_sync, translation_record)
            
            result["request_id"] = request_id
            translation_requests_total.labels(
                source_lang=resolved_source_lang,
                target_lang=body.target_lang,
                status="success",
            ).inc()
            return result
        
        result = await asyncio.wait_for(execute_translation(), timeout=request_timeout)
        future.set_result(result)
        return result
        
    except asyncio.TimeoutError:
        translation_requests_total.labels(
            source_lang="unknown",
            target_lang=body.target_lang,
            status="timeout",
        ).inc()
        future.set_exception(HTTPException(status_code=504, detail="Translation timeout"))
        raise HTTPException(status_code=504, detail="Translation timeout (>10s)")
        
    except Exception as e:
        translation_requests_total.labels(
            source_lang="unknown",
            target_lang=body.target_lang,
            status="error",
        ).inc()
        future.set_exception(e)
        logger.error(f"Translation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
        
    finally:
        async with _dedup_lock:
            _request_dedup_cache.pop(dedup_key, None)


@router.post("/batch_translate")
@limiter.limit("5/minute")
async def batch_translate(
    request: Request,
    body: BatchTranslateRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Translate multiple texts efficiently in one request.

    Stricter rate limiting (5/min vs 30/min for single translate)
    to prevent resource exhaustion. Database writes in background.
    """
    try:
        # Initialize results array to preserve input ordering
        final_results = [None] * len(body.texts)
        miss_indices = []
        
        # Check cache for each text
        for idx, text in enumerate(body.texts):
            cached = cache_service.get(text, body.source_lang, body.target_lang)
            if cached:
                final_results[idx] = {
                    "original": text,
                    "translation": cached.get("translation"),
                    "model_version": cached.get("model_version", "unknown"),
                    "source_lang": body.source_lang,
                    "target_lang": body.target_lang,
                }
            else:
                miss_indices.append(idx)
        
        translation_records = []
        total_latency = 0
        
        if miss_indices:
            texts_to_translate = [body.texts[i] for i in miss_indices]
            
            # Run batch translation in thread pool (non-blocking)
            loop = asyncio.get_event_loop()
            translated_results, total_latency = await loop.run_in_executor(
                None,
                lambda: translation_service.batch_translate(
                    texts=texts_to_translate,
                    source_lang=body.source_lang,
                    target_lang=body.target_lang,
                )
            )
            
            avg_latency_ms = total_latency // len(miss_indices)
            
            for original_idx, result in zip(miss_indices, translated_results):
                final_results[original_idx] = result
                
                # Cache the fresh result
                cached_val = {
                    "translation": result["translation"],
                    "model_version": result["model_version"],
                    "latency_ms": avg_latency_ms,
                    "source_lang": body.source_lang,
                    "target_lang": body.target_lang,
                    "char_count": len(result["original"]),
                }
                cache_service.set(result["original"], body.source_lang, body.target_lang, cached_val)
                
                # Create DB log record
                request_id = str(uuid.uuid4())
                translation_record = Translation(
                    request_id=request_id,
                    input_text=result["original"],
                    translated_text=result["translation"],
                    source_lang=body.source_lang,
                    target_lang=body.target_lang,
                    model_version=result["model_version"],
                    latency_ms=avg_latency_ms,
                    cached=False,
                    char_count=len(result["original"]),
                    ip_hash=hashlib.sha256(
                        (request.client.host if request.client else "unknown").encode()
                    ).hexdigest(),
                )
                translation_records.append(translation_record)
            
            # Log to database in background (non-blocking)
            background_tasks.add_task(_log_batch_translations_to_db_sync, translation_records)
            
        count = len(final_results)
        return {
            "translations": final_results,
            "count": count,
            "total_latency_ms": total_latency,
            "avg_latency_ms": total_latency // count if count else 0,
        }
    except Exception as e:
        logger.error(f"Batch translation error: {e}")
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


def perform_ocr(base64_image: str, lang: str) -> str:
    # Clean data URL prefix if present
    if "," in base64_image:
        base64_image = base64_image.split(",")[1]
    
    # Decode base64
    image_bytes = base64.b64decode(base64_image)
    image = Image.open(io.BytesIO(image_bytes))
    
    # Map target/source language code to Tesseract code
    lang_map = {
        "en": "eng",
        "es": "spa",
        "fr": "fra",
        "de": "deu",
        "zh": "chi_sim",
        "ja": "jpn",
    }
    
    if lang == "auto":
        tess_lang = "eng+spa+fra+deu+chi_sim+jpn"
    else:
        tess_lang = lang_map.get(lang, "eng")
    
    return pytesseract.image_to_string(image, lang=tess_lang)


@router.post("/ocr-translate")
@limiter.limit("15/minute")
async def ocr_translate(
    request: Request,
    body: OCRTranslateRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Perform OCR on a base64 encoded image and translate the extracted text.
    """
    start_time = time.time()
    request_timeout = 10.0
    
    # 1. OCR processing (run in thread pool to prevent event loop blocking)
    loop = asyncio.get_event_loop()
    try:
        extracted_text = await loop.run_in_executor(
            None,
            perform_ocr,
            body.image,
            body.source_lang
        )
        extracted_text = extracted_text.strip()
    except pytesseract.TesseractNotFoundError:
        logger.error("Tesseract OCR binary not found on the server.")
        raise HTTPException(
            status_code=501,
            detail="Tesseract OCR binary not found on the server. Please install tesseract-ocr."
        )
    except Exception as e:
        logger.error(f"OCR processing failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"OCR processing failed: {str(e)}"
        )

    if not extracted_text:
        return {
            "extracted_text": "",
            "translation": "",
            "source_lang": body.source_lang,
            "target_lang": body.target_lang,
            "model_version": "n/a",
            "latency_ms": int((time.time() - start_time) * 1000),
            "cached": False,
            "char_count": 0
        }

    # 2. Re-use translation endpoints logic
    # Normalized text for caching/translation key
    normalized_text = " ".join(extracted_text.split())
    dedup_key = f"{normalized_text}:{body.source_lang}:{body.target_lang}"
    
    async with _dedup_lock:
        if dedup_key in _request_dedup_cache:
            existing_future = _request_dedup_cache[dedup_key]
            logger.debug(f"Request deduplicated (OCR): {dedup_key[:50]}...")
            request_dedup_hits.inc()
            try:
                result = await asyncio.wait_for(existing_future, timeout=request_timeout)
                return {
                    "extracted_text": extracted_text,
                    **result
                }
            except asyncio.TimeoutError:
                raise HTTPException(status_code=504, detail="Request timeout (deduplicated)")
        else:
            future: asyncio.Future = asyncio.Future()
            _request_dedup_cache[dedup_key] = future

    try:
        async def execute_translation():
            if body.source_lang == "auto":
                cached_result = await _check_cache_all_langs(extracted_text, body.target_lang)
                if cached_result:
                    cached_latency_ms = int((time.time() - start_time) * 1000)
                    cached_result["cached"] = True
                    cached_result["original_latency_ms"] = cached_result.get("latency_ms")
                    cached_result["latency_ms"] = max(1, cached_latency_ms)
                    if "source_lang" not in cached_result:
                        cached_result["source_lang"] = cached_result.get("source_lang", "unknown")
                    if "target_lang" not in cached_result:
                        cached_result["target_lang"] = body.target_lang
                    if "model_version" not in cached_result:
                        cached_result["model_version"] = "unknown"
                    cache_hits_total.inc()
                    translation_requests_total.labels(
                        source_lang=cached_result.get("source_lang", "unknown"),
                        target_lang=body.target_lang,
                        status="success_cached",
                    ).inc()
                    return cached_result
                
                resolved_source_lang = _resolve_source_lang(extracted_text, body.source_lang)
            else:
                resolved_source_lang = body.source_lang
                cached_result = cache_service.get(
                    extracted_text, resolved_source_lang, body.target_lang
                )
                if cached_result:
                    cached_latency_ms = int((time.time() - start_time) * 1000)
                    cached_result["cached"] = True
                    cached_result["original_latency_ms"] = cached_result.get("latency_ms")
                    cached_result["latency_ms"] = max(1, cached_latency_ms)
                    if "source_lang" not in cached_result:
                        cached_result["source_lang"] = resolved_source_lang
                    if "target_lang" not in cached_result:
                        cached_result["target_lang"] = body.target_lang
                    if "model_version" not in cached_result:
                        cached_result["model_version"] = "unknown"
                    cache_hits_total.inc()
                    translation_requests_total.labels(
                        source_lang=resolved_source_lang,
                        target_lang=body.target_lang,
                        status="success_cached",
                    ).inc()
                    return cached_result

            cache_misses_total.inc()
            
            # Run translation in thread pool (non-blocking)
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                translation_service.translate,
                extracted_text,
                resolved_source_lang,
                body.target_lang,
            )
            
            result["cached"] = False
            translation_latency.labels(
                source_lang=resolved_source_lang,
                target_lang=body.target_lang,
            ).observe(time.time() - start_time)

            cache_service.set(
                extracted_text,
                resolved_source_lang,
                body.target_lang,
                result,
            )

            request_id = str(uuid.uuid4())
            translation_record = Translation(
                request_id=request_id,
                input_text=extracted_text,
                translated_text=result["translation"],
                source_lang=resolved_source_lang,
                target_lang=body.target_lang,
                model_version=result["model_version"],
                latency_ms=result["latency_ms"],
                cached=False,
                char_count=result["char_count"],
                ip_hash=hashlib.sha256(
                    (request.client.host if request.client else "unknown").encode()
                ).hexdigest(),
            )
            
            # Log to database in background (non-blocking)
            background_tasks.add_task(_log_translation_to_db_sync, translation_record)
            
            result["request_id"] = request_id
            translation_requests_total.labels(
                source_lang=resolved_source_lang,
                target_lang=body.target_lang,
                status="success",
            ).inc()
            return result
            
        result = await asyncio.wait_for(execute_translation(), timeout=request_timeout)
        future.set_result(result)
        return {
            "extracted_text": extracted_text,
            **result
        }

    except asyncio.TimeoutError:
        translation_requests_total.labels(
            source_lang="unknown",
            target_lang=body.target_lang,
            status="timeout",
        ).inc()
        future.set_exception(HTTPException(status_code=504, detail="Translation timeout"))
        raise HTTPException(status_code=504, detail="Translation timeout (>10s)")
        
    except Exception as e:
        translation_requests_total.labels(
            source_lang="unknown",
            target_lang=body.target_lang,
            status="error",
        ).inc()
        future.set_exception(e)
        logger.error(f"OCR Translation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))
        
    finally:
        async with _dedup_lock:
            _request_dedup_cache.pop(dedup_key, None)

