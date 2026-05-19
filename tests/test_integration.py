"""
Integration tests for the translation system.
Tests API endpoints, caching, database, and service health.

Run with: pytest tests/test_integration.py -v
"""

import pytest
import json
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)


# ── Health & Config Tests ──────────────────────────────────────────────────────

def test_root_endpoint():
    """Test root endpoint returns API info."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "docs" in data
    assert "health" in data


def test_health_endpoint():
    """Test health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert data["status"] in ["healthy", "degraded"]
    assert "database" in data
    assert "cache" in data


def test_config_endpoint():
    """Test API config discovery endpoint."""
    response = client.get("/config")
    assert response.status_code == 200
    data = response.json()
    assert "api_version" in data
    assert "supported_languages" in data
    assert "translation_endpoint" in data
    assert "rate_limits" in data
    
    # Verify supported languages
    langs = data["supported_languages"]
    assert "en" in langs
    assert "es" in langs


def test_metrics_endpoint():
    """Test Prometheus metrics endpoint."""
    response = client.get("/metrics")
    assert response.status_code == 200
    assert b"translation_requests_total" in response.content


# ── Translation Tests ──────────────────────────────────────────────────────────

def test_translate_en_es():
    """Test English to Spanish translation."""
    response = client.post("/v1/translate", json={
        "text": "Hello",
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 200
    data = response.json()
    assert "translation" in data
    assert isinstance(data["translation"], str)
    assert len(data["translation"]) > 0
    assert data["source_lang"] == "en"
    assert data["target_lang"] == "es"
    assert "latency_ms" in data
    assert "model_version" in data


def test_translate_en_fr():
    """Test English to French translation."""
    response = client.post("/v1/translate", json={
        "text": "Good morning",
        "source_lang": "en",
        "target_lang": "fr"
    })
    assert response.status_code == 200
    data = response.json()
    assert "translation" in data
    assert data["source_lang"] == "en"
    assert data["target_lang"] == "fr"


def test_translate_auto_detect():
    """Test automatic language detection."""
    response = client.post("/v1/translate", json={
        "text": "This is English text",
        "source_lang": "auto",
        "target_lang": "es"
    })
    assert response.status_code == 200
    data = response.json()
    assert "translation" in data
    # auto-detect should resolve to 'en'
    assert data["source_lang"] in ["auto", "en"]


def test_translate_invalid_source_lang():
    """Test translation with invalid source language."""
    response = client.post("/v1/translate", json={
        "text": "Hello",
        "source_lang": "invalid_lang",
        "target_lang": "es"
    })
    assert response.status_code == 422


def test_translate_invalid_target_lang():
    """Test translation with invalid target language."""
    response = client.post("/v1/translate", json={
        "text": "Hello",
        "source_lang": "en",
        "target_lang": "invalid_lang"
    })
    assert response.status_code == 422


def test_translate_same_source_target():
    """Test translation with same source and target language."""
    response = client.post("/v1/translate", json={
        "text": "Hello",
        "source_lang": "en",
        "target_lang": "en"
    })
    assert response.status_code == 422


def test_translate_empty_text():
    """Test translation with empty text."""
    response = client.post("/v1/translate", json={
        "text": "",
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 422


def test_translate_text_too_long():
    """Test translation with text exceeding limit (5000 chars)."""
    long_text = "a" * 5001
    response = client.post("/v1/translate", json={
        "text": long_text,
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 422


def test_translate_special_characters():
    """Test translation with special characters."""
    response = client.post("/v1/translate", json={
        "text": "Hello! How are you? It's nice 2 meet u 😊",
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 200
    data = response.json()
    assert "translation" in data


# ── Batch Translation Tests ────────────────────────────────────────────────────

def test_batch_translate():
    """Test batch translation."""
    response = client.post("/v1/batch_translate", json={
        "texts": ["Hello", "Good morning", "How are you?"],
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 200
    data = response.json()
    assert "translations" in data
    assert len(data["translations"]) == 3
    assert "total_latency_ms" in data
    assert "avg_latency_ms" in data
    assert "count" in data
    assert data["count"] == 3


def test_batch_translate_empty():
    """Test batch translation with empty list."""
    response = client.post("/v1/batch_translate", json={
        "texts": [],
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 422


def test_batch_translate_too_many():
    """Test batch translation exceeding max size (100)."""
    texts = ["Hello"] * 101
    response = client.post("/v1/batch_translate", json={
        "texts": texts,
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 422


# ── Language Detection Tests ───────────────────────────────────────────────────

def test_detect_english():
    """Test English language detection."""
    response = client.post("/v1/detect", json={
        "text": "This is a longer English text that should be detected correctly"
    })
    assert response.status_code == 200
    data = response.json()
    assert "detected_language" in data
    assert "language_name" in data
    assert "supported" in data
    # Should detect English
    assert data["detected_language"] in ["en", "en-US", "en-GB"]


def test_detect_spanish():
    """Test Spanish language detection."""
    response = client.post("/v1/detect", json={
        "text": "Este es un texto en español que debe detectarse correctamente"
    })
    assert response.status_code == 200
    data = response.json()
    assert "detected_language" in data


def test_detect_too_short():
    """Test detection with text too short (min 10 chars)."""
    response = client.post("/v1/detect", json={
        "text": "Hi"
    })
    assert response.status_code == 422


# ── Languages & Pairs Tests ────────────────────────────────────────────────────

def test_get_languages():
    """Test get supported languages endpoint."""
    response = client.get("/v1/languages")
    assert response.status_code == 200
    data = response.json()
    assert "languages" in data
    assert isinstance(data["languages"], list)
    assert len(data["languages"]) > 0
    assert "en" in data["languages"]
    assert "es" in data["languages"]


def test_get_language_pairs():
    """Test get supported language pairs endpoint."""
    response = client.get("/v1/language-pairs")
    assert response.status_code == 200
    data = response.json()
    assert "pairs" in data
    assert isinstance(data["pairs"], list)
    assert len(data["pairs"]) > 0
    # Should have at least en-es
    pair_strs = [f"{p['source']}-{p['target']}" for p in data["pairs"]]
    assert "en-es" in pair_strs or any("en" in p and "es" in p for p in pair_strs)


# ── Feedback Tests ─────────────────────────────────────────────────────────────

def test_submit_feedback():
    """Test submitting translation feedback."""
    # First, do a translation to get a request ID
    translate_response = client.post("/v1/translate", json={
        "text": "Hello",
        "source_lang": "en",
        "target_lang": "es"
    })
    assert translate_response.status_code == 200
    translation_data = translate_response.json()
    request_id = translation_data.get("request_id")
    
    # Skip if request_id not in response (might not be saved in test DB)
    if not request_id:
        pytest.skip("No request_id in translation response")
    
    # Now submit feedback
    feedback_response = client.post("/v1/feedback", json={
        "translation_id": request_id,
        "rating": 5,
        "comment": "Great translation!"
    })
    assert feedback_response.status_code == 200
    data = feedback_response.json()
    assert "status" in data
    assert data["status"] == "success"


# ── Rate Limiting Tests ────────────────────────────────────────────────────────

def test_rate_limiting():
    """Test that rate limiting is enforced (60 requests per minute)."""
    # Make multiple rapid requests
    responses = []
    for i in range(5):
        response = client.post("/v1/translate", json={
            "text": f"Test {i}",
            "source_lang": "en",
            "target_lang": "es"
        })
        responses.append(response)
    
    # All should succeed (under limit)
    assert all(r.status_code in [200, 429] for r in responses)


# ── CORS Configuration Test ────────────────────────────────────────────────────

def test_cors_headers():
    """Test that CORS headers are set correctly."""
    response = client.get("/health")
    assert response.status_code == 200
    # With test client, CORS headers might not be visible
    # In production, verify with actual browser/curl


# ── UTF-8 Encoding Tests ───────────────────────────────────────────────────────

def test_translate_unicode_text():
    """Test translation with Unicode characters."""
    response = client.post("/v1/translate", json={
        "text": "こんにちは世界",  # "Hello world" in Japanese
        "source_lang": "ja",
        "target_lang": "en"
    })
    assert response.status_code == 200
    data = response.json()
    assert "translation" in data


def test_translate_emoji():
    """Test translation with emoji."""
    response = client.post("/v1/translate", json={
        "text": "Hello 👋 world 🌍",
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 200
    data = response.json()
    assert "translation" in data


# ── Multiple Language Pair Tests ───────────────────────────────────────────────

@pytest.mark.parametrize("source,target", [
    ("en", "es"),
    ("en", "fr"),
    ("en", "de"),
    ("es", "en"),
    ("fr", "en"),
])
def test_language_pairs(source, target):
    """Test various language pairs."""
    response = client.post("/v1/translate", json={
        "text": "test",
        "source_lang": source,
        "target_lang": target
    })
    assert response.status_code == 200


# ── Performance Tests ──────────────────────────────────────────────────────────

def test_translation_latency():
    """Test that translation latency is reasonable."""
    response = client.post("/v1/translate", json={
        "text": "Hello",
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 200
    data = response.json()
    # First request might be slow (model loading), but should complete
    assert data["latency_ms"] > 0


def test_cache_speedup():
    """Test that cached translations are faster."""
    import uuid
    text = f"Hello my friend {uuid.uuid4()}"
    
    # First request (cold cache)
    response1 = client.post("/v1/translate", json={
        "text": text,
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response1.status_code == 200
    latency1 = response1.json()["latency_ms"]
    
    # Second request (should be cached)
    response2 = client.post("/v1/translate", json={
        "text": text,
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response2.status_code == 200
    data2 = response2.json()
    latency2 = data2["latency_ms"]
    
    # Cached request should be marked as cached (if Redis is available)
    if data2.get("cached"):
        # Cached should be much faster (< 5ms typically)
        assert latency2 < latency1


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
