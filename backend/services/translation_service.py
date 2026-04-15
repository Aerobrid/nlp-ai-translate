from transformers import AutoTokenizer, AutoModelForSeq2SeqLM, pipeline
import torch
from typing import Dict, List, Tuple
import time
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class TranslationService:
    """Core ML translation service with model versioning and caching."""

    def __init__(self):
        self.models = {}
        self.tokenizers = {}
        self.pipelines = {}

        # Model registry with version tracking
        self.model_versions = {
            "en-es": {"name": "Helsinki-NLP/opus-mt-en-es", "version": "v1.0"},
            "es-en": {"name": "Helsinki-NLP/opus-mt-es-en", "version": "v1.0"},
            "en-fr": {"name": "Helsinki-NLP/opus-mt-en-fr", "version": "v1.0"},
            "fr-en": {"name": "Helsinki-NLP/opus-mt-fr-en", "version": "v1.0"},
            "en-de": {"name": "Helsinki-NLP/opus-mt-en-de", "version": "v1.0"},
            "de-en": {"name": "Helsinki-NLP/opus-mt-de-en", "version": "v1.0"},
            "en-zh": {"name": "Helsinki-NLP/opus-mt-en-zh", "version": "v1.0"},
            "zh-en": {"name": "Helsinki-NLP/opus-mt-zh-en", "version": "v1.0"},
            "en-ja": {"name": "Helsinki-NLP/opus-mt-en-jap", "version": "v1.0"},
            "ja-en": {"name": "Helsinki-NLP/opus-mt-jap-en", "version": "v1.0"},
        }

        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info(f"Translation service initialized on device: {self.device}")

    def load_model(self, lang_pair: str):
        """Lazy load models only when needed."""
        if lang_pair not in self.pipelines:
            model_info = self.model_versions.get(lang_pair)
            if not model_info:
                raise ValueError(f"Language pair {lang_pair} not supported")

            model_name = model_info["name"]
            logger.info(f"Loading model: {model_name}")

            try:
                # Use pipeline for simpler inference.
                # On CUDA, load weights in FP16: ~2x faster inference, ~half VRAM.
                self.pipelines[lang_pair] = pipeline(
                    "translation",
                    model=model_name,
                    device=0 if self.device == "cuda" else -1,
                    torch_dtype=torch.float16 if self.device == "cuda" else torch.float32
                )
                logger.info(f"Model {model_name} loaded successfully")
            except Exception as e:
                logger.error(f"Failed to load model {model_name}: {e}")
                raise

        return self.pipelines[lang_pair]

    def translate(
        self,
        text: str,
        source_lang: str,
        target_lang: str,
        max_length: int = 512
    ) -> Dict:
        """
        Translate text with timing and version tracking.

        Returns:
            {
                "translation": str,
                "model_version": str,
                "latency_ms": int,
                "source_lang": str,
                "target_lang": str,
                "char_count": int
            }
        """
        start_time = time.time()

        # Create lang pair key
        lang_pair = f"{source_lang}-{target_lang}"

        # Load model/pipeline
        translator = self.load_model(lang_pair)

        # Translate.
        # max_new_tokens controls *output* length only — independent of input length.
        # truncation=True silently clips inputs > model's 512-token encoder limit.
        # (Using max_length here would cap input+output combined, causing degeneration
        #  on long inputs like the "betbetbet" repetition bug.)
        try:
            result = translator(text, max_new_tokens=max_length, truncation=True)
            translation = result[0]["translation_text"]
        except Exception as e:
            logger.error(f"Translation failed: {e}")
            raise

        latency_ms = int((time.time() - start_time) * 1000)

        return {
            "translation": translation,
            "model_version": self.model_versions[lang_pair]["version"],
            "latency_ms": latency_ms,
            "source_lang": source_lang,
            "target_lang": target_lang,
            "char_count": len(text)
        }

    def batch_translate(
        self,
        texts: List[str],
        source_lang: str,
        target_lang: str,
        max_length: int = 512
    ) -> Tuple[List[Dict], int]:
        """
        Batch translation for efficiency.
        Returns list of translation results.
        """
        lang_pair = f"{source_lang}-{target_lang}"
        translator = self.load_model(lang_pair)

        start_time = time.time()

        try:
            results = translator(texts, max_new_tokens=max_length, truncation=True)
            translations = [r["translation_text"] for r in results]
        except Exception as e:
            logger.error(f"Batch translation failed: {e}")
            raise

        total_latency_ms = int((time.time() - start_time) * 1000)

        # Return detailed results for each translation
        return [{
            "original": text,
            "translation": translation,
            "model_version": self.model_versions[lang_pair]["version"],
            "source_lang": source_lang,
            "target_lang": target_lang
        } for text, translation in zip(texts, translations)], total_latency_ms

    def get_available_languages(self) -> List[str]:
        """Get list of supported languages."""
        langs = set()
        for pair in self.model_versions.keys():
            src, tgt = pair.split("-")
            langs.add(src)
            langs.add(tgt)
        return sorted(list(langs))

    def get_available_pairs(self) -> List[Dict]:
        """Get list of supported language pairs."""
        return [
            {
                "source": pair.split("-")[0],
                "target": pair.split("-")[1],
                "model": info["name"],
                "version": info["version"]
            }
            for pair, info in self.model_versions.items()
        ]

# Singleton instance
translation_service = TranslationService()
