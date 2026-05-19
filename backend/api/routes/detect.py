from fastapi import APIRouter, HTTPException
from langdetect import detect, DetectorFactory, LangDetectException
from pydantic import BaseModel, Field

# Make langdetect deterministic (it uses a random seed internally by default)
DetectorFactory.seed = 0

router = APIRouter(prefix="/v1", tags=["detection"])

SUPPORTED_LANGS = {"en", "es", "fr", "de", "zh", "ja"}

LANG_NAMES = {
    "en": "English", "es": "Spanish", "fr": "French", "de": "German",
    "zh": "Chinese", "ja": "Japanese", "pt": "Portuguese", "it": "Italian",
    "ru": "Russian", "ar": "Arabic", "ko": "Korean", "nl": "Dutch",
    "pl": "Polish", "sv": "Swedish", "tr": "Turkish",
}

# langdetect returns 'zh-cn' / 'zh-tw'; normalize to our codes
LANG_NORMALIZE = {"zh-cn": "zh", "zh-tw": "zh"}


class DetectRequest(BaseModel):
    text: str = Field(
        ...,
        min_length=10,
        max_length=5000,
        description="Text to detect (minimum 10 characters for reliable detection)",
    )


@router.post("/detect")
async def detect_language(request: DetectRequest):
    """
    Detect the language of input text.

    Returns the detected language code, human-readable name, and whether
    it is supported by the /v1/translate endpoint.

    Use this to implement 'auto' source language in client applications.
    """
    try:
        raw = detect(request.text)
    except LangDetectException:
        raise HTTPException(
            status_code=422,
            detail="Could not detect language —> provide more text or more distinctive content",
        )

    normalized = LANG_NORMALIZE.get(raw, raw)
    return {
        "detected_language": normalized,
        "language_name": LANG_NAMES.get(normalized, normalized),
        "supported": normalized in SUPPORTED_LANGS,
        "raw_code": raw,
    }
