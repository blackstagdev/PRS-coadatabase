import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { apiError } from "../api/client.js";
import Icon from "../components/Icon.jsx";
import { Alert } from "../components/ui.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useDocumentTitle } from "../lib/hooks.js";

export default function Login() {
  const { user, login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useDocumentTitle("Sign in");

  if (user) return <Navigate to="/" replace />;

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email, password);
      navigate("/");
    } catch (err) {
      setError(err?.response?.status === 401 ? "Incorrect email or password." : apiError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth">
      <section className="auth-art prs-pattern">
        <img className="logo anim-fade" src="/brand/logo-white.svg" alt="Pure Research Supply" />
        <div>
          <span className="eyebrow anim-up" style={{ color: "#9a9a9a", display: "block", marginBottom: 14 }}>
            Committed to quality. Dedicated to research.
          </span>
          <h1 className="anim-up" style={{ "--i": 1 }}>Certificate<br />of Analysis<br />Database</h1>
          <p className="anim-up" style={{ "--i": 2 }}>
            Upload third-party lab results, watermark them automatically and publish verified certificates to
            pureresearchsupply.com.
          </p>
        </div>
        <span className="ruo anim-fade" style={{ "--i": 3 }}>Research use only</span>
        <div className="doc-stack" aria-hidden="true">
          <div className="doc d1"><i className="h" /><i /><i style={{ width: "80%" }} /><i /><i style={{ width: "60%" }} /><i /><i style={{ width: "70%" }} /></div>
          <div className="doc d2"><i className="h" /><i /><i style={{ width: "70%" }} /><i /><i style={{ width: "85%" }} /><i /><i style={{ width: "50%" }} /></div>
        </div>
      </section>

      <section className="auth-form">
        <form className="inner stack anim-up" onSubmit={submit} style={{ "--i": 1 }}>
          <div>
            <span className="eyebrow">Staff access</span>
            <h2 className="mt-8">Welcome back</h2>
            <p className="muted">Sign in to manage Pure Research Supply certificates.</p>
          </div>
          <Alert>{error}</Alert>
          <div className="field">
            <label htmlFor="email">Email address</label>
            <input id="email" className="input" type="email" autoComplete="username" required autoFocus
              value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@pureresearchsupply.com" />
          </div>
          <div className="field">
            <label htmlFor="password">Password</label>
            <div className="input-icon">
              <Icon name="lock" />
              <input id="password" className="input" type={show ? "text" : "password"} autoComplete="current-password" required
                value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" />
              <button type="button" className="icon-btn clear" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide password" : "Show password"}>
                <Icon name={show ? "eye-off" : "eye"} />
              </button>
            </div>
          </div>
          <button className="btn btn-primary btn-lg btn-block" disabled={busy}>
            {busy ? <span className="spinner" /> : null} Sign in
          </button>
          <p className="muted small" style={{ textAlign: "center" }}>
            Looking for a certificate? <a href="/verify">Verify a COA</a>
          </p>
        </form>
      </section>
    </div>
  );
}
