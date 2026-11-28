import { createContext, useCallback, useContext, useRef, useState } from "react";
import Icon from "../components/Icon.jsx";

const ToastContext = createContext(null);

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const idRef = useRef(0);

  const dismiss = useCallback((id) => setToasts((t) => t.filter((x) => x.id !== id)), []);

  const push = useCallback(
    (message, type = "success", ms = 4200) => {
      const id = ++idRef.current;
      setToasts((t) => [...t.slice(-3), { id, message, type }]);
      if (ms) setTimeout(() => dismiss(id), ms);
      return id;
    },
    [dismiss]
  );

  const api = useRef(null);
  api.current = {
    success: (m) => push(m, "success"),
    error: (m) => push(m, "error", 6500),
    info: (m) => push(m, "info"),
  };

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.type}`}>
            <Icon name={t.type === "error" ? "alert" : t.type === "info" ? "info" : "check-circle"} />
            <div className="grow">{t.message}</div>
            <button className="icon-btn" onClick={() => dismiss(t.id)} aria-label="Dismiss">
              <Icon name="x" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

/** const toast = useToast(); toast.success("Saved") */
export function useToast() {
  const ref = useContext(ToastContext);
  return {
    success: (m) => ref.current.success(m),
    error: (m) => ref.current.error(m),
    info: (m) => ref.current.info(m),
  };
}
