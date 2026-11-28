import api from "../api/client.js";

export function isPdfFile(f) {
  return f.type === "application/pdf" || f.name.toLowerCase().endsWith(".pdf");
}

/** Ask the server how many pages a PDF has, so the UI can offer page selection. */
export async function inspectFile(file) {
  if (!isPdfFile(file)) return { is_pdf: false, page_count: 1 };
  const form = new FormData();
  form.append("file", file);
  const { data } = await api.post("/coas/inspect", form);
  return { is_pdf: !!data.is_pdf, page_count: data.page_count || 1 };
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * Render ONE page into a raw webp + a watermarked webp (both stored in R2).
 *
 * Deliberately one page per request, and callers MUST await these one at a
 * time — never Promise.all a set of pages. Peak server memory is per request
 * (see backend/app/pipeline.py). A 503 means the render slot is busy: we wait
 * Retry-After and try again a few times.
 *
 * Pass extract=false for every page after a COA's extraction-source page so a
 * COA costs exactly one OpenAI call regardless of page count.
 */
export async function uploadPage({ file, page = 1, extract = true }) {
  const form = new FormData();
  form.append("file", file);
  form.append("page", page);
  form.append("extract", extract ? "true" : "false");
  for (let attempt = 0; ; attempt += 1) {
    try {
      const { data } = await api.post("/coas/upload", form, { timeout: 180000 });
      return data;
    } catch (err) {
      if (err?.response?.status === 503 && attempt < 4) {
        const wait = Number(err.response.headers?.["retry-after"]) || 5;
        await sleep(wait * 1000);
        continue;
      }
      throw err;
    }
  }
}
