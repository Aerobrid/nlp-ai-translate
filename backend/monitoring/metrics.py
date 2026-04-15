from prometheus_client import Counter, Histogram, Gauge
import time

# Define metrics
translation_requests_total = Counter(
    'translation_requests_total',
    'Total translation requests',
    ['source_lang', 'target_lang', 'status']
)

translation_latency = Histogram(
    'translation_latency_seconds',
    'Translation latency',
    ['source_lang', 'target_lang']
)

cache_hits_total = Counter(
    'cache_hits_total',
    'Total cache hits'
)

cache_misses_total = Counter(
    'cache_misses_total',
    'Total cache misses'
)

active_models = Gauge(
    'active_models',
    'Number of loaded models'
)
