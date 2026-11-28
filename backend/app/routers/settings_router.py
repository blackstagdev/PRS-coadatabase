"""App settings: the single watermark (file + look). Read: any role. Change: Admin."""
import io
import logging
import re

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from PIL import Image
from sqlalchemy.orm import Session

from .. import settings_store, storage
from ..auth import require_admin, require_any
from ..database import get_db
from ..image_processing import WatermarkSpec, composite_watermark, sample_page, to_webp
from ..models import User
from ..schemas import WatermarkSettings, WatermarkSettingsOut

logger = logging.getLogger("prs.settings")

router = APIRouter(prefix="/api/settings", tags=["settings"])

MAX_WATERMARK_BYTES = 2 * 1024 * 1024


def _out(db: Session) -> WatermarkSettingsOut:
    cfg = settings_store.watermark_config(db)
    return WatermarkSettingsOut(
        opacity=cfg["opacity"],
        position=cfg["position"],
        scale=cfg["scale"],
        watermark_url=cfg["watermark_url"],
        watermark_kind=cfg["watermark_kind"],
        is_default=cfg["is_default"],
    )


_SCRIPT = re.compile(rb"<script\b.*?</script\s*>", re.I | re.S)
_FOREIGN = re.compile(rb"<foreignObject\b.*?</foreignObject\s*>", re.I | re.S)
_ON_ATTR = re.compile(rb"\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*')", re.I)
_EXT_HREF = re.compile(
    rb"""\s(?:xlink:)?href\s*=\s*("(?!#|data:image/)[^"]*"|'(?!#|data:image/)[^']*')""", re.I
)
_DOCTYPE = re.compile(rb"<!DOCTYPE[^>\[]*(\[.*?\])?\s*>", re.I | re.S)


def sanitize_svg(data: bytes) -> bytes:
    """Strip scripts, event handlers, foreignObject, DOCTYPE/entities and external
    references. cairosvg (unsafe=False) also refuses external resources."""
    data = _DOCTYPE.sub(b"", data)
    data = _SCRIPT.sub(b"", data)
    data = _FOREIGN.sub(b"", data)
    data = _ON_ATTR.sub(b"", data)
    data = _EXT_HREF.sub(b"", data)
    return data


@router.get("/storage-check")
def storage_check(_: User = Depends(require_admin)):
    """Diagnose the R2 configuration (credential shape, bucket reach, write, delete)."""
    return storage.diagnose()


@router.get("/watermark", response_model=WatermarkSettingsOut)
def get_watermark(db: Session = Depends(get_db), _: User = Depends(require_any)):
    return _out(db)


@router.put("/watermark", response_model=WatermarkSettingsOut)
def update_watermark(
    payload: WatermarkSettings, db: Session = Depends(get_db), _: User = Depends(require_admin)
):
    settings_store.set_many(
        db,
        {
            settings_store.WM_OPACITY: f"{payload.opacity:.3f}",
            settings_store.WM_POSITION: payload.position,
            settings_store.WM_SCALE: f"{payload.scale:.3f}",
        },
    )
    db.commit()
    return _out(db)


@router.post("/watermark/file", response_model=WatermarkSettingsOut)
def upload_watermark(
    file: UploadFile = File(...), db: Session = Depends(get_db), _: User = Depends(require_admin)
):
    """Replace the watermark with an SVG or a transparent PNG (max 2 MB)."""
    data = file.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > MAX_WATERMARK_BYTES:
        raise HTTPException(status_code=413, detail="Watermark must be 2 MB or smaller")

    name = (file.filename or "").lower()
    head = data[:512].lstrip()
    if name.endswith(".svg") or b"<svg" in data[:4096] or head.startswith(b"<?xml"):
        kind, ext, ctype = "svg", "svg", "image/svg+xml"
        data = sanitize_svg(data)
        if b"<svg" not in data:
            raise HTTPException(status_code=400, detail="Not a valid SVG file")
    elif data[:8] == b"\x89PNG\r\n\x1a\n":
        kind, ext, ctype = "png", "png", "image/png"
    else:
        raise HTTPException(status_code=415, detail="Upload an SVG or a transparent PNG")

    # Prove it renders before saving it.
    try:
        composite_watermark(to_webp(sample_page(300, 380)), WatermarkSpec(data=data, kind=kind))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"This file could not be rendered: {exc}")

    old_key = settings_store.get(db, settings_store.WM_KEY)
    key = storage.make_watermark_key(ext)
    url = storage.upload_bytes(data, key, ctype)
    settings_store.set_many(
        db,
        {settings_store.WM_KEY: key, settings_store.WM_URL: url, settings_store.WM_KIND: kind},
    )
    db.commit()
    settings_store.remember_bytes(key, data)
    if old_key:
        try:
            storage.delete_object(old_key)
        except Exception as exc:  # best effort
            logger.warning("Could not delete old watermark %s: %s", old_key, exc)
    return _out(db)


@router.delete("/watermark/file", response_model=WatermarkSettingsOut)
def reset_watermark(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """Revert to the bundled default watermark."""
    old_key = settings_store.get(db, settings_store.WM_KEY)
    settings_store.set_many(
        db, {settings_store.WM_KEY: None, settings_store.WM_URL: None, settings_store.WM_KIND: None}
    )
    db.commit()
    if old_key:
        try:
            storage.delete_object(old_key)
        except Exception as exc:
            logger.warning("Could not delete old watermark %s: %s", old_key, exc)
    return _out(db)


@router.get("/watermark/image")
def watermark_image(db: Session = Depends(get_db), _: User = Depends(require_any)):
    """The current watermark file itself (the bundled default has no public URL)."""
    cfg = settings_store.watermark_config(db)
    spec = settings_store.load_watermark_spec(db)
    ctype = "image/png" if (cfg["watermark_kind"] == "png") else "image/svg+xml"
    return Response(content=spec.data, media_type=ctype, headers={"Cache-Control": "private, max-age=60"})


@router.post("/watermark/preview")
def preview_watermark(
    payload: WatermarkSettings, db: Session = Depends(get_db), _: User = Depends(require_any)
):
    """Render the current watermark file with the given (unsaved) look onto a
    sample page. Small image, so it doesn't need the render semaphore."""
    spec = settings_store.load_watermark_spec(
        db, {"opacity": payload.opacity, "position": payload.position, "scale": payload.scale}
    )
    base = to_webp(sample_page(), quality=80)
    out = composite_watermark(base, spec)
    # Re-encode lighter for the browser.
    img = Image.open(io.BytesIO(out))
    return Response(content=to_webp(img, quality=80), media_type="image/webp",
                    headers={"Cache-Control": "no-store"})
