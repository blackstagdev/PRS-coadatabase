import { Link } from "react-router-dom";
import Icon from "./Icon.jsx";

export function PageHead({ crumbs = [], title, sub, actions }) {
  return (
    <div className="page-head anim-up">
      <div>
        {crumbs.length > 0 && (
          <nav className="crumbs" aria-label="Breadcrumb">
            <Link to="/">Home</Link>
            {crumbs.map((c, i) => (
              <span key={i} className="row" style={{ gap: 8 }}>
                <span className="sep">/</span>
                {c.to ? <Link to={c.to}>{c.label}</Link> : <span className="current">{c.label}</span>}
              </span>
            ))}
          </nav>
        )}
        {title && <h1>{title}</h1>}
        {sub && <p className="sub">{sub}</p>}
      </div>
      {actions && <div className="actions">{actions}</div>}
    </div>
  );
}

export function EmptyState({ icon = "file", title, children, action }) {
  return (
    <div className="empty anim-fade">
      <div className="empty-icon"><Icon name={icon} /></div>
      <h3>{title}</h3>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

export function Pagination({ page, pageSize, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  if (total <= pageSize) return null;
  const win = [];
  const start = Math.max(1, Math.min(page - 2, pages - 4));
  for (let p = start; p <= Math.min(pages, start + 4); p += 1) win.push(p);
  const from = (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  return (
    <div className="pager">
      <span className="muted small">Showing {from}–{to} of {total} results</span>
      <div className="pager-pages">
        <button onClick={() => onPage(page - 1)} disabled={page <= 1} aria-label="Previous page"><Icon name="chev-left" /></button>
        {win.map((p) => (
          <button key={p} className={p === page ? "active" : ""} onClick={() => onPage(p)} aria-current={p === page ? "page" : undefined}>{p}</button>
        ))}
        <button onClick={() => onPage(page + 1)} disabled={page >= pages} aria-label="Next page"><Icon name="chev-right" /></button>
      </div>
    </div>
  );
}

export function Alert({ type = "error", children }) {
  if (!children) return null;
  const icon = { error: "alert", warn: "alert", success: "check-circle", info: "info" }[type];
  return (
    <div className={`alert ${type}`} role={type === "error" ? "alert" : "status"}>
      <Icon name={icon} />
      <div>{children}</div>
    </div>
  );
}

export function Switch({ checked, onChange, label, disabled }) {
  return (
    <label className="switch">
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      <span className="track" />
      {label && <span>{label}</span>}
    </label>
  );
}

export function Spinner() {
  return <span className="spinner" aria-label="Loading" />;
}
