"""Object storage for Cloudflare R2 (S3 API)."""
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .config import settings


class StorageError(RuntimeError):
    """A storage call failed. The message is safe to show to an admin."""


_HINTS = {
    "AccessDenied": (
        "R2 refused the request (Access Denied). Check that the R2 API token has "
        "'Object Read & Write' permission, includes bucket '{bucket}', has no IP filter, "
        "and that STORAGE_ACCESS_KEY / STORAGE_SECRET_KEY are the S3 'Access Key ID' and "
        "'Secret Access Key' (not the Cloudflare token value)."
    ),
    "InvalidAccessKeyId": "R2 doesn't recognise STORAGE_ACCESS_KEY. Copy the token's 'Access Key ID' again.",
    "SignatureDoesNotMatch": "STORAGE_SECRET_KEY is wrong for this access key. Copy the 'Secret Access Key' again.",
    "NoSuchBucket": "Bucket '{bucket}' doesn't exist on this R2 account. Check STORAGE_BUCKET and STORAGE_ENDPOINT.",
    "InvalidRegionName": "STORAGE_REGION must be 'auto' for Cloudflare R2.",
    # HEAD requests carry no error body, so R2's AccessDenied surfaces as a bare 403.
    "403": (
        "Forbidden: the key pair is valid but not authorised for bucket '{bucket}'. Edit the R2 API "
        "token: permission 'Object Read & Write', bucket list includes '{bucket}', no IP filter — and "
        "create it in the same Cloudflare account as the endpoint. Also compare STORAGE_ENDPOINT with the "
        "bucket's Settings → S3 API URL: jurisdiction buckets need e.g. https://<ACCOUNT_ID>.us.r2.cloudflarestorage.com."
    ),
    "404": "Bucket '{bucket}' not found on this account/endpoint. Check STORAGE_BUCKET and STORAGE_ENDPOINT.",
}


def _explain(exc: Exception) -> StorageError:
    if isinstance(exc, ClientError):
        code = exc.response.get("Error", {}).get("Code", "")
        hint = _HINTS.get(code)
        if hint:
            return StorageError(hint.format(bucket=settings.STORAGE_BUCKET))
        return StorageError(f"Storage error ({code or 'unknown'}): {exc}")
    return StorageError(f"Could not reach storage: {exc}")


def _is_r2() -> bool:
    return "r2.cloudflarestorage.com" in (settings.STORAGE_ENDPOINT or "")


def _client():
    kwargs = {
        "aws_access_key_id": settings.STORAGE_ACCESS_KEY,
        "aws_secret_access_key": settings.STORAGE_SECRET_KEY,
        "config": Config(signature_version="s3v4"),
    }
    if settings.STORAGE_ENDPOINT:
        kwargs["endpoint_url"] = settings.STORAGE_ENDPOINT.rstrip("/")
    # R2 only accepts region "auto" (a bucket's US/EU "location" is just a hint).
    kwargs["region_name"] = "auto" if _is_r2() else settings.STORAGE_REGION
    return boto3.client("s3", **kwargs)


def upload_bytes(data: bytes, key: str, content_type: str = "image/webp") -> str:
    """Upload bytes to object storage and return a public URL."""
    try:
        _client().put_object(
            Bucket=settings.STORAGE_BUCKET,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
    except (ClientError, BotoCoreError) as exc:
        raise _explain(exc) from exc
    return public_url(key)


def diagnose() -> dict:
    """Step-by-step R2 check for the admin UI. Never returns secrets."""
    from urllib.parse import urlparse

    ak, sk = settings.STORAGE_ACCESS_KEY or "", settings.STORAGE_SECRET_KEY or ""
    host = urlparse(settings.STORAGE_ENDPOINT or "").netloc
    account = host.split(".")[0] if host.endswith("r2.cloudflarestorage.com") else None
    checks: list[dict] = []

    def add(name, ok, detail):
        checks.append({"name": name, "ok": ok, "detail": detail})

    add("Endpoint", bool(account),
        f"{host or '(STORAGE_ENDPOINT not set)'}"
        + (f" — Cloudflare account {account}" if account else " — expected https://<ACCOUNT_ID>.r2.cloudflarestorage.com")
        + (" (jurisdiction endpoint: the bucket must have been created in that jurisdiction)"
           if any(j in host for j in (".eu.", ".fedramp.", ".us.")) else
           " (standard endpoint: if the bucket's Settings → S3 API URL contains .us./.eu./.fedramp., "
           "use that jurisdiction endpoint instead)"))
    add("Bucket name", bool(settings.STORAGE_BUCKET), settings.STORAGE_BUCKET or "(STORAGE_BUCKET not set)")
    add("Access Key ID", len(ak) == 32,
        f"{len(ak)} characters, starts '{ak[:4]}…'" + ("" if len(ak) == 32 else
        " — an R2 Access Key ID is 32 characters. A ~40-character value is the Cloudflare token value, not the S3 key."))
    add("Secret Access Key", len(sk) == 64,
        f"{len(sk)} characters" + ("" if len(sk) == 64 else " — an R2 Secret Access Key is 64 characters."))

    client = _client()
    steps = [
        ("Reach bucket", lambda: client.head_bucket(Bucket=settings.STORAGE_BUCKET)),
        ("Write test file", lambda: client.put_object(
            Bucket=settings.STORAGE_BUCKET, Key=f"{_prefix()}_healthcheck.txt", Body=b"ok", ContentType="text/plain")),
        ("Public URL serves the file", lambda: _check_public(f"{_prefix()}_healthcheck.txt")),
        ("Delete test file", lambda: client.delete_object(
            Bucket=settings.STORAGE_BUCKET, Key=f"{_prefix()}_healthcheck.txt")),
    ]
    for name, fn in steps:
        try:
            fn()
            add(name, True, "OK")
        except StorageError as exc:
            add(name, False, str(exc))
        except (ClientError, BotoCoreError) as exc:
            code = exc.response.get("Error", {}).get("Code", "") if isinstance(exc, ClientError) else ""
            add(name, False, f"{code or type(exc).__name__}: {_explain(exc)}")
            if name == "Write test file":
                break  # nothing to delete
    return {"ok": all(c["ok"] for c in checks), "checks": checks,
            "public_base_url": settings.STORAGE_PUBLIC_BASE_URL or None}


def _check_public(key: str) -> None:
    """GET the object through the public base URL, exactly as a browser would."""
    import urllib.error
    import urllib.request

    base = (settings.STORAGE_PUBLIC_BASE_URL or "").rstrip("/")
    if not base:
        raise StorageError(
            "STORAGE_PUBLIC_BASE_URL is not set, so images use the private S3 endpoint and won't load "
            "in browsers. Enable the bucket's Public Development URL (r2.dev) or a custom domain and set it."
        )
    if "r2.cloudflarestorage.com" in base:
        raise StorageError(
            f"STORAGE_PUBLIC_BASE_URL is the private S3 API endpoint ({base}). Use the bucket's public "
            "r2.dev URL or custom domain instead."
        )
    url = public_url(key)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "prs-coa-storage-check"})
        with urllib.request.urlopen(req, timeout=10) as r:
            if r.status != 200:
                raise StorageError(f"{url} returned HTTP {r.status}.")
    except urllib.error.HTTPError as e:
        raise StorageError(
            f"{url} returned HTTP {e.code}. Check that public access (r2.dev or custom domain) is enabled "
            "on this bucket and that STORAGE_PUBLIC_BASE_URL matches it exactly (no bucket name)."
        )
    except urllib.error.URLError as e:
        raise StorageError(f"Could not open {url}: {e.reason}. Is the public URL / custom domain correct?")


def download_bytes(key: str) -> bytes:
    """Fetch an object's bytes from storage (used for stored watermark SVGs)."""
    try:
        resp = _client().get_object(Bucket=settings.STORAGE_BUCKET, Key=key)
        return resp["Body"].read()
    except (ClientError, BotoCoreError) as exc:
        raise _explain(exc) from exc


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
