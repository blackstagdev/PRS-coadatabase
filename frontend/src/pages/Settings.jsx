import { useEffect, useRef, useState } from "react";
import api, { apiError } from "../api/client.js";
import Icon from "../components/Icon.jsx";
import { ConfirmDialog } from "../components/Modal.jsx";
import { Alert, PageHead } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { useDebounced, useDocumentTitle } from "../lib/hooks.js";

const POSITIONS = ["top-left", null, "top-right", null, "center", null, "bottom-left", null, "bottom-right"];

export default function Settings() {
  const { isAdmin } = useAuth();
  const toast = useToast();
  const fileRef = useRef(null);
  const [cfg, setCfg] = useState(null);
  const [look, setLook] = useState(null); // {opacity, position, scale}
  const [wmImg, setWmImg] = useState(null);
  const [preview, setPreview] = useState(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [resetOpen, setResetOpen] = useState(false);
  const [error, setError] = useState("");
  const [version, setVersion] = useState(0);
  const [check, setCheck] = useState(null);
  const [checking, setChecking] = useState(false);
  const [audit, setAudit] = useState(null);
  const [rewriting, setRewriting] = useState(false);
  useDocumentTitle("Watermark");

  useEffect(() => {
    api.get("/settings/watermark").then((r) => {
      setCfg(r.data);
      setLook({ opacity: r.data.opacity, position: r.data.position, scale: r.data.scale });
    }).catch((e) => setError(apiError(e)));
  }, []);

  // Current watermark file (served through the API: the bundled default has no public URL).
  useEffect(() => {
    let url;
    api.get("/settings/watermark/image", { responseType: "blob" })
      .then((r) => { url = URL.createObjectURL(r.data); setWmImg(url); })
      .catch(() => {});
    return () => url && URL.revokeObjectURL(url);
  }, [version]);

  const debouncedLook = useDebounced(look, 220);
  useEffect(() => {
    if (!debouncedLook) return undefined;
    let alive = true;
    let url;
    setPreviewBusy(true);
    api.post("/settings/watermark/preview", debouncedLook, { responseType: "blob" })
      .then((r) => { if (alive) { url = URL.createObjectURL(r.data); setPreview(url); } })
      .catch(() => {})
      .finally(() => alive && setPreviewBusy(false));
    return () => { alive = false; if (url) setTimeout(() => URL.revokeObjectURL(url), 2000); };
  }, [debouncedLook, version]);

  const dirty = cfg && look && (cfg.opacity !== look.opacity || cfg.position !== look.position || cfg.scale !== look.scale);

  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.put("/settings/watermark", look);
      setCfg(data);
      toast.success("Watermark settings saved — applies to new uploads");
    } catch (e) {
      toast.error(apiError(e));
    } finally {
      setSaving(false);
    }
  };

  const upload = async (file) => {
    if (!file) return;
    setUploading(true);
    try {
      const form = new FormData();
      form.append("file", file);
      const { data } = await api.post("/settings/watermark/file", form);
      setCfg(data);
      setVersion((v) => v + 1);
      toast.success("Watermark uploaded");
    } catch (e) {
      toast.error(apiError(e));
    } finally {
      setUploading(false);
    }
  };

  const reset = async () => {
    try {
      const { data } = await api.delete("/settings/watermark/file");
      setCfg(data);
      setVersion((v) => v + 1);
      toast.success("Reverted to the default watermark");
    } catch (e) {
      toast.error(apiError(e));
    } finally {
      setResetOpen(false);
    }
  };

  const loadAudit = () =>
    api.get("/settings/storage/url-audit").then((r) => setAudit(r.data)).catch(() => {});
  useEffect(() => { if (isAdmin) loadAudit(); }, [isAdmin]);

  const rewrite = async (fromBase) => {
    setRewriting(true);
    try {
      const { data } = await api.post("/settings/storage/rewrite-urls", { from_base: fromBase });
      toast.success(`${data.rewritten} image link${data.rewritten === 1 ? "" : "s"} updated`);
      loadAudit();
    } catch (e) {
      toast.error(apiError(e));
    } finally {
      setRewriting(false);
    }
  };

  const runCheck = async () => {
    setChecking(true);
    try {
      const { data } = await api.get("/settings/storage-check");
      setCheck(data);
    } catch (e) {
      toast.error(apiError(e));
    } finally {
      setChecking(false);
    }
  };

  return (
    <>
      <PageHead
        crumbs={[{ label: "Watermark" }]}
        title="Watermark"
        sub="Stamped on every certificate page when it's uploaded. Changes apply to new uploads; existing certificates keep their images."
        actions={isAdmin && (
          <button className="btn btn-accent" onClick={save} disabled={!dirty || saving}>
            {saving ? <span className="spinner" /> : <Icon name="check" />} Save changes
          </button>
        )}
      />
      <Alert>{error}</Alert>
      {!isAdmin && <Alert type="info">Only admins can change the watermark.</Alert>}

      {look && (
        <div className="settings-grid">
          <div className="stack">
            <section className="card card-pad">
              <h3>Watermark file</h3>
              <div className="wm-current">
                <div className="wm-img">{wmImg ? <img src={wmImg} alt="Current watermark" /> : <span className="spinner" />}</div>
                <div className="grow">
                  <div className="strong">{cfg.is_default ? "Default PRS watermark" : `Custom ${cfg.watermark_kind?.toUpperCase()}`}</div>
                  <div className="muted small">SVG or transparent PNG, up to 2 MB. Dark logos work best.</div>
                </div>
              </div>
              {isAdmin && (
                <div className="row wrap mt-16">
                  <button className="btn btn-primary" onClick={() => fileRef.current?.click()} disabled={uploading}>
                    {uploading ? <span className="spinner" /> : <Icon name="upload" />} Upload watermark
                  </button>
                  {!cfg.is_default && <button className="btn btn-outline" onClick={() => setResetOpen(true)}><Icon name="refresh" /> Use default</button>}
                  <input ref={fileRef} type="file" hidden accept=".svg,.png,image/svg+xml,image/png" onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
                </div>
              )}
            </section>

            {isAdmin && (
              <section className="card card-pad">
                <div className="row between mb-16">
                  <h3 className="mb-0">Storage (Cloudflare R2)</h3>
                  <button className="btn btn-outline btn-sm" onClick={runCheck} disabled={checking}>
                    {checking ? <span className="spinner" /> : <Icon name="activity" />} Test storage connection
                  </button>
                </div>
                {!check && <p className="muted small mb-0">Checks the R2 credentials, bucket access, and that files can be written and deleted.</p>}
                {check && (
                  <div className="stack sm">
                    {check.checks.map((c) => (
                      <div key={c.name} className="row" style={{ alignItems: "flex-start", gap: 10 }}>
                        <span className={`badge ${c.ok ? "success" : "danger"}`} style={{ flex: "none" }}>
                          <Icon name={c.ok ? "check" : "x"} />{c.name}
                        </span>
                        <span className="small" style={{ wordBreak: "break-word" }}>{c.detail}</span>
                      </div>
                    ))}
                    {check.ok && <Alert type="success">Storage is configured correctly.</Alert>}
                  </div>
                )}
              </section>
            )}

            {isAdmin && audit && (
              <section className="card card-pad">
                <h3>Image links</h3>
                <p className="muted small">
                  Saved certificates store full image addresses. If the public storage URL changed (or was missing when they
                  were saved), their images won't load — rewrite them to the current URL here.
                </p>
                <p className="small mb-16">Current: <code>{audit.current_base || "not set"}</code></p>
                {audit.stale.length === 0 ? (
                  <Alert type="success">All stored image links use the current URL.</Alert>
                ) : (
                  <div className="stack sm">
                    {audit.stale.map((s) => (
                      <div key={s.base} className="row between wrap" style={{ gap: 10 }}>
                        <div className="grow"><code className="small" style={{ wordBreak: "break-all" }}>{s.base}</code>
                          <div className="muted xs">{s.count} image link{s.count === 1 ? "" : "s"}</div></div>
                        <button className="btn btn-primary btn-sm" disabled={rewriting} onClick={() => rewrite(s.base)}>
                          {rewriting ? <span className="spinner" /> : <Icon name="refresh" />} Rewrite to current
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            )}

            <section className="card card-pad">
              <h3>Appearance</h3>
              <div className="stack">
                <div className="field">
                  <label htmlFor="op">Opacity</label>
                  <div className="slider-row">
                    <input id="op" className="range" type="range" min="0.05" max="0.8" step="0.01" disabled={!isAdmin}
                      value={look.opacity} onChange={(e) => setLook({ ...look, opacity: Number(e.target.value) })} />
                    <output>{Math.round(look.opacity * 100)}%</output>
                  </div>
                </div>
                <div className="field">
                  <label htmlFor="sc">Size</label>
                  <div className="slider-row">
                    <input id="sc" className="range" type="range" min="0.1" max="1" step="0.01" disabled={!isAdmin}
                      value={look.scale} onChange={(e) => setLook({ ...look, scale: Number(e.target.value) })} />
                    <output>{Math.round(look.scale * 100)}%</output>
                  </div>
                  <span className="hint">Watermark width as a share of the page width.</span>
                </div>
                <div className="field">
                  <span className="label">Position</span>
                  <div className="row wrap" style={{ alignItems: "flex-start", gap: 20 }}>
                    <div className="pos-grid" role="radiogroup" aria-label="Position">
                      {POSITIONS.map((p, i) => (
                        <button key={i} disabled={!p || !isAdmin} className={look.position === p ? "on" : ""} role="radio" aria-checked={look.position === p}
                          aria-label={p || undefined} onClick={() => p && setLook({ ...look, position: p })}><span /></button>
                      ))}
                    </div>
                    <button className={`btn ${look.position === "tile" ? "btn-primary" : "btn-outline"}`} disabled={!isAdmin}
                      onClick={() => setLook({ ...look, position: "tile" })}><Icon name="grid" /> Tile across page</button>
                  </div>
                </div>
              </div>
            </section>
          </div>

          <section className="card card-pad">
            <div className="row between mb-16">
              <h3 className="mb-0">Live preview</h3>
              {dirty ? <span className="badge warn">Unsaved</span> : <span className="badge success dot">Saved</span>}
            </div>
            <div className="preview-frame">
              {preview ? <img src={preview} alt="Watermark preview on a sample certificate" className={previewBusy ? "loading" : ""} /> : <span className="spinner" />}
            </div>
          </section>
        </div>
      )}
      {resetOpen && <ConfirmDialog title="Use the default watermark?" message="Your uploaded watermark file will be removed. New uploads use the bundled PRS mark." confirmLabel="Use default" onConfirm={reset} onClose={() => setResetOpen(false)} />}
    </>
  );
}
