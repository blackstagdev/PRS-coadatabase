# CLAUDE.md

Guidance for Claude Code working in this repository: the single-brand **Pure Research Supply** COA
database. It is a rebuild of the multi-brand "COA DATABASE RENDER APP" with brands removed and a PRS redesign.

## Commands

All backend commands run from `backend/`, because `alembic/env.py` imports `app.*`.

```bash
cd backend && pip install -r requirements.txt && cp .env.example .env
alembic upgrade head && python -m app.seed && uvicorn app.main:app --reload --port 8000
cd frontend && npm install && npm run dev      # :5173, proxies /api → :8000
npm run build                                   # → frontend/dist (Docker copies to backend/static)
docker build -t prs-coa . && docker run -p 8000:8000 --env-file backend/.env prs-coa
```

There are no tests, linters or CI. Verify changes by running the app. On Windows, poppler and cairo are
usually missing, so prefer Docker. `cairosvg` fails to import without native cairo.

## Architecture

**Single service.** FastAPI serves `/api/*` plus the built SPA. The SPA catch-all in `main.py` is declared
last, so **every API route must live under `/api`**. `/c/{CODE}` and `/verify` are SPA pages served by
that catch-all on purpose. Render runs `start.sh`, which does migrate → seed → uvicorn.

**No brands.** Brand identity is config only (`BRAND_NAME` and `BRAND_SLUG`). It is used solely to fill
the frozen `brand` object in public responses and on the public pages. Products have a globally unique
`sku`. One upload produces exactly one COA, with one watermarked image per page.

**Roles** are `require_admin`, `require_writer` (admin and upload) and `require_any`, defined in `auth.py`. The guards in
`frontend/src/App.jsx` mirror them, so a role change means editing both sides. The only non-admin COA
mutations are visibility (`PUT /coas/{id}/visibility`) and appending pages. Edits, deletes and page
reorders are admin only.

**Two-phase upload.** `POST /api/coas/upload` renders ONE page, uploads the raw and watermarked webp to R2,
and returns the URLs plus the extracted fields. It **persists nothing**. The client reviews the fields, then
`POST /api/coas` saves. `create_coas` validates that each URL maps to a `coa/` key in our bucket
(`storage.coa_key_root()`). Abandoned uploads leave orphaned objects.

**Memory contract (load-bearing).** The old app was taken down in production by breaking these:
- `/api/coas/upload` and `/inspect` **must stay sync `def`**. An `async def` blocks the event loop,
  `/api/health` times out (Render's limit is 5s), and the instance is killed.
- Renders are capped by `MAX_CONCURRENT_RENDERS` behind a semaphore (`pipeline.py`). A caller that waits
  longer than `RENDER_WAIT_SECONDS` gets a 503 with `Retry-After`, and the client retries.
- **One page per request.** Multi-page COAs are looped *by the client*, sequentially (`lib/coaPages.js`).
  Never `Promise.all` that loop. Pass `extract=false` after the extraction page, so each COA costs one OpenAI call.
- `RASTER_DPI=200` and `MAX_DIMENSION=2600`. Don't raise either without a bigger instance.

**Pipeline** (`pipeline.py`): rasterize the page once, then run two threads in parallel:
- watermark composite plus R2 upload
- OpenAI extraction from a downscaled JPEG copy of the same page

**OCR / extraction** (`ocr.py`):
- Native PDF text (pdfplumber, at least 40 characters) goes to OpenAI as text. Otherwise the rendered
  page goes to OpenAI **vision**. There is no Tesseract.
- Fields extracted: `lot_batch`, `analysis_date` (validated as ISO), `lab`, `product_name` (used only to auto-match a
  product in the UI) and `purity`.
- Every failure returns all-None. Extraction never blocks an upload.

**Watermark** (`settings_store.py`, `routers/settings_router.py`, `image_processing.py`):
- The `app_settings` key/value table holds the R2 key, kind (svg/png), opacity, position and scale.
- With no uploaded file, the app uses the bundled `backend/watermarks/prs_default.svg`.
- The watermark keeps its aspect ratio and is sized as `scale` × page width.
- Uploaded SVGs are sanitised (scripts, `on*` attributes, foreignObject, DOCTYPE and external hrefs removed) and test-rendered before saving.
- Bytes are cached in-process by key.

**A COA is a list of pages** (`coa_pages`). `coas.raw_url` / `watermarked_url` hold a denormalized page-1
cover, kept in sync by `_sync_coa_cover()`. Page mutations go through `_lock_coa()` (a row lock), then
`_sync_coa_cover()`. `(coa_id, position)` is unique and **DEFERRABLE INITIALLY DEFERRED** so reorders work.
Positions run contiguously from 1, and a COA always keeps at least one page (deleting the last one returns 409).

**Duplicate lot.** `POST /api/coas` checks `(product_id, lot_batch)` at the application level and counts hidden
rows. On a conflict it returns 409 with `detail.conflicts`, and the client re-sends with `overwrite: true`. The
replacement inherits every public code of the old row, so printed labels keep resolving. Ordering in
`create_coas` matters:
1. collect orphaned URLs
2. insert the replacement
3. re-point the codes
4. delete the old row
5. commit
6. delete the storage objects

**Public codes / QR** (`public_codes.py`, `coa_public_codes`):
- Codes are 8-character Crockford base32, resolved at `/c/{CODE}`.
- `coa_id` is `ON DELETE SET NULL`, and `COA.codes` must **not** have delete-orphan. A deleted COA's code must
  read "unavailable", not "unknown".
- The QR payload is uppercased on purpose (QR alphanumeric mode).
- `PUBLIC_BASE_URL` is required. It gets printed on labels.

**Public storefront API** (`routers/public_router.py`, `schemas_public.py`):
- Consumed by the PRS WooCommerce plugin, which lives outside this repo.
- Authenticated with `X-API-Key` (only the sha256 is stored).
- The shapes are **frozen**: add fields, never rename or remove. `PUBLIC_SCHEMA_VERSION` stays 1, since it feeds every ETag.
- Every query filters `hidden_from_public = false`. In `/search` that filter must be a *sibling* of the
  `or_()`, never inside it.
- `/skus` repeats the filter in both of its queries, and folds the COA count into its ETag.
- Aggregate over the subquery's own columns (`sub.c.updated_at`), never the entity, or you get a silent cross join.

**Anonymous routes** (`routers/certificate_router.py`): `/{code}` and `/search` are rate-limited per IP and
globally. `/search` is declared before `/{code}`. Both return only published COAs, and LIKE input is escaped.
The SPA mounts `/c/:code` and `/verify` **outside** AuthProvider and uses plain `fetch`, so a stale token can
never redirect a customer to `/login`.

**Storage:**
- Keys are `{STORAGE_KEY_PREFIX}coa/raw|wm/<uuid>.webp` and `{prefix}watermarks/…`.
- `key_from_url()` reverses `public_url()`, so changing storage config after data exists makes old objects
  undeletable.
- Deletes always happen after the DB commit and are best effort.
- Product delete also removes its COAs' objects.

**Rate limiting** is an in-process token bucket. It is only correct because uvicorn runs without `--workers`.

## Frontend

- Design tokens are in `src/styles/tokens.css`, extracted from the PRS WoodMart theme: Geologica headings, Cabin text,
  `#000` primary, `#1289EC` accent, 35px pill buttons and 16px cards.
- Motion lives in `animations.css`: fadeIn/fadeInUp entrances with a `--i` stagger, fadeInDownBig headers and 0.25s ease hovers. It respects `prefers-reduced-motion`.
- The JWT is stored in `localStorage` under `prs_coa_token`. On a 401 the axios interceptor redirects to `/login`, except on public pages.
- Protected images (QR code, watermark preview) are fetched as blobs through the axios client.

## Conventions

- Migrations are hand-written. The head is `0001_initial`. Postgres enums use `create_type=False` +
  `.create(checkfirst=True)`. Keep migrations additive. `start.sh` runs them under `set -e`, so a failing
  migration crash-loops the deploy.
- Routers return data through `serializers.py`. `coa_to_out(include_uploader=…)` hides the uploader from non-admins.
- The last active admin can't be demoted, deactivated or deleted, and you can't delete yourself.
