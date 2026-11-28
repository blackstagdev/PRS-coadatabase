import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";
import api, { apiError } from "../api/client.js";
import { useAuth } from "../context/AuthContext.jsx";
import { useToast } from "../context/ToastContext.jsx";
import { initials, ROLE_LABELS } from "../lib/format.js";
import Icon from "./Icon.jsx";
import Modal from "./Modal.jsx";

const NAV = [
  { to: "/", label: "Dashboard", icon: "home", end: true },
  { to: "/coas", label: "Certificates", icon: "files" },
  { to: "/upload", label: "Upload COA", icon: "upload", roles: ["admin", "upload"] },
  { to: "/products", label: "Products", icon: "box" },
];
const ADMIN_NAV = [
  { to: "/settings", label: "Watermark", icon: "settings" },
  { to: "/api-keys", label: "API Keys", icon: "key", roles: ["admin"] },
  { to: "/users", label: "Users", icon: "users", roles: ["admin"] },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const toast = useToast();
  const location = useLocation();
  const [open, setOpen] = useState(false);
  const [pwOpen, setPwOpen] = useState(false);
  const [pw, setPw] = useState({ current_password: "", new_password: "", confirm: "" });
  const [pwErr, setPwErr] = useState("");
  const [pwBusy, setPwBusy] = useState(false);

  useEffect(() => setOpen(false), [location.pathname]);
  useEffect(() => {
    document.body.style.overflow = open ? "hidden" : "";
    return () => { document.body.style.overflow = ""; };
  }, [open]);

  const allowed = (item) => !item.roles || item.roles.includes(user.role);

  const changePassword = async (e) => {
    e.preventDefault();
    setPwErr("");
    if (pw.new_password !== pw.confirm) return setPwErr("New passwords don't match.");
    setPwBusy(true);
    try {
      await api.post("/auth/change-password", {
        current_password: pw.current_password,
        new_password: pw.new_password,
      });
      setPwOpen(false);
      setPw({ current_password: "", new_password: "", confirm: "" });
      toast.success("Password updated");
    } catch (err) {
      setPwErr(apiError(err));
    } finally {
      setPwBusy(false);
    }
  };

  const link = (item) => (
    <NavLink key={item.to} to={item.to} end={item.end}>
      <Icon name={item.icon} />
      {item.label}
    </NavLink>
  );

  return (
    <div className="shell">
      <a href="#main" className="skip-link">Skip to main content</a>
      <aside className={`sidebar ${open ? "open" : ""}`} aria-label="Main navigation">
        <Link to="/" className="brand">
          <img src="/brand/logo-white.svg" alt="Pure Research Supply" />
          <span className="tag">COA Database</span>
        </Link>
        <nav className="nav">
          {NAV.filter(allowed).map(link)}
          <div className="nav-label">Manage</div>
          {ADMIN_NAV.filter(allowed).map(link)}
        </nav>
        <div className="sidebar-foot">
          <div className="user-chip">
            <div className="avatar">{initials(user.name)}</div>
            <div className="who">
              <strong className="truncate">{user.name}</strong>
              <span>{ROLE_LABELS[user.role]}</span>
            </div>
            <button className="icon-btn" onClick={() => setPwOpen(true)} data-tip="Password" aria-label="Change password">
              <Icon name="lock" />
            </button>
            <button className="icon-btn" onClick={logout} data-tip="Sign out" aria-label="Sign out">
              <Icon name="logout" />
            </button>
          </div>
          <a className="public-link" href="/verify" target="_blank" rel="noreferrer">
            <Icon name="external" /> Public verify page
          </a>
        </div>
      </aside>
      <div className={`drawer-backdrop ${open ? "open" : ""}`} onClick={() => setOpen(false)} />

      <div className="main">
        <header className="topbar">
          <button className="icon-btn" onClick={() => setOpen(true)} aria-label="Open menu">
            <Icon name="menu" />
          </button>
          <Link to="/"><img src="/brand/logo-black.svg" alt="Pure Research Supply" /></Link>
          <div className="avatar-sm" style={{ width: 36 }} />
        </header>
        <main id="main" className="content" key={location.pathname}>
          <Outlet />
        </main>
        <footer className="app-foot">
          <span>© {new Date().getFullYear()} Pure Research Supply · COA Database</span>
          <span>For laboratory research use only.</span>
        </footer>
      </div>

      {pwOpen && (
        <Modal title="Change password" onClose={() => setPwOpen(false)}>
          <form onSubmit={changePassword}>
            <div className="modal-body stack">
              {pwErr && <div className="alert error"><Icon name="alert" />{pwErr}</div>}
              <div className="field">
                <label htmlFor="pw-cur">Current password</label>
                <input id="pw-cur" className="input" type="password" autoComplete="current-password" required
                  value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
              </div>
              <div className="field">
                <label htmlFor="pw-new">New password</label>
                <input id="pw-new" className="input" type="password" minLength={8} autoComplete="new-password" required
                  value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
                <span className="hint">At least 8 characters.</span>
              </div>
              <div className="field">
                <label htmlFor="pw-conf">Confirm new password</label>
                <input id="pw-conf" className="input" type="password" minLength={8} autoComplete="new-password" required
                  value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} />
              </div>
            </div>
            <div className="modal-foot">
              <button type="button" className="btn btn-outline" onClick={() => setPwOpen(false)}>Cancel</button>
              <button className="btn btn-primary" disabled={pwBusy}>
                {pwBusy && <span className="spinner" />} Update password
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
