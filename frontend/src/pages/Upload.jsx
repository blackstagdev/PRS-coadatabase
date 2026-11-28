import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import api, { apiError } from "../api/client.js";
import Icon from "../components/Icon.jsx";
import Lightbox from "../components/Lightbox.jsx";
import Modal from "../components/Modal.jsx";
import ProductPicker from "../components/ProductPicker.jsx";
import { Alert, PageHead, Switch } from "../components/ui.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { inspectFile, isPdfFile, uploadPage } from "../lib/coaPages.js";
import { useDocumentTitle } from "../lib/hooks.js";

let nextGroupId = 1;
let nextPageId = 1;
let nextSrcId = 1;

/**
 * A "group" is one COA-to-be: `sources` (the Files added) and `pages` (array
 * order IS page order). A multi-page PDF = one source with several pages;
 * separate files grouped into one COA = several sources with one page each.
 */
function makeGroup(source, pages, productId = "") {
  return {
    id: nextGroupId++,
    sources: [source],
    pages,
    extractPageId: pages[0]?.id ?? null,
    ocrSucceeded: null, // null = extraction still owed
    lotBatch: "",
    analysisDate: "",
    lab: "",
    purity: "",
    productId,
    auto: {},
    extractedName: "",
    selected: false,
  };
}
const makePage = (srcId, pdfPage) => ({ id: nextPageId++, srcId, pdfPage, status: "pending", error: "", processed: null });

function groupStatus(g) {
  if (g.sources.some((s) => s.status === "inspecting")) return "inspecting";
  if (g.pages.some((p) => p.status === "processing")) return "processing";
  if (g.pages.some((p) => p.status === "error")) return "error";
  if (g.pages.length > 0 && g.pages.every((p) => p.status === "ready")) return "ready";
  return "pending";
}

function guessProduct(products, name) {
  if (!name) return null;
  const n = name.toLowerCase().replace(/[^a-z0-9]/g, "");
  if (n.length < 3) return null;
  const hits = products.filter((p) => {
    const pn = p.product_name.toLowerCase().replace(/[^a-z0-9]/g, "");
    return pn === n || pn.includes(n) || n.includes(pn);
  });
  return hits.length === 1 ? hits[0] : null;
}

const STATUS = {
  pending: { label: "Ready to process", cls: "" },
  inspecting: { label: "Reading file…", cls: "info" },
  processing: { label: "Processing…", cls: "info" },
  ready: { label: "Processed", cls: "success" },
  error: { label: "Needs attention", cls: "danger" },
};

export default function Upload() {
  const navigate = useNavigate();
  const toast = useToast();
  const [params] = useSearchParams();
  const presetProduct = params.get("product") || "";
  const fileInput = useRef(null);
  useDocumentTitle("Upload COA");

  const [products, setProducts] = useState([]);
  const [labs, setLabs] = useState([]);
  const [groups, setGroups] = useState([]);
  const [processing, setProcessing] = useState(false);
  const [progress, setProgress] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [hint, setHint] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [conflicts, setConflicts] = useState(null);
  const [publish, setPublish] = useState(true);
  const [newProduct, setNewProduct] = useState(null); // {groupId, product_name, sku}
  const [lightbox, setLightbox] = useState(null);

  const groupsRef = useRef(groups);
  useEffect(() => { groupsRef.current = groups; }, [groups]);

  useEffect(() => {
    api.get("/products").then((r) => setProducts(r.data)).catch(() => {});
    api.get("/coas/labs").then((r) => setLabs(r.data)).catch(() => {});
  }, []);

  // Warn before leaving with unsaved processed work (images already in storage).
  useEffect(() => {
    const dirty = groups.some((g) => g.pages.some((p) => p.processed));
    const h = (e) => { if (dirty && !saving) { e.preventDefault(); e.returnValue = ""; } };
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [groups, saving]);

  const updateGroup = (gid, patch) =>
    setGroups((prev) => prev.map((g) => (g.id === gid ? { ...g, ...(typeof patch === "function" ? patch(g) : patch) } : g)));
  const updatePage = (gid, pid, patch) =>
    updateGroup(gid, (g) => ({ pages: g.pages.map((p) => (p.id === pid ? { ...p, ...patch } : p)) }));
  const srcOf = (g, srcId) => g.sources.find((s) => s.srcId === srcId);

  const addFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    setError("");
    if (files.length > 1) setHint(`Added ${files.length} files as ${files.length} separate certificates. If they're pages of one COA, tick them and press “Group selected”.`);
    for (const file of files) {
      const srcId = nextSrcId++;
      const pdf = isPdfFile(file);
      const source = { srcId, file, name: file.name, isPdf: pdf, pageCount: 1, status: pdf ? "inspecting" : "ok", error: "" };
      const group = makeGroup(source, [makePage(srcId, 1)], presetProduct);
      setGroups((prev) => [...prev, group]);
      if (pdf) {
        try {
          const { page_count } = await inspectFile(file);
          updateGroup(group.id, (g) => ({
            sources: g.sources.map((s) => (s.srcId === srcId ? { ...s, status: "ok", pageCount: page_count } : s)),
          }));
        } catch (err) {
          const message = apiError(err, "Could not read the PDF");
          updateGroup(group.id, (g) => ({
            sources: g.sources.map((s) => (s.srcId === srcId ? { ...s, status: "error", error: message } : s)),
          }));
        }
      }
    }
  };

  const removeGroup = (gid) => setGroups((prev) => prev.filter((g) => g.id !== gid));

  const removePage = (gid, pid) =>
    setGroups((prev) => prev.flatMap((g) => {
      if (g.id !== gid) return [g];
      const pages = g.pages.filter((p) => p.id !== pid);
      if (!pages.length) return [];
      const keep = new Set(pages.map((p) => p.srcId));
      const extractKept = pages.some((p) => p.id === g.extractPageId);
      return [{ ...g, pages, sources: g.sources.filter((s) => keep.has(s.srcId)),
        extractPageId: extractKept ? g.extractPageId : pages[0].id, ocrSucceeded: extractKept ? g.ocrSucceeded : null }];
    }));

  const togglePdfPage = (gid, srcId, n) =>
    updateGroup(gid, (g) => {
      const existing = g.pages.find((p) => p.srcId === srcId && p.pdfPage === n);
      if (existing) {
        if (g.pages.length === 1) return {};
        const pages = g.pages.filter((p) => p.id !== existing.id);
        const lost = g.extractPageId === existing.id;
        return { pages, extractPageId: lost ? pages[0].id : g.extractPageId, ocrSucceeded: lost ? null : g.ocrSucceeded };
      }
      const page = makePage(srcId, n);
      const pages = [...g.pages, page].sort((a, b) => (a.srcId === b.srcId ? a.pdfPage - b.pdfPage : 0));
      return { pages };
    });

  const setAllPdfPages = (gid, srcId, all) =>
    updateGroup(gid, (g) => {
      const src = srcOf(g, srcId);
      const others = g.pages.filter((p) => p.srcId !== srcId);
      const mine = all
        ? Array.from({ length: src.pageCount }, (_, i) => g.pages.find((p) => p.srcId === srcId && p.pdfPage === i + 1) || makePage(srcId, i + 1))
        : [g.pages.find((p) => p.srcId === srcId) || makePage(srcId, 1)];
      const pages = [...others, ...mine];
      const kept = pages.some((p) => p.id === g.extractPageId);
      return { pages, extractPageId: kept ? g.extractPageId : pages[0].id, ocrSucceeded: kept ? g.ocrSucceeded : null };
    });

  const groupSelected = () => {
    setHint("");
    setGroups((prev) => {
      const picked = prev.filter((g) => g.selected);
      if (picked.length < 2) return prev;
      const merged = { ...picked[0], selected: false, sources: picked.flatMap((g) => g.sources), pages: picked.flatMap((g) => g.pages), ocrSucceeded: null };
      merged.extractPageId = merged.pages[0]?.id ?? null;
      const firstIdx = prev.findIndex((g) => g.id === picked[0].id);
      const rest = prev.filter((g) => !g.selected);
      return [...rest.slice(0, firstIdx), merged, ...rest.slice(firstIdx)];
    });
  };

  const ungroup = (gid) =>
    setGroups((prev) => prev.flatMap((g) => {
      if (g.id !== gid || g.sources.length < 2) return [g];
      return g.sources.map((s) => ({
        ...makeGroup(s, g.pages.filter((p) => p.srcId === s.srcId), g.productId),
        lotBatch: g.lotBatch, analysisDate: g.analysisDate, lab: g.lab, purity: g.purity,
      }));
    }));

  const movePage = (gid, from, to) =>
    updateGroup(gid, (g) => {
      if (to < 0 || to >= g.pages.length) return {};
      const pages = [...g.pages];
      pages.splice(to, 0, pages.splice(from, 1)[0]);
      return { pages };
    });

  const processAll = async () => {
    setError("");
    setHint("");
    const plan = groupsRef.current
      .map((g) => {
        const todo = g.pages.filter((p) => p.status === "pending" || p.status === "error");
        // Extraction page first, so AI-filled fields land before the rest grind through.
        todo.sort((a, b) => (a.id === g.extractPageId ? -1 : b.id === g.extractPageId ? 1 : 0));
        return { g, todo };
      })
      .filter(({ todo }) => todo.length);
    const total = plan.reduce((n, { todo }) => n + todo.length, 0);
    if (!total) return;

    setProcessing(true);
    let done = 0;
    for (const { g, todo } of plan) {
      let owes = g.ocrSucceeded === null;
      for (const p of todo) {
        setProgress({ done, total, name: srcOf(g, p.srcId)?.name });
        updatePage(g.id, p.id, { status: "processing", error: "" });
        try {
          const wantExtract = owes && p.id === g.extractPageId;
          // STRICTLY sequential — one page per request, one request at a time.
          // Do NOT Promise.all: peak server memory is per request (pipeline.py).
          const data = await uploadPage({ file: srcOf(g, p.srcId).file, page: p.pdfPage, extract: wantExtract });
          updatePage(g.id, p.id, { status: "ready", processed: { raw_url: data.raw_url, watermarked_url: data.watermarked_url } });
          if (wantExtract) {
            owes = false;
            const ex = data.extracted || {};
            updateGroup(g.id, (cur) => {
              const guess = !cur.productId ? guessProduct(products, ex.product_name) : null;
              return {
                ocrSucceeded: data.ocr_succeeded,
                lotBatch: cur.lotBatch || ex.lot_batch || "",
                analysisDate: cur.analysisDate || ex.analysis_date || "",
                lab: cur.lab || ex.lab || "",
                purity: cur.purity || ex.purity || "",
                productId: cur.productId || guess?.id || "",
                extractedName: ex.product_name || "",
                auto: {
                  lot_batch: !cur.lotBatch && !!ex.lot_batch,
                  analysis_date: !cur.analysisDate && !!ex.analysis_date,
                  lab: !cur.lab && !!ex.lab,
                  purity: !cur.purity && !!ex.purity,
                  product: !!guess,
                },
              };
            });
          }
        } catch (err) {
          updatePage(g.id, p.id, { status: "error", error: apiError(err, "Failed to process this page") });
        }
        done += 1;
      }
    }
    setProgress(null);
    setProcessing(false);
  };

  const createProduct = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.post("/products", { product_name: newProduct.product_name, sku: newProduct.sku });
      setProducts((prev) => [...prev, data].sort((a, b) => a.product_name.localeCompare(b.product_name)));
      updateGroup(newProduct.groupId, { productId: data.id, auto: {} });
      setNewProduct(null);
      toast.success(`Product “${data.product_name}” created`);
    } catch (err) {
      setNewProduct({ ...newProduct, error: apiError(err) });
    }
  };

  const ready = groups.length > 0 && groups.every((g) => groupStatus(g) === "ready");
  const missingProduct = groups.filter((g) => !g.productId).length;
  const pendingPages = groups.reduce((n, g) => n + g.pages.filter((p) => p.status === "pending" || p.status === "error").length, 0);
  const selectedCount = groups.filter((g) => g.selected).length;
  const step = !groups.length ? 1 : !ready ? (processing ? 2 : 1) : 3;

  const doSave = async (overwrite) => {
    setError("");
    // Client-side duplicate guard (mirrored server-side in create_coas).
    const seen = new Set();
    for (const g of groups) {
      const lot = g.lotBatch.trim().toLowerCase();
      if (!lot) continue;
      const k = `${g.productId}|${lot}`;
      if (seen.has(k)) {
        setError(`Two certificates in this upload share product + lot “${g.lotBatch.trim()}”. Remove one before saving.`);
        return;
      }
      seen.add(k);
    }
    setSaving(true);
    try {
      const items = groups.map((g) => ({
        product_id: g.productId,
        lot_batch: g.lotBatch || null,
        analysis_date: g.analysisDate || null,
        lab: g.lab || null,
        purity: g.purity || null,
        hidden_from_public: !publish,
        pages: g.pages.map((p) => p.processed),
      }));
      const { data } = await api.post("/coas", { items, overwrite });
      toast.success(`${data.length} certificate${data.length === 1 ? "" : "s"} saved`);
      setGroups([]);
      navigate(data.length === 1 ? `/coas/${data[0].id}` : "/coas");
    } catch (err) {
      if (err?.response?.status === 409 && err.response.data?.detail?.conflicts) setConflicts(err.response.data.detail.conflicts);
      else setError(apiError(err));
    } finally {
      setSaving(false);
    }
  };

  const onDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    addFiles(e.dataTransfer.files);
  };

  return (
    <>
      <PageHead
        crumbs={[{ label: "Certificates", to: "/coas" }, { label: "Upload" }]}
        title="Upload certificates"
        sub="Drop lab reports in. They're watermarked automatically and OpenAI reads the lot, date, lab and purity for you."
      />

      <div className="stepper mb-24 anim-up" style={{ "--i": 1 }}>
        {["Add files", "Process with AI", "Review & save"].map((label, i) => (
          <span key={label} className="row" style={{ gap: 8 }}>
            {i > 0 && <span className="step-line" />}
            <span className={`step ${step === i + 1 ? "active" : step > i + 1 ? "done" : ""}`}>
              <span className="num">{step > i + 1 ? <Icon name="check" /> : i + 1}</span>
              <span className="lbl">{label}</span>
            </span>
          </span>
        ))}
      </div>

      <div className="upload-layout">
        <div className="stack">
          <div
            className={`dropzone ${dragOver ? "over" : ""} ${groups.length ? "compact" : ""} anim-up`}
            style={{ "--i": 2 }}
            onClick={() => fileInput.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={() => setDragOver(false)}
            onDrop={onDrop}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && fileInput.current?.click()}
          >
            <div className="dz-icon"><Icon name="upload" /></div>
            <div>
              <h3>{groups.length ? "Add more files" : "Drop COA files here"}</h3>
              <p>or click to browse · PDF, PNG, JPG, WEBP, TIFF · multi-page PDFs supported</p>
            </div>
            <input ref={fileInput} type="file" hidden multiple accept=".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff"
              onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }} />
          </div>

          <Alert type="info">{hint}</Alert>
          <Alert>{error}</Alert>

          {groups.length > 1 && (
            <div className="row between wrap">
              <span className="muted small">{groups.length} certificates · tick two or more to merge them into one multi-page COA</span>
              <button className="btn btn-outline btn-sm" disabled={selectedCount < 2 || processing} onClick={groupSelected}>
                <Icon name="group" /> Group selected{selectedCount ? ` (${selectedCount})` : ""}
              </button>
            </div>
          )}

          {groups.map((g, gi) => {
            const st = groupStatus(g);
            const cover = g.pages.find((p) => p.processed);
            const product = products.find((p) => p.id === g.productId);
            return (
              <article key={g.id} className={`group-card anim-up ${g.selected ? "selected" : ""} ${st === "error" ? "err" : ""}`} style={{ "--i": Math.min(gi, 6) }}>
                <header className="group-head">
                  {groups.length > 1 && (
                    <input type="checkbox" className="check" checked={g.selected} disabled={processing}
                      onChange={() => updateGroup(g.id, { selected: !g.selected })} aria-label="Select for grouping" style={{ width: 18, height: 18, accentColor: "#000" }} />
                  )}
                  <Icon name="file" size={18} />
                  <span className="title truncate grow">
                    {g.sources[0]?.name}{g.sources.length > 1 ? ` + ${g.sources.length - 1} more` : ""}
                  </span>
                  <span className={`badge ${STATUS[st].cls}`}>{st === "processing" && <span className="spinner" style={{ width: 11, height: 11 }} />}{STATUS[st].label}</span>
                  {g.sources.length > 1 && <button className="icon-btn" onClick={() => ungroup(g.id)} disabled={processing} data-tip="Ungroup" aria-label="Ungroup"><Icon name="ungroup" /></button>}
                  <button className="icon-btn" onClick={() => removeGroup(g.id)} disabled={processing} data-tip="Remove" aria-label="Remove"><Icon name="trash" /></button>
                </header>

                <div className="group-body">
                  <div className="group-pages">
                    <div className="group-preview" onClick={() => cover && setLightbox(g.pages.filter((p) => p.processed).map((p, i) => ({ src: p.processed.watermarked_url, label: `Page ${i + 1}` })))} style={{ cursor: cover ? "zoom-in" : "default" }}>
                      {cover ? (
                        <img src={cover.processed.watermarked_url} alt="Watermarked preview" />
                      ) : (
                        <div className="state">
                          <Icon name={st === "error" ? "alert" : "image"} />
                          {st === "inspecting" ? "Reading PDF…" : st === "processing" ? "Watermarking…" : "Preview appears after processing"}
                        </div>
                      )}
                      {st === "processing" && <div className="processing-veil"><span className="spinner" style={{ width: 28, height: 28 }} /></div>}
                    </div>
                    <div className="page-chips">
                      {g.pages.map((p, i) => (
                        <span key={p.id} className={`page-chip ${p.status} ${p.id === g.extractPageId ? "extract" : ""}`}
                          title={p.error || (p.id === g.extractPageId ? "AI reads this page" : srcOf(g, p.srcId)?.name)}>
                          {i + 1}{srcOf(g, p.srcId)?.isPdf ? <span className="xs" style={{ opacity: 0.6 }}>·p{p.pdfPage}</span> : null}
                          {g.pages.length > 1 && !processing && (
                            <>
                              <button onClick={() => movePage(g.id, i, i - 1)} aria-label="Move earlier" disabled={i === 0}><Icon name="chev-left" /></button>
                              <button onClick={() => removePage(g.id, p.id)} aria-label="Remove page"><Icon name="x" /></button>
                            </>
                          )}
                        </span>
                      ))}
                    </div>
                    {g.pages.some((p) => p.error) && <p className="xs" style={{ color: "var(--error)", margin: 0 }}>{g.pages.find((p) => p.error).error}</p>}
                  </div>

                  <div className="stack">
                    {g.sources.filter((s) => s.isPdf && s.pageCount > 1).map((s) => (
                      <div key={s.srcId} className="field">
                        <div className="row between">
                          <span className="label">Pages to include {g.sources.length > 1 && <span className="muted">· {s.name}</span>}</span>
                          <span className="row" style={{ gap: 4 }}>
                            <button className="link-btn xs" onClick={() => setAllPdfPages(g.id, s.srcId, true)} disabled={processing}>All</button>
                            <span className="muted xs">/</span>
                            <button className="link-btn xs" onClick={() => setAllPdfPages(g.id, s.srcId, false)} disabled={processing}>First only</button>
                          </span>
                        </div>
                        <div className="pdf-pages">
                          {Array.from({ length: s.pageCount }, (_, i) => i + 1).map((n) => (
                            <button key={n} disabled={processing} className={g.pages.some((p) => p.srcId === s.srcId && p.pdfPage === n) ? "on" : ""}
                              onClick={() => togglePdfPage(g.id, s.srcId, n)}>{n}</button>
                          ))}
                        </div>
                      </div>
                    ))}
                    {g.sources.some((s) => s.status === "error") && <Alert>{g.sources.find((s) => s.error)?.error}</Alert>}

                    <div className="field">
                      <label>Product {g.auto.product && <span className="badge ai"><Icon name="sparkles" />AI matched</span>}</label>
                      <ProductPicker
                        products={products}
                        value={g.productId}
                        invalid={st === "ready" && !g.productId}
                        onChange={(v) => updateGroup(g.id, { productId: v, auto: { ...g.auto, product: false } })}
                        onCreate={(q) => setNewProduct({ groupId: g.id, product_name: q || g.extractedName || "", sku: "" })}
                      />
                      {!g.productId && g.extractedName && <span className="hint">AI read “{g.extractedName}” from the certificate.</span>}
                      {product && <span className="hint mono">SKU {product.sku}</span>}
                    </div>
                    <div className="form-grid">
                      <div className="field">
                        <label>Lot / batch {g.auto.lot_batch && <span className="badge ai"><Icon name="sparkles" />AI</span>}</label>
                        <input className={`input ${g.auto.lot_batch ? "is-auto" : ""}`} value={g.lotBatch} placeholder="e.g. PRS-2411-07"
                          onChange={(e) => updateGroup(g.id, { lotBatch: e.target.value, auto: { ...g.auto, lot_batch: false } })} />
                      </div>
                      <div className="field">
                        <label>Analysis date {g.auto.analysis_date && <span className="badge ai"><Icon name="sparkles" />AI</span>}</label>
                        <input type="date" className={`input ${g.auto.analysis_date ? "is-auto" : ""}`} value={g.analysisDate}
                          onChange={(e) => updateGroup(g.id, { analysisDate: e.target.value, auto: { ...g.auto, analysis_date: false } })} />
                      </div>
                      <div className="field">
                        <label>Laboratory {g.auto.lab && <span className="badge ai"><Icon name="sparkles" />AI</span>}</label>
                        <input className={`input ${g.auto.lab ? "is-auto" : ""}`} list={`labs-${g.id}`} value={g.lab} placeholder="Testing lab"
                          onChange={(e) => updateGroup(g.id, { lab: e.target.value, auto: { ...g.auto, lab: false } })} />
                        <datalist id={`labs-${g.id}`}>{labs.map((l) => <option key={l} value={l} />)}</datalist>
                      </div>
                      <div className="field">
                        <label>Purity {g.auto.purity && <span className="badge ai"><Icon name="sparkles" />AI</span>}</label>
                        <input className={`input ${g.auto.purity ? "is-auto" : ""}`} value={g.purity} placeholder="e.g. 99.41%"
                          onChange={(e) => updateGroup(g.id, { purity: e.target.value, auto: { ...g.auto, purity: false } })} />
                      </div>
                    </div>
                    {g.ocrSucceeded === false && st === "ready" && (
                      <p className="xs muted mb-0"><Icon name="info" size={13} style={{ display: "inline", verticalAlign: -2 }} /> AI couldn't read the fields from this certificate — please fill them in.</p>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>

        <aside className="upload-side">
          <section className="card card-pad anim-up" style={{ "--i": 3 }}>
            <h3>Summary</h3>
            <div className="summary-row"><span>Certificates</span><b>{groups.length}</b></div>
            <div className="summary-row"><span>Pages</span><b>{groups.reduce((n, g) => n + g.pages.length, 0)}</b></div>
            <div className="summary-row"><span>Still to process</span><b>{pendingPages}</b></div>
            <div className="summary-row"><span>Missing product</span><b style={{ color: missingProduct ? "var(--error)" : undefined }}>{missingProduct}</b></div>

            {progress && (
              <div className="stack sm mt-16">
                <div className="progress"><span style={{ width: `${Math.max(4, (progress.done / progress.total) * 100)}%` }} /></div>
                <span className="muted xs truncate">Page {progress.done + 1} of {progress.total} · {progress.name}</span>
              </div>
            )}

            <div className="mt-16">
              <Switch checked={publish} onChange={setPublish} label={<span className="small">Publish to website on save</span>} />
            </div>

            <div className="stack sm mt-16">
              {!ready ? (
                <button className="btn btn-primary btn-block" onClick={processAll}
                  disabled={processing || !pendingPages || groups.some((g) => groupStatus(g) === "inspecting")}>
                  {processing ? <span className="spinner" /> : <Icon name="sparkles" />}
                  {processing ? "Processing…" : groups.some((g) => g.pages.some((p) => p.status === "error")) ? "Retry failed pages" : "Process with AI"}
                </button>
              ) : (
                <button className="btn btn-accent btn-block btn-lg" onClick={() => doSave(false)} disabled={saving || missingProduct > 0}>
                  {saving ? <span className="spinner" /> : <Icon name="check" />} Save {groups.length} certificate{groups.length === 1 ? "" : "s"}
                </button>
              )}
              {ready && missingProduct > 0 && <p className="xs mb-0" style={{ color: "var(--error)" }}>Assign a product to every certificate to save.</p>}
            </div>
          </section>
          <section className="card card-pad mt-16 anim-up" style={{ "--i": 4 }}>
            <h4>How it works</h4>
            <ol className="steps-list small">
              <li>Each file becomes one certificate. Multi-page PDFs stay together.</li>
              <li>Every page gets the PRS watermark; the original is kept privately.</li>
              <li>OpenAI reads lot, date, lab and purity from the first page — check them.</li>
              <li>Save to publish. Each certificate gets a QR code for labels.</li>
            </ol>
          </section>
        </aside>
      </div>

      {lightbox && <Lightbox images={lightbox} onClose={() => setLightbox(null)} />}

      {newProduct && (
        <Modal title="New product" subtitle="Use the exact WooCommerce SKU so the website can show this COA." onClose={() => setNewProduct(null)}>
          <form onSubmit={createProduct}>
            <div className="modal-body stack">
              <Alert>{newProduct.error}</Alert>
              <div className="field"><label htmlFor="np-name">Product name</label>
                <input id="np-name" className="input" required value={newProduct.product_name} onChange={(e) => setNewProduct({ ...newProduct, product_name: e.target.value })} placeholder="BPC-157 (10mg)" /></div>
              <div className="field"><label htmlFor="np-sku">SKU</label>
                <input id="np-sku" className="input mono" required value={newProduct.sku} onChange={(e) => setNewProduct({ ...newProduct, sku: e.target.value })} placeholder="PRS-BPC157-10" /></div>
            </div>
            <div className="modal-foot">
              <button type="button" className="btn btn-outline" onClick={() => setNewProduct(null)}>Cancel</button>
              <button className="btn btn-primary">Create &amp; assign</button>
            </div>
          </form>
        </Modal>
      )}

      {conflicts && (
        <Modal title="Replace existing certificates?" onClose={() => setConflicts(null)}>
          <div className="modal-body stack">
            <p className="muted mb-0">These product + lot combinations already have a certificate. Replacing deletes the old one (and its images). Printed QR codes keep working and will show the new certificate.</p>
            <div className="stack sm">
              {conflicts.map((c, i) => (
                <div key={i} className="row between card" style={{ padding: "10px 14px" }}>
                  <span className="strong">{c.product_name}</span><span className="badge">Lot {c.lot_batch}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="modal-foot">
            <button className="btn btn-outline" onClick={() => setConflicts(null)}>Go back</button>
            <button className="btn btn-danger" disabled={saving} onClick={() => { setConflicts(null); doSave(true); }}>
              {saving && <span className="spinner" />} Replace {conflicts.length}
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
