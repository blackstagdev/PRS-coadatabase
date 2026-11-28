"""The public storefront API contract.

Kept in its own module because it is consumed by plugins we do not control and
cannot force-upgrade. Treat these shapes as frozen: add fields, never rename or
remove them, and bump the URL prefix (/api/public/v2) for a breaking change.

Deliberately excludes uploader identity and any field a storefront has no
business seeing.
"""
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel

PUBLIC_SCHEMA_VERSION = 1


class PublicBrandRef(BaseModel):
    name: str
    slug: str


class PublicCOAPage(BaseModel):
    position: int
    image_url: Optional[str] = None  # watermarked; the raw scan is never public


class PublicCOA(BaseModel):
    id: str
    lot_batch: Optional[str] = None
    analysis_date: Optional[date] = None
    lab: Optional[str] = None
    page_count: int
    pages: list[PublicCOAPage]
    updated_at: datetime
    # Which product this certificate belongs to. Additive fields (the contract
    # permits adding, never renaming), needed because /search spans products —
    # a result has to say what it is a certificate FOR. /coas populates them too;
    # there it is redundant with the top-level sku/product_name but harmless.
    sku: Optional[str] = None
    product_name: Optional[str] = None
    # The durable short code behind this certificate's QR, and the first
    # identifier in this system that survives a corrected re-upload. `id` does
    # NOT: the duplicate-lot overwrite path deletes the row and inserts a
    # replacement with a fresh uuid4, which is why a storefront pinning a COA by
    # `id` silently loses the pin whenever that lot is re-certified. Additive, so
    # no version bump. Primary code only — the retired aliases would reveal how
    # many times a lot has been re-certified.
    public_code: Optional[str] = None


class PublicCOAListResponse(BaseModel):
    schema_version: int = PUBLIC_SCHEMA_VERSION
    brand: PublicBrandRef
    sku: str
    product_name: Optional[str] = None
    count: int          # COAs in this response
    total: int          # COAs matching the SKU overall
    coas: list[PublicCOA]


class PublicSearchResponse(BaseModel):
    """Certificates matching a free-text query, newest analysis first.

    Unlike /coas this spans products, so each entry carries its own
    sku / product_name.
    """

    schema_version: int = PUBLIC_SCHEMA_VERSION
    brand: PublicBrandRef
    query: str
    count: int          # certificates in this response
    total: int          # certificates matching the query overall
    coas: list[PublicCOA]


class PublicSkuEntry(BaseModel):
    sku: str
    coa_count: int
    updated_at: Optional[datetime] = None


class PublicSkuListResponse(BaseModel):
    schema_version: int = PUBLIC_SCHEMA_VERSION
    brand: PublicBrandRef
    count: int
    truncated: bool = False
    skus: list[PublicSkuEntry]


class PublicMeResponse(BaseModel):
    schema_version: int = PUBLIC_SCHEMA_VERSION
    brand: PublicBrandRef
