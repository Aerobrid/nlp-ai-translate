import redis
import json
import hashlib
import os
from typing import Optional, Dict, Any, cast
import logging

logger = logging.getLogger(__name__)

class CacheService:
    """Redis-based caching for translations."""

    def __init__(self, redis_url: Optional[str] = None):
        redis_url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379")
        try:
            self.redis_client: Optional[redis.Redis] = cast(
                redis.Redis,
                redis.from_url(redis_url, decode_responses=True),
            )
            self.redis_client.ping()
            self.ttl = int(os.getenv("CACHE_TTL", str(86400 * 3)))  # default to 3 days
            logger.info(f"Cache service connected to Redis (TTL: {self.ttl}s)")
        except Exception as e:
            logger.warning(f"Redis connection failed: {e}. Cache disabled.")
            self.redis_client = None

    def _generate_key(self, text: str, source_lang: str, target_lang: str) -> str:
        """Generate cache key from input parameters.
        
        Normalizes whitespace to maximize cache hit rate:
        'hello  world' (2 spaces) and 'hello world' (1 space) produce same key.
        """
        # Normalize whitespace: collapse multiple spaces, strip leading/trailing
        normalized_text = " ".join(text.split())
        content = f"{normalized_text}:{source_lang}:{target_lang}"
        return f"trans:{hashlib.md5(content.encode()).hexdigest()}"

    def get(self, text: str, source_lang: str, target_lang: str) -> Optional[Dict]:
        """Retrieve cached translation."""
        if not self.redis_client:
            return None

        try:
            key = self._generate_key(text, source_lang, target_lang)
            cached = cast(Optional[str], self.redis_client.get(key))

            if cached:
                logger.debug(f"Cache hit for key: {key}")
                # Check if this hit was enabled by whitespace normalization
                normalized_text = " ".join(text.split())
                if normalized_text != text:
                    try:
                        from backend.monitoring.metrics import cache_key_normalization_hits
                        cache_key_normalization_hits.inc()
                    except Exception as ex:
                        logger.warning(f"Failed to increment cache normalization hits: {ex}")
                return json.loads(cached)
            return None
        except Exception as e:
            logger.warning(f"Cache get error (continuing without cache): {e}")
            return None

    def set(self, text: str, source_lang: str, target_lang: str, result: Dict):
        """Cache translation result."""
        if not self.redis_client:
            return

        try:
            key = self._generate_key(text, source_lang, target_lang)
            self.redis_client.setex(key, self.ttl, json.dumps(result))
            logger.debug(f"Cached result for key: {key}")
        except Exception as e:
            logger.warning(f"Cache set error (continuing without cache): {e}")

    def get_stats(self) -> Dict:
        """Get cache statistics."""
        if not self.redis_client:
            return {
                "keyspace_hits": 0,
                "keyspace_misses": 0,
                "total_keys": 0,
                "connected": False
            }

        try:
            info = cast(Dict[str, Any], self.redis_client.info("stats"))
            return {
                "keyspace_hits": info.get("keyspace_hits", 0),
                "keyspace_misses": info.get("keyspace_misses", 0),
                "total_keys": self.redis_client.dbsize(),
                "connected": True
            }
        except Exception as e:
            logger.error(f"Failed to get cache stats: {e}")
            return {
                "keyspace_hits": 0,
                "keyspace_misses": 0,
                "total_keys": 0,
                "connected": False
            }

# Singleton instance
cache_service = CacheService()
