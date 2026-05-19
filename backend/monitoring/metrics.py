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
    ['source_lang', 'target_lang'],
    buckets=[0.1, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 7.5, 10.0, 15.0]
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

# Performance monitoring metrics (new)
background_task_duration = Histogram(
    'background_task_duration_seconds',
    'Duration of background database write tasks'
)

database_connection_pool_usage = Gauge(
    'database_connection_pool_usage',
    'Current database connection pool utilization (0.0-1.0)'
)

request_dedup_hits = Counter(
    'request_dedup_hits_total',
    'Requests saved by deduplication (simultaneous identical requests)'
)

cache_key_normalization_hits = Counter(
    'cache_key_normalization_hits_total',
    'Additional cache hits from whitespace normalization'
)
