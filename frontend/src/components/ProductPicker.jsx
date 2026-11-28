import { useEffect, useMemo, useRef, useState } from "react";
import Icon from "./Icon.jsx";

/**
 * Searchable product combobox. `onCreate(query)` (optional) adds a
 * "+ Create product" row that hands the typed text to the caller.
 */
export default function ProductPicker({ products, value, onChange, onCreate, placeholder = "Search products…", id, invalid }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [hi, setHi] = useState(0);
  const wrap = useRef(null);
  const selected = products.find((p) => p.id === value);

  useEffect(() => {
    const onDoc = (e) => !wrap.current?.contains(e.target) && setOpen(false);
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  const matches = useMemo(() => {
    const s = q.trim().toLowerCase();
    const list = s
      ? products.filter((p) => p.product_name.toLowerCase().includes(s) || p.sku.toLowerCase().includes(s))
      : products;
    return list.slice(0, 60);
  }, [products, q]);

  const total = matches.length + (onCreate ? 1 : 0);
  const pick = (p) => {
    onChange(p.id);
    setQ("");
    setOpen(false);
  };
  const choose = (idx) => {
    if (idx < matches.length) pick(matches[idx]);
    else if (onCreate) {
      setOpen(false);
      onCreate(q.trim());
    }
  };

  const onKey = (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); setOpen(true); setHi((h) => Math.min(total - 1, h + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setHi((h) => Math.max(0, h - 1)); }
    else if (e.key === "Enter" && open) { e.preventDefault(); choose(hi); }
    else if (e.key === "Escape") setOpen(false);
  };

  return (
    <div className="combo" ref={wrap}>
      <div className="input-icon">
        <Icon name="search" />
        <input
          id={id}
          className="input"
          role="combobox"
          aria-expanded={open}
          aria-invalid={invalid || undefined}
          style={invalid ? { borderColor: "var(--error)" } : undefined}
          placeholder={selected ? `${selected.product_name} · ${selected.sku}` : placeholder}
          value={open ? q : selected ? `${selected.product_name} · ${selected.sku}` : q}
          onFocus={() => { setOpen(true); setHi(0); }}
          onChange={(e) => { setQ(e.target.value); setOpen(true); setHi(0); }}
          onKeyDown={onKey}
        />
        {selected && !open && (
          <button type="button" className="icon-btn clear" onClick={() => onChange("")} aria-label="Clear product">
            <Icon name="x" />
          </button>
        )}
      </div>
      {open && (
        <div className="combo-list" role="listbox">
          {matches.length === 0 && <div className="combo-empty">No products match “{q}”.</div>}
          {matches.map((p, i) => (
            <div
              key={p.id}
              role="option"
              aria-selected={p.id === value}
              className={`combo-opt ${i === hi ? "hi" : ""}`}
              onMouseEnter={() => setHi(i)}
              onMouseDown={(e) => { e.preventDefault(); pick(p); }}
            >
              <span className="truncate">{p.product_name}</span>
              <span className="sku">{p.sku}</span>
            </div>
          ))}
          {onCreate && (
            <div
              className={`combo-opt create ${hi === matches.length ? "hi" : ""}`}
              onMouseEnter={() => setHi(matches.length)}
              onMouseDown={(e) => { e.preventDefault(); choose(matches.length); }}
            >
              <span className="row" style={{ gap: 8 }}><Icon name="plus" size={16} /> Create product{q.trim() ? ` “${q.trim()}”` : ""}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
