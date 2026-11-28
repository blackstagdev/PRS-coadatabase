"""Anonymous certificate lookup — what a QR code on a product label resolves to,
plus the public /verify search.

EVERY ROUTE IN THIS FILE IS UNAUTHENTICATED. Nothing with a `rate_limited_client`
dependency belongs here. Because there is no API key, the gates must be applied by
hand: the code exists, `coa_id` is set, and `hidden_from_public` is false.
"""
import hashlib
from email.utils import format_datetime

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from .. import public_codes
from ..config import settings
from ..database import get_db
from ..models import COA, COAPublicCode, Product
from ..rate_limit import rate_limited_anonymous
from ..schemas_certificate import (
    CertificateDetail,
    CertificatePage,
    CertificateResponse,
    CertificateSearchHit,
    CertificateSearchResponse,
)

router = APIRouter(prefix="/api/certificate/v1", tags=["certificate"])

# 60s, not 300: hiding a COA is a recall lever.
CACHE_CONTROL_OK = "public, max-age=60"
SEARCH_LIMIT = 12


def _no_store(response: Response) -> None:
    """Never cache a negative answer — both states are reversible in one click."""
    response.headers["Cache-Control"] = "no-store"


def _like_term(term: str) -> str:
    """Escape LIKE metacharacters so a public query of `%` can't match everything."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


@router.get("/search", response_model=CertificateSearchResponse)
def search_certificates(
    response: Response,
    q: str = Query(..., min_length=3, max_length=64),
    db: Session = Depends(get_db),
    _: None = Depends(rate_limited_anonymous),
):
    """Public /verify search: an exact certificate code, or a lot number / product.

    Declared BEFORE /{code} so the path isn't captured as a code. Published COAs
    only; capped at SEARCH_LIMIT; lot/product matching is escaped ILIKE.
    """
    response.headers["X-Robots-Tag"] = "noindex"
    response.headers["Cache-Control"] = "no-store"
    norm = " ".join(q.split())
    if len(norm) < 3:
        return CertificateSearchResponse(query=norm, count=0)

    hits: list[COA] = []
    code = public_codes.normalize(norm)
    if code:
        row = db.get(COAPublicCode, code)
        if row and row.coa_id:
            coa = db.get(COA, row.coa_id)
            if coa and not coa.hidden_from_public:
                hits.append(coa)

    if not hits:
        like = _like_term(norm)
        hits = (
            db.scalars(
                select(COA)
                .join(Product, COA.product_id == Product.id)
                .where(
                    COA.hidden_from_public.is_(False),
                    or_(
                        COA.lot_batch.ilike(like, escape="\\"),
                        Product.product_name.ilike(like, escape="\\"),
                        func.lower(Product.sku) == norm.lower(),
                    ),
                )
                .options(joinedload(COA.product), selectinload(COA.codes))
                .order_by(COA.analysis_date.desc().nulls_last(), COA.created_at.desc())
                .limit(SEARCH_LIMIT)
            )
            .unique()
            .all()
        )

    results = []
    for c in hits:
        if not c.public_code:
            continue
        results.append(
            CertificateSearchHit(
                code=public_codes.format_display(c.public_code),
                product_name=c.product.product_name if c.product else None,
                sku=c.product.sku if c.product else None,
                lot_batch=c.lot_batch,
                analysis_date=c.analysis_date,
                lab=c.lab,
                thumbnail_url=c.watermarked_url,
            )
        )
    return CertificateSearchResponse(query=norm, count=len(results), results=results)


@router.get("/{code}", response_model=CertificateResponse)
def lookup_certificate(
    code: str,
    response: Response,
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
    db: Session = Depends(get_db),
    _: None = Depends(rate_limited_anonymous),
):
    """Resolve a printed code to its certificate. Always 200; outcome in `status`.

    O(1) by construction: one primary-key lookup plus a selectin for pages.
    """
    normalized = public_codes.normalize(code)
    response.headers["X-Robots-Tag"] = "noindex"

    if not normalized:
        _no_store(response)
        return CertificateResponse(status="not_found", code=code[:32])

    display = public_codes.format_display(normalized)
    row = db.get(COAPublicCode, normalized)
    if row is None or (row.coa_id is None and row.claimed_at is None):
        _no_store(response)
        return CertificateResponse(status="not_found", code=display)

    coa = (
        db.scalar(
            select(COA)
            .where(COA.id == row.coa_id)
            .options(joinedload(COA.product), selectinload(COA.pages))
        )
        if row.coa_id is not None
        else None
    )

    # Deleted (SET NULL left claimed_at behind) or withheld -> one `unavailable`
    # state, so an outsider can't infer a certificate existed and was pulled.
    if coa is None or coa.hidden_from_public:
        _no_store(response)
        return CertificateResponse(
            status="unavailable",
            code=display,
            lot_batch=coa.lot_batch if coa is not None else None,
        )

    pages = sorted(coa.pages, key=lambda p: p.position)
    items = [CertificatePage(position=i, image_url=p.watermarked_url) for i, p in enumerate(pages, start=1)]
    if not items and coa.watermarked_url:
        items = [CertificatePage(position=1, image_url=coa.watermarked_url)]

    etag = 'W/"{}"'.format(
        hashlib.sha256(
            "|".join([normalized, coa.updated_at.isoformat(), str(coa.hidden_from_public)]).encode("utf-8")
        ).hexdigest()[:32]
    )
    if if_none_match and any(c.strip() == etag for c in if_none_match.split(",")):
        not_modified = Response(status_code=status.HTTP_304_NOT_MODIFIED)
        not_modified.headers["ETag"] = etag
        not_modified.headers["Cache-Control"] = CACHE_CONTROL_OK
        not_modified.headers["X-Robots-Tag"] = "noindex"
        return not_modified

    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = CACHE_CONTROL_OK
    response.headers["Last-Modified"] = format_datetime(coa.updated_at, usegmt=True)

    return CertificateResponse(
        status="ok",
        code=display,
        lot_batch=coa.lot_batch,
        certificate=CertificateDetail(
            brand_name=settings.BRAND_NAME,
            product_name=coa.product.product_name if coa.product else None,
            sku=coa.product.sku if coa.product else None,
            lot_batch=coa.lot_batch,
            analysis_date=coa.analysis_date,
            lab=coa.lab,
            purity=coa.purity,
            updated_at=coa.updated_at,
            page_count=len(items),
            pages=items,
        ),
    )
