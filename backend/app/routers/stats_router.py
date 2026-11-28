"""Dashboard statistics (any signed-in role)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..auth import require_any
from ..database import get_db
from ..models import COA, Product, User
from ..schemas import ProductRef, RecentCOA, StatsOut

router = APIRouter(prefix="/api/stats", tags=["stats"])


@router.get("", response_model=StatsOut)
def get_stats(db: Session = Depends(get_db), _: User = Depends(require_any)):
    now = datetime.now(timezone.utc)
    total = db.scalar(select(func.count(COA.id))) or 0
    hidden = db.scalar(select(func.count(COA.id)).where(COA.hidden_from_public.is_(True))) or 0
    products = db.scalar(select(func.count(Product.id))) or 0
    has_coa = select(COA.product_id).distinct()
    without = db.scalar(select(func.count(Product.id)).where(Product.id.notin_(has_coa))) or 0
    last30 = db.scalar(select(func.count(COA.id)).where(COA.created_at >= now - timedelta(days=30))) or 0
    labs = db.scalar(
        select(func.count(func.distinct(func.lower(func.trim(COA.lab))))).where(COA.lab.isnot(None))
    ) or 0

    recent = db.scalars(
        select(COA).options(joinedload(COA.product)).order_by(COA.created_at.desc()).limit(8)
    ).unique().all()
    missing = db.scalars(
        select(Product).where(Product.id.notin_(has_coa)).order_by(Product.product_name).limit(8)
    ).all()

    # Uploads per month, last 6 months (zero-filled).
    start = (now.replace(day=1) - timedelta(days=155)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month = func.date_trunc("month", COA.created_at)
    rows = dict(
        db.execute(
            select(month, func.count(COA.id)).where(COA.created_at >= start).group_by(month)
        ).all()
    )
    by_key = {(k.year, k.month): v for k, v in rows.items()}
    monthly = []
    y, m = start.year, start.month
    for _ in range(6):
        monthly.append({"month": f"{y}-{m:02d}", "count": by_key.get((y, m), 0)})
        m += 1
        if m > 12:
            y, m = y + 1, 1

    return StatsOut(
        total_coas=total,
        published_coas=total - hidden,
        hidden_coas=hidden,
        total_products=products,
        products_without_coa=without,
        uploads_last_30_days=last30,
        labs=labs,
        recent=[
            RecentCOA(
                id=c.id,
                product_name=c.product.product_name if c.product else None,
                sku=c.product.sku if c.product else None,
                lot_batch=c.lot_batch,
                watermarked_url=c.watermarked_url,
                hidden_from_public=c.hidden_from_public,
                created_at=c.created_at,
            )
            for c in recent
        ],
        missing=[ProductRef(id=p.id, product_name=p.product_name, sku=p.sku) for p in missing],
        monthly=monthly,
    )
