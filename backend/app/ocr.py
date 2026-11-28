"""OCR + field extraction with OpenAI.

Flow:
  - Native PDF with embedded text -> pdfplumber text (whole document) -> OpenAI (text prompt)
  - Scanned PDF / image           -> the already-rasterized page as a small JPEG
                                     -> OpenAI vision (reads the page directly — no Tesseract)

Every failure path returns all-None fields: extraction never blocks an upload.
"""
import base64
import io
import json
import logging
import re
from datetime import date
from typing import Optional

import pdfplumber

from .config import settings

logger = logging.getLogger("prs.ocr")

FIELDS = ("lot_batch", "analysis_date", "lab", "product_name", "purity")

EXTRACTION_SYSTEM_PROMPT = """You extract data from a Certificate of Analysis (COA) for a research compound (usually a peptide). You will receive either the COA's text or an image of a COA page. Return ONLY a JSON object, no markdown, with exactly these keys:

- lot_batch: the lot number / batch number / batch-lot code of the tested sample (not an order number, not a report/certificate number unless it is explicitly the batch).
- analysis_date: the date the analysis/testing was performed or the report was issued, in ISO format YYYY-MM-DD. If only month and year are present, use the first of that month.
- lab: the name of the laboratory or testing facility that issued the COA.
- product_name: the compound/product name as printed (e.g. "BPC-157 10mg").
- purity: the reported purity result as printed, e.g. "99.41%". Only the main purity/HPLC result.

Use null for any field you cannot find. Never guess."""

MIN_NATIVE_TEXT_CHARS = 40  # below this we treat the PDF as scanned


def empty_fields() -> dict:
    return {k: None for k in FIELDS}


def _is_pdf(content_type: str, filename: str) -> bool:
    return content_type == "application/pdf" or (filename or "").lower().endswith(".pdf")


def _extract_pdf_native(file_bytes: bytes) -> str:
    try:
        chunks = []
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for p in pdf.pages:
                chunks.append(p.extract_text() or "")
        return "\n".join(chunks)
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("pdfplumber extraction failed: %s", exc)
        return ""


def _openai_client():
    from openai import OpenAI

    return OpenAI(api_key=settings.OPENAI_API_KEY, timeout=45.0, max_retries=1)


def _call_openai(user_content) -> dict:
    client = _openai_client()
    response = client.chat.completions.create(
        model=settings.OPENAI_MODEL,
        max_tokens=400,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    )
    data = _safe_json((response.choices[0].message.content or "").strip())
    return _normalize(data) if isinstance(data, dict) else empty_fields()


def extract_from_text(raw_text: str) -> dict:
    return _call_openai(
        "COA text follows. Extract the fields.\n\n" + raw_text[:20000]
    )


def extract_from_image(jpeg_bytes: bytes) -> dict:
    b64 = base64.b64encode(jpeg_bytes).decode("ascii")
    return _call_openai(
        [
            {"type": "text", "text": "This is a page of a Certificate of Analysis. Extract the fields."},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "high"}},
        ]
    )


def run_extraction(
    file_bytes: bytes, content_type: str, filename: str, page_jpeg: Optional[bytes]
) -> tuple[dict, bool]:
    """Returns (fields, succeeded). `page_jpeg` is the rasterized selected page."""
    if not settings.OPENAI_API_KEY:
        logger.info("OPENAI_API_KEY not set; skipping extraction")
        return empty_fields(), False
    try:
        fields = None
        if _is_pdf(content_type, filename):
            text = _extract_pdf_native(file_bytes)
            if text and len(text.strip()) >= MIN_NATIVE_TEXT_CHARS:
                logger.info("Native PDF text (%d chars) -> OpenAI text", len(text))
                fields = extract_from_text(text)
        if fields is None or not any(fields.values()):
            if page_jpeg:
                logger.info("Using OpenAI vision on rendered page")
                fields = extract_from_image(page_jpeg)
        fields = fields or empty_fields()
        return fields, any(fields.values())
    except Exception as exc:
        logger.warning("Extraction failed: %s", exc)
        return empty_fields(), False


# ---------------------------------------------------------------------------

def _safe_json(text: str) -> Optional[dict]:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return None
        return None


def _clean(value) -> Optional[str]:
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() in {"null", "none", "n/a", "na", "unknown", "-"}:
        return None
    return s[:255]


_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def _clean_date(value) -> Optional[str]:
    s = _clean(value)
    if not s:
        return None
    m = _ISO.match(s)
    if not m:
        return None
    try:
        d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    if d.year < 2000 or d > date.today().replace(year=date.today().year + 1):
        return None
    return d.isoformat()


def _normalize(data: dict) -> dict:
    out = {k: _clean(data.get(k)) for k in FIELDS}
    out["analysis_date"] = _clean_date(data.get("analysis_date"))
    if out["purity"]:
        out["purity"] = out["purity"][:64]
    return out
