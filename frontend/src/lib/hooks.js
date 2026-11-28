import { useEffect, useRef, useState } from "react";

export function useDebounced(value, ms = 250) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

/** Adds `.is-in` to `.reveal` children as they scroll into view (Elementor-style entrance). */
export function useReveal(deps = []) {
  const ref = useRef(null);
  useEffect(() => {
    const root = ref.current;
    if (!root) return undefined;
    const els = root.querySelectorAll(".reveal:not(.is-in)");
    if (!("IntersectionObserver" in window)) {
      els.forEach((el) => el.classList.add("is-in"));
      return undefined;
    }
    const io = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting) {
            e.target.classList.add("is-in");
            io.unobserve(e.target);
          }
        });
      },
      { rootMargin: "0px 0px -40px 0px", threshold: 0.05 }
    );
    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return ref;
}

export function useDocumentTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} · PRS COA Database` : "PRS COA Database";
  }, [title]);
}

/** Fetch a protected image (needs the bearer token) as an object URL. */
export function useBlobUrl(fetcher, deps) {
  const [url, setUrl] = useState(null);
  const [error, setError] = useState(null);
  useEffect(() => {
    let alive = true;
    let current = null;
    setError(null);
    fetcher()
      .then((blob) => {
        if (!alive || !blob) return;
        current = URL.createObjectURL(blob);
        setUrl(current);
      })
      .catch((e) => alive && setError(e));
    return () => {
      alive = false;
      if (current) URL.revokeObjectURL(current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return [url, error];
}
