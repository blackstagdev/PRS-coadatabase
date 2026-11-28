import { useEffect, useState } from "react";
import api, { apiError } from "../api/client.js";
import Icon from "../components/Icon.jsx";
import Modal, { ConfirmDialog } from "../components/Modal.jsx";
import { Alert, PageHead, Switch } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { fmtDate, initials, ROLE_LABELS } from "../lib/format.js";
import { useDocumentTitle } from "../lib/hooks.js";

const ROLE_HELP = {
  admin: "Everything, including users, API keys, watermark and deletes.",
  upload: "Upload certificates, add products and hide/publish COAs.",
  readonly: "Browse certificates and products only.",
};

export default function Users() {
  const { user: me } = useAuth();
  const toast = useToast();
  const [users, setUsers] = useState(null);
  const [form, setForm] = useState(null);
  const [formErr, setFormErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [del, setDel] = useState(null);
  const [error, setError] = useState("");
  useDocumentTitle("Users");

  const load = () => api.get("/users").then((r) => setUsers(r.data)).catch((e) => setError(apiError(e)));
  useEffect(() => { load(); }, []);

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setFormErr("");
    try {
      if (form.id) {
        const body = { name: form.name, role: form.role };
        if (form.password) body.password = form.password;
        await api.patch(`/users/${form.id}`, body);
        toast.success("User updated");
      } else {
        await api.post("/users", { name: form.name, email: form.email, password: form.password, role: form.role });
        toast.success("User created — share the temporary password securely");
      }
      setForm(null);
      load();
    } catch (ex) {
      setFormErr(apiError(ex));
    } finally {
      setBusy(false);
    }
  };

  const setActive = async (u, on) => {
    try {
      await api.patch(`/users/${u.id}`, { is_active: on });
      load();
    } catch (ex) {
      toast.error(apiError(ex));
    }
  };

  const remove = async () => {
    setBusy(true);
    try {
      await api.delete(`/users/${del.id}`);
      setDel(null);
      load();
      toast.success("User deleted");
    } catch (ex) {
      toast.error(apiError(ex));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHead
        crumbs={[{ label: "Users" }]}
        title="Team"
        sub="Who can sign in to the COA database."
        actions={<button className="btn btn-accent" onClick={() => { setFormErr(""); setForm({ name: "", email: "", password: "", role: "upload" }); }}><Icon name="plus" /> Add user</button>}
      />
      <Alert>{error}</Alert>
      <div className="card anim-up" style={{ "--i": 1 }}>
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Name</th><th>Role</th><th>Added</th><th>Active</th><th /></tr></thead>
            <tbody>
              {!users && Array.from({ length: 3 }).map((_, i) => <tr key={i}><td colSpan={5}><div className="skeleton" style={{ height: 28 }} /></td></tr>)}
              {users?.map((u) => (
                <tr key={u.id} style={{ opacity: u.is_active ? 1 : 0.55 }}>
                  <td>
                    <div className="row">
                      <div className="avatar" style={{ width: 36, height: 36, borderRadius: "50%", background: "#000", color: "#fff", display: "grid", placeItems: "center", fontFamily: "var(--font-title)", fontSize: 13, flex: "none" }}>{initials(u.name)}</div>
                      <div><div className="strong">{u.name}{u.id === me.id && <span className="badge info" style={{ marginLeft: 8 }}>You</span>}</div><div className="muted small">{u.email}</div></div>
                    </div>
                  </td>
                  <td><span className={`badge ${u.role === "admin" ? "dark" : u.role === "upload" ? "info" : ""}`}>{ROLE_LABELS[u.role]}</span></td>
                  <td className="muted small nowrap">{fmtDate(u.created_at)}{u.created_by_name ? ` · ${u.created_by_name}` : ""}</td>
                  <td><Switch checked={u.is_active} disabled={u.id === me.id} onChange={(on) => setActive(u, on)} /></td>
                  <td><div className="actions">
                    <button className="icon-btn" aria-label="Edit" data-tip="Edit" onClick={() => { setFormErr(""); setForm({ ...u, password: "" }); }}><Icon name="edit" /></button>
                    {u.id !== me.id && <button className="icon-btn" aria-label="Delete" data-tip="Delete" onClick={() => setDel(u)}><Icon name="trash" /></button>}
                  </div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {form && (
        <Modal title={form.id ? `Edit ${form.name}` : "Add user"} onClose={() => setForm(null)}>
          <form onSubmit={save}>
            <div className="modal-body stack">
              <Alert>{formErr}</Alert>
              <div className="field"><label htmlFor="u-name">Full name</label>
                <input id="u-name" className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
              {!form.id && (
                <div className="field"><label htmlFor="u-email">Email</label>
                  <input id="u-email" className="input" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
              )}
              <div className="field"><label htmlFor="u-pw">{form.id ? "Reset password" : "Temporary password"} {form.id && <span className="muted">(optional)</span>}</label>
                <input id="u-pw" className="input" type="text" minLength={8} required={!form.id} autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="At least 8 characters" /></div>
              <div className="field">
                <span className="label">Role</span>
                <div className="stack sm">
                  {Object.keys(ROLE_LABELS).map((r) => (
                    <label key={r} className="card" style={{ padding: "12px 14px", display: "flex", gap: 12, cursor: "pointer", borderColor: form.role === r ? "#000" : undefined, boxShadow: form.role === r ? "0 0 0 1px #000" : undefined }}>
                      <input type="radio" name="role" checked={form.role === r} onChange={() => setForm({ ...form, role: r })} style={{ accentColor: "#000" }} />
                      <span><span className="strong">{ROLE_LABELS[r]}</span><br /><span className="muted small">{ROLE_HELP[r]}</span></span>
                    </label>
                  ))}
                </div>
              </div>
            </div>
            <div className="modal-foot">
              <button type="button" className="btn btn-outline" onClick={() => setForm(null)}>Cancel</button>
              <button className="btn btn-primary" disabled={busy}>{busy && <span className="spinner" />} {form.id ? "Save" : "Create user"}</button>
            </div>
          </form>
        </Modal>
      )}
      {del && <ConfirmDialog danger busy={busy} title={`Delete ${del.name}?`} confirmLabel="Delete user"
        message="They will no longer be able to sign in. Certificates they uploaded are kept." onConfirm={remove} onClose={() => setDel(null)} />}
    </>
  );
}
