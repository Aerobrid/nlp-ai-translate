import redis
import json
import hashlib
import os
from typing import Optional, Dict
import logging

logger = logging.getLogger(__name__)

class CacheService:
    """Redis-based caching for translations."""

    def __init__(self, redis_url: str = None):
        redis_url = redis_url or os.getenv("REDIS_URL", "redis://localhost:6379")
        try:
            self.redis_client = redis.from_url(redis_url, decode_responses=True)
            self.redis_client.ping()
            self.ttl = 86400 * 7  # 7 days
            logger.info("Cache service connected to Redis")
        except Exception as e:
            logger.warning(f"Redis connection failed: {e}. Cache disabled.")
            self.redis_client = None

    def _generate_key(self, text: str, source_lang: str, target_lang: str) -> str:
        """Generate cache key from input parameters."""
        content = f"{text}:{source_lang}:{target_lang}"
        return f"trans:{hashlib.md5(content.encode()).hexdigest()}"

    def get(self, text: str, source_lang: str, target_lang: str) -> Optional[Dict]:
        """Retrieve cached translation."""
        if not self.redis_client:
            return None

        try:
            key = self._generate_key(text, source_lang, target_lang)
            cached = self.redis_client.get(key)

            if cached:
                logger.info(f"Cache hit for key: {key}")
                return json.loads(cached)
            return None
        except Exception as e:
            logger.error(f"Cache get error: {e}")
            return None

    def set(self, text: str, source_lang: str, target_lang: str, result: Dict):
        """Cache translation result."""
        if not self.redis_client:
            return

        try:
            key = self._generate_key(text, source_lang, target_lang)
            self.redis_client.setex(key, self.ttl, json.dumps(result))
            logger.info(f"Cached result for key: {key}")
        except Exception as e:
            logger.error(f"Cache set error: {e}")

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
            info = self.redis_client.info("stats")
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
