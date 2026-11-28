"""Tiny in-process token-bucket limiter for the public storefront API.

Deliberately dependency-free — no slowapi, no redis. backend/start.sh runs
uvicorn with NO --workers flag, i.e. a single process, so an in-memory bucket is
authoritative today. If workers are ever added the effective limit becomes N x
these numbers; change start.sh and this comment together.
"""
import time
from threading import Lock

from fastapi import Depends, HTTPException, Request, Response, status

from .api_keys import PublicClient, get_public_client
from .config import settings

_lock = Lock()
_buckets: dict[str, tuple[float, float]] = {}  # key -> (tokens, monotonic ts)
_MAX_TRACKED = 5000


def _evict_locked(now: float, full_after: float) -> None:
    """Drop buckets idle long enough to have fully refilled — rare and safe."""
    stale = [k for k, (_, last) in _buckets.items() if now - last > full_after]
    for k in stale:
        del _buckets[k]


def take(bucket: str, rate_per_sec: float, burst: float) -> tuple[bool, float]:
    """Consume one token. Returns (allowed, tokens_remaining)."""
    now = time.monotonic()
    with _lock:
        tokens, last = _buckets.get(bucket, (burst, now))
        tokens = min(burst, tokens + (now - last) * rate_per_sec)
        if tokens < 1.0:
            _buckets[bucket] = (tokens, now)
            return False, tokens
        tokens -= 1.0
        if len(_buckets) > _MAX_TRACKED:
            _evict_locked(now, burst / rate_per_sec if rate_per_sec else 3600.0)
        _buckets[bucket] = (tokens, now)
        return True, tokens


def rate_limited_client(
    response: Response,
    client: PublicClient = Depends(get_public_client),
) -> PublicClient:
    """get_public_client + a per-key token bucket."""
    rate_per_sec = max(settings.PUBLIC_RATE_PER_MINUTE, 1) / 60.0
    burst = float(max(settings.PUBLIC_RATE_BURST, 1))
    allowed, remaining = take(str(client.key_id), rate_per_sec, burst)
    response.headers["X-RateLimit-Limit"] = str(settings.PUBLIC_RATE_PER_MINUTE)
    response.headers["X-RateLimit-Remaining"] = str(int(max(0.0, remaining)))
    if not allowed:
        retry_after = max(1, int(1.0 / rate_per_sec))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )
    return client


def client_ip(request: Request) -> str:
    """Best-effort caller IP.

    Render terminates TLS at a proxy, and uvicorn's forwarded_allow_ips defaults
    to 127.0.0.1, so request.client.host is the proxy rather than the caller —
    read the left-most X-Forwarded-For entry instead. It is trivially spoofable,
    which is why the per-IP bucket below is only a courtesy limit and the global
    bucket is what actually protects the threadpool.
    """
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first[:64]
    return request.client.host if request.client else "unknown"


def rate_limited_anonymous(request: Request, response: Response) -> None:
    """Two buckets for the unauthenticated certificate lookup.

    There is no API key here to key a bucket on, and the handler is a sync `def`
    that occupies one of the 40 threadpool threads for its duration — so an
    unbudgeted anonymous route is a threadpool-exhaustion vector. The global
    bucket is the real protection; the per-IP one just keeps a single careless
    caller from eating it.
    """
    global_rate = max(settings.CERT_RATE_GLOBAL_PER_MINUTE, 1) / 60.0
    global_burst = float(max(settings.CERT_RATE_GLOBAL_BURST, 1))
    ip_rate = max(settings.CERT_RATE_PER_MINUTE, 1) / 60.0
    ip_burst = float(max(settings.CERT_RATE_BURST, 1))

    ok_global, _ = take("cert:global", global_rate, global_burst)
    ok_ip, remaining = take(f"cert:ip:{client_ip(request)}", ip_rate, ip_burst)

    response.headers["X-RateLimit-Limit"] = str(settings.CERT_RATE_PER_MINUTE)
    response.headers["X-RateLimit-Remaining"] = str(int(max(0.0, remaining)))
    if not (ok_global and ok_ip):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests",
            headers={"Retry-After": "5"},
        )
