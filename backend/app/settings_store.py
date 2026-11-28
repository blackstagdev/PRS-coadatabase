"""Key/value app settings backed by the `app_settings` table, plus the watermark loader."""
import logging
import os
import threading
from typing import Optional

from sqlalchemy.orm import Session

from . import storage
from .config import settings
from .image_processing import WatermarkSpec
from .models import AppSetting

logger = logging.getLogger("prs.settings")

DEFAULT_WATERMARK_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "watermarks", "prs_default.svg"
)

WM_KEY = "watermark_key"      # R2 object key of the uploaded watermark (None = bundled default)
WM_URL = "watermark_url"
WM_KIND = "watermark_kind"    # "svg" | "png"
WM_OPACITY = "watermark_opacity"
WM_POSITION = "watermark_position"
WM_SCALE = "watermark_scale"

_bytes_cache: dict[str, bytes] = {}
_cache_lock = threading.Lock()


def get(db: Session, key: str, default: Optional[str] = None) -> Optional[str]:
    row = db.get(AppSetting, key)
    return row.value if row and row.value is not None else default


def set_many(db: Session, values: dict[str, Optional[str]]) -> None:
    for k, v in values.items():
        row = db.get(AppSetting, k)
        if row is None:
            db.add(AppSetting(key=k, value=v))
        else:
            row.value = v


def _float(v: Optional[str], default: float) -> float:
    try:
        return float(v) if v is not None else default
    except ValueError:
        return default


def watermark_config(db: Session) -> dict:
    key = get(db, WM_KEY)
    return {
        "watermark_key": key,
        "watermark_url": get(db, WM_URL) if key else None,
        "watermark_kind": get(db, WM_KIND) if key else None,
        "is_default": not key,
        "opacity": _float(get(db, WM_OPACITY), settings.WATERMARK_OPACITY),
        "position": get(db, WM_POSITION, settings.WATERMARK_POSITION),
        "scale": _float(get(db, WM_SCALE), settings.WATERMARK_SCALE),
    }


def _load_bytes(key: Optional[str]) -> bytes:
    if not key:
        with open(DEFAULT_WATERMARK_PATH, "rb") as fh:
            return fh.read()
    with _cache_lock:
        cached = _bytes_cache.get(key)
    if cached is not None:
        return cached
    data = storage.download_bytes(key)
    with _cache_lock:
        _bytes_cache.clear()  # only ever one live watermark
        _bytes_cache[key] = data
    return data


def remember_bytes(key: str, data: bytes) -> None:
    with _cache_lock:
        _bytes_cache.clear()
        _bytes_cache[key] = data


def load_watermark_spec(db: Session, overrides: Optional[dict] = None) -> WatermarkSpec:
    cfg = watermark_config(db)
    if overrides:
        cfg.update({k: v for k, v in overrides.items() if v is not None})
    data = _load_bytes(cfg["watermark_key"])
    return WatermarkSpec(
        data=data,
        kind=cfg["watermark_kind"] or "svg",
        opacity=cfg["opacity"],
        position=cfg["position"],
        scale=cfg["scale"],
    )
