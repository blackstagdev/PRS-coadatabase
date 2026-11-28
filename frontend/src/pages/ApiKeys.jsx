import { useEffect, useState } from "react";
import api, { apiError } from "../api/client.js";
import Icon from "../components/Icon.jsx";
import Modal, { ConfirmDialog } from "../components/Modal.jsx";
import { Alert, EmptyState, PageHead, Switch } from "../components/ui.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { copyText, fmtDate, fmtRelative } from "../lib/format.js";
import { useDocumentTitle } from "../lib/hooks.js";

const parseOrigins = (s) => s.split(/[\s,]+/).map((x) => x.trim()).filter(Boolean);

export default function ApiKeys() {
  const toast = useToast();
  const [keys, setKeys] = useState(null);
  const [form, setForm] = useState(null); // {id?, label, origins}
  const [formErr, setFormErr] = useState("");
  const [created, setCreated] = useState(null);
  const [del, setDel] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useDocumentTitle("API Keys");
  const apiUrl = `${window.location.origin}/api/public/v1`;

  const load = () => api.get("/integrations/keys").then((r) => setKeys(r.data)).catch((e) => setError(apiError(e)));
  useEffect(() => { load(); }, []);

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setFormErr("");
    try {
      const body = { label: form.label, allowed_origins: parseOrigins(form.origins) };
      if (form.id) {
        await api.patch(`/integrations/keys/${form.id}`, body);
        toast.success("Key updated");
      } else {
        const { data } = await api.post("/integrations/keys", body);
        setCreated(data);
      }
      setForm(null);
      load();
    } catch (ex) {
      setFormErr(apiError(ex));
    } finally {
      setBusy(false);
    }
  };

  const toggle = async (k, on) => {
    try {
      await api.patch(`/integrations/keys/${k.id}`, { is_active: on });
      toast.success(on ? "Key re-activated" : "Key revoked");
      load();
    } catch (ex) {
      toast.error(apiError(ex));
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await api.delete(`/integrations/keys/${del.id}`);
      setDel(null);
      load();
      toast.success("Key deleted");
    } catch (ex) {
      toast.error(apiError(ex));
    } finally {
      setBusy(false);
    }
  };

  const copy = async (text, what) => (await copyText(text)) && toast.success(`${what} copied`);

  return (
    <>
      <PageHead
        crumbs={[{ label: "API Keys" }]}
        title="Website connection"
        sub="Read-only keys for the PRS WooCommerce plugin (COA Manager). A key can only read published certificates."
        actions={<button className="btn btn-accent" onClick={() => { setFormErr(""); setForm({ label: "pureresearchsupply.com", origins: "" }); }}><Icon name="plus" /> New API key</button>}
      />
      <Alert>{error}</Alert>

      <div className="settings-grid">
        <section className="card anim-up" style={{ "--i": 1 }}>
          <div className="card-head"><h3>Keys</h3></div>
          {keys && keys.length === 0 ? (
            <EmptyState icon="key" title="No API keys yet" action={<button className="btn btn-primary" onClick={() => setForm({ label: "pureresearchsupply.com", origins: "" })}>Create a key</button>}>
              Create one key per website and paste it into the plugin's settings.
            </EmptyState>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>Label</th><th>Key</th><th>Last used</th><th>Active</th><th /></tr></thead>
                <tbody>
                  {!keys && <tr><td colSpan={5}><div className="skeleton" style={{ height: 24 }} /></td></tr>}
                  {keys?.map((k) => (
                    <tr key={k.id}>
                      <td><div className="strong">{k.label}</div><div className="muted xs">Created {fmtDate(k.created_at)}{k.created_by_name ? ` by ${k.created_by_name}` : ""}</div>
                        {k.allowed_origins.length > 0 && <div className="muted xs">Origins: {k.allowed_origins.join(", ")}</div>}</td>
                      <td className="mono small nowrap">{k.key_prefix}…</td>
                      <td className="muted small nowrap">{k.last_used_at ? fmtRelative(k.last_used_at) : "Never"}</td>
                      <td><Switch checked={k.is_active} onChange={(on) => toggle(k, on)} /></td>
                      <td><div className="actions">
                        <button className="icon-btn" aria-label="Edit" data-tip="Edit" onClick={() => { setFormErr(""); setForm({ id: k.id, label: k.label, origins: k.allowed_origins.join(", ") }); }}><Icon name="edit" /></button>
                        <button className="icon-btn" aria-label="Delete" data-tip="Delete" onClick={() => setDel(k)}><Icon name="trash" /></button>
                      </div></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="card card-pad anim-up" style={{ "--i": 2 }}>
          <h3>Connect the WooCommerce plugin</h3>
          <ol className="steps-list mt-16">
            <li><span>In WordPress, open <b>Settings → COA Database</b>.</span></li>
            <li>
              <div className="grow">
                <span>Set <b>API URL</b> to:</span>
                <div className="row mt-8" style={{ gap: 6 }}>
                  <input className="input mono" readOnly value={apiUrl} onFocus={(e) => e.target.select()} style={{ height: 38, fontSize: 13 }} aria-label="API URL" />
                  <button className="btn btn-primary btn-sm btn-icon" onClick={() => copy(apiUrl, "API URL")} aria-label="Copy API URL"><Icon name="copy" /></button>
                </div>
              </div>
            </li>
            <li><span>Paste a key from here into <b>API key</b> (or define <code>COA_STOREFRONT_API_KEY</code> in wp-config.php).</span></li>
            <li><span>Click <b>Test connection</b> — it should report “Pure Research Supply”.</span></li>
          </ol>
          <Alert type="info">Product SKUs in this app must match the WooCommerce SKUs exactly (case-insensitive).</Alert>
        </section>
      </div>

      {form && (
        <Modal title={form.id ? "Edit API key" : "New API key"} onClose={() => setForm(null)}>
          <form onSubmit={save}>
            <div className="modal-body stack">
              <Alert>{formErr}</Alert>
              <div className="field"><label htmlFor="k-label">Label</label>
                <input id="k-label" className="input" required value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} /></div>
              <div className="field"><label htmlFor="k-orig">Allowed browser origins <span className="muted">(optional)</span></label>
                <textarea id="k-orig" className="textarea" rows={2} value={form.origins} onChange={(e) => setForm({ ...form, origins: e.target.value })} placeholder="https://pureresearchsupply.com" />
                <span className="hint">Leave empty for the WooCommerce plugin — it calls the API server-side and sends no origin.</span></div>
            </div>
            <div className="modal-foot">
              <button type="button" className="btn btn-outline" onClick={() => setForm(null)}>Cancel</button>
              <button className="btn btn-primary" disabled={busy}>{busy && <span className="spinner" />} {form.id ? "Save" : "Create key"}</button>
            </div>
          </form>
        </Modal>
      )}

      {created && (
        <Modal title="Copy your API key now" subtitle="For security it's shown only once. Store it in the plugin settings." onClose={() => setCreated(null)}>
          <div className="modal-body stack">
            <div className="key-reveal">
              <span className="grow">{created.key}</span>
              <button className="icon-btn" onClick={() => copy(created.key, "API key")} aria-label="Copy key"><Icon name="copy" /></button>
            </div>
            <Alert type="warn">If you lose it, revoke this key and create a new one.</Alert>
          </div>
          <div className="modal-foot"><button className="btn btn-primary" onClick={() => setCreated(null)}>I've saved it</button></div>
        </Modal>
      )}
      {del && (
        <ConfirmDialog danger busy={busy} title={`Delete “${del.label}”?`} confirmLabel="Delete key"
          message="Any website using this key will immediately stop showing certificates." onConfirm={remove} onClose={() => setDel(null)} />
      )}
    </>
  );
}
