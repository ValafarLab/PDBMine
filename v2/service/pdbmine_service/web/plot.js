// The angle plot. Three kinds of data: a density of matches, the same as 5 degree counts, or one point per residue.
import { h, minus, num } from "./ui.js";
import { levels, outline, sample, smooth } from "./kde.js";

const rgb = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
const HEAT = ["#FFE9D6", "#F5BDA6", "#E07A72", "#CC2E40", "#73000A", "#2B0004"].map(rgb);
const SHARES = [0.5, 0.8, 0.95], REGION = ["#CC2E40", "#E8968F", "#F8DDD2"];
const TICKS = [-180, -90, 0, 90, 180], INK = "#111111", SELECT = "#73000A";
const POINT = { helix: "#466A9F", strand: "#65780B", other: "#5C5C5C" };
export const MIN_SHAPE = 30, MAX_DOTS = 5000;

const heat = t => {
  const x = t * (HEAT.length - 1), i = Math.min(HEAT.length - 2, Math.floor(x));
  return `rgb(${HEAT[i].map((v, k) => Math.round(v + (HEAT[i + 1][k] - v) * (x - i)))})`;
};
// Shape as well as color tells helix (circle), strand (square) and other (open diamond) apart
function symbol(c, group, x, y, r) {
  c.beginPath();
  if (group === "helix") { c.arc(x, y, r, 0, 7); c.fill(); }
  else if (group === "strand") c.fillRect(x - r, y - r, 2 * r, 2 * r);
  else {
    c.moveTo(x, y - r * 1.2); c.lineTo(x + r * 1.2, y); c.lineTo(x, y + r * 1.2); c.lineTo(x - r * 1.2, y); c.closePath();
    c.strokeStyle = POINT.other; c.lineWidth = r / 2.5; c.stroke();
  }
}
const range = (i, bins) => `${minus(i * 360 / bins - 180)} to ${minus((i + 1) * 360 / bins - 180)}`;
const X = (v, size) => (v + 180) / 360 * size, Y = (v, size) => (180 - v) / 360 * size;

// Everything but the cursor, marker and selection. `u` is one screen pixel.
function paint(c, size, u, d, view) {
  c.fillStyle = "#fff";
  c.fillRect(0, 0, size, size);
  const guides = () => {
    c.fillStyle = "rgba(0,0,0,.18)";
    for (const t of [-90, 0, 90]) { c.fillRect(X(t, size), 0, u, size); c.fillRect(0, Y(t, size), size, u); }
  };
  if (view.kind === "counts" && d.counts) {
    const n = d.counts.length, b = size / n, top = Math.log(d.max || 1);
    d.counts.forEach((row, y) => row.forEach((k, x) => {
      if (!k) return;
      c.fillStyle = heat(d.max > 1 ? Math.log(k) / top : 1);
      c.fillRect(x * b, (n - 1 - y) * b, b, b);
    }));
    guides();
  } else if (view.kind === "density" && d.counts) {
    guides();
    if (view.shape) {
      const { z, at } = view.shape, img = c.getImageData(0, 0, size, size), fill = REGION.map(rgb);
      for (let py = 0; py < size; py++) for (let px = 0; px < size; px++) {
        const v = sample(z, (px + 0.5) / size * 360 - 180, 180 - (py + 0.5) / size * 360);
        const k = v >= at[0] ? 0 : v >= at[1] ? 1 : v >= at[2] ? 2 : -1;
        if (k >= 0) img.data.set(fill[k], (py * size + px) * 4);
      }
      c.putImageData(img, 0, 0);
      c.strokeStyle = INK; c.lineWidth = 1.5 * u; c.lineCap = "round";
      for (const v of at) {
        c.beginPath();
        for (const [x1, y1, x2, y2] of outline(z, v)) { c.moveTo(X(x1, size), Y(y1, size)); c.lineTo(X(x2, size), Y(y2, size)); }
        c.stroke();
      }
    }
    for (const [r, color] of view.dots ? [[2.5, "#fff"], [1.5, INK]] : []) {
      c.fillStyle = color;
      for (const [x, y] of d.points) { c.beginPath(); c.arc(X(x, size), Y(y, size), r * u, 0, 7); c.fill(); }
    }
  } else guides();
  if (view.kind === "residues") for (const g of ["other", "strand", "helix"]) {
    c.fillStyle = POINT[g];
    for (const p of d.residues) if (p.group === g) symbol(c, g, X(p.x, size), Y(p.y, size), 3 * u);
  }
}
const cased = (c, u, color, draw) => { for (const [w, s] of [[6, "#fff"], [2, color]]) { c.lineWidth = w * u; c.strokeStyle = s; c.beginPath(); draw(); c.stroke(); } };

// options: small (no axes, readout or keyboard), onselect(box or null), ondraft(box while it is drawn, then null)
export function anglePlot({ small = false, onselect, ondraft } = {}) {
  const canvas = h("canvas", small ? { "aria-hidden": "true" } : { tabindex: "0", role: "application", "aria-roledescription": "plot" });
  const read = h("p", { class: "readout mono" }), legend = h("div", { class: "legend mono" });
  const frame = h("div", { class: "frame" }, canvas), base = document.createElement("canvas");
  let xName, yName;
  const el = small ? h("div", { class: "plot small" }, frame) : h("div", { class: "plot" },
    h("div", { class: "yaxis mono" }, TICKS.map(t => h("span", { style: { top: (180 - t) / 3.6 + "%" } }, minus(t))), yName = h("b")),
    frame,
    h("div", { class: "xaxis mono" }, TICKS.map(t => h("span", { style: { left: (t + 180) / 3.6 + "%" } }, minus(t))), xName = h("b")),
    h("div", { class: "under" }, legend, read));
  let d = {}, names = ["x", "y"], text = "", css = 0, cap = 8, cursor = null, mark = null, box = null, draft = null, touchSelect = false;
  const view = { kind: "density", sigma: 9, shape: null, show: true, dots: false };

  function resize() {
    const next = small ? el.clientWidth - 2 : 72 * Math.max(3, Math.min(cap, Math.floor((el.clientWidth - 46) / 72)));
    if (!el.clientWidth || next === css) return;
    css = next;
    base.width = base.height = canvas.width = canvas.height = css * Math.max(1, Math.round(devicePixelRatio));
    canvas.style.width = canvas.style.height = css + "px";
    el.style.setProperty("--plot", css + "px");
    redraw();
  }
  function shape() {
    const n = d.with_angles || 0;
    view.dots = !!d.points && n <= MAX_DOTS && (view.show || n < MIN_SHAPE);
    view.shape = null;
    if (view.kind !== "density" || !d.fine_counts || n < MIN_SHAPE || !view.sigma) return;
    const z = smooth(d.fine_counts, view.sigma);
    view.shape = { z, at: levels(z, SHARES) };
  }
  // fade: true when the picture is of something else than before
  function redraw(fade) {
    if (!css) return;
    if (fade && !small && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      frame.querySelector(".old")?.remove();
      const old = h("canvas", { class: "old", width: canvas.width, height: canvas.height, "aria-hidden": "true" });
      old.getContext("2d").drawImage(base, 0, 0);
      old.style.width = old.style.height = css + "px";
      frame.append(old);
      old.getBoundingClientRect();
      old.addEventListener("transitionend", () => old.remove());
      setTimeout(() => old.remove(), 400);
      old.classList.add("gone");
    }
    paint(base.getContext("2d", { willReadFrequently: true }), base.width, base.width / css, d, view);
    over();
  }
  function over() {
    if (!css) return;
    const c = canvas.getContext("2d"), size = canvas.width, u = size / css, b = size / 72;
    c.drawImage(base, 0, 0);
    const s = draft ? draft.box : box;
    if (s) cased(c, u, SELECT, () => {
      const [x0, x1, y0, y1] = bins(s);
      for (const i of [-72, 0, 72]) for (const j of [-72, 0, 72]) c.rect((x0 + i) * b, (72 - y1 - j) * b, (x1 - x0) * b, (y1 - y0) * b);
    });
    if (cursor) {
      if (cursor.text) cased(c, u, INK, () => c.arc(X(cursor.x, size), Y(cursor.y, size), 6 * u, 0, 7));
      else cased(c, u, INK, () => c.rect(cursor.x * b, (71 - cursor.y) * b, b, b));
    }
    if (mark) cased(c, u, INK, () => c.arc(X(mark[0], size), Y(mark[1], size), 6 * u, 0, 7));
  }
  // A box is [x from, x to, y from, y to] in degrees; from > to crosses 180. As bins, "to" may pass 72.
  const bins = s => [0, 2].flatMap(i => { const a = (s[i] + 180) / 5, z = (s[i + 1] + 180) / 5; return [a, z > a ? z : z + 72]; });
  const toBox = (a, b) => [0, 1].flatMap(i => {
    let lo = Math.min(a[i], b[i]), hi = Math.max(a[i], b[i]) + 1;
    if (hi - lo >= 72) return [-180, 180];
    lo = (lo % 72 + 72) % 72; hi = hi - 1 - Math.min(a[i], b[i]) + lo + 1;
    return [lo * 5 - 180, (hi > 72 ? hi - 72 : hi) * 5 - 180];
  });

  let told = null;
  function describe() {
    if (ondraft && (draft?.box || null) !== told) ondraft(told = draft?.box || null);
    if (draft) read.textContent = extent(draft.box, names);
    else if (!cursor) read.textContent = "";
    else if (cursor.text) read.textContent = `${cursor.text}: ${names[0]} ${minus(cursor.x.toFixed(1))}, ${names[1]} ${minus(cursor.y.toFixed(1))}`;
    else read.textContent = `${names[0]} ${range(cursor.x, 72)}, ${names[1]} ${range(cursor.y, 72)}: ${num(d.counts[cursor.y][cursor.x])}`;
  }
  const move = c => { cursor = c; over(); describe(); };
  const place = e => { const r = canvas.getBoundingClientRect(); return [(e.clientX - r.left) / r.width, 1 - (e.clientY - r.top) / r.height]; };
  const cell = p => p.map(v => Math.floor(Math.max(-1, Math.min(1.999, v)) * 72));
  function under(e) {
    const p = place(e);
    if (p.some(v => v < 0 || v >= 1)) return null;
    if (d.counts) return { x: Math.floor(p[0] * 72), y: Math.floor(p[1] * 72) };
    let best = null, far = 100;
    for (const r of d.residues || []) {
      const k = (r.x - (p[0] * 360 - 180)) ** 2 + (r.y - (p[1] * 360 - 180)) ** 2;
      if (k < far) [best, far] = [r, k];
    }
    return best;
  }
  function select(next) { draft = null; box = next; over(); describe(); onselect(next); }

  if (!small) {
    let start = null;
    canvas.addEventListener("pointerdown", e => {
      move(under(e));
      if (!onselect || !d.counts || e.button || (e.pointerType === "touch" && !touchSelect)) return;
      start = { at: cell(place(e)), x: e.clientX, y: e.clientY };
      canvas.setPointerCapture(e.pointerId);
      e.preventDefault();
      canvas.focus({ preventScroll: true });
    });
    canvas.addEventListener("pointermove", e => {
      read.removeAttribute("aria-live");
      if (start && (draft || Math.hypot(e.clientX - start.x, e.clientY - start.y) >= 4)) {
        draft = { box: toBox(start.at, cell(place(e))) };
        cursor = null; over(); describe();
      } else move(under(e));
    });
    canvas.addEventListener("pointerup", () => { const done = draft && start; start = null; if (done) select(draft.box); });
    canvas.addEventListener("dblclick", () => { if (box) select(null); });
    canvas.addEventListener("pointercancel", () => { start = null; draft = null; over(); describe(); });
    canvas.addEventListener("pointerleave", e => { if (e.pointerType === "mouse" && !start) move(null); });
    canvas.addEventListener("blur", () => { if (!start) { draft = null; move(null); } });
    canvas.addEventListener("keydown", e => {
      const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
      if (e.key === "Escape") {
        if (draft) { draft = null; over(); describe(); } else if (box) select(null); else move(null);
      } else if (e.key === "Enter" && onselect && d.counts && cursor) {
        if (draft) select(draft.box);
        else { draft = { from: [cursor.x, cursor.y], to: [cursor.x, cursor.y] }; draft.box = toBox(draft.from, draft.to); over(); describe(); }
      } else if (step) {
        read.setAttribute("aria-live", "polite");
        const k = e.shiftKey ? 6 : 1;
        if (draft?.to) {
          draft.to = draft.to.map((v, i) => Math.max(draft.from[i] - 71, Math.min(draft.from[i] + 71, v + step[i] * k)));
          draft.box = toBox(draft.from, draft.to); over(); describe();
        } else if (d.counts) move(cursor ? { x: (cursor.x + step[0] * k + 72) % 72, y: (cursor.y + step[1] * k + 72) % 72 } : peak());
        else if (d.residues?.length) move(d.residues[((cursor ? d.residues.indexOf(cursor) + (step[0] || step[1]) : 0) + d.residues.length) % d.residues.length]);
      } else return;
      e.preventDefault();
    });
  }
  function peak() {
    for (let y = 0; y < 72; y++) { const x = d.counts[y].indexOf(d.max); if (x >= 0) return { x, y }; }
    return { x: 0, y: 0 };
  }
  function label() {
    if (small) return;
    const p = d.counts && d.max ? peak() : null;
    canvas.setAttribute("aria-label", text + (p && view.kind === "density" && !view.shape ? ", matches only" : p ? `, ${view.kind} view, densest at ${names[0]} ${range(p.x, 72)}, ${names[1]} ${range(p.y, 72)}` : ""));
    const swatch = (k, t) => h("span", {}, h("i", { class: "swatch " + k }), t);
    legend.replaceChildren(...!d.max ? [] : view.kind === "counts" ? [h("span", {}, "1"), h("i", { class: "scale" }), h("span", {}, `${num(d.max)} per 5° bin`)] :
      [...view.shape ? [swatch("r50", "50%"), swatch("r80", "80%"), swatch("r95", "95% of density")] : [], ...view.dots ? [swatch("dot", "match")] : !view.show && d.points ? [h("span", { class: "gone" }, h("i", { class: "swatch dot" }), "match")] : []]);     // keeps its place, so nothing moves
  }
  new ResizeObserver(resize).observe(el);

  return {
    el, canvas,
    // data: an answer of /density, with fine_counts and points
    set(data, axes, name, fade = true) {
      d = { ...data, max: Math.max(0, ...data.counts.map(r => Math.max(...r))) };
      if (view.kind === "residues") view.kind = "density";
      names = axes; text = name; cursor = mark = draft = null;
      if (!small) { xName.textContent = axes[0]; yName.textContent = axes[1]; }
      shape(); redraw(fade); label(); describe();
      if (!d.with_angles && d.matches) read.textContent = "No values for these angles";
    },
    setResidues(residues, axes, name) {
      d = { residues }; view.kind = "residues"; names = axes; text = name; cursor = null;
      xName.textContent = axes[0]; yName.textContent = axes[1];
      redraw(true); label(); describe();
    },
    view(kind, sigma, show = true) {
      if (kind === view.kind && sigma === view.sigma && show === view.show) return;
      const fade = kind !== view.kind;
      view.kind = kind; view.sigma = sigma; view.show = show;
      if (d.counts) { shape(); redraw(fade); label(); }
    },
    get shaped() { return !!view.shape; },
    get dotted() { return view.dots; },
    get tooMany() { return d.with_angles > MAX_DOTS; },
    get canHide() { return !!d.points && d.with_angles >= MIN_SHAPE && d.with_angles <= MAX_DOTS; },
    cap(n) { cap = n; resize(); },
    box(b) { box = b; draft = null; over(); },
    mark(p) { mark = p && p[0] != null && p[1] != null ? p : null; over(); },
    touchSelect(on) { touchSelect = on; canvas.classList.toggle("draw", on); },
    clear(message = "") { d = {}; if (view.kind === "residues") view.kind = "density"; cursor = mark = draft = null; text = message; redraw(); label(); if (!small) read.textContent = message; },
    // A figure with axes, for papers
    async png(title) {
      await document.fonts.ready;
      const S = 1728, L = 200, T = title ? 110 : 40, u = S / 576, W = S + L + 60, H = S + T + (d.counts ? 250 : 170);
      const c = h("canvas", { width: W, height: H }), g = c.getContext("2d"), inner = h("canvas", { width: S, height: S });
      g.fillStyle = "#fff"; g.fillRect(0, 0, W, H);
      paint(inner.getContext("2d"), S, u, d, view);
      g.drawImage(inner, L, T);
      g.strokeStyle = INK; g.lineWidth = 3; g.strokeRect(L, T, S, S);
      g.fillStyle = INK; g.font = '40px "Libre Franklin", Arial, sans-serif'; g.textBaseline = "middle";
      for (const t of TICKS) {
        g.textAlign = "right"; g.fillText(minus(t), L - 18, T + Y(t, S));
        g.textAlign = "center"; g.fillText(minus(t), L + X(t, S), T + S + 42);
      }
      g.font = '52px "STIX Two Text", serif';
      g.fillText(names[0], L + S / 2, T + S + 105); g.fillText(names[1], 40, T + S / 2);
      g.textAlign = "left";
      if (title) g.fillText(title, L, 52);
      g.font = '40px "Libre Franklin", Arial, sans-serif';
      const y = T + S + 170;
      let x = L;
      const put = (t, gap = 50) => { g.fillStyle = INK; g.fillText(t, x, y + 17); x += g.measureText(t).width + gap; };
      if (view.kind === "counts" && d.max) {
        put("1", 24);
        const grad = g.createLinearGradient(x, 0, x + 500, 0);
        HEAT.forEach((s, i) => grad.addColorStop(i / (HEAT.length - 1), `rgb(${s})`));
        g.fillStyle = grad; g.fillRect(x, y, 500, 32); x += 524;
        put(`${num(d.max)} per 5° bin`);
      } else if (view.kind === "density" && d.max) {
        if (view.shape) {
          REGION.forEach((s, i) => { g.fillStyle = s; g.fillRect(x, y - 4, 40, 40); g.lineWidth = 3; g.strokeRect(x, y - 4, 40, 40); x += 56; put(["50%", "80%", "95% of density"][i]); });
          put(`Smoothing ${view.sigma}°`);
        }
        if (view.dots) { g.fillStyle = INK; g.beginPath(); g.arc(x + 8, y + 16, 8, 0, 7); g.fill(); x += 30; put("match"); }
      }
      return new Promise(done => c.toBlob(done, "image/png"));
    },
  };
}
export const extent = (b, names) => `${names[0]} ${minus(b[0])} to ${minus(b[1])}, ${names[1]} ${minus(b[2])} to ${minus(b[3])}`;
