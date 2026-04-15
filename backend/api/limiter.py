from slowapi import Limiter
from slowapi.util import get_remote_address

# Singleton rate limiter — imported by main.py (to register with the app)
# and by route modules (to apply @limiter.limit() decorators).
limiter = Limiter(key_func=get_remote_address)
