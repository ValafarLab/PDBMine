// The whole sequence at once: every residue is a column, with its secondary structure, how often each φ and ψ occurs,
// and the matches of the window that starts there. The letters are buttons with one tab stop; the drawing below them
// covers only what is in view, because a long sequence is wider than a canvas can be.
import { ANGLES, GROUPS, h, minus, num, plural, residueName } from "./ui.js";
import { MIN_SHAPE } from "./plot.js";

const BINS = 72, GUTTER = 48, WIDEST = 26, OVERVIEW = 40, TRACKS = ["phi", "psi"];
const COLOR = { helix: "#466A9F", strand: "#65780B", other: "#D9D9D9" }, INK = "#111111", SELECT = "#73000A", BAR = "#767676";
const STOPS = ["#FFFFFF", "#F8DDD2", "#E8968F", "#CC2E40", "#73000A"].map(c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)));
const RAMP = Array.from({ length: 65 }, (_, k) => {
  const x = (k / 64) ** 0.7 * 4, i = Math.min(3, Math.floor(x));
  return `rgb(${STOPS[i].map((v, j) => Math.round(v + (STOPS[i + 1][j] - v) * (x - i)))})`;
});
const from = b => minus(b * 360 / BINS - 180), range = b => `${from(b)} to ${from(b + 1)}`;
const top = v => v.indexOf(Math.max(...v)), sum = v => v.reduce((a, b) => a + b, 0);

// Shares of the largest density, smoothed around the circle; few matches are shown as counted
function profile(counts, sigma) {
  const s = sigma * BINS / 360, out = new Float32Array(BINS), n = sum(counts);
  if (!n) return out;
  if (n < MIN_SHAPE) out.set(counts);
  else {
    const reach = Math.min(BINS / 2 - 1, Math.ceil(4 * s));
    for (let k = -reach; k <= reach; k++) {
      const w = Math.exp(-0.5 * (k / s) ** 2);
      for (let b = 0; b < BINS; b++) out[(b + k + BINS) % BINS] += counts[b] * w;
    }
  }
  const most = Math.max(...out);
  return out.map(v => v / most);
}
function stripes(color) {
  const p = h("canvas", { width: 6, height: 6 }), c = p.getContext("2d");
  c.strokeStyle = color;
  c.lineWidth = 2;
  for (const x of [-6, 0, 6]) { c.moveTo(x - 1, 7); c.lineTo(x + 7, -1); }
  c.stroke();
  return p;
}

export function landscape({ q, frames, structure, W }, most, sigma, onpick, onpreview, action) {
  const seq = q.seq, N = seq.length;
  const share = structure.map(({ ss }) => {
    const n = GROUPS.map(g => [...g[2]].reduce((t, c) => t + (ss[c] || 0), 0)), all = sum(n);
    return n.map(x => all ? x / all : 0);
  });
  const peaks = structure.map(r => sum(r.angles[0]) ? `φ peak ${range(top(r.angles[0]))}, ψ peak ${range(top(r.angles[1]))}` : "no φ, ψ values");
  const shares = i => GROUPS.map(([, t], k) => `${t.toLowerCase()} ${Math.round(100 * share[i][k])}%`).join(", ");
  const cells = [...seq].map((a, i) => {
    const c = h("button", { tabindex: "-1", "aria-pressed": "false" }, a);
    c.name = [residueName(a, i), sum(share[i]) ? shares(i) : null, peaks[i], i < frames.length ? `window ${i + 1}, ${plural(frames[i].matches, "match", "matches")}` : null].filter(Boolean).join(", ");
    c.setAttribute("aria-label", c.name);
    c.i = i;
    return c;
  });
  const numbers = h("div", { class: "lnums mono", "aria-hidden": "true" }), letters = h("div", { class: "letters", role: "group", "aria-label": "Residues" }, cells);
  const canvas = h("canvas", { "aria-hidden": "true" }), wide = h("div", { class: "lwide" }, numbers, letters, canvas), view = h("div", { class: "lview" }, wide);
  const gutter = h("div", { class: "lgut mono", "aria-hidden": "true" }), overview = h("canvas", { class: "lover", "aria-hidden": "true" }), read = h("p", { class: "lread mono" });
  const jump = h("input", { type: "number", min: 1, max: N, step: 1, required: true, "aria-label": "Residue", placeholder: "Residue" });
  const form = h("form", { class: "jump", onsubmit: e => {
    e.preventDefault();
    onpick(jump.valueAsNumber - 1);
  } }, jump, h("button", { class: "btn" }, "Go"));
  const tools = h("div", { class: "lnav" }, overview, form);
  const swatch = (k, t) => h("span", {}, h("i", { class: "ss " + k }), t);
  const el = h("div", { class: most ? "land" : "land bare" },
    h("div", { class: "lhead" }, h("h2", { id: "sh" }, "Backbone angles along the sequence"), read, action),
    most ? h("div", { class: "key lkey mono" }, GROUPS.map(([k, t]) => swatch(k, t)), h("span", {}, "Density 0", h("i", { class: "lramp" }), "residue maximum"), h("span", {}, h("i", { class: "lbar" }), "Matches per window")) : null,
    most ? tools : null, h("div", { class: "lbody" }, gutter, view));

  const strand = stripes(COLOR.strand);
  let shape = [], cw = 0, seen = 0, size = {}, now = -1, frame = -1, pin = -1, drawn = 0;
  const reshape = () => { shape = structure.map(r => r.angles.map(a => profile(a, sigma))); };
  const small = matchMedia("(max-width: 700px)"), low = matchMedia("(max-height: 959px)");

  // A little under the least width is better than scrolling for the sake of a few pixels
  const fits = (w, least) => w >= 0.9 * least ? Math.min(WIDEST, w) : least;

  function layout() {
    const space = view.clientWidth;
    if (!space) return;
    const track = small.matches ? 110 : low.matches ? 112 : 150, ss = small.matches ? 16 : 24;
    const next = fits(space / N, small.matches ? 14 : 12);
    if (space === seen && next === cw && track === size.track) return;
    const at = cw ? view.scrollLeft / cw : 0;
    seen = space; cw = next;
    size = { track, ss, phi: ss + 6, psi: ss + 6 + track + 14, bars: ss + 6 + 2 * track + 14 + 8, height: ss + 6 + 2 * track + 14 + 8 + 24 };
    wide.style.width = cw * N + "px";
    letters.style.setProperty("--cw", cw + "px");
    letters.classList.toggle("fine", cw < 14);
    numbers.replaceChildren(...Array.from({ length: Math.floor(N / 10) + 1 }, (_, k) => k ? k * 10 : 1).map(n => h("span", { style: { left: (n - 0.5) * cw + "px" } }, n)));
    const scrolls = cw * N > space + 0.5;
    el.classList.toggle("scrolls", scrolls);
    if (!most) return;
    const w = Math.min(space, cw * N);
    fit(canvas, w, size.height);
    const y0 = 44, tick = (y, t, bold) => h(bold ? "b" : "span", { style: { top: y0 + y + "px" } }, t);
    gutter.replaceChildren(...["phi", "psi"].flatMap((k, i) => [...[180, 90, 0, -90, -180].filter(v => v % 180 === 0 || track > 120).map(v => tick(size[k] + (180 - v) / 360 * track, minus(v))), tick(size[k] + track * (track > 120 ? 0.375 : 0.25), ANGLES[TRACKS[i]], true)]),
      tick(size.bars + 2, most < 10000 ? num(most) : most < 999500 ? Math.round(most / 1000) + "k" : (most / 1e6).toFixed(1) + "M"), tick(size.bars + 24, "0"));
    view.scrollLeft = at * cw;
    if (scrolls) { fit(overview, overview.parentElement.clientWidth - form.offsetWidth - 12, OVERVIEW); compress(); }
    reveal();
    draw();
  }
  function fit(c, w, height) {
    const u = Math.max(1, Math.round(devicePixelRatio));
    c.width = w * u; c.height = height * u;
    c.style.width = w + "px"; c.style.height = height + "px";
  }
  const pen = c => { const g = c.getContext("2d"), u = c.width / parseFloat(c.style.width); g.setTransform(u, 0, 0, u, 0, 0); return [g, parseFloat(c.style.width), u]; };

  function draw() {
    drawn = 0;
    if (!most || !cw) return;
    const [g, w, u] = pen(canvas), left = view.scrollLeft, { track, ss, phi, psi, bars, height } = size;
    const snap = v => Math.round(v * u) / u, x = i => snap(i * cw - left), wide1 = i => x(i + 1) - x(i) - 1;
    g.clearRect(0, 0, w, height);
    const fills = [COLOR.helix, g.createPattern(strand, "repeat"), COLOR.other];
    for (let i = Math.max(0, Math.floor(left / cw)); i < N && x(i) < w; i++) {
      let y = 0;
      share[i].forEach((s, k) => { g.fillStyle = fills[k]; g.fillRect(x(i), y, wide1(i), s * ss); y += s * ss; });
      [phi, psi].forEach((y0, k) => {
        const p = shape[i][k];
        for (let b = 0; b < BINS; b++) {
          if (p[b] < 0.03) continue;
          const a = snap(y0 + track * (1 - (b + 1) / BINS)), z = snap(y0 + track * (1 - b / BINS));
          g.fillStyle = RAMP[Math.round(p[b] * 64)];
          g.fillRect(x(i), a, wide1(i), z - a);
        }
      });
      const n = frames[i]?.matches;
      if (n) { const t = Math.max(1, 24 * n / most); g.fillStyle = i === frame ? SELECT : BAR; g.fillRect(x(i), bars + 24 - t, wide1(i), t); }
    }
    const end = Math.min(w, N * cw - left);
    for (const y of [phi, psi]) {
      g.fillStyle = "rgba(0,0,0,.2)"; g.fillRect(0, y + track / 2, end, 1);
      g.fillStyle = BAR; g.fillRect(0, y, end, 1); g.fillRect(0, y + track - 1, end, 1);
    }
    const column = (i, dash) => {
      for (const [lw, s] of [[4, "#fff"], [2, dash ? INK : SELECT]]) {
        g.lineWidth = lw; g.strokeStyle = s; g.setLineDash(dash && lw === 2 ? [4, 3] : []);
        g.strokeRect(x(i) - 1, phi - 2, wide1(i) + 2, psi + track - phi + 4);
      }
      g.setLineDash([]);
    };
    if (pin >= 0 && pin !== now) column(pin, true);
    if (now >= 0) column(now);
    if (el.classList.contains("scrolls")) box();
  }
  const redraw = () => { drawn ||= requestAnimationFrame(draw); };

  // The whole sequence, squeezed: each pixel shows the strongest density of the residues under it
  const map = h("canvas", {});
  function compress() {
    const w = Math.round(parseFloat(overview.style.width)), half = OVERVIEW / 2;
    map.width = w; map.height = OVERVIEW;
    const g = map.getContext("2d");
    for (let px = 0; px < w; px++) {
      const a = Math.floor(px * N / w), z = Math.max(a + 1, Math.floor((px + 1) * N / w));
      for (let k = 0; k < 2; k++) for (let y = 0; y < half - 1; y++) {
        const hi = BINS - Math.floor(y * BINS / (half - 1)), lo = BINS - Math.floor((y + 1) * BINS / (half - 1));
        let v = 0;
        for (let i = a; i < z; i++) for (let b = lo; b < hi; b++) v = Math.max(v, shape[i][k][b]);
        if (v >= 0.2) { g.fillStyle = RAMP[Math.round(v * 64)]; g.fillRect(px, k * half + y, 1, 1); }
      }
    }
  }
  function box() {
    const [g, w] = pen(overview), all = N * cw;
    g.clearRect(0, 0, w, OVERVIEW);
    g.imageSmoothingEnabled = false;
    g.drawImage(map, 0, 0, w, OVERVIEW);
    if (now >= 0) { g.fillStyle = SELECT; g.fillRect((now + 0.5) / N * w - 1, 0, 2, OVERVIEW); }
    g.lineWidth = 2; g.strokeStyle = INK;
    g.strokeRect(view.scrollLeft / all * w + 1, 1, Math.max(4, view.clientWidth / all * w - 2), OVERVIEW - 2);
  }
  const slide = e => { const r = overview.getBoundingClientRect(); view.scrollLeft = (e.clientX - r.left) / r.width * N * cw - view.clientWidth / 2; };
  overview.addEventListener("pointerdown", e => { overview.setPointerCapture(e.pointerId); slide(e); });
  overview.addEventListener("pointermove", e => { if (overview.hasPointerCapture(e.pointerId)) slide(e); });

  function reveal(i = now) {
    if (i < 0 || !cw || !el.classList.contains("scrolls")) return;
    const a = i * cw, left = view.scrollLeft, space = view.clientWidth;
    if (a < left + cw || a + 2 * cw > left + space) view.scrollLeft = a - space / 2;
  }

  // Pointing: letters and columns are one target
  const under = e => { const r = wide.getBoundingClientRect(), i = Math.floor((e.clientX - r.left) / cw); return i >= 0 && i < N ? i : -1; };
  function tell(i, y) {
    if (i < 0) { read.textContent = ""; return; }
    const { track, phi, psi, bars } = size, k = y >= phi && y < phi + track ? 0 : y >= psi && y < psi + track ? 1 : -1;
    if (k >= 0) {
      const b = Math.min(BINS - 1, Math.floor((1 - (y - (k ? psi : phi)) / track) * BINS));
      read.textContent = `${residueName(seq[i], i)}, ${ANGLES[TRACKS[k]]} ${range(b)}: ${num(structure[i].angles[k][b])}`;
    } else if (y >= bars && frames[i]) read.textContent = `Window ${i + 1}: ${plural(frames[i].matches, "match", "matches")}`;
    else read.textContent = `${residueName(seq[i], i)}, ${shares(i)}`;
  }
  let mouse = null;
  const height = e => e.clientY - canvas.getBoundingClientRect().top;
  if (most) {
    let over = -1;
    const point = () => {
      const i = under(mouse);
      tell(i, height(mouse));
      if (i !== over) { over = i; onpreview(i < 0 ? null : i); }
    };
    wide.addEventListener("pointermove", e => {
      if (e.pointerType !== "mouse") return;
      mouse = { clientX: e.clientX, clientY: e.clientY };
      point();
    });
    // Scrolling sideways moves another residue under a mouse that is still
    view.addEventListener("scroll", () => { if (mouse) point(); }, { passive: true });
    wide.addEventListener("pointerleave", () => { mouse = null; if (over >= 0) { over = -1; read.textContent = ""; onpreview(null); } });
    wide.addEventListener("click", e => {
      const i = e.target.closest("button")?.i ?? under(e);
      if (i >= 0) { onpick(i); if (e.detail) tell(i, height(e)); }
    });
    letters.addEventListener("focusin", e => { if (e.target.matches(":focus-visible")) { onpreview(e.target.i); read.textContent = `${residueName(seq[e.target.i], e.target.i)}, ${peaks[e.target.i]}`; } });
    letters.addEventListener("focusout", e => { if (!letters.contains(e.relatedTarget)) { onpreview(null); read.textContent = ""; } });
  }
  letters.addEventListener("keydown", e => {
    const c = e.target.closest("button");
    if (!c || e.ctrlKey || e.metaKey || e.altKey) return;
    const to = { ArrowLeft: c.i - 1, ArrowRight: c.i + 1, PageUp: Math.max(0, c.i - 10), PageDown: Math.min(N - 1, c.i + 10), Home: 0, End: N - 1 }[e.key];
    if (to == null) return;
    e.preventDefault();
    if (cells[to]) { c.tabIndex = -1; cells[to].tabIndex = 0; cells[to].focus({ preventScroll: true }); reveal(to); }
  });
  view.addEventListener("scroll", redraw, { passive: true });
  reshape();
  const watch = new ResizeObserver(layout);
  watch.observe(view);
  low.addEventListener("change", layout);
  return {
    el, reveal,
    stop() { watch.disconnect(); low.removeEventListener("change", layout); },
    smooth(s) { if (s === sigma) return; sigma = s; reshape(); if (el.classList.contains("scrolls")) compress(); redraw(); },
    select(r, f, p = -1) {
      if (now >= 0) { cells[now].classList.remove("on"); cells[now].setAttribute("aria-pressed", "false"); cells[now].tabIndex = -1; }
      for (let i = Math.max(0, frame); frame >= 0 && i < frame + W; i++) cells[i].classList.remove("inw");
      for (let i = f; f >= 0 && i < f + W; i++) cells[i].classList.add("inw");
      if (pin >= 0) { cells[pin].classList.remove("pin"); cells[pin].setAttribute("aria-label", cells[pin].name); }
      if (p >= 0) { cells[p].classList.add("pin"); cells[p].setAttribute("aria-label", cells[p].name + ", pinned"); }
      letters.querySelector('[tabindex="0"]')?.setAttribute("tabindex", "-1");
      [now, frame, pin] = [r, f, p];
      if (r >= 0) { cells[r].classList.add("on"); cells[r].setAttribute("aria-pressed", "true"); }
      cells[Math.max(0, r)].tabIndex = 0;
      redraw();
    },
  };
}
