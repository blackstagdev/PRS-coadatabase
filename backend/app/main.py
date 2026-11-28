"""FastAPI application entrypoint: CORS, routers, health check, static frontend."""
import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .storage import StorageError
from .routers import (
    auth_router,
    certificate_router,
    coas_router,
    integrations_router,
    products_router,
    public_router,
    settings_router,
    stats_router,
    users_router,
)

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="PRS COA Database API", version="1.0.0")


# ---------- CORS ----------
def _cors_origins() -> list[str]:
    """The SPA origin plus every storefront allowed to call the public API."""
    origins = {
        o.strip().rstrip("/")
        for o in (settings.CORS_ALLOWED_ORIGINS or "").split(",")
        if o.strip()
    }
    if settings.FRONTEND_ORIGIN:
        origins.add(settings.FRONTEND_ORIGIN.rstrip("/"))
    if settings.ENVIRONMENT != "production":
        origins |= {
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        }
    return sorted(origins)


app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_origin_regex=settings.CORS_ALLOWED_ORIGIN_REGEX or None,
    # The SPA is same-origin and authenticates with a localStorage JWT in the
    # Authorization header, not cookies — nothing here needs credentialed CORS,
    # and turning it off is what makes a multi-origin allowlist safe. Listing a
    # storefront origin does not expose the admin API: those requests still
    # carry no JWT and get a 401.
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "If-None-Match"],
    expose_headers=["ETag", "X-RateLimit-Limit", "X-RateLimit-Remaining", "Retry-After"],
    # X-API-Key makes every public request non-simple, so each one costs a
    # preflight. Cache it for a day.
    max_age=86400,
)

# ---------- API routers ----------
app.include_router(auth_router.router)
app.include_router(users_router.router)
app.include_router(products_router.router)
app.include_router(coas_router.router)
app.include_router(integrations_router.router)
app.include_router(public_router.router)
app.include_router(certificate_router.router)
app.include_router(settings_router.router)
app.include_router(stats_router.router)


@app.exception_handler(StorageError)
def _storage_error(_request: Request, exc: StorageError):
    # Misconfigured R2 credentials/bucket: show the admin what to fix instead of a bare 500.
    logging.getLogger("prs.storage").error("Storage error: %s", exc)
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ---------- Serve built frontend (single-service deployment) ----------
# The Docker build copies the Vite production build into ./static.
STATIC_DIR = os.path.join(os.path.dirname(__file__), "..", "static")
STATIC_DIR = os.path.abspath(STATIC_DIR)

if os.path.isdir(STATIC_DIR):
    assets_dir = os.path.join(STATIC_DIR, "assets")
    if os.path.isdir(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    # Note on /c/{CODE}, the URL inside every certificate QR code: it is a PAGE,
    # not an API route, so being swallowed by this fallback is exactly the intent.
    # The rule that every API route lives under /api still holds — its data comes
    # from /api/certificate/v1/{code}. Do not "fix" /c/ by moving it under /api;
    # the path is printed on physical labels and cannot be changed afterwards.
    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str):
        # Never shadow API routes
        if full_path.startswith("api/"):
            return FileResponse(os.path.join(STATIC_DIR, "index.html"), status_code=404)
        candidate = os.path.join(STATIC_DIR, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(STATIC_DIR, "index.html"))
