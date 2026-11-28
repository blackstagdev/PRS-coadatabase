import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import api, { apiError } from "../api/client.js";
import Icon from "../components/Icon.jsx";
import Modal, { ConfirmDialog } from "../components/Modal.jsx";
import { Alert, EmptyState, PageHead } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { fmtDate } from "../lib/format.js";
import { useDocumentTitle } from "../lib/hooks.js";

export default function Products() {
  const { isAdmin, isWriter } = useAuth();
  const toast = useToast();
  const [products, setProducts] = useState(null);
  const [q, setQ] = useState("");
  const [filter, setFilter] = useState("all");
  const [form, setForm] = useState(null); // {id?, product_name, sku}
  const [formErr, setFormErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [del, setDel] = useState(null);
  const [error, setError] = useState("");
  useDocumentTitle("Products");

  const load = () => api.get("/products").then((r) => setProducts(r.data)).catch((e) => setError(apiError(e)));
  useEffect(() => { load(); }, []);

  const shown = useMemo(() => {
    if (!products) return null;
    const s = q.trim().toLowerCase();
    return products.filter((p) =>
      (!s || p.product_name.toLowerCase().includes(s) || p.sku.toLowerCase().includes(s)) &&
      (filter === "all" || (filter === "missing" ? p.coa_count === 0 : p.coa_count > 0)));
  }, [products, q, filter]);

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setFormErr("");
    try {
      if (form.id) await api.patch(`/products/${form.id}`, { product_name: form.product_name, sku: form.sku });
      else await api.post("/products", { product_name: form.product_name, sku: form.sku });
      toast.success(form.id ? "Product updated" : "Product added");
      setForm(null);
      load();
    } catch (ex) {
      setFormErr(apiError(ex));
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await api.delete(`/products/${del.id}`);
      toast.success("Product deleted");
      setDel(null);
      load();
    } catch (ex) {
      toast.error(apiError(ex));
    } finally {
      setBusy(false);
    }
  };

  const missing = products?.filter((p) => p.coa_count === 0).length ?? 0;

  return (
    <>
      <PageHead
        crumbs={[{ label: "Products" }]}
        title="Products"
        sub="SKUs must match WooCommerce exactly — that's how the website finds each product's certificates."
        actions={isWriter && <button className="btn btn-accent" onClick={() => { setFormErr(""); setForm({ product_name: "", sku: "" }); }}><Icon name="plus" /> Add product</button>}
      />
      <Alert>{error}</Alert>

      <div className="toolbar anim-up" style={{ "--i": 1 }}>
        <div className="input-icon search">
          <Icon name="search" />
          <input className="input" placeholder="Search by name or SKU…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search products" />
        </div>
        <div className="segmented">
          <button className={filter === "all" ? "active" : ""} onClick={() => setFilter("all")}>All {products ? `(${products.length})` : ""}</button>
          <button className={filter === "has" ? "active" : ""} onClick={() => setFilter("has")}>With COA</button>
          <button className={filter === "missing" ? "active" : ""} onClick={() => setFilter("missing")}>Missing {missing ? `(${missing})` : ""}</button>
        </div>
      </div>

      <div className="card anim-up" style={{ "--i": 2 }}>
        {shown && shown.length === 0 ? (
          <EmptyState icon="box" title={products?.length ? "No products match" : "No products yet"}
            action={isWriter && !products?.length && <button className="btn btn-primary" onClick={() => setForm({ product_name: "", sku: "" })}>Add your first product</button>}>
            {products?.length ? "Try another search or filter." : "Add products with their WooCommerce SKUs, then upload certificates for them."}
          </EmptyState>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Product</th><th>SKU</th><th>Certificates</th><th>Latest analysis</th><th>Added</th><th /></tr></thead>
              <tbody>
                {!shown && Array.from({ length: 6 }).map((_, i) => <tr key={i}><td colSpan={6}><div className="skeleton" style={{ height: 22 }} /></td></tr>)}
                {shown?.map((p) => (
                  <tr key={p.id}>
                    <td className="strong">{p.product_name}</td>
                    <td className="mono small">{p.sku}</td>
                    <td>
                      {p.coa_count > 0
                        ? <Link to={`/coas?product=${p.id}`} className="badge success">{p.coa_count} COA{p.coa_count === 1 ? "" : "s"}</Link>
                        : <span className="badge danger">None</span>}
                    </td>
                    <td className="nowrap">{fmtDate(p.latest_analysis_date)}</td>
                    <td className="muted small nowrap">{fmtDate(p.created_at)}</td>
                    <td>
                      <div className="actions">
                        {isWriter && <Link to={`/upload?product=${p.id}`} className="icon-btn" data-tip="Upload COA" aria-label="Upload COA"><Icon name="upload" /></Link>}
                        {isAdmin && <button className="icon-btn" data-tip="Edit" aria-label="Edit" onClick={() => { setFormErr(""); setForm({ ...p }); }}><Icon name="edit" /></button>}
                        {isAdmin && <button className="icon-btn" data-tip="Delete" aria-label="Delete" onClick={() => setDel(p)}><Icon name="trash" /></button>}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {form && (
        <Modal title={form.id ? "Edit product" : "Add product"} onClose={() => setForm(null)}>
          <form onSubmit={save}>
            <div className="modal-body stack">
              <Alert>{formErr}</Alert>
              <div className="field"><label htmlFor="p-name">Product name</label>
                <input id="p-name" className="input" required value={form.product_name} onChange={(e) => setForm({ ...form, product_name: e.target.value })} placeholder="BPC-157 (10mg)" /></div>
              <div className="field"><label htmlFor="p-sku">SKU</label>
                <input id="p-sku" className="input mono" required value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} placeholder="Exactly as in WooCommerce" />
                {form.id && <span className="hint">Changing the SKU changes which WooCommerce product shows these certificates.</span>}</div>
            </div>
            <div className="modal-foot">
              <button type="button" className="btn btn-outline" onClick={() => setForm(null)}>Cancel</button>
              <button className="btn btn-primary" disabled={busy}>{busy && <span className="spinner" />} {form.id ? "Save" : "Add product"}</button>
            </div>
          </form>
        </Modal>
      )}
      {del && (
        <ConfirmDialog danger busy={busy} title={`Delete ${del.product_name}?`} confirmLabel="Delete product"
          message={del.coa_count ? `This also permanently deletes its ${del.coa_count} certificate(s) and their images.` : "This product has no certificates."}
          onConfirm={remove} onClose={() => setDel(null)} />
      )}
    </>
  );
}
