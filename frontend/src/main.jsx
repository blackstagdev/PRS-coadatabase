import React, { Suspense, lazy } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext.jsx";
import { ToastProvider } from "./context/ToastContext.jsx";
import PublicCertificate from "./pages/PublicCertificate.jsx";
import Verify from "./pages/Verify.jsx";
import "./styles/tokens.css";
import "./styles/base.css";
import "./styles/animations.css";
import "./styles/components.css";
import "./styles/layout.css";

// The admin app is split out so a customer who scanned a QR downloads only the viewer.
const App = lazy(() => import("./App.jsx"));

// /c/:code and /verify are mounted OUTSIDE AuthProvider on purpose: AuthProvider
// calls /auth/me whenever a token exists, and a stale token would 401 and redirect
// a customer holding the product to /login instead of showing the certificate.
ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <Routes>
          <Route path="/c/:code" element={<PublicCertificate />} />
          <Route path="/verify" element={<Verify />} />
          <Route
            path="*"
            element={
              <AuthProvider>
                <Suspense fallback={<div className="center-screen"><span className="spinner" /></div>}>
                  <App />
                </Suspense>
              </AuthProvider>
            }
          />
        </Routes>
      </ToastProvider>
    </BrowserRouter>
  </React.StrictMode>
);
