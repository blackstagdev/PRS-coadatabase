"""Upload pipeline: rasterize ONE page, then run two branches concurrently —
(a) raw webp + watermark + upload to R2, (b) OpenAI extraction."""
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

from .config import settings
from .image_processing import WatermarkSpec, composite_watermark, load_image_from_bytes, to_jpeg, to_webp
from .ocr import empty_fields, run_extraction
from .storage import make_key, upload_bytes

logger = logging.getLogger("prs.pipeline")

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "pdf", "tiff", "tif", "webp"}
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp", "image/tiff", "application/pdf"}

# Memory limits — load-bearing on small Render instances (see CLAUDE.md).
# 200 DPI letter ≈ 1700x2200; 300 DPI full pages + concurrent RGBA composites OOM'd.
RASTER_DPI = settings.RASTER_DPI
MAX_DIMENSION = settings.MAX_DIMENSION

# /api/coas/upload is a sync `def` so the event loop stays free for /api/health.
# That also removes the event loop's accidental serialisation, so concurrency is
# capped explicitly here. Raising it needs a bigger instance.
MAX_CONCURRENT_RENDERS = max(1, settings.MAX_CONCURRENT_RENDERS)
RENDER_WAIT_SECONDS = settings.RENDER_WAIT_SECONDS
_render_slot = threading.BoundedSemaphore(MAX_CONCURRENT_RENDERS)


class PipelineBusy(RuntimeError):
    """No render slot became free in time. The caller should retry shortly."""


def is_pdf(content_type: str, filename: str) -> bool:
    return content_type == "application/pdf" or (filename or "").lower().endswith(".pdf")


def pdf_page_count(file_bytes: bytes) -> int:
    try:
        from pdf2image import pdfinfo_from_bytes

        return int(pdfinfo_from_bytes(file_bytes).get("Pages", 1))
    except Exception as exc:
        logger.warning("Could not read PDF page count: %s", exc)
        return 1


def _cap_size(image):
    w, h = image.size
    longest = max(w, h)
    if longest <= MAX_DIMENSION:
        return image
    s = MAX_DIMENSION / longest
    return image.resize((max(1, int(w * s)), max(1, int(h * s))))


def _rasterize(file_bytes: bytes, content_type: str, filename: str, page: int = 1):
    if is_pdf(content_type, filename):
        from pdf2image import convert_from_bytes

        page = max(1, page)
        pages = convert_from_bytes(file_bytes, dpi=RASTER_DPI, first_page=page, last_page=page)
        if not pages:
            raise ValueError(f"Could not render PDF page {page}")
        return _cap_size(pages[0])
    img = load_image_from_bytes(file_bytes)
    if getattr(img, "n_frames", 1) > 1:
        img.seek(max(0, min(page - 1, img.n_frames - 1)))
    return _cap_size(img.convert("RGB"))


def process_upload(
    file_bytes: bytes,
    content_type: str,
    filename: str,
    watermark: WatermarkSpec,
    page: int = 1,
    extract: bool = True,
) -> dict:
    """Process ONE page into a raw webp + a watermarked webp (both uploaded to R2).

    A multi-page COA is built by the client calling this once per page — never
    loop pages in here: peak memory is per request. `extract=False` skips the
    OpenAI branch for pages after the COA's extraction-source page.
    """
    if not _render_slot.acquire(timeout=RENDER_WAIT_SECONDS):
        raise PipelineBusy("The server is still rendering another page. Please retry in a moment.")

    try:
        image = _rasterize(file_bytes, content_type, filename, page)
        raw_webp = to_webp(image, quality=92)
        page_jpeg = to_jpeg(image) if extract else None
        del image

        def image_branch():
            raw_url = upload_bytes(raw_webp, make_key("raw"), "image/webp")
            wm_webp = composite_watermark(raw_webp, watermark)
            wm_url = upload_bytes(wm_webp, make_key("wm"), "image/webp")
            return raw_url, wm_url

        if extract:
            with ThreadPoolExecutor(max_workers=2) as pool:
                img_f = pool.submit(image_branch)
                ocr_f = pool.submit(run_extraction, file_bytes, content_type, filename, page_jpeg)
                raw_url, wm_url = img_f.result()
                fields, ok = ocr_f.result()
        else:
            raw_url, wm_url = image_branch()
            fields, ok = empty_fields(), False
    finally:
        _render_slot.release()

    return {"raw_url": raw_url, "watermarked_url": wm_url, "extracted": fields, "ocr_succeeded": ok}
