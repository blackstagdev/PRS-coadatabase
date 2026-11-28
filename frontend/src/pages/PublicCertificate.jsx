import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import Icon from "../components/Icon.jsx";
import Lightbox from "../components/Lightbox.jsx";
import PublicShell from "../components/PublicShell.jsx";
import { fmtDate } from "../lib/format.js";

// Plain fetch on purpose — never the authenticated axios client (see main.jsx).
export default function PublicCertificate() {
  const { code } = useParams();
  const [state, setState] = useState({ loading: true });
  const [lightbox, setLightbox] = useState(null);

  useEffect(() => {
    let alive = true;
    setState({ loading: true });
    fetch(`/api/certificate/v1/${encodeURIComponent(code)}`)
      .then(async (r) => {
        if (r.status === 429) throw new Error("rate");
        if (!r.ok) throw new Error("http");
        return r.json();
      })
      .then((data) => alive && setState({ loading: false, data }))
      .catch((e) => alive && setState({ loading: false, error: e.message }));
    return () => { alive = false; };
  }, [code]);

  const { loading, data, error } = state;
  const cert = data?.certificate;

  return (
    <PublicShell title={cert ? `${cert.product_name} COA` : "Certificate of Analysis"}>
      <section className="pub-hero prs-pattern">
        <div className="in">
          <span className="eyebrow anim-up">Certificate of Analysis</span>
          <h1 className="anim-up" style={{ "--i": 1 }}>{cert ? cert.product_name : loading ? "Verifying…" : "Certificate lookup"}</h1>
          {data?.code && <p className="anim-up" style={{ "--i": 2 }}>Certificate code <span className="code-chip" style={{ background: "#fff", color: "#000", marginLeft: 6 }}>{data.code}</span></p>}
        </div>
      </section>

      <main className="pub-main">
        {loading && (
          <div className="cert-layout">
            <div className="skeleton" style={{ aspectRatio: "0.77", borderRadius: 16 }} />
            <div className="stack"><div className="skeleton" style={{ height: 56 }} /><div className="skeleton" style={{ height: 260 }} /></div>
          </div>
        )}

        {!loading && (error || data?.status !== "ok") && (
          <div className="cert-state anim-up">
            <div className="ic"><Icon name={data?.status === "unavailable" ? "eye-off" : "search"} /></div>
            <h2>
              {error === "rate" ? "Too many requests" : data?.status === "unavailable" ? "Certificate not currently available" : error ? "Something went wrong" : "We don't recognise this code"}
            </h2>
            <p className="muted">
              {error === "rate" ? "Please wait a moment and try again."
                : data?.status === "unavailable"
                  ? `This certificate${data.lot_batch ? ` (lot ${data.lot_batch})` : ""} isn't published right now. Please contact Pure Research Supply support and quote the code above.`
                  : error ? "Please try again in a moment."
                    : "Check the code printed on your label and try again, or search by lot number."}
            </p>
            <Link to="/verify" className="btn btn-primary mt-16"><Icon name="search" /> Search certificates</Link>
          </div>
        )}

        {cert && (
          <div className="cert-layout">
            <div className="cert-pages">
              {cert.pages.map((p, i) => (
                <button key={p.position} className="cert-page anim-up" style={{ "--i": i, padding: 0 }}
                  onClick={() => setLightbox(i)} aria-label={`View page ${p.position} full screen`}>
                  <img src={p.image_url} alt={`${cert.product_name} certificate page ${p.position}`} loading={i ? "lazy" : "eager"} />
                </button>
              ))}
            </div>
            <aside className="cert-side">
              <div className="cert-verified anim-up">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
                  <path className="tick" d="m9 12 2 2 4-4" />
                </svg>
                <div>Verified certificate<div className="xs" style={{ fontWeight: 400, opacity: 0.85 }}>Issued by {cert.brand_name}</div></div>
              </div>
              <section className="card card-pad anim-up" style={{ "--i": 1 }}>
                <dl className="meta-list">
                  <div style={{ gridColumn: "1 / -1" }}><dt>Product</dt><dd>{cert.product_name}</dd></div>
                  <div><dt>Lot / batch</dt><dd>{cert.lot_batch || "—"}</dd></div>
                  <div><dt>Analysis date</dt><dd>{fmtDate(cert.analysis_date)}</dd></div>
                  <div><dt>Laboratory</dt><dd>{cert.lab || "—"}</dd></div>
                  <div><dt>Purity</dt><dd>{cert.purity || "—"}</dd></div>
                  {cert.sku && <div><dt>SKU</dt><dd className="mono small">{cert.sku}</dd></div>}
                  <div><dt>Pages</dt><dd>{cert.page_count}</dd></div>
                </dl>
              </section>
              <div className="row wrap anim-up" style={{ "--i": 2 }}>
                <button className="btn btn-primary" onClick={() => setLightbox(0)}><Icon name="zoom" /> View full size</button>
                <a className="btn btn-outline" href="https://pureresearchsupply.com"><Icon name="external" /> Shop</a>
              </div>
              <p className="muted xs anim-fade" style={{ "--i": 3 }}>
                Compare the code above with the one printed on your label. For laboratory research use only.
              </p>
            </aside>
          </div>
        )}
      </main>
      {lightbox !== null && cert && (
        <Lightbox images={cert.pages.map((p) => ({ src: p.image_url, label: `Page ${p.position}` }))} index={lightbox} onClose={() => setLightbox(null)} />
      )}
    </PublicShell>
  );
}
