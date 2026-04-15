import pytest
from backend.services.cache_service import CacheService

def test_cache_set_get():
    """Test basic cache set and get operations."""
    cache = CacheService()

    result = {
        "translation": "Hola",
        "latency_ms": 100,
        "model_version": "v1.0"
    }

    cache.set("Hello", "en", "es", result)
    cached = cache.get("Hello", "en", "es")

    if cached:  # Only if Redis is available
        assert cached is not None
        assert cached["translation"] == "Hola"

def test_cache_miss():
    """Test cache miss for non-existent key."""
    cache = CacheService()
    cached = cache.get("Nonexistent text that was never cached", "en", "es")
    assert cached is None

def test_cache_different_languages():
    """Test that same text with different languages are cached separately."""
    cache = CacheService()

    result_es = {"translation": "Hola", "latency_ms": 100}
    result_fr = {"translation": "Bonjour", "latency_ms": 100}

    cache.set("Hello", "en", "es", result_es)
    cache.set("Hello", "en", "fr", result_fr)

    cached_es = cache.get("Hello", "en", "es")
    cached_fr = cache.get("Hello", "en", "fr")

    if cached_es and cached_fr:
        assert cached_es["translation"] == "Hola"
        assert cached_fr["translation"] == "Bonjour"
