"""Helpers to convert ORM objects into response schemas with denormalized names."""
from datetime import date
from typing import Optional

from .config import settings
from .models import COA, ApiKey, Product, User
from .schemas import ApiKeyOut, COAOut, COAPageOut, ProductOut, UserOut


def api_key_to_out(key: ApiKey) -> ApiKeyOut:
    """Never includes the key itself — only the non-secret prefix."""
    return ApiKeyOut(
        id=key.id,
        label=key.label,
        key_prefix=key.key_prefix,
        allowed_origins=list(key.allowed_origins or []),
        is_active=key.is_active,
        last_used_at=key.last_used_at,
        revoked_at=key.revoked_at,
        created_by_name=key.creator.name if key.creator else None,
        created_at=key.created_at,
    )


def user_to_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_by=user.created_by,
        created_by_name=user.creator.name if user.creator else None,
        created_at=user.created_at,
    )


def product_to_out(
    product: Product, coa_count: int = 0, latest: Optional[date] = None
) -> ProductOut:
    return ProductOut(
        id=product.id,
        product_name=product.product_name,
        sku=product.sku,
        coa_count=coa_count,
        latest_analysis_date=latest,
        created_by=product.created_by,
        created_by_name=product.creator.name if product.creator else None,
        created_at=product.created_at,
        updated_at=product.updated_at,
    )


def coa_to_out(coa: COA, include_uploader: bool = True) -> COAOut:
    pages = sorted(coa.pages, key=lambda p: p.position)
    return COAOut(
        id=coa.id,
        product_id=coa.product_id,
        product_name=coa.product.product_name if coa.product else None,
        sku=coa.product.sku if coa.product else None,
        lot_batch=coa.lot_batch,
        analysis_date=coa.analysis_date,
        lab=coa.lab,
        purity=coa.purity,
        hidden_from_public=coa.hidden_from_public,
        public_code=coa.public_code,
        public_url=(
            f"{settings.PUBLIC_BASE_URL.rstrip('/')}/c/{coa.public_code}"
            if coa.public_code and settings.PUBLIC_BASE_URL else None
        ),
        # Admin-only: the length of this list reveals re-certifications.
        retired_codes=[c.code for c in coa.codes if not c.is_primary],
        raw_url=(pages[0].raw_url if pages else coa.raw_url),
        watermarked_url=(pages[0].watermarked_url if pages else coa.watermarked_url),
        pages=[COAPageOut.model_validate(p) for p in pages],
        page_count=len(pages),
        uploaded_by=coa.uploaded_by if include_uploader else None,
        uploaded_by_name=(coa.uploader.name if coa.uploader else None) if include_uploader else None,
        created_at=coa.created_at,
        updated_at=coa.updated_at,
    )
