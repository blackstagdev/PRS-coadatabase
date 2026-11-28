"""Public storefront API — authenticated by X-API-Key.

Consumed by the PRS WooCommerce plugin (COA Manager). Lives under /api because the
SPA catch-all in main.py swallows everything else, and under /v1 because these
shapes are consumed by clients we cannot force-upgrade.
"""
import hashlib
from email.utils import format_datetime

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..api_keys import PublicClient
from ..database import get_db
from ..models import COA, Product
from ..rate_limit import rate_limited_client
from ..schemas_public import (
    PUBLIC_SCHEMA_VERSION,
    PublicBrandRef,
    PublicCOA,
    PublicCOAListResponse,
    PublicCOAPage,
    PublicMeResponse,
    PublicSearchResponse,
    PublicSkuEntry,
    PublicSkuListResponse,
)

router = APIRouter(prefix="/api/public/v1", tags=["public"])

MAX_SKUS = 5000
CACHE_CONTROL = "public, max-age=300"


def _etag(*parts) -> str:
    raw = "|".join("" if p is None else str(p) for p in parts)
    return f'W/"{hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]}"'


def _matches_etag(if_none_match: str | None, etag: str) -> bool:
    if not if_none_match:
        return False
    return any(candidate.strip() == etag for candidate in if_none_match.split(","))


def _cache_headers(response: Response, etag: str) -> None:
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = CACHE_CONTROL


def _coa_to_public(coa: COA) -> PublicCOA:
    pages = sorted(coa.pages, key=lambda p: p.position)
    if not pages and coa.watermarked_url:
        # A COA written before multi-page, if the backfill has not been applied.
        items = [PublicCOAPage(position=1, image_url=coa.watermarked_url)]
    else:
        items = [
            PublicCOAPage(position=i, image_url=p.watermarked_url)
            for i, p in enumerate(pages, start=1)
        ]
    return PublicCOA(
        id=str(coa.id),
        lot_batch=coa.lot_batch,
        analysis_date=coa.analysis_date,
        lab=coa.lab,
        page_count=len(items),
        pages=items,
        updated_at=coa.updated_at,
        sku=coa.product.sku if coa.product else None,
        product_name=coa.product.product_name if coa.product else None,
        public_code=coa.public_code,
    )


@router.get("/coas", response_model=PublicCOAListResponse)
def coas_by_sku(
    response: Response,
    sku: str = Query(..., min_length=1, max_length=255, description="Exact product SKU"),
    limit: int = Query(default=20, ge=1, le=100),
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
    db: Session = Depends(get_db),
    client: PublicClient = Depends(rate_limited_client),
):
    """COAs for one SKU newest analysis first.

    An unknown SKU returns 200 with count 0, not 404: a storefront calls this for
    every product and most products have no COA, so 404 would make the error path
    the common path and bury real failures in the logs.
    """
    norm = sku.strip()
    base = (
        select(COA)
        .join(Product, COA.product_id == Product.id)
        .where(
            func.lower(Product.sku) == norm.lower(),
            # Admin-withheld: not pure, missing weight, and so on. The row stays
            # in the database and in the admin SPA; it is simply not published.
            COA.hidden_from_public.is_(False),
        )
    )

    # Cheap aggregate first, so a cache hit costs exactly one query.
    #
    # The subquery is materialised ONCE and aggregated over its OWN columns.
    # func.max(COA.updated_at) names the entity instead, which puts `coas` back
    # into the FROM clause and cross-joins it against the subquery: measured in
    # production that made `total` = matching rows x 1420 (every COA row), and
    # Last-Modified the newest COA in the whole table rather than in this SKU.
    sub = base.subquery()
    total, last_modified = db.execute(
        select(func.count(), func.max(sub.c.updated_at)).select_from(sub)
    ).one()
    total = total or 0

    etag = _etag(PUBLIC_SCHEMA_VERSION, client.brand_slug, norm.lower(), limit, total, last_modified)
    if _matches_etag(if_none_match, etag):
        not_modified = Response(status_code=status.HTTP_304_NOT_MODIFIED)
        _cache_headers(not_modified, etag)
        return not_modified

    coas = (
        db.scalars(
            base.options(joinedload(COA.product), selectinload(COA.pages))
            .order_by(COA.analysis_date.desc().nulls_last(), COA.created_at.desc())
            .limit(limit)
        )
        .unique()
        .all()
    )

    product = (
        coas[0].product
        if coas
        else db.scalar(
            select(Product).where(
                func.lower(Product.sku) == norm.lower(),
            )
        )
    )

    _cache_headers(response, etag)
    if last_modified:
        response.headers["Last-Modified"] = format_datetime(last_modified, usegmt=True)

    return PublicCOAListResponse(
        brand=PublicBrandRef(name=client.brand_name, slug=client.brand_slug),
        sku=product.sku if product else norm,  # canonical casing when known
        product_name=product.product_name if product else None,
        count=len(coas),
        total=total,
        coas=[_coa_to_public(c) for c in coas],
    )


def _like_term(term: str) -> str:
    """Escape LIKE metacharacters so a query cannot widen its own match.

    Without this a query of `%` matches every row — which the authenticated
    admin search (coas_router.list_coas) does allow, and which is exactly the
    thing not to copy onto a public endpoint.
    """
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    return f"%{escaped}%"


@router.get("/search", response_model=PublicSearchResponse)
def search_coas(
    response: Response,
    q: str = Query(..., min_length=2, max_length=255, description="Lot, product name or SKU"),
    limit: int = Query(default=20, ge=1, le=50),
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
    db: Session = Depends(get_db),
    client: PublicClient = Depends(rate_limited_client),
):
    """Free-text search across the certificates.

    Matches lot/batch, product name and SKU. Intended for a storefront "look up
    your lot number" page, so it spans products and every result carries its own
    sku / product_name.

    A query matching nothing is 200 with `count: 0`, consistent with /coas —
    "no results" is an ordinary outcome of a search, not an error.
    """
    norm = " ".join(q.split())  # collapse internal whitespace
    if len(norm) < 2:
        # Reachable when the input was all whitespace, which passes min_length.
        return PublicSearchResponse(
            brand=PublicBrandRef(name=client.brand_name, slug=client.brand_slug),
            query=norm,
            count=0,
            total=0,
            coas=[],
        )

    like = _like_term(norm)
    base = (
        select(COA)
        .join(Product, COA.product_id == Product.id)
        .where(
            # A sibling of the or_() below, NOT a member of it —
            # inside the or_ it would be satisfied by any row matching the search
            # text, making it a no-op that publishes every withheld COA.
            COA.hidden_from_public.is_(False),
            # escape="\\" is declared explicitly rather than relying on Postgres's
            # default, so _like_term's escaping cannot be defeated by a server
            # setting we do not control.
            or_(
                COA.lot_batch.ilike(like, escape="\\"),
                Product.product_name.ilike(like, escape="\\"),
                Product.sku.ilike(like, escape="\\"),
            ),
        )
    )

    # Cheap aggregate first, so a cache hit costs exactly one query. Aggregated
    # over the subquery's own columns — see the note in coas_by_sku for what
    # naming the entity here does to `total`.
    sub = base.subquery()
    total, last_modified = db.execute(
        select(func.count(), func.max(sub.c.updated_at)).select_from(sub)
    ).one()
    total = total or 0

    etag = _etag(PUBLIC_SCHEMA_VERSION, client.brand_slug, "search", norm.lower(), limit, total, last_modified)
    if _matches_etag(if_none_match, etag):
        not_modified = Response(status_code=status.HTTP_304_NOT_MODIFIED)
        _cache_headers(not_modified, etag)
        return not_modified

    coas = (
        db.scalars(
            base.options(joinedload(COA.product), selectinload(COA.pages))
            .order_by(COA.analysis_date.desc().nulls_last(), COA.created_at.desc())
            .limit(limit)
        )
        .unique()
        .all()
    )

    _cache_headers(response, etag)
    if last_modified:
        response.headers["Last-Modified"] = format_datetime(last_modified, usegmt=True)

    return PublicSearchResponse(
        brand=PublicBrandRef(name=client.brand_name, slug=client.brand_slug),
        query=norm,
        count=len(coas),
        total=total,
        coas=[_coa_to_public(c) for c in coas],
    )


@router.get("/skus", response_model=PublicSkuListResponse)
def skus_with_coas(
    response: Response,
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
    db: Session = Depends(get_db),
    client: PublicClient = Depends(rate_limited_client),
):
    """Every SKU that has at least one COA.

    A plugin caches this (hourly is plenty) and then renders nothing for the many
    products with no COA without making any request at all.
    """
    # `visible_coas` never reaches the body — it exists so the ETag can see a
    # change the other two aggregates are blind to. Hide the OLDER of two COAs on
    # one SKU: COUNT(DISTINCT sku) does not move (the SKU still has one) and
    # MAX(updated_at) does not move either (the newer one still holds it) — but
    # the body DOES change, because that SKU's coa_count drops 2 -> 1. Without
    # this the response is served from cache indefinitely: the WooCommerce
    # client's 304 path calls Cache::touch(), which re-arms the fresh TTL from
    # the stale payload, so a frozen ETag is permanent staleness rather than an
    # hour of it. It costs nothing — same scan, one more aggregate.
    total, visible_coas, last_modified = db.execute(
        select(
            func.count(func.distinct(Product.sku)),
            func.count(COA.id),
            func.max(COA.updated_at),
        )
        .select_from(COA)
        .join(Product, COA.product_id == Product.id)
        .where(COA.hidden_from_public.is_(False))
    ).one()
    total = total or 0

    etag = _etag(
        PUBLIC_SCHEMA_VERSION, client.brand_slug, "skus", total, visible_coas or 0, last_modified
    )
    if _matches_etag(if_none_match, etag):
        not_modified = Response(status_code=status.HTTP_304_NOT_MODIFIED)
        _cache_headers(not_modified, etag)
        return not_modified

    # The same filter as the aggregate above — this endpoint writes its query
    # twice, so the predicate has to be added twice or `total` and the body
    # disagree. Because both are GROUP BY Product.sku over COA rows, a SKU whose
    # certificates are all hidden produces no group at all and drops out of the
    # list entirely: no coa_count: 0 entry, no HAVING needed. That is what stops
    # a storefront believing a product has certificates and then rendering an
    # empty card.
    rows = db.execute(
        select(Product.sku, func.count(COA.id), func.max(COA.updated_at))
        .select_from(COA)
        .join(Product, COA.product_id == Product.id)
        .where(COA.hidden_from_public.is_(False))
        .group_by(Product.sku)
        .order_by(Product.sku)
        .limit(MAX_SKUS + 1)
    ).all()
    truncated = len(rows) > MAX_SKUS
    rows = rows[:MAX_SKUS]

    _cache_headers(response, etag)
    return PublicSkuListResponse(
        brand=PublicBrandRef(name=client.brand_name, slug=client.brand_slug),
        count=len(rows),
        truncated=truncated,
        skus=[
            PublicSkuEntry(sku=sku, coa_count=count, updated_at=updated)
            for sku, count, updated in rows
        ],
    )


@router.get("/me", response_model=PublicMeResponse)
def whoami(client: PublicClient = Depends(rate_limited_client)):
    """Key introspection, so a plugin's setup screen can confirm its credential."""
    return PublicMeResponse(
        brand=PublicBrandRef(name=client.brand_name, slug=client.brand_slug)
    )
