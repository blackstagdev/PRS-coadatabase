"""Response shapes for the anonymous certificate lookup behind a QR code.

Separate from schemas_public.py on purpose. That file is the frozen contract for
key-authenticated storefront integrations and is consumed by a WooCommerce plugin
that fails closed on an unsupported schema version; nothing here should ever be
able to perturb it. This consumer is a person holding a product, not a storefront.
"""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel


class CertificatePage(BaseModel):
    position: int
    image_url: Optional[str] = None


class CertificateDetail(BaseModel):
    brand_name: str
    product_name: Optional[str] = None
    sku: Optional[str] = None
    lot_batch: Optional[str] = None
    analysis_date: Optional[date] = None
    lab: Optional[str] = None
    purity: Optional[str] = None
    updated_at: datetime
    page_count: int = 0
    pages: list[CertificatePage] = []


class CertificateResponse(BaseModel):
    """Always HTTP 200 — the status lives in the body.

    Same reasoning as the unknown-SKU case on the storefront API: a 404 to someone
    standing there with the physical product in their hand reads as "this site is
    broken", and it pushes an ordinary outcome onto the client's error path.

    `unavailable` deliberately covers withdrawn AND deleted as one state. Distinguishing them would tell an outsider that a certificate
    existed and was pulled, which is precisely the inference hidden_from_public
    exists to suppress.
    """

    status: Literal["ok", "unavailable", "not_found"]
    # Echoed back formatted (ABCD-1234) so the holder can compare it character by
    # character with what is printed on the label.
    code: Optional[str] = None
    # Present on `unavailable` when known, so a customer can quote it to support.
    lot_batch: Optional[str] = None
    certificate: Optional[CertificateDetail] = None


class CertificateSearchHit(BaseModel):
    code: str                      # display form, e.g. ABCD-1234
    product_name: Optional[str] = None
    sku: Optional[str] = None
    lot_batch: Optional[str] = None
    analysis_date: Optional[date] = None
    lab: Optional[str] = None
    thumbnail_url: Optional[str] = None


class CertificateSearchResponse(BaseModel):
    query: str
    count: int
    results: list[CertificateSearchHit] = []
