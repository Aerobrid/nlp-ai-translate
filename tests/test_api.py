import pytest
from fastapi.testclient import TestClient
from backend.main import app

client = TestClient(app)

def test_root():
    """Test root endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    assert "message" in response.json()

def test_health():
    """Test health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "database" in data
    assert "cache" in data

def test_translate_success():
    """Test successful translation."""
    response = client.post("/v1/translate", json={
        "text": "Hello world",
        "source_lang": "en",
        "target_lang": "es"
    })

    assert response.status_code == 200
    data = response.json()
    assert "translation" in data
    assert "latency_ms" in data
    assert "model_version" in data
    assert data["source_lang"] == "en"
    assert data["target_lang"] == "es"

def test_translate_invalid_language():
    """Test translation with invalid language code."""
    response = client.post("/v1/translate", json={
        "text": "Hello",
        "source_lang": "xx",
        "target_lang": "es"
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
    """Test translation with text exceeding limit."""
    long_text = "a" * 10000
    response = client.post("/v1/translate", json={
        "text": long_text,
        "source_lang": "en",
        "target_lang": "es"
    })

    assert response.status_code == 422

def test_batch_translate():
    """Test batch translation."""
    response = client.post("/v1/batch_translate", json={
        "texts": ["Hello", "Good morning", "Thank you"],
        "source_lang": "en",
        "target_lang": "es"
    })

    assert response.status_code == 200
    data = response.json()
    assert "translations" in data
    assert len(data["translations"]) == 3
    assert "total_latency_ms" in data

def test_get_languages():
    """Test get supported languages."""
    response = client.get("/v1/languages")
    assert response.status_code == 200
    data = response.json()
    assert "languages" in data
    assert isinstance(data["languages"], list)

def test_get_language_pairs():
    """Test get supported language pairs."""
    response = client.get("/v1/language-pairs")
    assert response.status_code == 200
    data = response.json()
    assert "pairs" in data
    assert isinstance(data["pairs"], list)


from unittest.mock import patch

def test_ocr_translate_success():
    """Test successful OCR translation using mocked pytesseract."""
    # A tiny valid 1x1 transparent base64-encoded PNG image
    test_image_b64 = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    
    with patch("backend.api.routes.translate.pytesseract.image_to_string") as mock_ocr:
        mock_ocr.return_value = "Hello world"
        
        response = client.post("/v1/ocr-translate", json={
            "image": test_image_b64,
            "source_lang": "en",
            "target_lang": "es"
        })
        
        assert response.status_code == 200
        data = response.json()
        assert data["extracted_text"] == "Hello world"
        assert "translation" in data
        assert data["source_lang"] == "en"
        assert data["target_lang"] == "es"
        assert "latency_ms" in data
        assert "cached" in data


def test_ocr_translate_empty_image():
    """Test OCR translation with empty image field."""
    response = client.post("/v1/ocr-translate", json={
        "image": "",
        "source_lang": "en",
        "target_lang": "es"
    })
    assert response.status_code == 422


def test_ocr_translate_tesseract_missing():
    """Test OCR translation handling of missing Tesseract installation."""
    test_image_b64 = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    
    with patch("backend.api.routes.translate.pytesseract.image_to_string") as mock_ocr:
        import pytesseract
        mock_ocr.side_effect = pytesseract.TesseractNotFoundError()
        
        response = client.post("/v1/ocr-translate", json={
            "image": test_image_b64,
            "source_lang": "en",
            "target_lang": "es"
        })
        
        assert response.status_code == 501
        assert "Tesseract OCR binary not found" in response.json()["detail"]

