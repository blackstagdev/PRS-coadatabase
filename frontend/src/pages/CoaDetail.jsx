import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { apiError } from "../api/client.js";
import Icon from "../components/Icon.jsx";
import Lightbox from "../components/Lightbox.jsx";
import Modal, { ConfirmDialog } from "../components/Modal.jsx";
import ProductPicker from "../components/ProductPicker.jsx";
import { Alert, EmptyState, PageHead, Switch } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { inspectFile, isPdfFile, uploadPage } from "../lib/coaPages.js";
import { copyText, fmtCode, fmtDate, fmtRelative } from "../lib/format.js";
import { useDocumentTitle } from "../lib/hooks.js";

export default function CoaDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { isAdmin, isWriter } = useAuth();

  const [coa, setCoa] = useState(null);
  const [error, setError] = useState("");
  const [active, setActive] = useState(0);
  const [showRaw, setShowRaw] = useState(false);
  const [lightbox, setLightbox] = useState(null);
  const [editOpen, setEditOpen] = useState(false);
  const [addOpen, setAddOpen] = useState(false);
  const [confirm, setConfirm] = useState(null); // {kind, page?}
  const [busy, setBusy] = useState(false);
  const [qrUrl, setQrUrl] = useState(null);
  const [dragId, setDragId] = useState(null);
  const [overId, setOverId] = useState(null);
  useDocumentTitle(coa ? `${coa.product_name} · ${coa.lot_batch || "COA"}` : "Certificate");

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/coas/${id}`);
      setCoa(data);
      setActive((a) => Math.min(a, Math.max(0, data.pages.length - 1)));
    } catch (e) {
      setError(e?.response?.status === 404 ? "not_found" : apiError(e));
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  // QR preview must go through the authenticated client (bearer token), as a blob.
  useEffect(() => {
    if (!coa?.public_code) return undefined;
    let url;
    let alive = true;
    api.get(`/coas/${id}/qr.png`, { params: { scale: 8 }, responseType: "blob" })
      .then((r) => { if (alive) { url = URL.createObjectURL(r.data); setQrUrl(url); } })
      .catch(() => alive && setQrUrl("error"));
    return () => { alive = false; if (url) URL.revokeObjectURL(url); };
  }, [id, coa?.public_code]);

  if (error === "not_found") {
    return (
      <div className="card">
        <EmptyState icon="search" title="Certificate not found" action={<Link to="/coas" className="btn btn-primary">Back to certificates</Link>}>
          It may have been deleted or replaced by a newer upload for the same lot.
        </EmptyState>
      </div>
    );
  }
  if (!coa) {
    return (
      <div className="detail">
        <div className="skeleton" style={{ aspectRatio: "0.77", borderRadius: 16 }} />
        <div className="stack"><div className="skeleton" style={{ height: 40 }} /><div className="skeleton" style={{ height: 220 }} /><div className="skeleton" style={{ height: 160 }} /></div>
      </div>
    );
  }

  const pages = coa.pages;
  const page = pages[active] || pages[0];
  const src = page ? (showRaw ? page.raw_url : page.watermarked_url) : null;
  // Same origin the QR encodes (PUBLIC_BASE_URL), not whichever host this admin page is on.
  const publicUrl = coa.public_code ? (coa.public_url || `${window.location.origin}/c/${coa.public_code}`) : null;

  const setVisibility = async (hidden) => {
    setBusy(true);
    try {
      const { data } = await api.put(`/coas/${id}/visibility`, { hidden_from_public: hidden });
      setCoa(data);
      toast.success(hidden ? "Hidden from the website" : "Published to the website");
    } catch (e) {
      toast.error(apiError(e));
    } finally {
      setBusy(false);
    }
  };

  const generateCode = async () => {
    try {
      const { data } = await api.post(`/coas/${id}/code`);
      setCoa(data);
    } catch (e) {
      toast.error(apiError(e));
    }
  };

  const downloadQr = async (ext) => {
    try {
      const res = await api.get(`/coas/${id}/qr.${ext}`, { responseType: "blob" });
      const cd = res.headers["content-disposition"] || "";
      const name = /filename="([^"]+)"/.exec(cd)?.[1] || `qr-${coa.public_code}.${ext}`;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(res.data);
      a.download = name;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (e) {
      // Blob error bodies need decoding to show FastAPI's detail.
      let msg = apiError(e);
      try { msg = JSON.parse(await e.response.data.text()).detail || msg; } catch { /* keep */ }
      toast.error(msg);
    }
  };

  const doDelete = async () => {
    setBusy(true);
    try {
      if (confirm.kind === "coa") {
        await api.delete(`/coas/${id}`);
        toast.success("Certificate deleted");
        navigate("/coas");
        return;
      }
      await api.delete(`/coas/${id}/pages/${confirm.page.id}`);
      await load();
      toast.success("Page removed");
    } catch (e) {
      toast.error(apiError(e));
    } finally {
      setBusy(false);
      setConfirm(null);
    }
  };

  const onDrop = async (targetId) => {
    if (!dragId || dragId === targetId) return;
    const order = pages.map((p) => p.id);
    const from = order.indexOf(dragId);
    const to = order.indexOf(targetId);
    order.splice(to, 0, order.splice(from, 1)[0]);
    const prev = coa;
    setCoa({ ...coa, pages: order.map((pid, i) => ({ ...pages.find((p) => p.id === pid), position: i + 1 })) });
    setActive(to);
    try {
      const { data } = await api.put(`/coas/${id}/pages/order`, { page_ids: order });
      setCoa(data);
      toast.success("Page order saved");
    } catch (e) {
      setCoa(prev);
      toast.error(apiError(e));
    }
  };

  return (
    <>
      <PageHead
        crumbs={[{ label: "Certificates", to: "/coas" }, { label: coa.product_name }]}
        actions={
          <>
            {isAdmin && <button className="btn btn-outline" onClick={() => setEditOpen(true)}><Icon name="edit" /> Edit details</button>}
            {isAdmin && <button className="btn btn-danger-outline btn-icon" onClick={() => setConfirm({ kind: "coa" })} aria-label="Delete certificate" data-tip="Delete"><Icon name="trash" /></button>}
          </>
        }
      />

      <div className="detail">
        <section className="viewer anim-up">
          <div className="viewer-bar">
            <div className="segmented">
              <button className={!showRaw ? "active" : ""} onClick={() => setShowRaw(false)}><Icon name="shield" /> Watermarked</button>
              <button className={showRaw ? "active" : ""} onClick={() => setShowRaw(true)}><Icon name="image" /> Original</button>
            </div>
            <span className="muted small">Page {active + 1} of {pages.length}</span>
          </div>
          <div className="viewer-stage">
            {src ? (
              <img key={src} src={src} alt={`Page ${active + 1}`}
                onClick={() => setLightbox(pages.map((p, i) => ({ src: showRaw ? p.raw_url : p.watermarked_url, label: `Page ${i + 1}` })))} />
            ) : (
              <div className="empty"><p>No image</p></div>
            )}
            {src && (
              <div className="viewer-tools">
                <button className="icon-btn" aria-label="Full screen" onClick={() => setLightbox(pages.map((p) => ({ src: showRaw ? p.raw_url : p.watermarked_url })))}><Icon name="zoom" /></button>
                <a className="icon-btn" href={src} target="_blank" rel="noreferrer" aria-label="Open image"><Icon name="download" /></a>
              </div>
            )}
          </div>
          <div className="thumbs" aria-label="Pages">
            {pages.map((p, i) => (
              <button
                key={p.id}
                className={`thumb-item ${i === active ? "active" : ""} ${dragId === p.id ? "dragging" : ""} ${overId === p.id && dragId !== p.id ? "drop-target" : ""}`}
                onClick={() => setActive(i)}
                draggable={isAdmin && pages.length > 1}
                onDragStart={() => setDragId(p.id)}
                onDragEnd={() => { setDragId(null); setOverId(null); }}
                onDragOver={(e) => { if (dragId) { e.preventDefault(); setOverId(p.id); } }}
                onDrop={(e) => { e.preventDefault(); onDrop(p.id); setDragId(null); setOverId(null); }}
                aria-label={`Page ${i + 1}`}
                title={isAdmin && pages.length > 1 ? "Drag to reorder" : undefined}
              >
                <img src={p.watermarked_url} alt="" loading="lazy" />
                <span className="n">{i + 1}</span>
                {isAdmin && pages.length > 1 && (
                  <span role="button" tabIndex={0} className="del" aria-label={`Delete page ${i + 1}`}
                    onClick={(e) => { e.stopPropagation(); setConfirm({ kind: "page", page: p }); }}>
                    <Icon name="x" />
                  </span>
                )}
              </button>
            ))}
            {isWriter && (
              <button className="thumb-add" onClick={() => setAddOpen(true)} aria-label="Add pages" data-tip="Add pages"><Icon name="plus" /></button>
            )}
          </div>
        </section>

        <aside className="stack">
          <section className="card card-pad anim-up" style={{ "--i": 1 }}>
            <div className="row wrap mb-16" style={{ gap: 8 }}>
              {coa.hidden_from_public ? <span className="badge danger"><Icon name="eye-off" />Hidden</span> : <span className="badge success dot">Live on website</span>}
              {coa.purity && <span className="badge dark">{coa.purity} purity</span>}
              <span className="badge">{coa.page_count} page{coa.page_count === 1 ? "" : "s"}</span>
            </div>
            <h1 className="hero-title">{coa.product_name}</h1>
            <p className="muted mono small mt-8 mb-24">{coa.sku}</p>
            <dl className="meta-list">
              <div><dt>Lot / batch</dt><dd>{coa.lot_batch || "—"}</dd></div>
              <div><dt>Analysis date</dt><dd>{fmtDate(coa.analysis_date)}</dd></div>
              <div><dt>Laboratory</dt><dd>{coa.lab || "—"}</dd></div>
              <div><dt>Purity</dt><dd>{coa.purity || "—"}</dd></div>
              <div><dt>Uploaded</dt><dd>{fmtRelative(coa.created_at)}</dd></div>
              {isAdmin && <div><dt>Uploaded by</dt><dd>{coa.uploaded_by_name || "—"}</dd></div>}
            </dl>
          </section>

          {isWriter && (
            <section className="card card-pad anim-up visibility-card" style={{ "--i": 2 }}>
              <div>
                <h4 className="mb-0">Show on website</h4>
                <p className="muted small mb-0">Hidden certificates are withheld from the storefront and QR page — nothing is deleted.</p>
              </div>
              <Switch checked={!coa.hidden_from_public} disabled={busy} onChange={(on) => setVisibility(!on)} />
            </section>
          )}

          <section className="card card-pad anim-up" style={{ "--i": 3 }}>
            <div className="row between mb-16">
              <h4 className="mb-0">QR code &amp; public link</h4>
              {coa.public_code && <span className="code-chip">{fmtCode(coa.public_code)}</span>}
            </div>
            {coa.public_code ? (
              <>
                <div className="qr-box">
                  <div className="qr">
                    {qrUrl && qrUrl !== "error" ? <img src={qrUrl} alt="Certificate QR code" /> : qrUrl === "error" ? <Icon name="alert" /> : <span className="spinner" />}
                  </div>
                  <div className="stack sm grow">
                    <p className="muted small mb-0">Print this on the product label. Scanning opens the verified certificate — it keeps working even if this lot is re-certified.</p>
                    <div className="row wrap" style={{ gap: 6 }}>
                      <button className="btn btn-outline btn-sm" onClick={() => downloadQr("png")}><Icon name="download" />PNG</button>
                      <button className="btn btn-outline btn-sm" onClick={() => downloadQr("svg")}><Icon name="download" />SVG</button>
                    </div>
                  </div>
                </div>
                <div className="row mt-16" style={{ gap: 6 }}>
                  <input className="input" readOnly value={publicUrl} onFocus={(e) => e.target.select()} aria-label="Public link" style={{ height: 38, fontSize: 13 }} />
                  <button className="btn btn-primary btn-sm btn-icon" aria-label="Copy link" data-tip="Copy"
                    onClick={async () => (await copyText(publicUrl)) && toast.success("Link copied")}><Icon name="copy" /></button>
                  <a className="btn btn-outline btn-sm btn-icon" href={publicUrl} target="_blank" rel="noreferrer" aria-label="Open public page" data-tip="Open"><Icon name="external" /></a>
                </div>
                {qrUrl === "error" && <p className="small mt-8" style={{ color: "var(--error)" }}>QR could not be generated — is PUBLIC_BASE_URL set?</p>}
                {isAdmin && coa.retired_codes.length > 0 && (
                  <p className="muted xs mt-16 mb-0">Older label codes that still resolve here: {coa.retired_codes.map(fmtCode).join(", ")}</p>
                )}
              </>
            ) : (
              <div className="stack sm">
                <p className="muted small mb-0">This certificate has no public code yet.</p>
                {isWriter && <button className="btn btn-primary btn-sm" onClick={generateCode}><Icon name="qr" /> Generate code</button>}
              </div>
            )}
          </section>
        </aside>
      </div>

      {lightbox && <Lightbox images={lightbox} index={active} onClose={() => setLightbox(null)} />}
      {editOpen && <EditModal coa={coa} onClose={() => setEditOpen(false)} onSaved={(d) => { setCoa(d); setEditOpen(false); toast.success("Details saved"); }} />}
      {addOpen && <AddPagesModal coa={coa} onClose={() => setAddOpen(false)} onSaved={(d) => { setCoa(d); setAddOpen(false); setActive(d.pages.length - 1); toast.success("Pages added"); }} />}
      {confirm && (
        <ConfirmDialog
          danger busy={busy}
          title={confirm.kind === "coa" ? "Delete this certificate?" : `Delete page ${confirm.page.position}?`}
          message={confirm.kind === "coa"
            ? "The certificate and its images are permanently removed. Printed QR codes will show “not currently available”. To take it off the website temporarily, hide it instead."
            : "This page image is permanently removed from the certificate."}
          confirmLabel="Delete"
          onConfirm={doDelete}
          onClose={() => setConfirm(null)}
        />
      )}
    </>
  );
}

function EditModal({ coa, onClose, onSaved }) {
  const [products, setProducts] = useState([]);
  const [labs, setLabs] = useState([]);
  const [f, setF] = useState({
    product_id: coa.product_id, lot_batch: coa.lot_batch || "", analysis_date: coa.analysis_date || "",
    lab: coa.lab || "", purity: coa.purity || "",
  });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get("/products").then((r) => setProducts(r.data)).catch(() => {});
    api.get("/coas/labs").then((r) => setLabs(r.data)).catch(() => {});
  }, []);

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try {
      const { data } = await api.patch(`/coas/${coa.id}`, { ...f, analysis_date: f.analysis_date || null });
      onSaved(data);
    } catch (ex) {
      setErr(apiError(ex));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Edit certificate details" onClose={onClose} wide>
      <form onSubmit={save}>
        <div className="modal-body stack">
          <Alert>{err}</Alert>
          <div className="form-grid">
            <div className="field span-2"><label>Product</label>
              <ProductPicker products={products} value={f.product_id} onChange={(v) => v && setF({ ...f, product_id: v })} />
            </div>
            <div className="field"><label htmlFor="e-lot">Lot / batch</label><input id="e-lot" className="input" value={f.lot_batch} onChange={(e) => setF({ ...f, lot_batch: e.target.value })} /></div>
            <div className="field"><label htmlFor="e-date">Analysis date</label><input id="e-date" className="input" type="date" value={f.analysis_date} onChange={(e) => setF({ ...f, analysis_date: e.target.value })} /></div>
            <div className="field"><label htmlFor="e-lab">Laboratory</label><input id="e-lab" className="input" list="e-labs" value={f.lab} onChange={(e) => setF({ ...f, lab: e.target.value })} />
              <datalist id="e-labs">{labs.map((l) => <option key={l} value={l} />)}</datalist></div>
            <div className="field"><label htmlFor="e-pur">Purity</label><input id="e-pur" className="input" placeholder="e.g. 99.41%" value={f.purity} onChange={(e) => setF({ ...f, purity: e.target.value })} /></div>
          </div>
        </div>
        <div className="modal-foot">
          <button type="button" className="btn btn-outline" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={busy}>{busy && <span className="spinner" />} Save changes</button>
        </div>
      </form>
    </Modal>
  );
}

function AddPagesModal({ coa, onClose, onSaved }) {
  const input = useRef(null);
  const [items, setItems] = useState([]); // {file, pages:[n], pageCount}
  const [progress, setProgress] = useState(null);
  const [err, setErr] = useState("");

  const add = async (list) => {
    for (const file of Array.from(list || [])) {
      const entry = { key: `${file.name}-${Math.random()}`, file, pageCount: 1, pages: [1] };
      if (isPdfFile(file)) {
        try {
          const { page_count } = await inspectFile(file);
          entry.pageCount = page_count;
          entry.pages = Array.from({ length: page_count }, (_, i) => i + 1);
        } catch (e) {
          setErr(apiError(e, "Could not read PDF"));
          continue;
        }
      }
      setItems((prev) => [...prev, entry]);
    }
  };

  const total = items.reduce((n, it) => n + it.pages.length, 0);

  const run = async () => {
    setErr("");
    const built = [];
    let done = 0;
    setProgress({ done, total });
    try {
      // Strictly sequential: one page per request. Never parallelise.
      for (const it of items) {
        for (const n of it.pages) {
          const d = await uploadPage({ file: it.file, page: n, extract: false });
          built.push({ raw_url: d.raw_url, watermarked_url: d.watermarked_url });
          done += 1;
          setProgress({ done, total });
        }
      }
      const { data } = await api.post(`/coas/${coa.id}/pages`, { pages: built });
      onSaved(data);
    } catch (e) {
      setErr(apiError(e));
      setProgress(null);
    }
  };

  return (
    <Modal title="Add pages" subtitle={`Appended after page ${coa.page_count}, watermarked automatically.`} onClose={progress ? undefined : onClose}>
      <div className="modal-body stack">
        <Alert>{err}</Alert>
        <div className="dropzone compact" onClick={() => input.current?.click()}>
          <div className="dz-icon"><Icon name="upload" /></div>
          <div><strong>Choose files</strong><div className="muted small">PDF, PNG, JPG, WEBP, TIFF</div></div>
          <input ref={input} type="file" hidden multiple accept=".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff" onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
        </div>
        {items.map((it) => (
          <div key={it.key} className="card card-pad" style={{ padding: 14 }}>
            <div className="row between"><span className="strong truncate">{it.file.name}</span>
              <button className="icon-btn" onClick={() => setItems(items.filter((x) => x !== it))} aria-label="Remove"><Icon name="x" /></button></div>
            {it.pageCount > 1 && (
              <div className="pdf-pages mt-8">
                {Array.from({ length: it.pageCount }, (_, i) => i + 1).map((n) => (
                  <button key={n} className={it.pages.includes(n) ? "on" : ""}
                    onClick={() => setItems(items.map((x) => x === it ? { ...x, pages: x.pages.includes(n) ? x.pages.filter((p) => p !== n) : [...x.pages, n].sort((a, b) => a - b) } : x))}>{n}</button>
                ))}
              </div>
            )}
          </div>
        ))}
        {progress && (
          <div className="stack sm"><div className="progress"><span style={{ width: `${(progress.done / progress.total) * 100}%` }} /></div>
            <span className="muted small">Processing page {Math.min(progress.done + 1, progress.total)} of {progress.total}…</span></div>
        )}
      </div>
      <div className="modal-foot">
        <button className="btn btn-outline" onClick={onClose} disabled={!!progress}>Cancel</button>
        <button className="btn btn-primary" onClick={run} disabled={!total || !!progress}>
          {progress && <span className="spinner" />} Add {total || ""} page{total === 1 ? "" : "s"}
        </button>
      </div>
    </Modal>
  );
}
