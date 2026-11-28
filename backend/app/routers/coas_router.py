"""COA routes: inspect, upload/process, batch create, browse, detail, edit, delete, pages, QR."""
import logging
import re
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from ..auth import require_admin, require_any, require_writer
from ..config import settings
from ..database import get_db
from ..models import COA, COAPage, COAPublicCode, Product, User, UserRole
from .. import public_codes, settings_store, storage
from ..pipeline import (
    ALLOWED_CONTENT_TYPES,
    ALLOWED_EXTENSIONS,
    PipelineBusy,
    is_pdf,
    pdf_page_count,
    process_upload,
)
from ..schemas import (
    COABatchCreate,
    COAExtractedFields,
    COAInspectResponse,
    COAOut,
    COAPageOut,
    COAPagesAppend,
    COAPagesReorder,
    COAUpdate,
    COAUploadResponse,
    COAVisibilityUpdate,
    PaginatedCOAs,
)
from ..serializers import coa_to_out

logger = logging.getLogger("prs.coas")

router = APIRouter(prefix="/api/coas", tags=["coas"])

SORT_COLUMNS = {
    "product_name": Product.product_name,
    "sku": Product.sku,
    "analysis_date": COA.analysis_date,
    "upload_date": COA.created_at,
}


def _validate_file(file: UploadFile, data: bytes) -> None:
    ext = (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else ""
    if ext not in ALLOWED_EXTENSIONS and file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB}MB",
        )


@router.post("/inspect", response_model=COAInspectResponse)
def inspect(file: UploadFile = File(...), _: User = Depends(require_writer)):
    """Return page metadata so the client can offer PDF page selection.

    Sync `def` on purpose — see the note on upload_and_process. `pdf_page_count`
    shells out to `pdfinfo`, which would block the event loop from an `async def`.
    """
    data = file.file.read()
    _validate_file(file, data)
    pdf = is_pdf(file.content_type or "", file.filename or "")
    return COAInspectResponse(is_pdf=pdf, page_count=pdf_page_count(data) if pdf else 1)


@router.post("/upload", response_model=COAUploadResponse)
def upload_and_process(
    file: UploadFile = File(...),
    page: int = Form(default=1),
    extract: bool = Form(default=True),
    db: Session = Depends(get_db),
    current: User = Depends(require_writer),
):
    """Process ONE page into a raw webp + a watermarked webp (uploaded to R2).

    Persists nothing: the client reviews the AI-filled fields, then POST /api/coas.
    A multi-page COA = one call per page (client loop, sequential). Pass
    extract=false after the extraction-source page so a COA costs one AI call.

    MUST stay a sync `def`: process_upload is CPU work; from `async def` it blocks
    the event loop, /api/health times out, and Render kills the instance.
    """
    data = file.file.read()
    _validate_file(file, data)

    # Image URLs are stored permanently with each COA, so refuse to mint URLs that
    # browsers can't open (unset base -> private S3 endpoint URLs).
    base = (settings.STORAGE_PUBLIC_BASE_URL or "").strip()
    if not base or "r2.cloudflarestorage.com" in base:
        raise HTTPException(
            status_code=503,
            detail="Storage public URL is not configured: set STORAGE_PUBLIC_BASE_URL to the bucket's "
                   "public r2.dev URL or custom domain (not the S3 API endpoint), then try again.",
        )

    try:
        spec = settings_store.load_watermark_spec(db)
    except Exception as exc:
        logger.exception("Watermark load failed")
        raise HTTPException(status_code=500, detail=f"Watermark could not be loaded: {exc}")
    # Release the DB connection before the long render.
    db.close()

    try:
        result = process_upload(data, file.content_type or "", file.filename or "", spec, page, extract)
    except PipelineBusy as exc:
        raise HTTPException(status_code=503, detail=str(exc), headers={"Retry-After": "5"})
    except Exception as exc:
        logger.exception("Upload processing failed")
        raise HTTPException(status_code=422, detail=f"Failed to process file: {exc}")

    pdf = is_pdf(file.content_type or "", file.filename or "")
    return COAUploadResponse(
        raw_url=result["raw_url"],
        watermarked_url=result["watermarked_url"],
        page=page,
        page_count=pdf_page_count(data) if pdf else 1,
        extracted=COAExtractedFields(**result["extracted"]),
        ocr_succeeded=result["ocr_succeeded"],
    )


@router.post("", response_model=list[COAOut], status_code=status.HTTP_201_CREATED)
def create_coas(
    payload: COABatchCreate,
    db: Session = Depends(get_db),
    current: User = Depends(require_writer),
):
    """Create one or more COA records. Handles the duplicate (product, lot/batch)
    overwrite confirmation flow (409 -> client re-sends with overwrite=true)."""
    resolved = []  # list of (item, product)
    for item in payload.items:
        product = db.get(Product, item.product_id)
        if not product:
            raise HTTPException(status_code=400, detail="Product assignment is required and must exist")
        resolved.append((item, product))

    # --- strict guard: no two items in the same batch may share (product, lot_batch) ---
    seen: dict[tuple, str] = {}
    for item, product in resolved:
        lot = (item.lot_batch or "").strip().lower()
        if not lot:
            continue
        key = (item.product_id, lot)
        if key in seen:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Duplicate in this upload: product '{product.product_name}' has two COAs "
                    f"with lot/batch '{item.lot_batch.strip()}'. Remove one before saving."
                ),
            )
        seen[key] = product.product_name

    # --- detect duplicate (product, lot_batch) ---
    conflicts = []
    duplicate_coas = {}  # index -> existing COA
    for idx, (item, product) in enumerate(resolved):
        lot = (item.lot_batch or "").strip()
        if not lot:
            continue
        existing = db.scalar(
            select(COA).where(COA.product_id == item.product_id, COA.lot_batch == lot)
        )
        if existing:
            duplicate_coas[idx] = existing
            conflicts.append(
                {
                    "product_id": str(product.id),
                    "product_name": product.product_name,
                    "lot_batch": lot,
                }
            )

    if conflicts and not payload.overwrite:
        raise HTTPException(status_code=409, detail={"conflicts": conflicts})

    # --- overwrite: collect storage objects BEFORE anything is inserted ---
    #
    # _collect_coa_object_urls asks "is this raw image still referenced by a COA
    # that is not doomed?". The replacement rows are inserted further down, and if
    # they existed yet they would make a shared raw_url look live and skip its
    # delete. So collect here, insert below, and only touch storage after commit.
    orphaned_urls: list[str] = []
    if payload.overwrite:
        doomed = {existing.id for existing in duplicate_coas.values()}
        for existing in duplicate_coas.values():
            orphaned_urls.extend(_collect_coa_object_urls(db, existing, doomed))

    created = []
    for item, product in resolved:
        for page in item.pages:
            _validate_storage_url(page.raw_url)
            _validate_storage_url(page.watermarked_url)
        coa = COA(
            product_id=item.product_id,
            lot_batch=item.lot_batch,
            analysis_date=item.analysis_date,
            lab=item.lab,
            purity=item.purity,
            hidden_from_public=item.hidden_from_public,
            # Cover == page 1.
            raw_url=item.pages[0].raw_url,
            watermarked_url=item.pages[0].watermarked_url,
            uploaded_by=current.id,
            pages=[
                COAPage(position=i, raw_url=p.raw_url, watermarked_url=p.watermarked_url)
                for i, p in enumerate(item.pages, start=1)
            ],
        )
        db.add(coa)
        created.append(coa)

    # Flush so the replacements have ids before any code is pointed at them.
    db.flush()

    # --- public codes: inherit, then mint ---
    #
    # `created` is built in `resolved` order and duplicate_coas is keyed by that
    # same index, so created[idx] is exactly the row replacing duplicate_coas[idx].
    for idx, replacement in enumerate(created):
        superseded = duplicate_coas.get(idx) if payload.overwrite else None
        if superseded is not None:
            # Inherit every code the replaced certificate answered to, demoted to
            # retired. This is the whole point of the table: labels already printed
            # for this lot keep resolving, to the corrected certificate.
            db.execute(
                update(COAPublicCode)
                .where(COAPublicCode.coa_id == superseded.id)
                .values(coa_id=replacement.id, is_primary=False)
            )
            # The rows just moved underneath the ORM; drop the stale collection so
            # the delete below cannot act on it.
            db.expire(superseded, ["codes"])
        _mint_primary_code(db, replacement)

    # Delete the superseded rows last, after their codes have been moved off them.
    if payload.overwrite:
        for existing in duplicate_coas.values():
            db.delete(existing)
        db.flush()

    db.commit()
    for coa in created:
        db.refresh(coa)
    _delete_storage_urls(orphaned_urls)
    return [coa_to_out(c) for c in created]


_CODE_MINT_ATTEMPTS = 8


def _slug(value: str | None) -> str:
    """Filename-safe fragment. A SKU or lot may contain a slash or a newline,
    which browsers mostly but not reliably sanitise out of a download name."""
    if not value:
        return ""
    return re.sub(r"-{2,}", "-", re.sub(r"[^A-Za-z0-9._]+", "-", value)).strip("-")


def _mint_primary_code(db: Session, coa: COA) -> str:
    """Attach a fresh primary public code to `coa` and return it.

    Retries on collision via a SAVEPOINT rather than a SELECT-then-INSERT, so a
    concurrent mint of the same code loses cleanly instead of raising out of the
    whole request. At 32^8 this loop effectively never runs twice.
    """
    for _ in range(_CODE_MINT_ATTEMPTS):
        code = public_codes.mint()
        try:
            with db.begin_nested():
                db.add(
                    COAPublicCode(
                        code=code,
                        coa_id=coa.id,
                        is_primary=True,
                        claimed_at=func.now(),
                    )
                )
            return code
        except IntegrityError:
            continue
    raise HTTPException(
        status_code=500, detail="Could not allocate a public code for this COA"
    )


def _get_coa_scoped(db: Session, coa_id: uuid.UUID, current: User) -> COA:
    """Load a COA the user may see. Convention: inaccessible -> 404, not 403."""
    coa = db.get(COA, coa_id)
    if not coa:
        raise HTTPException(status_code=404, detail="COA not found")
    return coa


def _lock_coa(db: Session, coa_id: uuid.UUID) -> None:
    """Serialize every page mutation for one COA on its parent row."""
    db.execute(select(COA.id).where(COA.id == coa_id).with_for_update())


def _validate_storage_url(url: str) -> None:
    """Reject page urls that don't resolve to a COA object in our own bucket."""
    key = storage.key_from_url(url)
    if not key or not key.startswith(storage.coa_key_root()):
        raise HTTPException(status_code=400, detail="Image URL is not a valid COA object URL")


def _sync_coa_cover(db: Session, coa: COA) -> None:
    """Keep coas.raw_url/watermarked_url pointing at page 1. Call after flush()."""
    first = db.scalar(
        select(COAPage)
        .where(COAPage.coa_id == coa.id)
        .order_by(COAPage.position)
        .limit(1)
    )
    coa.raw_url = first.raw_url if first else None
    coa.watermarked_url = first.watermarked_url if first else None
    # Appending a page leaves the cover unchanged, so onupdate=func.now() would
    # not fire and the `upload_date` sort would go stale. Touch it explicitly.
    db.execute(update(COA).where(COA.id == coa.id).values(updated_at=func.now()))


def _collect_coa_object_urls(
    db: Session, coa: COA, doomed_coa_ids: set[uuid.UUID] | None = None
) -> list[str]:
    """Every stored image belonging to a COA: the cover columns plus every page.

    Must be called BEFORE db.delete(coa) — COA.pages uses passive_deletes=True,
    so the collection is not loaded during the delete.

    Defensive refcount: a raw_url still referenced by a COA that is NOT being
    deleted is left alone (a client could reuse one upload for two COAs).
    """
    watermarked = {u for u in (coa.watermarked_url, *(p.watermarked_url for p in coa.pages)) if u}
    raw = {u for u in (coa.raw_url, *(p.raw_url for p in coa.pages)) if u}
    if raw:
        doomed = (doomed_coa_ids or set()) | {coa.id}
        shared = set(
            db.scalars(
                select(COAPage.raw_url).where(
                    COAPage.raw_url.in_(raw), COAPage.coa_id.notin_(doomed)
                )
            ).all()
        )
        raw -= shared
    return sorted(watermarked | raw)


def _delete_storage_urls(urls) -> None:
    """Best-effort delete of image URLs, de-duplicated by storage key."""
    seen: set[str] = set()
    for url in urls:
        key = storage.key_from_url(url) if url else None
        if not key or key in seen:
            continue
        seen.add(key)
        try:
            storage.delete_object(key)
        except Exception as exc:  # pragma: no cover - best effort
            logger.warning("Could not delete object %s: %s", key, exc)


@router.get("", response_model=PaginatedCOAs)
def list_coas(
    q: str | None = Query(default=None, description="Search product, SKU, lot/batch, lab"),
    product_id: uuid.UUID | None = Query(default=None),
    lab: str | None = Query(default=None),
    hidden: bool | None = Query(
        default=None, description="true = hidden only, false = published only, omit = all"
    ),
    sort: str = Query(default="upload_date"),
    order: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    current: User = Depends(require_any),
):
    base = select(COA).join(Product, COA.product_id == Product.id)

    if q:
        like = f"%{q.strip()}%"
        base = base.where(
            or_(
                Product.product_name.ilike(like),
                Product.sku.ilike(like),
                COA.lot_batch.ilike(like),
                COA.lab.ilike(like),
            )
        )
    if lab:
        base = base.where(func.lower(COA.lab) == lab.strip().lower())
    if product_id:
        base = base.where(COA.product_id == product_id)
    # The admin list is NEVER filtered by default — hiding a COA withholds it from
    # the storefronts, not from the people managing it. This is an opt-in filter so
    # an admin can find what has been withheld. Note `is not None`: the `if <param>:`
    # style used by the filters above would silently swallow hidden=false.
    if hidden is not None:
        base = base.where(COA.hidden_from_public.is_(hidden))

    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0

    sort_col = SORT_COLUMNS.get(sort, COA.created_at)
    sort_col = sort_col.asc() if order == "asc" else sort_col.desc()

    stmt = (
        base.options(
            joinedload(COA.product), joinedload(COA.uploader)
        )
        .order_by(sort_col)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    coas = db.scalars(stmt).all()
    include_uploader = current.role == UserRole.admin
    return PaginatedCOAs(
        items=[coa_to_out(c, include_uploader=include_uploader) for c in coas],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/labs", response_model=list[str])
def list_labs(
    db: Session = Depends(get_db),
    current: User = Depends(require_any),
):
    """Return distinct, non-empty lab names for the
    Lab combobox on the upload form."""
    stmt = select(COA.lab).where(COA.lab.isnot(None), func.trim(COA.lab) != "").distinct()
    labs = db.scalars(stmt).all()
    return sorted({lab.strip() for lab in labs if lab and lab.strip()}, key=str.lower)


@router.get("/{coa_id}", response_model=COAOut)
def get_coa(
    coa_id: uuid.UUID,
    db: Session = Depends(get_db),
    current: User = Depends(require_any),
):
    coa = _get_coa_scoped(db, coa_id, current)
    return coa_to_out(coa, include_uploader=current.role == UserRole.admin)


@router.patch("/{coa_id}", response_model=COAOut)
def update_coa(
    coa_id: uuid.UUID,
    payload: COAUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    coa = _get_coa_scoped(db, coa_id, current)
    if payload.product_id is not None:
        product = db.get(Product, payload.product_id)
        if not product:
            raise HTTPException(status_code=400, detail="Assigned product does not exist")
        coa.product_id = payload.product_id
    if payload.lot_batch is not None:
        # Empty string clears the field
        coa.lot_batch = payload.lot_batch.strip() or None
    if payload.analysis_date is not None:
        coa.analysis_date = payload.analysis_date
    if payload.lab is not None:
        coa.lab = payload.lab.strip() or None
    if payload.purity is not None:
        coa.purity = payload.purity.strip()[:64] or None
    db.commit()
    db.refresh(coa)
    return coa_to_out(coa)


@router.put("/{coa_id}/visibility", response_model=COAOut)
def set_coa_visibility(
    coa_id: uuid.UUID,
    payload: COAVisibilityUpdate,
    db: Session = Depends(get_db),
    current: User = Depends(require_writer),
):
    """Withhold a COA from the public storefront API, or publish it again.

    The one COA mutation that is not admin-only. Split from PATCH /{coa_id}
    rather than relaxing it, so the upload team — who are the people that notice
    an impure result or a missing weight first — can pull a certificate off the
    connected sites without also gaining edit rights over lot, lab or product
    assignment. Mirrors the page-management split: appending is require_writer,
    destructive edits are require_admin. Hiding is fully reversible (the row, its
    pages and its storage objects are untouched), which is why delete_coa stays
    admin-only and this does not.

    Assigning the flag dirties the row, so updated_at's onupdate fires and the
    public ETags move. Setting it to the value it already holds emits no UPDATE
    at all, so a no-op save does not invalidate every storefront's cache.
    """
    coa = _get_coa_scoped(db, coa_id, current)
    coa.hidden_from_public = payload.hidden_from_public
    db.commit()
    db.refresh(coa)
    # Unlike update_coa, this is reachable by a non-admin — the default
    # include_uploader=True would leak uploader identity to the upload team.
    return coa_to_out(coa, include_uploader=current.role == UserRole.admin)


@router.post("/{coa_id}/code", response_model=COAOut)
def generate_coa_code(
    coa_id: uuid.UUID,
    db: Session = Depends(get_db),
    current: User = Depends(require_writer),
):
    """Mint a primary public code for a COA that has none.

    Normally every COA gets one at creation; this is a safety valve. Explicit
    rather than lazy in get_coa so a list load never becomes a bulk write.
    """
    coa = _get_coa_scoped(db, coa_id, current)
    if coa.public_code:
        return coa_to_out(coa, include_uploader=current.role == UserRole.admin)
    _mint_primary_code(db, coa)
    db.commit()
    db.refresh(coa)
    return coa_to_out(coa, include_uploader=current.role == UserRole.admin)


def _coa_code_or_404(db: Session, coa_id: uuid.UUID, current: User) -> tuple[COA, str]:
    coa = _get_coa_scoped(db, coa_id, current)
    code = coa.public_code
    if not code:
        raise HTTPException(
            status_code=409,
            detail="This COA has no public code yet — generate one first",
        )
    return coa, code


def _qr_filename(coa: COA, code: str, ext: str) -> str:
    """e.g. PEP-BPC157-5MG-LOT2409A-qr-ABCD1234.png

    The code is in the filename on purpose: a print shop handed forty of these has
    to match each file to a lot without opening it, and the code is the only
    string that also appears on the label.
    """
    parts = [_slug(coa.product.sku if coa.product else None) or "coa"]
    lot = _slug(coa.lot_batch)
    if lot:
        parts.append(lot)
    parts.extend(["qr", code])
    return f"{'-'.join(parts)}.{ext}"


@router.get("/{coa_id}/qr.png")
def coa_qr_png(
    coa_id: uuid.UUID,
    scale: int = Query(default=20, ge=4, le=40, description="Pixels per QR module"),
    db: Session = Depends(get_db),
    current: User = Depends(require_any),
):
    """The COA's QR as a PNG, for printing on a label.

    Served as bytes rather than linked as an <img src>, because the SPA
    authenticates with a localStorage bearer token: a plain <img> would send no
    Authorization header and render broken. The client fetches this with
    responseType "blob" and points the <img> at the object URL.
    """
    coa, code = _coa_code_or_404(db, coa_id, current)
    try:
        png = public_codes.render_qr_png(code, scale=scale)
    except public_codes.PublicBaseUrlNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return Response(
        content=png,
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{_qr_filename(coa, code, "png")}"',
            "Cache-Control": "private, max-age=300",
        },
    )


@router.get("/{coa_id}/qr.svg")
def coa_qr_svg(
    coa_id: uuid.UUID,
    scale: int = Query(default=20, ge=4, le=40),
    db: Session = Depends(get_db),
    current: User = Depends(require_any),
):
    """Vector version — what a label designer actually wants, since it has no
    resampling artifacts at any printed size."""
    coa, code = _coa_code_or_404(db, coa_id, current)
    try:
        svg = public_codes.render_qr_svg(code, scale=scale)
    except public_codes.PublicBaseUrlNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return Response(
        content=svg,
        media_type="image/svg+xml",
        headers={
            "Content-Disposition": f'attachment; filename="{_qr_filename(coa, code, "svg")}"',
            "Cache-Control": "private, max-age=300",
        },
    )


@router.delete("/{coa_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_coa(
    coa_id: uuid.UUID,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    coa = _get_coa_scoped(db, coa_id, current)
    # Collect before the delete, and only touch storage once the rows are gone —
    # otherwise a failed commit leaves rows pointing at deleted images.
    urls = _collect_coa_object_urls(db, coa)
    db.delete(coa)
    db.commit()
    _delete_storage_urls(urls)


# ---------------------------------------------------------------------------
# Page management on existing COAs
# ---------------------------------------------------------------------------

@router.get("/{coa_id}/pages", response_model=list[COAPageOut])
def list_coa_pages(
    coa_id: uuid.UUID,
    db: Session = Depends(get_db),
    current: User = Depends(require_any),
):
    coa = _get_coa_scoped(db, coa_id, current)
    return [
        COAPageOut.model_validate(p) for p in sorted(coa.pages, key=lambda p: p.position)
    ]


@router.post("/{coa_id}/pages", response_model=COAOut, status_code=status.HTTP_201_CREATED)
def append_coa_pages(
    coa_id: uuid.UUID,
    payload: COAPagesAppend,
    db: Session = Depends(get_db),
    current: User = Depends(require_writer),
):
    """Append page(s) to an existing COA (Admin + Upload Team). Images must
    already exist in storage via POST /api/coas/upload (one call per page)."""
    coa = _get_coa_scoped(db, coa_id, current)

    for page in payload.pages:
        _validate_storage_url(page.raw_url)
        _validate_storage_url(page.watermarked_url)

    _lock_coa(db, coa.id)
    start = db.scalar(
        select(func.coalesce(func.max(COAPage.position), 0)).where(COAPage.coa_id == coa.id)
    ) or 0
    for offset, page in enumerate(payload.pages, start=1):
        db.add(
            COAPage(
                coa_id=coa.id,
                position=start + offset,
                raw_url=page.raw_url,
                watermarked_url=page.watermarked_url,
            )
        )
    db.flush()
    _sync_coa_cover(db, coa)
    db.commit()
    db.refresh(coa)
    return coa_to_out(coa, include_uploader=current.role == UserRole.admin)


@router.delete("/{coa_id}/pages/{page_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_coa_page(
    coa_id: uuid.UUID,
    page_id: uuid.UUID,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    coa = _get_coa_scoped(db, coa_id, current)
    _lock_coa(db, coa.id)

    page = db.scalar(
        select(COAPage).where(COAPage.id == page_id, COAPage.coa_id == coa.id)
    )
    if not page:
        raise HTTPException(status_code=404, detail="Page not found")

    remaining = db.scalar(
        select(func.count()).select_from(COAPage).where(COAPage.coa_id == coa.id)
    ) or 0
    if remaining <= 1:
        raise HTTPException(
            status_code=409,
            detail="A COA must keep at least one page. Delete the COA instead.",
        )

    raw_url, watermarked_url = page.raw_url, page.watermarked_url
    removed_at = page.position
    db.delete(page)
    db.flush()
    # Close the gap so positions stay contiguous 1..N.
    db.execute(
        update(COAPage)
        .where(COAPage.coa_id == coa.id, COAPage.position > removed_at)
        .values(position=COAPage.position - 1)
    )
    db.flush()
    _sync_coa_cover(db, coa)

    # Only drop the raw image if no page anywhere still points at it. The delete above is already
    # flushed, so this page is excluded from the check automatically.
    urls = [watermarked_url]
    if raw_url and not db.scalar(
        select(COAPage.id).where(COAPage.raw_url == raw_url).limit(1)
    ):
        urls.append(raw_url)

    db.commit()
    _delete_storage_urls(urls)


@router.put("/{coa_id}/pages/order", response_model=COAOut)
def reorder_coa_pages(
    coa_id: uuid.UUID,
    payload: COAPagesReorder,
    db: Session = Depends(get_db),
    current: User = Depends(require_admin),
):
    """Reorder a COA's pages.

    The body must list EVERY current page id exactly once — a total permutation.
    That doubles as an optimistic-concurrency check: if someone appended or
    deleted a page since the client loaded the COA, the id sets won't match and
    we reject instead of applying a stale order.
    """
    coa = _get_coa_scoped(db, coa_id, current)
    _lock_coa(db, coa.id)

    pages = db.scalars(
        select(COAPage).where(COAPage.coa_id == coa.id).order_by(COAPage.position)
    ).all()
    given = payload.page_ids
    if len(set(given)) != len(given):
        raise HTTPException(status_code=400, detail="Duplicate page ids in ordering")
    if set(given) != {p.id for p in pages}:
        raise HTTPException(
            status_code=409,
            detail="This COA's pages changed since you loaded it. Reload and try again.",
        )

    by_id = {p.id: p for p in pages}
    for new_position, page_id in enumerate(given, start=1):
        by_id[page_id].position = new_position
    # Legal because uq_coa_pages_coa_position is DEFERRABLE INITIALLY DEFERRED:
    # transient duplicates during a swap are only checked at COMMIT.
    db.flush()
    _sync_coa_cover(db, coa)
    db.commit()
    db.refresh(coa)
    return coa_to_out(coa)
