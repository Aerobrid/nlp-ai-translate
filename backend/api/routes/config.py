from fastapi import APIRouter

router = APIRouter(tags=["config"])


@router.get("/config")
async def get_config():
    """
    Get API configuration for clients (e.g., Chrome extension).
    
    The extension can call this to discover the API endpoint and capabilities.
    This is useful for deployments where the API URL is not hardcoded.
    """
    return {
        "api_version": "1.0.0",
        "supported_languages": {
            "en": "English",
            "es": "Spanish",
            "fr": "French",
            "de": "German",
            "zh": "Chinese",
            "ja": "Japanese"
        },
        "translation_endpoint": "/v1/translate",
        "batch_translate_endpoint": "/v1/batch_translate",
        "detect_endpoint": "/v1/detect",
        "health_endpoint": "/health",
        "max_text_length": 5000,
        "max_batch_size": 100,
        "rate_limits": {
            "translate": "60 requests per minute",
            "batch_translate": "10 requests per minute"
        }
    }
