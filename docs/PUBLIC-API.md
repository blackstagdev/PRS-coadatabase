# Public API (storefront)

Read-only API used by the **PRS WooCommerce plugin (COA Manager)** to show certificates on
pureresearchsupply.com product pages and on the `/coa` lookup page.

- **Base URL:** `https://<your-app>/api/public/v1`. This is the value of the plugin's **API URL** setting.
- **Auth:** `X-API-Key: coa_live_…`. Create keys in the app under **API Keys**. Only a sha256 hash
  of each key is stored, so the key itself is shown once, when it's created.
- **Only published certificates are returned.** Hidden COAs never appear.
- **Caching:** responses carry a weak `ETag` and `Cache-Control: public, max-age=300`. Send
  `If-None-Match` and you get `304` back when nothing changed.
- **Rate limit:** `PUBLIC_RATE_PER_MINUTE` per key (default 120/min), using a token bucket.

These response shapes are **frozen**: fields get added but never renamed or removed. `schema_version` is `1`.

| Endpoint | Purpose |
|---|---|
| `GET /me` | Key check. Returns `{ "brand": { "name": "Pure Research Supply", "slug": "pure-research-supply" } }` |
| `GET /coas?sku=PRS-BPC157-10&limit=20` | Certificates for one SKU, matched exactly but case-insensitive, newest analysis first. An unknown SKU gives `200` with `count: 0`. |
| `GET /search?q=2411&limit=20` | Free-text search over lot, product name and SKU. `q` needs at least 2 characters. |
| `GET /skus` | Every SKU that has at least one published certificate, so the plugin can skip the others. |

Each certificate object looks like this:

```json
{
  "id": "uuid",
  "lot_batch": "PRS-2411-07",
  "analysis_date": "2026-11-02",
  "lab": "Janoshik Analytical",
  "page_count": 2,
  "pages": [{ "position": 1, "image_url": "https://<r2-public>/coa/wm/…webp" }],
  "updated_at": "2026-11-03T10:00:00Z",
  "sku": "PRS-BPC157-10",
  "product_name": "BPC-157 (10mg)",
  "public_code": "ABCD1234"
}
```

`image_url` is always the **watermarked** image. The original scan is never exposed.
`public_code` survives a corrected re-upload of the same lot, so use it to pin a certificate, not `id`.

## Anonymous endpoints (no key)

Used by the app's own public pages:

- `GET /api/certificate/v1/{code}`: the certificate behind a QR code. Always returns `200`, with `status` set to `ok`, `unavailable`
  or `not_found`.
- `GET /api/certificate/v1/search?q=…`: backs the `/verify` page. Accepts an exact code, or a lot / product (at least 3 characters).
  Returns at most 12 results.

Both are rate-limited per IP and globally (`CERT_RATE_*`).
