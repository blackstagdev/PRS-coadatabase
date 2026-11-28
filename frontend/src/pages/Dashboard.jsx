import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api, { apiError } from "../api/client.js";
import Icon from "../components/Icon.jsx";
import { Alert, PageHead } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { fmtRelative } from "../lib/format.js";
import { useDocumentTitle } from "../lib/hooks.js";

function Stat({ icon, value, label, dark, i, to }) {
  const body = (
    <>
      <div className="ico"><Icon name={icon} /></div>
      <div className="val">{value ?? <span className="skeleton" style={{ display: "inline-block", width: 60, height: 30 }} />}</div>
      <div className="lbl">{label}</div>
    </>
  );
  const cls = `stat anim-up ${dark ? "dark prs-pattern" : ""}`;
  return to ? (
    <Link to={to} className={cls} style={{ "--i": i, color: "inherit" }}>{body}</Link>
  ) : (
    <div className={cls} style={{ "--i": i }}>{body}</div>
  );
}

export default function Dashboard() {
  const { user, isWriter } = useAuth();
  const [s, setS] = useState(null);
  const [error, setError] = useState("");
  useDocumentTitle("Dashboard");

  useEffect(() => {
    api.get("/stats").then((r) => setS(r.data)).catch((e) => setError(apiError(e)));
  }, []);

  const max = Math.max(1, ...(s?.monthly || []).map((m) => m.count));
  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";

  return (
    <>
      <PageHead
        title={`${greet}, ${user.name.split(" ")[0]}`}
        sub="Here's what's happening with Pure Research Supply certificates."
        actions={isWriter && (
          <Link to="/upload" className="btn btn-accent"><Icon name="upload" /> Upload COA</Link>
        )}
      />
      <Alert>{error}</Alert>

      <div className="stats">
        <Stat i={0} dark icon="files" value={s?.total_coas} label="Total certificates" to="/coas" />
        <Stat i={1} icon="globe" value={s?.published_coas} label="Published on site" to="/coas?hidden=false" />
        <Stat i={2} icon="eye-off" value={s?.hidden_coas} label="Hidden from public" to="/coas?hidden=true" />
        <Stat i={3} icon="box" value={s?.total_products} label={`Products · ${s?.products_without_coa ?? "–"} without COA`} to="/products" />
      </div>

      <div className="dash-grid">
        <section className="card anim-up" style={{ "--i": 4 }}>
          <div className="card-head">
            <h3>Recent uploads</h3>
            <Link to="/coas" className="btn btn-ghost btn-sm">View all <Icon name="arrow-right" /></Link>
          </div>
          <div className="recent-list" style={{ padding: "8px 0" }}>
            {!s && Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="recent-item">
                <div className="ph skeleton" />
                <div className="grow"><div className="skeleton" style={{ height: 14, width: "50%" }} /><div className="skeleton mt-8" style={{ height: 12, width: "30%" }} /></div>
              </div>
            ))}
            {s && s.recent.length === 0 && (
              <div className="empty" style={{ padding: 32 }}>
                <p>No certificates yet.</p>
                {isWriter && <Link to="/upload" className="btn btn-primary btn-sm">Upload the first COA</Link>}
              </div>
            )}
            {s?.recent.map((c) => (
              <Link key={c.id} to={`/coas/${c.id}`} className="recent-item">
                {c.watermarked_url ? <img src={c.watermarked_url} alt="" loading="lazy" /> : <div className="ph" />}
                <div className="grow">
                  <div className="strong truncate">{c.product_name}</div>
                  <div className="muted small">{c.sku} · Lot {c.lot_batch || "—"}</div>
                </div>
                {c.hidden_from_public ? <span className="badge danger">Hidden</span> : <span className="badge success dot">Live</span>}
                <span className="muted xs nowrap" style={{ minWidth: 60, textAlign: "right" }}>{fmtRelative(c.created_at)}</span>
              </Link>
            ))}
          </div>
        </section>

        <div className="stack">
          <section className="card card-pad anim-up" style={{ "--i": 5 }}>
            <div className="row between mb-16">
              <h3 className="mb-0">Uploads per month</h3>
              <span className="badge">{s?.uploads_last_30_days ?? "–"} in 30 days</span>
            </div>
            <div className="bars">
              {(s?.monthly || Array.from({ length: 6 }, () => ({ month: "", count: 0 }))).map((m, i) => (
                <div key={i} className="bar">
                  <b>{m.count || ""}</b>
                  <span className="fill" style={{ height: `${(m.count / max) * 100}%` }} />
                  <small>{m.month ? new Date(`${m.month}-01T00:00:00`).toLocaleDateString(undefined, { month: "short" }) : ""}</small>
                </div>
              ))}
            </div>
          </section>

          <section className="card card-pad anim-up" style={{ "--i": 6 }}>
            <h3>Needs a certificate</h3>
            {!s ? (
              <div className="skeleton" style={{ height: 60 }} />
            ) : s.missing.length === 0 ? (
              <p className="muted mb-0">Every product has at least one COA. 🎉</p>
            ) : (
              <div className="stack sm">
                {s.missing.map((p) => (
                  <div key={p.id} className="row between">
                    <div className="grow"><div className="truncate strong small">{p.product_name}</div><div className="muted xs mono">{p.sku}</div></div>
                    {isWriter && <Link to={`/upload?product=${p.id}`} className="btn btn-outline btn-sm">Upload</Link>}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="quick anim-up" style={{ "--i": 7 }}>
            <Link to="/coas"><Icon name="search" />Find a certificate</Link>
            <Link to="/products"><Icon name="box" />Manage products</Link>
            <Link to="/settings"><Icon name="image" />Watermark</Link>
            <a href="/verify" target="_blank" rel="noreferrer"><Icon name="shield" />Public verify page</a>
          </section>
        </div>
      </div>
    </>
  );
}
