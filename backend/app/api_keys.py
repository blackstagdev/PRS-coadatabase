"""API-key generation, hashing, and the public-API auth dependency.

Entirely separate from the JWT deps in auth.py — a key grants read-only access to
the published COAs and nothing else. It can never reach an admin route.
"""
import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .config import settings
from .models import ApiKey

KEY_ENV_PREFIX = "coa_live_"
PREFIX_LEN = len(KEY_ENV_PREFIX) + 6  # e.g. "coa_live_Xk3p9Q"
# last_used_at is a coarse "is this key alive" signal, not an access log — only
# write it when it is meaningfully stale, so a busy storefront doesn't turn every
# read into a write.
LAST_USED_THROTTLE = timedelta(minutes=15)


@dataclass(frozen=True)
class PublicClient:
    """What a valid API key resolves to. The brand fields are fixed (single-brand
    app) but kept so the frozen public response shapes stay unchanged."""
    key_id: uuid.UUID
    brand_name: str
    brand_slug: str


def generate_key() -> tuple[str, str, str]:
    """Return (plaintext, prefix, sha256hex). The plaintext is never persisted."""
    plaintext = f"{KEY_ENV_PREFIX}{secrets.token_urlsafe(32)}"
    return plaintext, plaintext[:PREFIX_LEN], hash_key(plaintext)


def hash_key(plaintext: str) -> str:
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def get_public_client(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    origin: str | None = Header(default=None, alias="Origin"),
    db: Session = Depends(get_db),
) -> PublicClient:
    """Resolve X-API-Key. 401 on anything unusable."""
    invalid = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key",
    )
    if not x_api_key:
        raise invalid

    digest = hash_key(x_api_key.strip())
    key = db.scalar(select(ApiKey).where(ApiKey.key_hash == digest))
    # The lookup is already an exact match on a digest; compare_digest is belt
    # and braces against any future non-constant-time comparison creeping in.
    if not key or not hmac.compare_digest(key.key_hash, digest):
        raise invalid
    if not key.is_active or key.revoked_at is not None:
        raise invalid

    # Defence in depth only: CORS middleware runs before dependencies and
    # browsers omit custom headers on preflight, so this cannot be the CORS
    # mechanism. What it does buy: a key scraped out of a storefront's client-side
    # JS stops working from anyone else's site. Empty list = unrestricted, which
    # is right because server-side callers send no Origin at all.
    if origin and key.allowed_origins and origin.rstrip("/") not in [
        o.rstrip("/") for o in key.allowed_origins
    ]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This API key is not allowed from this origin",
        )

    now = datetime.now(timezone.utc)
    if key.last_used_at is None or now - key.last_used_at > LAST_USED_THROTTLE:
        key.last_used_at = now
        db.commit()

    return PublicClient(
        key_id=key.id,
        brand_name=settings.BRAND_NAME,
        brand_slug=settings.BRAND_SLUG,
    )
