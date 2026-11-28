export function fmtDate(value, opts = { year: "numeric", month: "short", day: "numeric" }) {
  if (!value) return "—";
  // Date-only strings (YYYY-MM-DD) must not shift by timezone.
  const d = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T00:00:00`) : new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleDateString(undefined, opts);
}

export function fmtRelative(value) {
  if (!value) return "—";
  const d = new Date(value);
  const s = Math.round((Date.now() - d.getTime()) / 1000);
  if (s < 60) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m}m ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h}h ago`;
  const days = Math.round(h / 24);
  if (days < 30) return `${days}d ago`;
  return fmtDate(value);
}

export function fmtCode(code) {
  if (!code) return "";
  return code.length === 8 ? `${code.slice(0, 4)}-${code.slice(4)}` : code;
}

export function initials(name = "") {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("") || "?";
}

export const ROLE_LABELS = { admin: "Admin", upload: "Upload Team", readonly: "Read-Only" };

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const ta = document.createElement("textarea");
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    ta.remove();
    return ok;
  }
}
