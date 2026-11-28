# PRS COA Database

The Certificate of Analysis database for **Pure Research Supply** (pureresearchsupply.com).

Staff upload third-party lab reports (PDF or image). For each upload the app:

- watermarks every page with the PRS mark
- stores the images in Cloudflare R2
- uses OpenAI to read the lot number, analysis date, lab, purity and product name

Certificates are then published to the website through the PRS WooCommerce plugin. Each one also gets a
**QR code** that opens a public, verified certificate page.

- **Admin app:** dashboard, certificate library, a three-step upload flow, products, watermark settings with live preview, API keys and users.
- **Public pages:** `/verify` searches by certificate code or lot number. `/c/{CODE}` opens the certificate a QR code points to.
- **Design:** matches pureresearchsupply.com, with Geologica and Cabin fonts, black and blue (#1289EC), pill buttons, the dot-pattern shop cards, and Elementor-style fadeInUp entrance animations.

## Stack

| | |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL |
| Frontend | React 18 + Vite (no CSS framework; design tokens in `frontend/src/styles/tokens.css`) |
| Storage | Cloudflare R2 (S3 API via boto3) |
| AI / OCR | OpenAI (`gpt-4o-mini` by default): native PDF text when it exists, otherwise vision on the rendered page |
| Images | pdf2image (poppler), Pillow, cairosvg; webp output |
| Deploy | One Docker service + managed Postgres on Render (`render.yaml` Blueprint) |

## Deploy to Render (Blueprint)

1. **Create an R2 bucket** in Cloudflare (for example `prs-coa`).
   - Under *Settings → Public access*, enable the r2.dev URL or attach a custom domain. That address is your `STORAGE_PUBLIC_BASE_URL`.
   - Under *R2 → Manage API tokens*, create a token with **Object Read & Write** on the bucket. This gives you the access key and secret.
   - The endpoint is shown under the bucket's *Settings → S3 API*. Use it **without** the bucket name.
     It is `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`, or `https://<ACCOUNT_ID>.us.r2.cloudflarestorage.com` (also `.eu.` / `.fedramp.`)
     if the bucket was created in a jurisdiction. Using the wrong one gives `403 Forbidden`.
2. **Create an OpenAI API key.**
3. In Render, go to **New → Blueprint** and select this repository. Render reads `render.yaml` and creates:
   - `prs-coa-database`: a Docker web service on the *standard* plan
   - `prs-coa-db`: PostgreSQL
4. Fill in the values Render prompts for:

   | Variable | Value |
   |---|---|
   | `STORAGE_BUCKET`, `STORAGE_ACCESS_KEY`, `STORAGE_SECRET_KEY`, `STORAGE_ENDPOINT`, `STORAGE_PUBLIC_BASE_URL` | from step 1 |
   | `OPENAI_API_KEY` | from step 2 |
   | `PUBLIC_BASE_URL` | the app's final public origin, e.g. `https://coa.pureresearchsupply.com` or `https://prs-coa-database.onrender.com`. It is printed inside every QR code, so set the final domain **before printing labels**. |
   | `SEED_ADMIN_EMAIL`, `SEED_ADMIN_PASSWORD`, `SEED_ADMIN_NAME` | the first admin account |
5. Deploy. Every boot runs the migrations, creates the admin if it doesn't exist, then starts the server.
   The health check is `/api/health`.
6. Sign in, then:
   - upload the official watermark under **Watermark**
   - add products with their exact WooCommerce SKUs
   - create a key under **API Keys**

### Connect the WooCommerce plugin

In WordPress go to **Settings → COA Database** and set:

- **API URL:** `https://<app>/api/public/v1`
- **API key:** the key from the app

Then click **Test connection**. It should report *Pure Research Supply*. See [docs/PUBLIC-API.md](docs/PUBLIC-API.md) for the API itself.

## Local development

Install poppler (`pdftoppm`) and cairo for PDF rendering and watermarking. On Windows it is easiest to use Docker.

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                # fill in DB, R2, OpenAI
alembic upgrade head
python -m app.seed
uvicorn app.main:app --reload --port 8000

# Frontend (separate shell)
cd frontend
npm install
npm run dev          # http://localhost:5173, proxies /api → :8000
```

Full stack in one container, exactly as it runs in production:

```bash
docker build -t prs-coa . && docker run -p 8000:8000 --env-file backend/.env prs-coa
```

## Roles

| Role | Can |
|---|---|
| Admin | Everything, including users, API keys, watermark, edits and deletes |
| Upload Team | Upload COAs, add products, add pages, hide/publish COAs |
| Read-Only | Browse certificates and products |

## Branding assets

The logos in `frontend/public/brand/` (`logo-black.svg`, `logo-white.svg`, `favicon.svg`) are placeholder
wordmarks. To use the official files, replace them and keep the same filenames. The default watermark is
`backend/watermarks/prs_default.svg`. Admins can override it from the app without a redeploy.
