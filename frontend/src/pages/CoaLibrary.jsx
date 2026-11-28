import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import api, { apiError } from "../api/client.js";
import CoaCard, { CoaCardSkeleton } from "../components/CoaCard.jsx";
import Icon from "../components/Icon.jsx";
import { Alert, EmptyState, PageHead, Pagination } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { fmtDate, fmtRelative } from "../lib/format.js";
import { useDebounced, useDocumentTitle } from "../lib/hooks.js";

const PAGE_SIZE = 24;
const VIEW_KEY = "prs_coa_view";

export default function CoaLibrary() {
  const { isWriter, isAdmin } = useAuth();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  useDocumentTitle("Certificates");

  const q = params.get("q") || "";
  const productId = params.get("product") || "";
  const lab = params.get("lab") || "";
  const hidden = params.get("hidden") || "";
  const sort = params.get("sort") || "upload_date";
  const order = params.get("order") || "desc";
  const page = Number(params.get("page") || 1);

  const [search, setSearch] = useState(q);
  const debounced = useDebounced(search, 280);
  const [view, setView] = useState(() => {
    try { return localStorage.getItem(VIEW_KEY) || "grid"; } catch { return "grid"; }
  });
  const [data, setData] = useState(null);
  const [products, setProducts] = useState([]);
  const [labs, setLabs] = useState([]);
  const [error, setError] = useState("");

  const setParam = (patch) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    if (!("page" in patch)) next.delete("page");
    setParams(next, { replace: true });
  };

  useEffect(() => {
    if (debounced !== q) setParam({ q: debounced });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  useEffect(() => {
    api.get("/products").then((r) => setProducts(r.data)).catch(() => {});
    api.get("/coas/labs").then((r) => setLabs(r.data)).catch(() => {});
  }, []);

  useEffect(() => {
    let alive = true;
    setData(null);
    const p = { page, page_size: PAGE_SIZE, sort, order };
    if (q) p.q = q;
    if (productId) p.product_id = productId;
    if (lab) p.lab = lab;
    if (hidden) p.hidden = hidden;
    api.get("/coas", { params: p })
      .then((r) => alive && setData(r.data))
      .catch((e) => alive && (setError(apiError(e)), setData({ items: [], total: 0 })));
    return () => { alive = false; };
  }, [q, productId, lab, hidden, sort, order, page]);

  const changeView = (v) => {
    setView(v);
    try { localStorage.setItem(VIEW_KEY, v); } catch { /* ignore */ }
  };

  const sortBy = (col) => setParam({ sort: col, order: sort === col && order === "desc" ? "asc" : "desc" });
  const sortIcon = (col) => (sort === col ? <Icon name={order === "asc" ? "arrow-up" : "arrow-down"} /> : null);
  const productName = products.find((p) => p.id === productId)?.product_name;
  const anyFilter = q || productId || lab || hidden;

  return (
    <>
      <PageHead
        crumbs={[{ label: "Certificates" }]}
        title="Certificates of Analysis"
        sub="Every lab report on file. Hidden certificates stay here but are withheld from the website."
        actions={isWriter && <Link to="/upload" className="btn btn-accent"><Icon name="upload" /> Upload COA</Link>}
      />
      <Alert>{error}</Alert>

      <div className="toolbar anim-up" style={{ "--i": 1 }}>
        <div className="input-icon search">
          <Icon name="search" />
          <input className="input" placeholder="Search product, SKU, lot number or lab…" value={search}
            onChange={(e) => setSearch(e.target.value)} aria-label="Search certificates" />
          {search && <button className="icon-btn clear" onClick={() => setSearch("")} aria-label="Clear search"><Icon name="x" /></button>}
        </div>
        <select className="select" value={productId} onChange={(e) => setParam({ product: e.target.value })} aria-label="Filter by product">
          <option value="">All products</option>
          {products.map((p) => <option key={p.id} value={p.id}>{p.product_name}</option>)}
        </select>
        <select className="select" value={lab} onChange={(e) => setParam({ lab: e.target.value })} aria-label="Filter by lab">
          <option value="">All labs</option>
          {labs.map((l) => <option key={l} value={l}>{l}</option>)}
        </select>
        <select className="select" value={hidden} onChange={(e) => setParam({ hidden: e.target.value })} aria-label="Filter by visibility">
          <option value="">Any visibility</option>
          <option value="false">Published</option>
          <option value="true">Hidden</option>
        </select>
        <select className="select" value={`${sort}:${order}`} aria-label="Sort"
          onChange={(e) => { const [s, o] = e.target.value.split(":"); setParam({ sort: s, order: o }); }}>
          <option value="upload_date:desc">Newest uploads</option>
          <option value="upload_date:asc">Oldest uploads</option>
          <option value="analysis_date:desc">Latest analysis</option>
          <option value="analysis_date:asc">Earliest analysis</option>
          <option value="product_name:asc">Product A–Z</option>
          <option value="sku:asc">SKU A–Z</option>
        </select>
      </div>

      <div className="result-meta">
        <div className="filter-chips">
          {data ? <span>{data.total} certificate{data.total === 1 ? "" : "s"}</span> : <span>Loading…</span>}
          {productName && <button className="filter-chip" onClick={() => setParam({ product: "" })}>{productName}<Icon name="x" /></button>}
          {lab && <button className="filter-chip" onClick={() => setParam({ lab: "" })}>{lab}<Icon name="x" /></button>}
          {hidden && <button className="filter-chip" onClick={() => setParam({ hidden: "" })}>{hidden === "true" ? "Hidden" : "Published"}<Icon name="x" /></button>}
          {anyFilter && <button className="link-btn small" onClick={() => { setSearch(""); setParams({}, { replace: true }); }}>Clear all</button>}
        </div>
        <div className="segmented" role="tablist" aria-label="View">
          <button className={view === "grid" ? "active" : ""} onClick={() => changeView("grid")} aria-label="Grid view"><Icon name="grid" /></button>
          <button className={view === "table" ? "active" : ""} onClick={() => changeView("table")} aria-label="Table view"><Icon name="list" /></button>
        </div>
      </div>

      {data && data.items.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={anyFilter ? "search" : "files"}
            title={anyFilter ? "No certificates match" : "No certificates yet"}
            action={isWriter && !anyFilter && <Link to="/upload" className="btn btn-primary">Upload the first COA</Link>}
          >
            {anyFilter ? "Try a different search or clear the filters." : "Upload a COA and it will appear here, watermarked and ready to publish."}
          </EmptyState>
        </div>
      ) : view === "grid" ? (
        <div className="coa-grid">
          {!data
            ? Array.from({ length: 8 }).map((_, i) => <CoaCardSkeleton key={i} />)
            : data.items.map((c, i) => <CoaCard key={c.id} coa={c} index={i} />)}
        </div>
      ) : (
        <div className="card anim-fade">
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th style={{ width: 60 }} />
                  <th><button onClick={() => sortBy("product_name")}>Product {sortIcon("product_name")}</button></th>
                  <th><button onClick={() => sortBy("sku")}>SKU {sortIcon("sku")}</button></th>
                  <th>Lot / batch</th>
                  <th><button onClick={() => sortBy("analysis_date")}>Analysis {sortIcon("analysis_date")}</button></th>
                  <th>Lab</th>
                  <th>Status</th>
                  <th><button onClick={() => sortBy("upload_date")}>Uploaded {sortIcon("upload_date")}</button></th>
                  {isAdmin && <th>By</th>}
                </tr>
              </thead>
              <tbody>
                {!data && Array.from({ length: 6 }).map((_, i) => (
                  <tr key={i}><td colSpan={isAdmin ? 9 : 8}><div className="skeleton" style={{ height: 40 }} /></td></tr>
                ))}
                {data?.items.map((c) => (
                  <tr key={c.id} className="clickable" onClick={() => navigate(`/coas/${c.id}`)}>
                    <td>{c.watermarked_url ? <img className="thumb" src={c.watermarked_url} alt="" loading="lazy" /> : <div className="thumb" />}</td>
                    <td><Link to={`/coas/${c.id}`} className="strong" onClick={(e) => e.stopPropagation()}>{c.product_name}</Link>{c.page_count > 1 && <div className="muted xs">{c.page_count} pages</div>}</td>
                    <td className="mono small">{c.sku}</td>
                    <td className="strong">{c.lot_batch || <span className="muted">—</span>}</td>
                    <td className="nowrap">{fmtDate(c.analysis_date)}</td>
                    <td className="truncate" style={{ maxWidth: 180 }}>{c.lab || <span className="muted">—</span>}</td>
                    <td>{c.hidden_from_public ? <span className="badge danger">Hidden</span> : <span className="badge success dot">Live</span>}</td>
                    <td className="muted small nowrap">{fmtRelative(c.created_at)}</td>
                    {isAdmin && <td className="muted small">{c.uploaded_by_name || "—"}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {data && <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={(p) => { setParam({ page: String(p) }); window.scrollTo({ top: 0, behavior: "smooth" }); }} />}
    </>
  );
}
