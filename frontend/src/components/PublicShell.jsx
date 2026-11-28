import { useEffect } from "react";
import Icon from "./Icon.jsx";

const SITE = "https://pureresearchsupply.com";

/** Header + footer matching pureresearchsupply.com, for customer-facing pages. */
export default function PublicShell({ children, title }) {
  useEffect(() => {
    document.title = title ? `${title} · Pure Research Supply` : "Certificates of Analysis · Pure Research Supply";
  }, [title]);

  return (
    <div className="pub">
      <header className="pub-header">
        <div className="in">
          <a href={SITE} aria-label="Pure Research Supply home">
            <img src="/brand/logo-black.svg" alt="Pure Research Supply" />
          </a>
          <nav className="pub-nav">
            <a className="hide-sm" href={`${SITE}/product-category/research-peptides/`}>Catalog</a>
            <a className="hide-sm" href={`${SITE}/about-us/`}>About Us</a>
            <a href="/verify">Verify COA</a>
            <a className="btn btn-primary btn-sm" href={SITE} style={{ color: "#fff" }}>
              Shop <Icon name="arrow-right" />
            </a>
          </nav>
        </div>
      </header>
      {children}
      <footer className="pub-footer">
        <div className="in">
          <div>
            <img src="/brand/logo-white.svg" alt="Pure Research Supply" />
            <p style={{ maxWidth: 380, fontSize: 15 }}>
              Quality research compounds. Clear documentation. Secure packaging. Reliable shipping.
              For laboratory research only.
            </p>
          </div>
          <div>
            <h5>Explore</h5>
            <a href={`${SITE}/product-category/research-peptides/`}>View Catalog</a>
            <a href={`${SITE}/about-us/`}>About Us</a>
            <a href={`${SITE}/contact-us/`}>Contact Us</a>
            <a href="/verify">Verify a Certificate</a>
          </div>
          <div>
            <h5>Policies</h5>
            <a href={`${SITE}/privacy-policy/`}>Privacy Policy</a>
            <a href={`${SITE}/terms-and-conditions/`}>Terms and Conditions</a>
            <a href={`${SITE}/refund_returns/`}>Refund and Returns Policy</a>
          </div>
          <div className="ruo-block">
            <b>RESEARCH USE ONLY</b>
            Products sold by Pure Research Supply are intended exclusively for in vitro studies conducted outside a
            living organism. They are not FDA-approved for human or veterinary use and are not intended to diagnose,
            treat, cure, mitigate, or prevent any disease. Human or animal consumption is strictly prohibited.
          </div>
          <div className="copy">© {new Date().getFullYear()} Pure Research Supply.</div>
        </div>
      </footer>
    </div>
  );
}
