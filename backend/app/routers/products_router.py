"""Product routes. List: any role. Create: Admin + Upload. Edit/delete: Admin."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from ..auth import require_admin, require_any, require_writer
from ..database import get_db
from ..models import COA, COAPage, Product, User
from ..schemas import ProductCreate, ProductOut, ProductUpdate
from ..serializers import product_to_out
from .coas_router import _delete_storage_urls

router = APIRouter(prefix="/api/products", tags=["products"])


def _sku_taken(db: Session, sku: str, exclude: uuid.UUID | None = None) -> bool:
    stmt = select(Product.id).where(func.lower(Product.sku) == sku.lower())
    if exclude:
        stmt = stmt.where(Product.id != exclude)
    return db.scalar(stmt.limit(1)) is not None


@router.get("", response_model=list[ProductOut])
def list_products(
    q: str | None = Query(default=None, description="Search by name or SKU"),
    db: Session = Depends(get_db),
    _: User = Depends(require_any),
):
    counts = (
        select(
            COA.product_id.label("pid"),
            func.count(COA.id).label("n"),
            func.max(COA.analysis_date).label("latest"),
        )
        .group_by(COA.product_id)
        .subquery()
    )
    stmt = (
        select(Product, counts.c.n, counts.c.latest)
        .outerjoin(counts, counts.c.pid == Product.id)
        .options(joinedload(Product.creator))
        .order_by(Product.product_name)
    )
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Product.product_name.ilike(like), Product.sku.ilike(like)))
    rows = db.execute(stmt).all()
    return [product_to_out(p, n or 0, latest) for p, n, latest in rows]


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    current: User = Depends(require_writer),
):
    sku = payload.sku.strip()
    if not sku:
        raise HTTPException(status_code=400, detail="SKU is required")
    if _sku_taken(db, sku):
        raise HTTPException(status_code=409, detail="A product with this SKU already exists")
    product = Product(product_name=payload.product_name.strip(), sku=sku, created_by=current.id)
    db.add(product)
    db.commit()
    db.refresh(product)
    return product_to_out(product)


@router.patch("/{product_id}", response_model=ProductOut)
def update_product(
    product_id: uuid.UUID,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if payload.sku is not None:
        new_sku = payload.sku.strip()
        if not new_sku:
            raise HTTPException(status_code=400, detail="SKU is required")
        if _sku_taken(db, new_sku, exclude=product.id):
            raise HTTPException(status_code=409, detail="A product with this SKU already exists")
        product.sku = new_sku
    if payload.product_name is not None and payload.product_name.strip():
        product.product_name = payload.product_name.strip()
    db.commit()
    db.refresh(product)
    n = db.scalar(select(func.count(COA.id)).where(COA.product_id == product.id)) or 0
    return product_to_out(product, n)


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: uuid.UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Deletes the product and (cascade) its COAs, then their R2 objects after commit."""
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    coa_ids = db.scalars(select(COA.id).where(COA.product_id == product.id)).all()
    urls: set[str] = set()
    if coa_ids:
        for raw, wm in db.execute(
            select(COAPage.raw_url, COAPage.watermarked_url).where(COAPage.coa_id.in_(coa_ids))
        ).all():
            urls.update(u for u in (raw, wm) if u)
        for raw, wm in db.execute(
            select(COA.raw_url, COA.watermarked_url).where(COA.id.in_(coa_ids))
        ).all():
            urls.update(u for u in (raw, wm) if u)
    db.delete(product)
    db.commit()
    _delete_storage_urls(urls)
