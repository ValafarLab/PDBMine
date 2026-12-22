// The angle plot: a density of matches, or one point per residue.
import { h, minus, num } from "./ui.js";

const SCALE = ["#FBEFE6", "#F6C9B0", "#E88F8A", "#C2527F", "#7E2A74", "#2E1245"].map(c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)));
const TICKS = [-180, -90, 0, 90, 180];
const POINT = { helix: "#1F5FA8", strand: "#B35900", other: "#767676" };

function color(t) {
  const x = t * (SCALE.length - 1), i = Math.min(SCALE.length - 2, Math.floor(x));
  return `rgb(${SCALE[i].map((v, k) => Math.round(v + (SCALE[i + 1][k] - v) * (x - i)))})`;
}
// Shape as well as color tells helix (circle), strand (square) and other (open diamond) apart
function mark(c, group, x, y, r) {
  c.beginPath();
  if (group === "helix") { c.arc(x, y, r, 0, 7); c.fill(); }
  else if (group === "strand") c.fillRect(x - r, y - r, 2 * r, 2 * r);
  else {
    c.moveTo(x, y - r * 1.2); c.lineTo(x + r * 1.2, y); c.lineTo(x, y + r * 1.2); c.lineTo(x - r * 1.2, y); c.closePath();
    c.strokeStyle = POINT.other; c.lineWidth = r / 2.5; c.stroke();
  }
}
const range = (i, bins) => `${minus(i * 360 / bins - 180)}° to ${minus((i + 1) * 360 / bins - 180)}°`;

function paint(c, size, data, cursor) {
  c.fillStyle = "#fff";
  c.fillRect(0, 0, size, size);
  if (data.counts) {
    const n = data.counts.length, b = size / n, top = Math.log(data.max || 1);
    data.counts.forEach((row, y) => row.forEach((k, x) => {
      if (!k) return;
      c.fillStyle = color(data.max > 1 ? Math.log(k) / top : 1);
      c.fillRect(x * b, (n - 1 - y) * b, b, b);
    }));
  }
  c.fillStyle = "rgba(0,0,0,.18)";
  const line = Math.max(1, size / 1200);
  for (const t of TICKS.slice(1, 4)) {
    const at = (t + 180) / 360 * size;
    c.fillRect(at, 0, line, size);
    c.fillRect(0, size - at, size, line);
  }
  if (data.points) {
    for (const g of ["other", "strand", "helix"]) {
      c.fillStyle = POINT[g];
      for (const p of data.points) if (p.group === g) {
        mark(c, g, (p.x + 180) / 360 * size, (180 - p.y) / 360 * size, Math.max(3 * size / 576, size / 220));
      }
    }
  }
  if (cursor) {
    c.lineWidth = size / 288;
    c.strokeStyle = "#111";
    if (data.counts) {
      const b = size / data.counts.length;
      c.strokeRect(cursor.x * b, (data.counts.length - 1 - cursor.y) * b, b, b);
    } else {
      c.beginPath();
      c.arc((cursor.x + 180) / 360 * size, (180 - cursor.y) / 360 * size, size / 100, 0, 7);
      c.stroke();
    }
  }
}

export function anglePlot() {
  const canvas = h("canvas", { tabindex: "0", role: "application", "aria-roledescription": "plot" });
  const read = h("p", { class: "readout mono" });
  const frame = h("div", { class: "frame" }, canvas);
  const legend = h("div", { class: "legend mono" });
  let xName, yName;
  const el = h("div", { class: "plot" },
    h("div", { class: "yaxis mono" }, TICKS.map(t => h("span", { style: { top: (180 - t) / 3.6 + "%" } }, minus(t))), yName = h("b")),
    frame,
    h("div", { class: "xaxis mono" }, TICKS.map(t => h("span", { style: { left: (t + 180) / 3.6 + "%" } }, minus(t))), xName = h("b")),
    h("div", { class: "under" }, legend, read));
  let data = {}, cursor = null, css = 0, names = ["x", "y"];

  function resize() {
    const room = el.clientWidth - 46;
    const next = 72 * Math.max(3, Math.min(innerWidth > 1100 ? 9 : 8, Math.floor(room / 72)));
    if (!el.clientWidth || next === css) return;
    css = next;
    const k = Math.max(1, Math.round(devicePixelRatio));
    canvas.width = canvas.height = css * k;
    canvas.style.width = canvas.style.height = css + "px";
    el.style.setProperty("--plot", css + "px");
    draw();
  }
  const draw = () => css && paint(canvas.getContext("2d"), canvas.width, data, cursor);
  function describe() {
    if (!cursor) read.textContent = "";
    else if (data.counts) {
      const n = data.counts.length;
      read.textContent = `${names[0]} ${range(cursor.x, n)}, ${names[1]} ${range(cursor.y, n)}: ${num(data.counts[cursor.y][cursor.x])}`;
    } else read.textContent = `${cursor.text}: ${names[0]} ${minus(cursor.x.toFixed(1))}°, ${names[1]} ${minus(cursor.y.toFixed(1))}°`;
  }
  const move = c => { cursor = c; draw(); describe(); };
  function at(e) {
    const r = canvas.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = 1 - (e.clientY - r.top) / r.height;
    if (x < 0 || y < 0 || x >= 1 || y >= 1) return null;
    if (data.counts) return { x: Math.floor(x * data.counts.length), y: Math.floor(y * data.counts.length) };
    let best = null, d = 100;
    for (const p of data.points || []) {
      const k = (p.x - (x * 360 - 180)) ** 2 + (p.y - (y * 360 - 180)) ** 2;
      if (k < d) [best, d] = [p, k];
    }
    return best;
  }
  canvas.addEventListener("pointermove", e => { read.removeAttribute("aria-live"); move(at(e)); });
  canvas.addEventListener("pointerdown", e => move(at(e)));
  canvas.addEventListener("pointerleave", e => { if (e.pointerType === "mouse") move(null); });
  canvas.addEventListener("blur", () => move(null));
  canvas.addEventListener("keydown", e => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (e.key === "Escape") return move(null);
    if (!step) return;
    e.preventDefault();
    read.setAttribute("aria-live", "polite");
    if (data.counts) {
      const n = data.counts.length, c = cursor || peak(), k = e.shiftKey ? 6 : 1;
      move(cursor ? { x: (c.x + step[0] * k + n) % n, y: (c.y + step[1] * k + n) % n } : c);
    } else if (data.points?.length) {
      const i = cursor ? data.points.indexOf(cursor) + (step[0] || step[1]) : 0;
      move(data.points[(i + data.points.length) % data.points.length]);
    }
  });
  function peak() {
    for (let y = 0; y < data.counts.length; y++) {
      const x = data.counts[y].indexOf(data.max);
      if (x >= 0) return { x, y };
    }
    return { x: 0, y: 0 };
  }
  function setNames(axes) { names = axes; xName.textContent = axes[0]; yName.textContent = axes[1]; }
  new ResizeObserver(resize).observe(el);

  return {
    el,
    // counts: rows of y, columns of x, both from -180
    setCounts(counts, axes, text) {
      data = { counts, max: Math.max(0, ...counts.map(r => Math.max(...r))) };
      setNames(axes); cursor = null;
      canvas.setAttribute("aria-label", text);
      legend.replaceChildren(...data.max ? [h("span", {}, "1"), h("i", { class: "scale" }), h("span", {}, `${num(data.max)} per ${360 / counts.length}° bin`)] : []);
      draw(); describe();
    },
    setPoints(points, axes, text) {
      data = { points }; setNames(axes); cursor = null;
      canvas.setAttribute("aria-label", text);
      legend.replaceChildren();
      draw(); describe();
    },
    clear(text = "") {
      data = {}; cursor = null; legend.replaceChildren(); draw(); read.textContent = text;
    },
    // A figure with axes, for papers
    async png(title) {
      await document.fonts.ready;
      const S = 1728, L = 200, T = title ? 110 : 40, W = S + L + 60, H = S + T + (data.counts ? 250 : 170);
      const c = h("canvas", { width: W, height: H }), g = c.getContext("2d");
      g.fillStyle = "#fff"; g.fillRect(0, 0, W, H);
      const inner = h("canvas", { width: S, height: S });
      paint(inner.getContext("2d"), S, data, null);
      g.drawImage(inner, L, T);
      g.strokeStyle = "#111"; g.lineWidth = 3; g.strokeRect(L, T, S, S);
      g.fillStyle = "#111"; g.font = '40px "Libre Franklin", Arial, sans-serif'; g.textBaseline = "middle";
      for (const t of TICKS) {
        g.textAlign = "right"; g.fillText(minus(t), L - 18, T + (180 - t) / 360 * S);
        g.textAlign = "center"; g.fillText(minus(t), L + (t + 180) / 360 * S, T + S + 42);
      }
      g.font = '52px "STIX Two Text", serif';
      g.fillText(names[0], L + S / 2, T + S + 105); g.fillText(names[1], 40, T + S / 2);
      if (title) { g.textAlign = "left"; g.fillText(title, L, 52); }
      if (data.counts && data.max) {
        const y = T + S + 170, grad = g.createLinearGradient(L + 50, 0, L + 550, 0);
        SCALE.forEach((s, i) => grad.addColorStop(i / (SCALE.length - 1), `rgb(${s})`));
        g.fillStyle = grad; g.fillRect(L + 50, y, 500, 32);
        g.fillStyle = "#111"; g.font = '40px "Libre Franklin", Arial, sans-serif'; g.textAlign = "left";
        g.fillText("1", L, y + 17); g.fillText(`${num(data.max)} per ${360 / data.counts.length}° bin`, L + 570, y + 17);
      }
      return new Promise(done => c.toBlob(done, "image/png"));
    },
  };
}
