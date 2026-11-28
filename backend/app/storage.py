"""Object storage for Cloudflare R2 (S3 API)."""
import uuid

import boto3
from botocore.config import Config

from .config import settings


def _client():
    kwargs = {
        "aws_access_key_id": settings.STORAGE_ACCESS_KEY,
        "aws_secret_access_key": settings.STORAGE_SECRET_KEY,
        "config": Config(signature_version="s3v4"),
    }
    # R2 and custom S3 endpoints require an explicit endpoint URL
    if settings.STORAGE_ENDPOINT:
        kwargs["endpoint_url"] = settings.STORAGE_ENDPOINT
    # R2 uses region "auto"; S3 uses a real region
    kwargs["region_name"] = settings.STORAGE_REGION
    return boto3.client("s3", **kwargs)


def upload_bytes(data: bytes, key: str, content_type: str = "image/webp") -> str:
    """Upload bytes to object storage and return a public URL."""
    client = _client()
    client.put_object(
        Bucket=settings.STORAGE_BUCKET,
        Key=key,
        Body=data,
        ContentType=content_type,
    )
    return public_url(key)


def download_bytes(key: str) -> bytes:
    """Fetch an object's bytes from storage (used for stored watermark SVGs)."""
    client = _client()
    resp = client.get_object(Bucket=settings.STORAGE_BUCKET, Key=key)
    return resp["Body"].read()


def delete_object(key: str) -> None:
    """Best-effort delete of an object by key. Errors are swallowed by the caller."""
    client = _client()
    client.delete_object(Bucket=settings.STORAGE_BUCKET, Key=key)


def key_from_url(url: str) -> str | None:
    """Recover the storage key from a public URL produced by public_url(), if possible."""
    if not url:
        return None
    if settings.STORAGE_PUBLIC_BASE_URL and url.startswith(settings.STORAGE_PUBLIC_BASE_URL):
        return url[len(settings.STORAGE_PUBLIC_BASE_URL):].lstrip("/")
    if settings.STORAGE_ENDPOINT:
        prefix = f"{settings.STORAGE_ENDPOINT.rstrip('/')}/{settings.STORAGE_BUCKET}/"
        if url.startswith(prefix):
            return url[len(prefix):]
    marker = ".amazonaws.com/"
    if marker in url:
        return url.split(marker, 1)[1]
    return None


def public_url(key: str) -> str:
    if settings.STORAGE_PUBLIC_BASE_URL:
        return f"{settings.STORAGE_PUBLIC_BASE_URL.rstrip('/')}/{key}"
    if settings.STORAGE_ENDPOINT:
        return f"{settings.STORAGE_ENDPOINT.rstrip('/')}/{settings.STORAGE_BUCKET}/{key}"
    # Default AWS S3 virtual-hosted style URL
    return f"https://{settings.STORAGE_BUCKET}.s3.{settings.STORAGE_REGION}.amazonaws.com/{key}"


def _prefix() -> str:
    p = (settings.STORAGE_KEY_PREFIX or "").strip().strip("/")
    return f"{p}/" if p else ""


def coa_key_root() -> str:
    """Every COA image key starts with this — used to validate client-sent URLs."""
    return f"{_prefix()}coa/"


def make_key(prefix: str, ext: str = "webp") -> str:
    return f"{coa_key_root()}{prefix}/{uuid.uuid4().hex}.{ext}"


def make_watermark_key(ext: str) -> str:
    return f"{_prefix()}watermarks/watermark-{uuid.uuid4().hex}.{ext}"
