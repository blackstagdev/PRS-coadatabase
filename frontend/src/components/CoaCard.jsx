import { Link } from "react-router-dom";
import { fmtDate } from "../lib/format.js";
import Icon from "./Icon.jsx";

/** COA as a Pure Research Supply shop card: black patterned panel, big uppercase
 *  title, the certificate "vial" tilted at the right, red circular badge. */
export default function CoaCard({ coa, index = 0 }) {
  const badge = coa.hidden_from_public
    ? { top: "Hidden", bottom: "", cls: "dark" }
    : coa.purity
      ? { top: coa.purity.replace(/\s/g, ""), bottom: "Purity" }
      : coa.page_count > 1
        ? { top: String(coa.page_count), bottom: "Pages" }
        : null;

  return (
    <Link
      to={`/coas/${coa.id}`}
      className={`coa-card anim-up ${coa.hidden_from_public ? "is-hidden" : ""}`}
      style={{ "--i": Math.min(index, 12) }}
    >
      <div className="panel prs-pattern">
        {badge && (
          <span className={`sale-badge ${badge.cls || ""}`}>
            <span>{badge.top}{badge.bottom && <small>{badge.bottom}</small>}</span>
          </span>
        )}
        <img className="mini-logo" src="/brand/logo-white.svg" alt="" />
        <span className="fav">{coa.hidden_from_public ? <Icon name="eye-off" /> : <Icon name="shield" />}</span>
        <div className="ttl">{coa.product_name || "Unassigned"}</div>
        <div className="sub">{coa.lot_batch ? `LOT ${coa.lot_batch}` : "NO LOT"}</div>
        <span className="ruo">RESEARCH USE ONLY</span>
        <div className="doc">
          {coa.watermarked_url ? <img src={coa.watermarked_url} alt="" loading="lazy" /> : null}
        </div>
      </div>
      <div className="foot">
        <span className="name truncate">{coa.product_name}</span>
        <div className="meta">
          <span className="lot">{coa.sku}</span>
          <span>{fmtDate(coa.analysis_date)}</span>
        </div>
        <span className="muted small truncate">{coa.lab || "Lab not set"}</span>
      </div>
    </Link>
  );
}

export function CoaCardSkeleton() {
  return (
    <div className="coa-card skel">
      <div className="panel skeleton" style={{ borderRadius: 0 }} />
      <div className="foot">
        <div className="skeleton" style={{ height: 16, width: "70%" }} />
        <div className="skeleton" style={{ height: 12, width: "45%", marginTop: 6 }} />
      </div>
    </div>
  );
}
