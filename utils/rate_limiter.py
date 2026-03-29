"""
Simple in-memory rate limiter for API endpoints.
Prevents abuse of data-fetching endpoints.
"""
import time
import threading
from collections import defaultdict

_lock = threading.Lock()
_requests: dict = defaultdict(list)


def is_rate_limited(key: str, max_requests: int = 30, window_seconds: int = 60) -> bool:
    """
    Returns True if the key has exceeded max_requests in the past window_seconds.
    key is typically f"{ip}:{endpoint}" or just IP.
    """
    now = time.time()
    cutoff = now - window_seconds

    with _lock:
        # Clean old requests
        _requests[key] = [t for t in _requests[key] if t > cutoff]

        if len(_requests[key]) >= max_requests:
            return True

        _requests[key].append(now)
        return False


def get_client_key(request) -> str:
    """Extract client identifier from request."""
    # X-Forwarded-For for reverse proxy, fallback to remote_addr
    ip = request.headers.get('X-Forwarded-For', request.remote_addr)
    if ip and ',' in ip:
        ip = ip.split(',')[0].strip()
    return ip or 'unknown'


def is_rate_limited_strict(key: str, max_requests: int = 5, window_seconds: int = 300) -> bool:
    """Stricter rate limit for sensitive endpoints (login, register).
    Default: 5 attempts per 5 minutes per IP.
    """
    return is_rate_limited(key + ':strict', max_requests, window_seconds)
