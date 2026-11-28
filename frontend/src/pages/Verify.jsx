import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import Icon from "../components/Icon.jsx";
import PublicShell from "../components/PublicShell.jsx";
import { fmtDate } from "../lib/format.js";
import { useReveal } from "../lib/hooks.js";

export default function Verify() {
  const [params, setParams] = useSearchParams();
  const initial = params.get("q") || "";
  const [q, setQ] = useState(initial);
  const [state, setState] = useState({ idle: !initial });
  const revealRef = useReveal([state]);

  const run = async (term) => {
    const t = term.trim();
    if (t.length < 3) {
      setState({ error: "Enter at least 3 characters." });
      return;
    }
    setParams({ q: t }, { replace: true });
    setState({ loading: true });
    try {
      const r = await fetch(`/api/certificate/v1/search?q=${encodeURIComponent(t)}`);
      if (r.status === 429) throw new Error("Too many searches — please wait a moment.");
      if (!r.ok) throw new Error("Search failed. Please try again.");
      const data = await r.json();
      // A single exact code match goes straight to the certificate.
      if (data.count === 1 && data.results[0].code.replace("-", "").toUpperCase() === t.replace(/[-\s]/g, "").toUpperCase()) {
        window.location.href = `/c/${data.results[0].code.replace("-", "")}`;
        return;
      }
      setState({ data });
    } catch (e) {
      setState({ error: e instanceof TypeError ? "We couldn't reach the server. Check your connection and try again." : e.message });
    }
  };

  useEffect(() => {
    if (initial) run(initial);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <PublicShell title="Verify a Certificate of Analysis">
      <section className="pub-hero prs-pattern">
        <div className="in">
          <span className="eyebrow anim-up">Third-party tested</span>
          <h1 className="anim-up" style={{ "--i": 1 }}>Verify your<br />certificate</h1>
          <p className="anim-up" style={{ "--i": 2 }}>
            Enter the certificate code from your label (e.g. ABCD-1234) or your lot number to view the independent lab report.
          </p>
          <form className="verify-box anim-up" style={{ "--i": 3 }} onSubmit={(e) => { e.preventDefault(); run(q); }}>
            <div className="input-icon">
              <Icon name="search" />
              <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Certificate code or lot number" aria-label="Certificate code or lot number" autoFocus />
            </div>
            <button className="btn btn-accent" disabled={state.loading}>{state.loading ? <span className="spinner" /> : null} Verify</button>
          </form>
        </div>
      </section>

      <main className="pub-main" ref={revealRef}>
        {state.error && <div className="alert error anim-fade"><Icon name="alert" />{state.error}</div>}

        {state.loading && (
          <div className="hit-list">{Array.from({ length: 3 }).map((_, i) => <div key={i} className="skeleton" style={{ height: 118, borderRadius: 16 }} />)}</div>
        )}

        {state.data && (
          state.data.count === 0 ? (
            <div className="cert-state anim-up">
              <div className="ic"><Icon name="search" /></div>
              <h2>No certificates found</h2>
              <p className="muted">Nothing matches “{state.data.query}”. Double-check the code or lot number on your label.</p>
            </div>
          ) : (
            <>
              <p className="muted mb-16">{state.data.count} certificate{state.data.count === 1 ? "" : "s"} found for “{state.data.query}”</p>
              <div className="hit-list">
                {state.data.results.map((h, i) => (
                  <Link key={h.code} to={`/c/${h.code.replace("-", "")}`} className="hit reveal" style={{ "--i": i }}>
                    {h.thumbnail_url ? <img src={h.thumbnail_url} alt="" loading="lazy" /> : <div className="ph" />}
                    <div className="grow">
                      <div className="name">{h.product_name}</div>
                      <div className="muted small">Lot {h.lot_batch || "—"} · {fmtDate(h.analysis_date)}</div>
                      <div className="muted xs truncate">{h.lab}</div>
                      <span className="badge dark mt-8" style={{ fontFamily: "var(--font-mono)" }}>{h.code}</span>
                    </div>
                    <Icon name="chev-right" size={18} />
                  </Link>
                ))}
              </div>
            </>
          )
        )}

        <div className="trust">
          <div className="t reveal"><Icon name="flask" /><h4>Independent labs</h4><p>Every batch is tested by a third-party laboratory before release.</p></div>
          <div className="t reveal" style={{ "--i": 1 }}><Icon name="shield" /><h4>Tamper-evident</h4><p>Certificates are watermarked and served directly from Pure Research Supply.</p></div>
          <div className="t reveal" style={{ "--i": 2 }}><Icon name="qr" /><h4>Scan your label</h4><p>The QR code on each vial opens its exact certificate — no searching needed.</p></div>
        </div>
      </main>
    </PublicShell>
  );
}
