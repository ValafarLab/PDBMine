// Small helpers: building elements, talking to the API, formatting.

export function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") for (const [p, x] of Object.entries(v)) e.style.setProperty(p, x);
    else if (k === "value" || k === "checked" || k === "disabled" || k === "selected") e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat(3).filter(k => k != null && k !== false));
  return e;
}

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

export async function api(path, body, signal) {
  let r;
  try {
    r = await fetch("v2/api/" + path, body === undefined ? { signal } :
      { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body), signal });
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new ApiError("Could not reach the server.", 0);
  }
  if (r.ok) return r;
  let msg = "";
  try { msg = (await r.json()).error || ""; } catch { /* not ours */ }
  if (!msg) msg = `The server answered with an error (${r.status}).`;
  msg = msg[0].toUpperCase() + msg.slice(1);
  throw new ApiError(/[.!?]$/.test(msg) ? msg : msg + ".", r.status);
}
export const getJson = async (path, body, signal) => (await api(path, body, signal)).json();

let infoPromise;
export const info = () => (infoPromise ||= getJson("info").catch(e => { infoPromise = null; throw e; }));

// Saves the answer as a file. onprogress(received, total) runs as it arrives; total is 0 when the server does not say. Returns the size.
export async function download(response, fallback, onprogress) {
  const name = /filename="?([^";]+)/.exec(response.headers.get("content-disposition") || "")?.[1] || fallback;
  const total = response.headers.has("content-encoding") ? 0 : Number(response.headers.get("content-length")) || 0;
  const parts = [], reader = response.body.getReader();
  let got = 0, chunks = [], held = 0;
  onprogress?.(0, total);
  try {
    for (let r; !(r = await reader.read()).done;) {
      chunks.push(r.value);
      got += r.value.length;
      held += r.value.length;
      if (held > 16e6) { parts.push(new Blob(chunks)); chunks = []; held = 0; }     // the browser can keep a blob on disk
      onprogress?.(got, total);
    }
  } catch (e) {
    if (e.name === "AbortError") throw e;
    throw new ApiError("The connection was lost during the download.", 0);
  }
  if (total && got !== total) throw new ApiError("The connection was lost during the download.", 0);
  save(new Blob([...parts, ...chunks], { type: response.headers.get("content-type") || "" }), name);
  return got;
}
export function save(blob, name) {
  const a = h("a", { href: URL.createObjectURL(blob), download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}

export const say = text => { document.getElementById("status").textContent = text; };
const EN = new Intl.NumberFormat("en-US");   // made once: a long sequence formats thousands of numbers
export const num = n => EN.format(n);
// A file size, or "part of whole" in the whole's unit
export function bytes(n, total = 0) {
  const all = total || n, [unit, by] = all < 1e6 ? ["KB", 1e3] : ["MB", 1e6], f = x => all >= 1e6 && all < 1e7 ? (x / by).toFixed(1) : num(Math.round(x / by));
  return total ? `${f(n)} of ${f(total)} ${unit}` : `${f(n)} ${unit}`;
}
export const minus = s => String(s).replace("-", "−");
export const deg = v => v == null ? "–" : minus(Math.round(v));
export const plural = (n, one, many = one + "s") => `${num(n)} ${n === 1 ? one : many}`;

export const THREE = { A: "Ala", R: "Arg", N: "Asn", D: "Asp", B: "Asx", C: "Cys", E: "Glu", Q: "Gln", Z: "Glx", G: "Gly", H: "His",
  I: "Ile", L: "Leu", K: "Lys", M: "Met", F: "Phe", P: "Pro", S: "Ser", T: "Thr", W: "Trp", Y: "Tyr", V: "Val", U: "Sec", O: "Pyl" };
export const residueName = (aa, i) => `${THREE[aa] || aa} ${i + 1}`;

export const ANGLES = { phi: "φ", psi: "ψ", omega: "ω", chi1: "χ1", chi2: "χ2", chi3: "χ3", chi4: "χ4" };
export const SS = { H: "α helix", G: "3₁₀ helix", I: "π helix", E: "strand", B: "bridge", T: "turn", S: "bend",
  P: "PPII helix", "-": "none" };
export const GROUPS = [["helix", "Helix", "HGI"], ["strand", "Strand", "EB"], ["other", "Other", "TSP-"]];
export const groupOf = c => GROUPS.find(g => g[2].includes(c))?.[0] || "other";

const METHODS = { "X-RAY DIFFRACTION": "X-ray", "ELECTRON MICROSCOPY": "electron microscopy", "SOLUTION NMR": "solution NMR",
  "SOLID-STATE NMR": "solid-state NMR", "NEUTRON DIFFRACTION": "neutron diffraction", "ELECTRON CRYSTALLOGRAPHY": "electron crystallography",
  "FIBER DIFFRACTION": "fiber diffraction", "POWDER DIFFRACTION": "powder diffraction", "SOLUTION SCATTERING": "solution scattering",
  "EPR": "EPR", "FLUORESCENCE TRANSFER": "fluorescence transfer", "INFRARED SPECTROSCOPY": "infrared spectroscopy", "THEORETICAL MODEL": "theoretical model" };
export const methodName = m => (m || "").split(";").map(x => METHODS[x.trim()] || x.trim().toLowerCase()).join(" and ");
export const METHOD_ORDER = Object.keys(METHODS);

// Source files write organisms in any case
export const organism = o => !o ? "" : o !== o.toUpperCase() ? o : o.replace(/^[^(]+/, x => x[0] + x.slice(1).toLowerCase());

export function structureBar(ss, missing = 0, table = true) {
  const n = GROUPS.map(g => [...g[2]].reduce((t, c) => t + (ss[c] || 0), 0));
  const total = n.reduce((a, b) => a + b, 0);
  if (!total) return h("p", { class: "muted" }, "No secondary structure");
  const share = n.map(x => 100 * x / total);
  return h("div", {},
    h("div", { class: "ssbar", "aria-hidden": "true" }, GROUPS.map(([k], i) => h("i", { class: "bar-" + k, style: { width: share[i] + "%" } }))),
    h("div", { class: "key" }, GROUPS.map(([k, label], i) =>
      h("span", {}, h("i", { class: "ss " + k }), `${label} ${share[i] > 0 && share[i] < 1 ? "<1" : Math.round(share[i])}%`))),
    table ? structureTable(ss, missing) : null);
}
export const structureTable = (ss, missing = 0) => h("table", { class: "counts" }, h("caption", { class: "sr" }, "Secondary structure"), h("tbody", {},
      Object.entries(ss).sort((a, b) => b[1] - a[1]).map(([c, k]) =>
        h("tr", {}, h("td", { class: "mono" }, c), h("td", {}, SS[c] || c), h("td", { class: "mono right" }, num(k)))),
      missing ? h("tr", {}, h("td", {}), h("td", {}, "not assigned"), h("td", { class: "mono right" }, num(missing))) : null));

export function pager(offset, size, total, go) {
  if (!total) return null;
  const last = Math.min(offset + size, total);
  return h("span", { class: "pager" },
    h("span", { class: "mono" }, `${num(offset + 1)}–${num(last)} of ${num(total)}`),
    total > size ? [
      h("button", { class: "btn", disabled: offset === 0, "data-key": "page-prev", onclick: () => go(Math.max(0, offset - size)) }, "Previous"),
      h("button", { class: "btn", disabled: last >= total, "data-key": "page-next", onclick: () => go(offset + size) }, "Next")] : null);
}

// A button that shows and hides `panel`. Escape in either closes it. ontoggle(open) keeps the state when both are rebuilt.
export function disclosure(key, label, panel, open, ontoggle) {
  panel.id = "panel-" + key;
  const set = on => { panel.hidden = !on; button.setAttribute("aria-expanded", String(on)); };
  const button = h("button", { class: "toggle", "data-key": key, "aria-controls": panel.id, onclick: () => { set(panel.hidden); ontoggle?.(!panel.hidden); } }, label);
  for (const x of [button, panel]) x.addEventListener("keydown", e => {
    if (e.key !== "Escape" || panel.hidden) return;
    set(false); ontoggle?.(false); button.focus({ preventScroll: true });
  });
  set(open);
  return button;
}

// Rebuild part of the page without losing keyboard focus
export function replace(el, ...kids) {
  const key = el.contains(document.activeElement) ? document.activeElement.closest("[data-key]")?.dataset.key : null;
  el.replaceChildren(...kids.flat(3).filter(Boolean));
  if (key) {
    const next = el.querySelector(`[data-key="${CSS.escape(key)}"]`);
    if (next && !next.disabled) next.focus({ preventScroll: true });
    else { el.tabIndex = -1; el.focus({ preventScroll: true }); }
  }
}

export const problem = (message, retry) => h("div", { class: "problem", role: "alert" }, h("p", {}, message),
  retry ? h("button", { class: "btn", onclick: retry }, "Try again") : null);

// Says what is wrong with a field, or that nothing is
export function flag(input, box, message) {
  box.textContent = message || "";
  if (message) { input.setAttribute("aria-invalid", "true"); input.setAttribute("aria-describedby", box.id); }
  else { input.removeAttribute("aria-invalid"); input.removeAttribute("aria-describedby"); }
  return !!message;
}

export async function copyText(text, button) {
  button.dataset.label ||= button.textContent;       // a second click finds "Copied" there
  clearTimeout(button.back);
  try { await navigator.clipboard.writeText(text); button.textContent = "Copied"; say("Copied"); } catch { button.textContent = "Copy failed"; }
  button.back = setTimeout(() => { button.textContent = button.dataset.label; }, 2000);
}

export const link = (href, text) => h("a", { href, target: "_blank", rel: "noopener noreferrer" }, text);
export const copier = (text, label = "Copy", name) => { const b = h("button", { class: "btn", "aria-label": name, onclick: () => copyText(typeof text === "function" ? text() : text, b) }, label); return b; };
export const facts = list => h("dl", { class: "facts2" }, list.filter(r => r[1]).map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v))));
