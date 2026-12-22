// Routing and the pages.
import { ANGLES, SS, api, copyText, deg, download, getJson, groupOf, h, info, methodName, minus, num, organism, pager, plural, problem, replace,
  residueName, save, say, structureBar } from "./ui.js";
import { cleanSequence, copy, fromParams, toBody, toParams } from "./query.js";
import { filterSentence, openEditor } from "./filters.js";
import { anglePlot } from "./plot.js";

const main = document.getElementById("main");
const PAGE = 50, ROWS = 100;
let leave = new AbortController();          // aborted when the page changes
let last = null;                            // the latest query, to fill the form again

const stopped = e => e.name === "AbortError";
const title = t => { document.title = t ? `${t}, PDBMine` : "PDBMine"; };
const go = hash => { if (location.hash === hash) route(); else location.hash = hash; };

async function route() {
  leave.abort();
  leave = new AbortController();
  document.querySelectorAll("dialog").forEach(d => d.close());
  const [path, search] = (location.hash.slice(1) || "/").split("?"), params = new URLSearchParams(search);
  const [, page, id] = path.split("/");
  const known = { results: "search", protein: "protein", api: "api", about: "about" };
  document.querySelectorAll("[data-nav]").forEach(a => a.dataset.nav === (known[page] || "search") ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  try {
    await ({ results, protein, api: apiPage, about }[page] || form)(params, id ? decodeURIComponent(id) : "", leave.signal);
  } catch (e) {
    if (!stopped(e)) main.replaceChildren(problem(e.message, route));
  }
}

// What the address leaves out: organism names and target results
async function complete(q, signal) {
  const ids = q.organisms.filter(o => o.unnamed).map(o => o.id);
  if (ids.length) {
    const r = await getJson("organisms?" + new URLSearchParams({ taxonomy_id: ids.join(","), limit: 100 }), undefined, signal);
    for (const o of r.organisms) Object.assign(q.organisms.find(x => x.id === o.taxonomy_id), { name: organism(o.name), unnamed: false });
  }
  if (q.targets && !q.targets.targets) {
    try { q.targets = await getJson("targets/" + encodeURIComponent(q.targets.id), undefined, signal); }
    catch (e) { if (stopped(e)) throw e; if (e.status !== 404 && e.status !== 400) throw e; e.targets = true; throw e; }
  }
  return q;
}

// ------------------------------------------------------------- the form ---
async function form(params, _, signal) {
  title("");
  const i = await info();
  let q = params.get("seq") ? fromParams(params) : last ? copy(last) : fromParams(params);
  try { await complete(q, signal); } catch (e) { if (!e.targets) throw e; q.targets = null; }
  if (signal.aborted) return;
  const sentenceBox = h("div", {});
  const seq = h("textarea", { id: "seq", rows: 5, class: "mono", spellcheck: "false", autocapitalize: "off", autocorrect: "off", autocomplete: "off", value: q.seq });
  const w = h("input", { id: "w", type: "number", inputmode: "numeric", min: 1, max: i.limits.window, step: 1, value: q.w });
  const seqError = h("p", { id: "seq-error", class: "error" }), wError = h("p", { id: "w-error", class: "error" });
  const flag = (input, box, message) => {
    box.textContent = message || "";
    if (message) { input.setAttribute("aria-invalid", "true"); input.setAttribute("aria-describedby", box.id); }
    else { input.removeAttribute("aria-invalid"); input.removeAttribute("aria-describedby"); }
    return !!message;
  };
  const show = () => replace(sentenceBox, filterSentence(q, i, n => {
    const window = w.value;
    q = n;
    if (String(n.w) !== window && n.w !== oldW) w.value = n.w;
    oldW = n.w;
    show();
  }, { window: false }));
  let oldW = q.w;
  show();
  main.replaceChildren(h("h1", { class: "sr" }, "Search"),
    h("form", { class: "search", novalidate: true, onsubmit: e => {
      e.preventDefault();
      const r = cleanSequence(seq.value), size = w.valueAsNumber, max = i.limits.sequence;
      const message = r.error || (r.seq.length > max ? `${plural(r.seq.length, "residue")}; the limit is ${num(max)}.` : r.seq.length < size ? "The window is longer than the sequence." : "");
      const a = flag(seq, seqError, message);
      const b = flag(w, wError, Number.isInteger(size) && size >= 1 && size <= i.limits.window ? "" : `Enter a whole number from 1 to ${i.limits.window}.`);
      if (a) return seq.focus();
      if (b) return w.focus();
      go("#/results?" + toParams({ ...q, seq: r.seq, w: size }));
    } },
      h("div", { class: "field" }, h("label", { for: "seq" }, "Sequence"), seq, seqError),
      h("div", { class: "field short" }, h("label", { for: "w" }, "Window, residues"), w, wError),
      sentenceBox,
      h("div", { class: "tools" }, h("button", { class: "btn main" }, "Search"),
        h("button", { type: "button", class: "btn tall", onclick: () => { seq.value = "MQIFVKTLTGKTITLEVEPSDTIENVKAKIQDKEGIPPDQQRLIFAGKQLEDGRTLSDYNIQKESTLHLVLRLRGG"; w.value = 5; flag(seq, seqError); flag(w, wError); } }, "Example"))));
}

// ------------------------------------------------------------- results ---
async function results(params, _, signal) {
  const i = await info(), q = fromParams(params), seqOk = cleanSequence(q.seq);
  if (seqOk.error) return go("#/");
  q.seq = seqOk.seq;
  const head = h("h1", { class: "sr", tabindex: "-1" }, "Results"), top = h("div", {}), rest = h("div", { class: "results", "aria-busy": "true" }, h("p", { class: "pad" }, "Searching"));
  const rerun = n => go("#/results?" + toParams(n));
  title("Results");
  main.replaceChildren(head, top, rest);
  head.focus({ preventScroll: true });
  scrollTo(0, 0);
  say("Searching");
  const fail = (e, retry) => {
    rest.removeAttribute("aria-busy");
    const box = problem(e.message, retry);
    if (/longer window/.test(e.message)) box.lastChild.replaceWith(h("button", { class: "btn", onclick: ev => openEditor(["window"], q, rerun, ev.currentTarget) }, "Change window"));
    if (e.targets || /target/i.test(e.message)) box.lastChild.replaceWith(h("button", { class: "btn", onclick: ev => openEditor(["targets"], { ...q, targets: null }, rerun, ev.currentTarget) }, "Upload again"));
    rest.replaceChildren(box);
  };
  top.replaceChildren(filterSentence(q, i, rerun));
  try { await complete(q, signal); } catch (e) { if (stopped(e)) return; return fail(e, route); }
  last = copy(q);
  top.replaceChildren(filterSentence(q, i, rerun));
  const body = toBody(q, i.options.methods);
  let frames;
  try { frames = (await getJson("search", body, signal)).frames; } catch (e) { if (stopped(e)) return; return fail(e, route); }

  const N = q.seq.length, W = q.w, F = frames.length, most = Math.max(...frames.map(f => f.matches));
  const covering = r => { const o = []; for (let f = Math.max(0, r - W + 1); f <= Math.min(r, F - 1); f++) o.push(f); return o; };
  const whole = (k, max) => { const v = parseInt(params.get(k), 10); return v >= 1 && v <= max ? v - 1 : null; };
  const angle = (k, d) => i.options.angles.includes(params.get(k)) ? params.get(k) : d;
  const first = Math.max(0, frames.findIndex(f => f.matches));
  const st = { r: whole("r", N), f: whole("window", F), all: !params.has("only"), x: angle("x", "phi"), y: angle("y", "psi"), offset: 0 };
  if (st.r == null) st.r = (st.f ?? first) + Math.floor((W - 1) / 2);
  if (st.f == null || !covering(st.r).includes(st.f)) st.f = covering(st.r).includes(first) ? first : covering(st.r)[0];
  const remember = () => {
    const p = toParams(q);
    p.set("r", st.r + 1); p.set("window", st.f + 1);
    if (!st.all) p.set("only", 1);
    if (st.x !== "phi") p.set("x", st.x);
    if (st.y !== "psi") p.set("y", st.y);
    history.replaceState(null, "", "#/results?" + p);
  };

  const strip = sequence(q.seq, frames, most, W, r => pick(r));
  const seqHead = h("div", { class: "sequence" }, strip.el);
  rest.removeAttribute("aria-busy");
  const total = frames.reduce((t, f) => t + f.matches, 0);
  say(most ? `${plural(total, "match", "matches")} in ${plural(F, "window")}` : "No matches in any window.");
  if (!most) {
    strip.select(-1, -1);
    return rest.replaceChildren(seqHead, h("p", { class: "pad rule" }, "No matches in any window."));
  }

  const plot = anglePlot(), details = h("div", { class: "details" }), figureError = h("div", {}), matchesBox = h("section", { class: "matches", "aria-labelledby": "mh" });
  const axis = k => h("label", {}, k, h("select", { onchange: e => { st[k] = e.target.value; remember(); loadFigure(); } },
    i.options.angles.map(a => h("option", { value: a, selected: a === st[k] }, ANGLES[a]))));
  const png = h("button", { class: "btn", onclick: async () => save(await plot.png(`${residueName(q.seq[st.r], st.r)}, ${st.all ? "all windows" : "window " + (st.f + 1)}`),
    `pdbmine_${q.seq[st.r]}${st.r + 1}_${st.x}_${st.y}.png`) }, "PNG");
  rest.replaceChildren(seqHead,
    h("section", { class: "figure" }, h("div", {}, plot.el, h("div", { class: "axes" }, axis("x"), axis("y"), png), figureError), details), matchesBox);

  function pick(r) {
    st.r = r;
    const c = covering(r);
    if (!c.includes(st.f)) { st.f = c.find(f => frames[f].matches) ?? c[0]; st.all = true; st.offset = 0; loadMatches(); }
    else if (narrow) drawMatches();
    changed();
  }
  function pickWindow(f) {
    if (f == null) st.all = true;
    else { st.all = false; if (f !== st.f) { st.f = f; st.offset = 0; loadMatches(); } }
    changed();
  }
  function changed() {
    strip.select(st.r, st.f);
    title(residueName(q.seq[st.r], st.r));
    remember();
    drawDetails(null);
    loadFigure();
  }

  const cache = new Map();
  let figureCtl = new AbortController(), figureNow = null;
  signal.addEventListener("abort", () => { figureCtl.abort(); matchCtl.abort(); });
  async function loadFigure() {
    figureCtl.abort();
    figureCtl = new AbortController();
    const mine = figureCtl.signal, key = [st.r, st.all ? "all" : st.f, st.x, st.y].join();
    const wait = setTimeout(() => plot.clear("Loading"), 300);
    try {
      let d = cache.get(key);
      if (!d) {
        d = await getJson("density", { ...body, residue: st.r, ...(st.all ? {} : { frame: st.f }), x: st.x, y: st.y }, mine);
        cache.set(key, d);
        if (cache.size > 200) cache.delete(cache.keys().next().value);
      }
      if (mine.aborted) return;
      figureError.replaceChildren();
      figureNow = d;
      const names = [ANGLES[st.x], ANGLES[st.y]], who = residueName(q.seq[st.r], st.r);
      plot.setCounts(d.counts, names, `${names[0]} and ${names[1]} of ${who}, ${plural(d.with_angles, "match", "matches")}`);
      if (d.matches && !d.with_angles) plot.clear("No values for these angles");
      png.disabled = !d.with_angles;
      drawDetails(d);
    } catch (e) {
      if (stopped(e)) return;
      plot.clear();
      figureError.replaceChildren(problem(e.message, loadFigure));
    } finally { clearTimeout(wait); }
  }
  function drawDetails(d) {
    const c = covering(st.r), f = frames[st.f];
    const count = (n, one, many) => h("div", {}, h("b", { class: "mono" }, num(n)), n === 1 ? one : many);
    const n = d ? d.matches : st.all ? c.reduce((t, k) => t + frames[k].matches, 0) : f.matches;
    const windows = W <= 12 ? c.map(k => h("button", { class: "toggle", "aria-pressed": String(!st.all && k === st.f), "data-key": "w" + k, onclick: () => pickWindow(k) }, `${k + 1} `, h("span", { class: "mono" }, frames[k].sequence))) :
      h("select", { "aria-label": "Window", "data-key": "wsel", onchange: e => pickWindow(e.target.value === "" ? null : +e.target.value) }, h("option", { value: "", selected: st.all }, "Window"),
        c.map(k => h("option", { value: k, selected: !st.all && k === st.f }, `${k + 1}  ${frames[k].sequence.slice(0, 12)}…`)));
    const step = (to, label, arrow) => h("button", { class: "btn step", disabled: to < 0 || to >= N, "aria-label": label, "data-key": label, onclick: () => { pick(to); strip.reveal(); } }, arrow);
    replace(details,
      h("div", { class: "residue" }, step(st.r - 1, "Previous residue", "←"), h("h2", { class: "big" }, residueName(q.seq[st.r], st.r)), step(st.r + 1, "Next residue", "→")),
      h("div", { class: "windows", role: "group", "aria-label": "Windows" }, h("button", { class: "toggle", "aria-pressed": String(st.all), "data-key": "wall", onclick: () => pickWindow(null) }, "All windows"), windows),
      h("div", { class: "tallies" }, count(n, "match", "matches"), st.all ? null : [count(f.chains, "chain", "chains"), count(f.entries, "entry", "entries")],
        d && d.with_angles < d.matches ? count(d.with_angles, "with both angles", "with both angles") : null),
      d ? d.matches ? structureBar(d.ss, d.ss_missing) : null : figureNow ? structureBar(figureNow.ss, figureNow.ss_missing) : null);
  }

  let matchCtl = new AbortController(), page = null;
  const wide = matchMedia("(min-width: 1160px)");
  let narrow = W > 7 || !wide.matches;
  wide.addEventListener("change", () => { narrow = W > 7 || !wide.matches; if (page) drawMatches(); }, { signal });
  async function loadMatches() {
    matchCtl.abort();
    matchCtl = new AbortController();
    const mine = matchCtl.signal;
    matchesBox.setAttribute("aria-busy", "true");
    try {
      const r = await getJson("matches", { ...body, frame: st.f, offset: st.offset, limit: PAGE }, mine);
      if (mine.aborted) return;
      page = r;
      drawMatches();
    } catch (e) {
      if (stopped(e)) return;
      page = null;
      matchesBox.replaceChildren(problem(e.message, loadMatches));
    }
    matchesBox.removeAttribute("aria-busy");
  }
  function drawMatches() {
    const frag = page.sequence, short = frag.length > 24 ? `${frag.slice(0, 12)}…${frag.slice(-6)}` : frag, at = Math.max(0, Math.min(W - 1, st.r - page.frame));
    const scope = h("select", { "aria-label": "Export", "data-key": "scope" }, h("option", { value: "one" }, `Window ${page.frame + 1}`), h("option", { value: "all" }, "All windows"));
    const exportError = h("div", {});
    const save1 = format => h("button", { class: "btn", "data-key": format, onclick: async e => {
      const b = e.currentTarget, label = b.textContent;
      b.disabled = true; b.textContent = "Exporting"; say("Exporting"); exportError.replaceChildren();
      try {
        await download(await api("export", { ...body, format, ...(scope.value === "one" ? { frame: page.frame } : {}) }, signal), "pdbmine." + format);
        say("Exported");
      } catch (x) { if (!stopped(x)) exportError.replaceChildren(problem(x.message)); }
      b.disabled = false; b.textContent = label;
    } }, format === "csv" ? "CSV" : "Parquet");
    const turn = o => { st.offset = o; loadMatches().then(() => matchesBox.scrollIntoView()); };
    const angles = (m, k) => narrow ? deg(m.residues[k][at]) : m.residues[k].map(v => deg(v).padStart(5)).join("");
    const names = narrow ? [`φ at ${page.frame + at + 1}`, `ψ at ${page.frame + at + 1}`] : ["φ", "ψ"];
    const showConf = q.conformers !== "first", ens = page.matches.some(m => m.model !== 1);
    const cols = ["Entry", "Chain", ens ? "Model" : null, showConf ? "Conformation" : null, "Organism", "Resolution", "Position", ...names, "Structure"].filter(Boolean);
    const cell = (m, c) => {
      const res = m.residues, link = `#/protein/${m.entry}?chain=${encodeURIComponent(m.label_chain)}&at=${res.seq_position[0]}`;
      const mono = x => h("td", { class: "mono", "data-label": c }, x);
      if (c === "Entry") return h("td", {}, h("a", { href: link }, m.entry));
      if (c === "Chain") return h("td", { "data-label": c }, m.chain);
      if (c === "Model") return mono(m.model);
      if (c === "Conformation") return h("td", { "data-label": c }, m.conformation);
      if (c === "Organism") return h("td", { class: "wrap" }, organism(m.organism));
      if (c === "Resolution") return mono(m.resolution == null ? "–" : m.resolution.toFixed(2) + " Å");
      if (c === "Position") return mono(minus(res.author_number[0]) + (res.insertion_code[0] || ""));
      if (c === "Structure") return h("td", { class: "mono break", "data-label": c }, res.ss.map(x => x || "·").join(""));
      return h("td", { class: "mono pre", "data-label": c }, angles(m, c === names[0] ? "phi" : "psi"));
    };
    replace(matchesBox, h("div", { class: "bar" }, h("h2", { id: "mh" }, `${short}, window ${page.frame + 1}`),
      page.total ? [pager(page.offset, PAGE, page.total, turn), h("span", { class: "tools" }, F > 1 ? scope : null, save1("csv"), save1("parquet"))] : null), exportError,
      page.total ? h("table", { class: "rows" }, h("caption", { class: "sr" }, `Matches for ${short}`), h("thead", {}, h("tr", {}, cols.map(c => h("th", { scope: "col" }, c)))),
        h("tbody", {}, page.matches.map(m => h("tr", {}, cols.map(c => cell(m, c)))))) : h("p", { class: "pad" }, `No matches for ${short} with these filters.`));
  }
  loadMatches();
  changed();
}

// The sequence as text: one tab stop, arrows to move, a bar for the window starting at each residue
function sequence(seq, frames, most, W, onpick) {
  const box = h("div", { class: "lines", role: "group", "aria-label": "Sequence" });
  const cells = [...seq].map((a, i) => {
    const n = frames[i]?.matches || 0, bar = h("i", n ? { style: { height: Math.max(1, 15 * n / most) + "px" } } : {});
    const c = h("button", { tabindex: "-1", "aria-pressed": "false", "aria-label": residueName(a, i) + (i < frames.length ? `, window ${i + 1}, ${plural(n, "match", "matches")}` : "") },
      h("span", { class: "l" }, a), h("span", { class: "u" }, bar));
    c.i = i;
    return c;
  });
  let per = 0, now = -1, frame = -1;
  function layout() {
    const w = box.clientWidth, next = w >= 1110 ? 60 : w >= 752 ? 40 : w >= 574 ? 30 : w >= 338 ? 20 : 10;
    if (!w || next === per) return;
    per = next;
    const had = box.contains(document.activeElement) ? document.activeElement : null, lines = [];
    for (let i = 0; i < seq.length; i += per) {
      const line = h("div", { class: "ln" }, h("span", { class: "pos", "aria-hidden": "true" }, i + 1));
      for (let j = i; j < Math.min(i + per, seq.length); j++) {
        cells[j].classList.toggle("gap", j > i && (j - i) % 10 === 0);
        line.append(cells[j]);
      }
      lines.push(line);
    }
    box.replaceChildren(...lines);
    el.classList.toggle("long", lines.length > 6);
    had?.focus({ preventScroll: true });
  }
  const jump = h("input", { type: "number", min: 1, max: seq.length, "aria-label": "Residue", placeholder: "Residue" });
  const el = h("div", {}, h("form", { class: "jump", onsubmit: e => {
    e.preventDefault();
    const r = jump.valueAsNumber;
    if (r >= 1 && r <= seq.length) { onpick(Math.floor(r) - 1); reveal(); }
  } }, jump, h("button", { class: "btn" }, "Go")), box);
  new ResizeObserver(layout).observe(box);
  function reveal() {
    const c = cells[now];
    if (!c || !el.classList.contains("long")) return;
    const a = c.getBoundingClientRect(), b = box.getBoundingClientRect();
    if (a.top < b.top) box.scrollTop -= b.top - a.top; else if (a.bottom > b.bottom) box.scrollTop += a.bottom - b.bottom;
  }
  box.addEventListener("click", e => { const c = e.target.closest("button"); if (c) onpick(c.i); });
  box.addEventListener("keydown", e => {
    const c = e.target.closest("button");
    if (!c || e.ctrlKey || e.metaKey || e.altKey) return;
    const start = c.i - c.i % per, to = { ArrowLeft: c.i - 1, ArrowRight: c.i + 1, ArrowUp: c.i - per, ArrowDown: c.i + per, Home: start, End: Math.min(start + per, seq.length) - 1 }[e.key];
    if (to == null) return;
    e.preventDefault();
    if (cells[to]) { c.tabIndex = -1; cells[to].tabIndex = 0; cells[to].focus(); }
  });
  return {
    el, reveal,
    select(r, f) {
      if (now >= 0) { cells[now].classList.remove("on"); cells[now].setAttribute("aria-pressed", "false"); }
      cells.forEach(c => { c.tabIndex = -1; });
      if (f !== frame) {
        for (let i = Math.max(0, frame); frame >= 0 && i < frame + W; i++) cells[i].classList.remove("inw", "w0");
        for (let i = f; f >= 0 && i < f + W; i++) cells[i].classList.add("inw");
        if (f >= 0) cells[f].classList.add("w0");
      }
      [now, frame] = [r, f];
      if (r >= 0) { cells[r].classList.add("on"); cells[r].setAttribute("aria-pressed", "true"); }
      cells[Math.max(0, r)].tabIndex = 0;
    },
  };
}

// ------------------------------------------------------------- protein ---
async function protein(params, id, signal) {
  id = id.toUpperCase();
  title(id || "Protein");
  const input = h("input", { id: "pdb", class: "mono", value: id, autocomplete: "off", autocapitalize: "characters", spellcheck: "false", maxlength: 12 });
  const error = h("p", { class: "error", id: "pdb-error", role: "alert" });
  const finder = h("form", { class: "finder", onsubmit: e => { e.preventDefault(); const v = input.value.trim(); if (v) go("#/protein/" + encodeURIComponent(v.toUpperCase())); } },
    h("div", { class: "field short" }, h("label", { for: "pdb" }, "PDB ID"), h("div", { class: "tools" }, input, h("button", { class: "btn tall" }, "Open")), error));
  const head = h("h1", { tabindex: "-1" }, id || "Protein"), rest = h("div", {});
  main.replaceChildren(h("div", { class: "title" }, head), finder, rest);
  scrollTo(0, 0);
  if (!id) return input.focus();
  head.focus({ preventScroll: true });
  let e;
  try { e = await getJson(`protein/${encodeURIComponent(id)}?residues=false`, undefined, signal); }
  catch (x) {
    if (stopped(x)) return;
    if (x.status !== 404) { rest.replaceChildren(problem(x.message, route)); return; }
    head.textContent = "Protein"; title("Protein"); error.textContent = x.message; input.setAttribute("aria-invalid", "true"); input.setAttribute("aria-describedby", "pdb-error");
    return input.focus();
  }
  head.after(h("a", { href: "https://www.rcsb.org/structure/" + encodeURIComponent(id), target: "_blank", rel: "noopener noreferrer" }, "RCSB PDB"));
  const fact = (k, v) => v == null || v === "" ? null : h("div", {}, h("dt", {}, k), h("dd", {}, v));
  const facts = h("dl", { class: "facts" }, fact("Method", methodName(e.method)), fact("Resolution", e.resolution == null ? null : e.resolution.toFixed(2) + " Å"),
    fact("R-free", e.r_free), fact("Released", e.released), fact("Deposited", e.deposited), fact("Models", e.models || null), fact("Protein chains", num(e.chains.length)));
  if (!e.chains.length) return rest.replaceChildren(facts, h("p", { class: "pad rule" }, "No protein chains in this entry."));

  const wanted = params.get("chain"), at = parseInt(params.get("at"), 10);
  const st = { chain: e.chains.find(c => c.label_chain === wanted) || e.chains[0], conformers: "first", models: "first", offset: null };
  const several = e.chains.filter((c, k) => e.chains.findIndex(x => x.chain === c.chain) !== k).map(c => c.chain);
  const name = c => several.includes(c.chain) && c.chain !== c.label_chain ? `${c.chain} (${c.label_chain})` : c.chain;
  const chainBox = h("div", {}), plot = anglePlot(), side = h("div", { class: "details" }), table = h("section", { class: "matches" }), chainError = h("div", {});
  const select = (label, key, options) => h("label", {}, label, h("select", { onchange: ev => { st[key] = ev.target.value; st.offset = 0; load(); } }, options.map(([v, t]) => h("option", { value: v }, t))));
  let showAll = e.chains.length <= 12 || e.chains.indexOf(st.chain) >= 12;
  const drawChains = () => replace(chainBox, h("div", { class: "windows", role: "group", "aria-label": "Chains" },
    (showAll ? e.chains : e.chains.slice(0, 12)).map(c => h("button", { class: "toggle", "aria-pressed": String(c === st.chain), "data-key": "c" + c.label_chain, onclick: () => { st.chain = c; st.offset = 0; drawChains(); load(); } }, name(c))),
    showAll ? null : h("button", { class: "btn", onclick: () => { showAll = true; drawChains(); } }, `Show all ${num(e.chains.length)}`)));
  drawChains();
  const png = h("button", { class: "btn", onclick: async () => save(await plot.png(`${id}, chain ${name(st.chain)}`), `pdbmine_${id}_${st.chain.chain}.png`) }, "PNG");
  rest.replaceChildren(facts, h("section", { class: "chains" }, h("h2", {}, "Chains"), chainBox),
    h("section", { class: "figure" }, h("div", {}, plot.el, h("div", { class: "axes" }, png), chainError), side), table);
  const pickers = h("div", { class: "axes" }, select("Conformations", "conformers", [["first", "First"], ["major", "Major"], ["all", "All"]]),
    e.models > 1 ? select("Models", "models", [["first", "First"], ["all", "All"]]) : null);

  let ctl = new AbortController();
  signal.addEventListener("abort", () => ctl.abort());
  async function load() {
    ctl.abort();
    ctl = new AbortController();
    const mine = ctl.signal, wait = setTimeout(() => plot.clear("Loading"), 300), chain = st.chain;
    history.replaceState(null, "", `#/protein/${encodeURIComponent(id)}?chain=${encodeURIComponent(chain.label_chain)}`);
    try {
      const r = await getJson(`protein/${encodeURIComponent(id)}?` + new URLSearchParams({ chain: chain.label_chain, conformers: st.conformers, models: st.models }), undefined, mine);
      if (mine.aborted) return;
      chainError.replaceChildren();
      draw(chain, rowsOf(r.chains.filter(c => c.label_chain === chain.label_chain)));
    } catch (x) {
      if (stopped(x)) return;
      plot.clear(); table.replaceChildren(); chainError.replaceChildren(problem(x.message, load));
    } finally { clearTimeout(wait); }
  }
  function draw(chain, rows) {
    const label = x => `${x.name[0]}${x.name.slice(1).toLowerCase()} ${x.seq_position}`;
    const points = rows.filter(x => x.phi != null && x.psi != null).map(x => ({ x: x.phi, y: x.psi, group: groupOf(x.ss || "-"), text: `${label(x)}, ${SS[x.ss || "-"]}` }));
    plot.setPoints(points, ["φ", "ψ"], `φ and ψ of chain ${name(chain)}, ${plural(points.length, "residue")}`);
    const ss = {};
    let none = 0;
    rows.forEach(x => { if (x.ss) ss[x.ss] = (ss[x.ss] || 0) + 1; else none++; });
    replace(side, h("h2", { class: "big" }, `Chain ${name(chain)}`),
      h("dl", { class: "facts one" }, fact("Organism", organism(chain.organism)), fact("UniProt", (chain.uniprot || "").replaceAll(",", ", ")), fact("Residues", num(rows.length))), pickers, structureBar(ss, none));
    if (st.offset == null) { const k = rows.findIndex(x => x.seq_position === at); st.offset = k > 0 ? Math.floor(k / ROWS) * ROWS : 0; }
    residues(chain, rows, label);
  }
  function residues(chain, rows, label) {
    const any = k => rows.some(x => x[k] != null);
    const f = d => v => v == null ? "–" : minus(v.toFixed(d));
    const cols = [["Position", "seq_position", String], ["Author", "author", String], ["Residue", "name", x => x], st.models === "all" ? ["Model", "model", String] : null, any("altloc") ? ["Conformation", "altloc", x => x || ""] : null,
      ...Object.entries(ANGLES).map(([k, s]) => [s, k, deg]), ["Structure", "ss", x => x || "–"], ["Rel. accessibility", "rsa", f(2)], ["B-factor", "bfactor", f(1)], ["Occupancy", "occupancy", f(2)]].filter(Boolean);
    const body = [], shown = rows.slice(st.offset, st.offset + ROWS);
    shown.forEach((x, k) => {
      const prev = k ? shown[k - 1] : rows[st.offset - 1];
      if (prev && prev.model === x.model && x.seq_position > prev.seq_position + 1) {
        const [a, b] = [prev.seq_position + 1, x.seq_position - 1];
        body.push(h("tr", { class: "muted" }, h("td", { colspan: cols.length }, `${a === b ? a : `${a}–${b}`} missing`)));
      }
      body.push(h("tr", { class: x.seq_position === at ? "here" : null }, cols.map(([, k2, show], j) => h(j ? "td" : "th", { class: "mono right", ...(j ? {} : { scope: "row" }) }, show(x[k2])))));
    });
    const csv = h("button", { class: "btn", "data-key": "csv", onclick: () => {
      const keys = Object.keys(rows[0]).filter(k => k !== "author"), cell = v => v == null ? "" : /[",\n]/.test(v) ? `"${String(v).replaceAll('"', '""')}"` : v;
      save(new Blob([[keys, ...rows.map(x => keys.map(k => x[k]))].map(r => r.map(cell).join(",")).join("\n") + "\n"], { type: "text/csv" }), `pdbmine_${id}_${chain.label_chain}.csv`);
    } }, "CSV");
    replace(table, h("div", { class: "bar" }, h("h2", {}, "Residues"), pager(st.offset, ROWS, rows.length, o => { st.offset = o; residues(chain, rows, label); table.scrollIntoView(); }), rows.length ? csv : null),
      h("div", { class: "wide", tabindex: "0", role: "region", "aria-label": "Residues" }, h("table", { class: "grid" }, h("thead", {}, h("tr", {}, cols.map(c => h("th", { scope: "col", class: "right" }, c[0])))), h("tbody", {}, body))));
  }
  await load();
  if (at && !signal.aborted) table.querySelector(".here")?.scrollIntoView({ block: "center" });
}
const rowsOf = chains => chains.flatMap(c => {
  const r = c.residues, keys = Object.keys(r);
  return (r[keys[0]] || []).map((_, i) => ({ chain: c.chain, label_chain: c.label_chain, model: c.model, ...Object.fromEntries(keys.map(k => [k, r[k][i]])), author: minus(r.author_number[i]) + (r.insertion_code[i] || "") }));
});

// ---------------------------------------------------------- text pages ---
const EXAMPLE = { sequence: "AKYVCKICGYIYDEDAGDPDNGVSPG", window: 7, filters: { before: "2022-05-01", max_resolution: 2.5, nonredundant: 90 } };
const code = text => h("div", { class: "code" }, h("pre", {}, h("code", {}, text)), copyButton(text));
const copyButton = text => { const b = h("button", { class: "btn", onclick: () => copyText(text, b) }, "Copy"); return b; };
const rows = list => h("tbody", {}, list.map(r => h("tr", {}, r.map((c, i) => h(i ? "td" : "th", i ? {} : { scope: "row" }, c)))));

async function apiPage() {
  title("API");
  const i = await info(), base = new URL("v2/api/", location.href.split("#")[0]).href;
  main.replaceChildren(h("div", { class: "prose" }, h("h1", {}, "API"),
    h("h2", {}, "Endpoints"), h("table", { class: "plain" }, rows([
      ["GET /v2/api/info", "Release, counts and options"], ["GET /v2/api/organisms?q=", "Organism names and taxonomy IDs"], ["POST /v2/api/search", "Matches, chains and entries per window"],
      ["POST /v2/api/matches", "The matches of one window, by page"], ["POST /v2/api/density", "Counts over any two angles, and secondary structure"], ["POST /v2/api/export", "All matches as CSV or Parquet"],
      ["POST /v2/api/targets", "Target sequences in, an ID that excludes similar chains out"], ["GET /v2/api/protein/{id}", "One entry, residue by residue"]].map(([a, b]) => [h("code", {}, a), b]))),
    h("p", {}, h("a", { href: "docs" }, "Interactive reference")),
    h("h2", {}, "Example"), code(`curl -s ${base}search \\\n  -H 'content-type: application/json' \\\n  -d '${JSON.stringify(EXAMPLE)}'`),
    h("h2", {}, "Limits"), h("table", { class: "plain" }, rows([["Sequence", plural(i.limits.sequence, "residue")], ["Window", plural(i.limits.window, "residue")], ["Export", plural(i.limits.export_rows, "row")]])),
    h("h2", {}, "Version 1"), h("p", {}, "The first PDBMine API is still served at ", h("code", {}, "/v1/api"), ", with the same requests and answers.")));
}

const CITE = "Cole C, Ott C, Valdes D, Valafar H. PDBMine: A Reformulation of the Protein Data Bank to Facilitate Structural Data Mining. 2019 International Conference on Computational Science and Computational Intelligence (CSCI), 2019. doi:10.1109/CSCI49370.2019.00272";
async function about() {
  title("About");
  const i = await info(), link = (href, text) => h("a", { href, target: "_blank", rel: "noopener noreferrer" }, text);
  const v = i.versions || {};
  main.replaceChildren(h("div", { class: "prose" }, h("h1", {}, "About"),
    h("h2", {}, "Citation"), h("p", {}, CITE), h("div", { class: "tools" }, copyButton(CITE), link("https://doi.org/10.1109/CSCI49370.2019.00272", "DOI")),
    h("h2", {}, "Database"), h("table", { class: "plain" }, rows([["Release", i.release], ["Newest entry", i.latest_release_date], ["Entries", num(i.entries)], ["Protein chains", num(i.chains)],
      ["Residues", num(i.residues)], ["Alternate conformations", num(i.alternate_conformations)]].filter(r => r[1]))),
    h("h2", {}, "Sources"), h("table", { class: "plain" }, rows([["Structures", link("https://www.wwpdb.org/", "wwPDB")], ["Angles", `Gemmi ${v.gemmi || ""}`], ["Secondary structure, accessibility", (v.dssp || "DSSP 4").replace("mkdssp version", "DSSP")],
      ["Relative accessibility", link("https://doi.org/10.1371/journal.pone.0080635", "Tien et al. 2013")], ["Target search", "MMseqs2"]])),
    h("h2", {}, "Code"), h("p", {}, link("https://github.com/ValafarLab/PDBMine", "ValafarLab/PDBMine"))));
}

document.querySelector('[data-nav="search"]').addEventListener("click", e => { e.preventDefault(); go("#/"); });
document.querySelector(".skip").addEventListener("click", e => { e.preventDefault(); main.focus(); });
addEventListener("hashchange", route);
route();
