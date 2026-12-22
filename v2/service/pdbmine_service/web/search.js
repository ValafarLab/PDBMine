// The search page: one live page. The query is at the top; everything below follows it.
import { ANGLES, GROUPS, api, deg, download, getJson, groupOf, h, info, minus, num, organism, pager, plural, problem, replace, residueName, save, say, structureBar } from "./ui.js";
import { cleanSequence, copy, fromParams, isPdbId, toBody, toParams } from "./query.js";
import { filterSentence, openEditor } from "./filters.js";
import { anglePlot, extent } from "./plot.js";

const PAGE = 50, EXAMPLE = { seq: "MQIFVKTLTGKTITLEVEPSDTIENVKAKIQDKEGIPPDQQRLIFAGKQLEDGRTLSDYNIQKESTLHLVLRLRGG", w: 5, r: 10 };
const MAX_FILE = 1_000_000;
const stopped = e => e.name === "AbortError";
let last = "";                              // the latest address, for coming back from another page

// What the address leaves out: organism names and target results
async function complete(q, signal) {
  const ids = q.organisms.filter(o => o.unnamed).map(o => o.id);
  if (ids.length) {
    const r = await getJson("organisms?" + new URLSearchParams({ taxonomy_id: ids.join(","), limit: 100 }), undefined, signal);
    for (const o of r.organisms) Object.assign(q.organisms.find(x => x.id === o.taxonomy_id), { name: organism(o.name), unnamed: false });
  }
  if (q.targets && !q.targets.targets) q.targets = await getJson("targets/" + encodeURIComponent(q.targets.id), undefined, signal);
}

export async function searchPage(main, params, signal, go) {
  document.title = "PDBMine";
  if (!params.has("seq") && last && !document.getElementById("seq")) params = new URLSearchParams(last);
  const i = await info();
  if (signal.aborted) return;
  let q = fromParams(params);
  const example = !q.seq;                   // the address stays "#/" until something is changed
  if (example) Object.assign(q, { seq: EXAMPLE.seq, w: EXAMPLE.w });
  let want = q.w;                           // the window asked for; a shorter sequence limits it
  const angle = (k, d) => i.options.angles.includes(params.get(k)) ? params.get(k) : d;
  const whole = k => /^\d+$/.test(params.get(k) || "") && +params.get(k) > 0 ? +params.get(k) - 1 : null;
  const boxOf = t => { const v = (t || "").split(",").map(Number); return v.length === 4 && v.every(x => Number.isInteger(x) && x % 5 === 0 && Math.abs(x) <= 180) ? v : null; };
  const sm = Number(params.get("sm"));
  const st = { r: example ? EXAMPLE.r - 1 : whole("r"), f: whole("window"), all: !params.has("only"), x: angle("x", "phi"), y: angle("y", "psi"), box: boxOf(params.get("box")), offset: 0,
    view: params.get("view") === "counts" ? "counts" : "density", sigma: Number.isInteger(sm) && sm >= 5 && sm <= 30 ? sm : 9,
    pin: whole("pin") == null ? null : { r: whole("pin"), f: whole("pinw"), all: whole("pinw") == null } };
  let start = null;
  let res = null;                           // the results on screen: { q, body, frames, N, W, F, cache }

  // ------------------------------------------------------- the query ---
  const seq = h("textarea", { id: "seq", rows: 3, class: "mono", spellcheck: "false", autocapitalize: "off", autocorrect: "off", autocomplete: "off", value: q.seq });
  const slider = h("input", { type: "range", min: 1, max: 100, value: want, "aria-label": "Window, residues, slider" });
  const w = h("input", { id: "w", type: "number", inputmode: "numeric", min: 1, max: 100, step: 1, value: want, class: "mono" });
  const seqError = h("p", { id: "seq-error", class: "error", role: "alert" }), wError = h("p", { id: "w-error", class: "error", role: "alert" });
  const file = h("input", { type: "file", class: "sr", tabindex: "-1", "aria-hidden": "true", accept: ".fa,.fasta,.faa,.txt,.seq", onchange: () => { readFiles(file.files); file.value = ""; } });
  const open = h("button", { class: "btn main", hidden: true, onclick: () => openEntry() });
  const sentenceBox = h("div", { class: "sentence" }), status = h("div", { class: "status" });
  const flag = (input, box, message) => {
    box.textContent = message || "";
    if (message) { input.setAttribute("aria-invalid", "true"); input.setAttribute("aria-describedby", box.id); }
    else { input.removeAttribute("aria-invalid"); input.removeAttribute("aria-describedby"); }
    return !!message;
  };
  const tell = (text, button) => status.replaceChildren(...text ? [h("span", button !== undefined ? { role: "alert" } : {}, text)] : [], ...button ? [button] : []);

  let timer = 0, runCtl = new AbortController(), push = false, delta = null;
  const drawSentence = focus => {
    replace(sentenceBox, filterSentence(q, i, (n, removed) => {
      delta = res && !st.box && figure ? { key: selKey(st), from: figure.matches } : null;
      q = { ...n, seq: q.seq, w: q.w };
      drawSentence(removed && "edit-" + removed);
      update(0);
    }));
    if (focus) (sentenceBox.querySelector(`[data-key="${CSS.escape(focus)}"]`) || sentenceBox.querySelector('[data-key="all"]')).focus({ preventScroll: true });
  };
  // Waits, then runs; a newer change replaces an older one
  function update(wait) {
    clearTimeout(timer);
    runCtl.abort();
    if (wait) { tell("Waiting"); timer = setTimeout(run, wait); } else run();
  }
  const pause = ms => update(Math.min(want, seq.value.trim().length) < 4 ? 1000 : ms);

  function readQuery(strict) {
    const text = seq.value;
    if (isPdbId(text)) { flag(seq, seqError); return false; }
    const r = cleanSequence(text), size = Number(w.value);
    const empty = !text.trim();
    if (empty && !strict) { flag(seq, seqError); return false; }
    const max = i.limits.sequence;
    if (flag(seq, seqError, r.error || (r.seq.length > max ? `${plural(r.seq.length, "residue")}; the limit is ${num(max)}.` : ""))) return false;
    if (flag(w, wError, w.value.trim() && Number.isInteger(size) && size >= 1 && size <= i.limits.window ? "" : `Enter a whole number from 1 to ${i.limits.window}.`)) return false;
    q.w = Math.min(want, r.seq.length);
    q.seq = r.seq;
    slider.max = Math.min(i.limits.window, r.seq.length);
    slider.value = q.w;
    if (document.activeElement !== w) w.value = q.w;
    return true;
  }
  const same = () => res && !res.stale && JSON.stringify(toBody(q, i.options.methods)) === JSON.stringify(res.body);

  async function run(strict = false) {
    clearTimeout(timer);
    runCtl.abort();
    runCtl = new AbortController();
    const mine = runCtl.signal;
    if (!readQuery(strict)) { work.removeAttribute("aria-busy"); return tell(""); }
    if (same()) { work.removeAttribute("aria-busy"); tell(want > q.w ? `Window set to ${q.w}.` : ""); return; }
    tell("Updating");
    work.setAttribute("aria-busy", "true");
    const query = copy(q);
    try {
      await complete(query, mine);
      q.organisms = query.organisms; q.targets = query.targets;
      drawSentence();
      const body = toBody(q, i.options.methods);
      const [found, structure] = await Promise.all([getJson("search", body, mine), getJson("structure", body, mine)]);
      if (mine.aborted || signal.aborted) return;
      if (res && res.q.seq !== query.seq) { st.r = st.f = st.box = st.pin = null; st.all = true; delta = null; }
      st.offset = 0;
      // Back returns to the previous sequence or filters; a new window size alone adds no step
      push = !!res && JSON.stringify({ ...res.body, window: 0 }) !== JSON.stringify({ ...body, window: 0 });
      res = { q: query, body, frames: found.frames, structure: structure.residues, N: query.seq.length, W: query.w, F: found.frames.length, cache: new Map() };
      work.removeAttribute("aria-busy");
      tell(want > q.w ? `Window set to ${q.w}.` : "");
      show();
    } catch (e) {
      if (stopped(e) || mine.aborted) return;
      failed(e);
    }
  }
  function failed(e) {
    work.removeAttribute("aria-busy");
    if (res) { res.stale = true; work.classList.add("stale"); }
    const prefix = res ? "Showing the previous results. " : "";
    if (/longer window/.test(e.message)) { flag(w, wError, e.message); return tell(prefix.trim(), null); }
    if (/target/i.test(e.message) && q.targets) {
      return tell(prefix + e.message, h("button", { class: "btn", onclick: ev => openEditor(["targets"], { ...q, targets: null }, n => { q = { ...n, seq: q.seq, w: q.w }; drawSentence(); update(0); }, ev.currentTarget) }, "Upload again"));
    }
    tell(prefix + e.message, e.status >= 400 && e.status < 500 ? null : h("button", { class: "btn", onclick: () => run() }, "Try again"));
  }

  async function readFiles(files) {
    if (!files.length) return;
    const bad = m => flag(seq, seqError, m);
    if (files.length > 1) return bad("Drop one file.");
    if (files[0].size > MAX_FILE) return bad("The file is larger than 1 MB.");
    const text = await files[0].text();
    if (text.includes("\0")) return bad("That file is not text.");
    const r = cleanSequence(text);
    if (r.error) return bad(r.error);
    seq.value = r.seq;
    typed();
    update(0);
  }
  async function openEntry() {
    const id = seq.value.trim().toUpperCase();
    try { await getJson(`protein/${encodeURIComponent(id)}?residues=false`, undefined, signal); go("#/protein/" + encodeURIComponent(id)); }
    catch (e) { if (!stopped(e)) flag(seq, seqError, e.message); }
  }
  function typed() {
    const id = isPdbId(seq.value);
    open.hidden = !id;
    if (id) { open.textContent = `Open ${seq.value.trim().toUpperCase()}`; clearTimeout(timer); runCtl.abort(); work.removeAttribute("aria-busy"); flag(seq, seqError); tell(""); }
    return id;
  }
  seq.addEventListener("input", e => { if (!typed()) { if (/^insertFrom(Paste|Drop)/.test(e.inputType)) update(0); else pause(400); } });
  seq.addEventListener("blur", () => { if (!seq.value.trim()) flag(seq, seqError, "Enter a sequence."); });
  seq.addEventListener("keydown", e => {
    if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
    e.preventDefault();
    if (isPdbId(seq.value)) openEntry(); else { clearTimeout(timer); run(true); }
  });
  seq.addEventListener("dragover", e => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); seq.classList.add("drop"); } });
  for (const t of ["dragleave", "drop"]) seq.addEventListener(t, () => seq.classList.remove("drop"));
  seq.addEventListener("drop", e => { if (e.dataTransfer.files.length) { e.preventDefault(); readFiles(e.dataTransfer.files); } });
  slider.addEventListener("input", () => { want = slider.valueAsNumber; w.value = want; flag(w, wError); if (!isPdbId(seq.value)) pause(300); });
  w.addEventListener("input", () => {
    if (!Number.isInteger(w.valueAsNumber) || w.valueAsNumber < 1 || w.valueAsNumber > i.limits.window) {
      clearTimeout(timer); runCtl.abort(); work.removeAttribute("aria-busy"); tell("");
      return flag(w, wError, `Enter a whole number from 1 to ${i.limits.window}.`);
    }
    flag(w, wError);
    want = w.valueAsNumber; slider.value = want;
    if (!isPdbId(seq.value)) pause(300);
  });
  w.addEventListener("blur", () => { if (!w.hasAttribute("aria-invalid") && res) w.value = q.w; });
  for (const x of [w, slider]) x.addEventListener("keydown", e => { if (e.key === "Enter") { clearTimeout(timer); run(true); } });

  // ----------------------------------------------------- the results ---
  const stripBox = h("section", { class: "sequence", "aria-label": "Sequence" }), picker = h("section", { class: "picker", "aria-label": "Residue and window" });
  const details = h("section", { class: "details", "aria-label": "Matches at this residue" }), matchesBox = h("section", { class: "matches", "aria-labelledby": "mh" });
  const plot = anglePlot({ onselect: b => { st.box = b; st.offset = 0; delta = null; remember(); drawSelection(); loadSelected(); loadMatches(); } });
  const pinned = anglePlot(), name = h("div", { class: "ptitle" }), pinName = h("div", { class: "ptitle" });
  const pinBox = h("div", { class: "one", hidden: true }, pinName, pinned.el), figureError = h("div", {}), selection = h("div", { class: "selection" });
  const axis = k => h("label", {}, k, h("select", { onchange: e => { st[k] = e.target.value; st.box = null; plot.box(null); st.offset = 0; delta = null; remember(); drawSelection(); loadFigure(); loadPinned(); loadMatches(); } },
    i.options.angles.map(a => h("option", { value: a, selected: a === st[k] }, ANGLES[a]))));
  const kinds = [["density", "Density"], ["counts", "Counts"]].map(([k, t]) => h("button", { class: "toggle", onclick: () => { st.view = k; setView(); remember(); } }, t));
  const smoothValue = h("output", { class: "mono" }), smooth = h("input", { type: "range", min: 5, max: 30, value: st.sigma, oninput: () => { st.sigma = smooth.valueAsNumber; setView(); remember(); } });
  const smoothBox = h("label", { class: "smooth" }, "Smoothing", smooth, smoothValue);
  const area = h("button", { class: "toggle", "aria-pressed": "false", onclick: () => { const on = area.getAttribute("aria-pressed") !== "true"; area.setAttribute("aria-pressed", String(on)); plot.touchSelect(on); } }, "Select area");
  const pngOf = (p, s) => h("button", { class: "btn", onclick: async () => save(await p.png(`${who(s())}, ${s().all ? "all windows" : "window " + (s().f + 1)}`), `pdbmine_${res.q.seq[s().r]}${s().r + 1}_${st.x}_${st.y}_${st.view}.png`) }, "PNG");
  const fig = h("section", { class: "fig", "aria-label": "Plot" }, h("div", { class: "plots" }, pinBox, h("div", { class: "one" }, name, plot.el, selection)), figureError,
    h("div", { class: "axes" }, axis("x"), axis("y"), h("div", { class: "seg", role: "group", "aria-label": "View" }, kinds), smoothBox), h("div", { class: "axes" }, area, pngOf(plot, () => st)));
  const none = h("p", { class: "pad", hidden: true }, "No matches in any window.");
  const work = h("div", { class: "work", hidden: true }, stripBox, none, picker, fig, details, matchesBox);

  main.replaceChildren(h("h1", { class: "sr" }, "Search"),
    h("div", { class: "band" }, h("section", { class: "query", "aria-label": "Query" },
      h("div", {}, h("div", { class: "field" }, h("div", { class: "over" }, h("label", { for: "seq" }, "Sequence or PDB ID"), open, h("button", { class: "btn", onclick: () => file.click() }, "Choose file"), file), seq, seqError),
        h("div", { class: "field" }, h("label", { for: "w" }, "Window, residues"), h("div", { class: "winrow" }, slider, w), wError)),
      h("div", {}, sentenceBox, status))), work);
  scrollTo(0, 0);
  drawSentence();
  setView();

  const who = s => residueName(res.q.seq[s.r], s.r);
  const selKey = s => `${s.r},${s.all ? "all" : s.f}`;
  const covering = r => { const o = []; for (let f = Math.max(0, r - res.W + 1); f <= Math.min(r, res.F - 1); f++) o.push(f); return o; };
  const target = r => {                     // what choosing residue r selects
    const c = covering(r);
    return c.includes(st.f) ? { r, f: st.f, all: st.all } : { r, f: c.find(f => res.frames[f].matches) ?? c[0], all: true };
  };
  // The address always describes the results on screen, so a query that failed is not in it
  function remember() {
    const p = toParams(res.q);
    if (st.r != null) p.set("r", st.r + 1);
    if (st.f != null) p.set("window", st.f + 1);
    if (!st.all) p.set("only", 1);
    if (st.x !== "phi") p.set("x", st.x);
    if (st.y !== "psi") p.set("y", st.y);
    if (st.view !== "density") p.set("view", st.view);
    if (st.sigma !== 9) p.set("sm", st.sigma);
    if (st.box) p.set("box", st.box.join(","));
    if (st.pin) { p.set("pin", st.pin.r + 1); if (!st.pin.all) p.set("pinw", st.pin.f + 1); }
    last = p.toString();
    if (example && start == null) start = last;
    history[push ? "pushState" : "replaceState"](null, "", example && last === start ? "#/" : "#/?" + last);
    push = false;
  }
  function setView() {
    kinds.forEach((b, k) => b.setAttribute("aria-pressed", String((k ? "counts" : "density") === st.view)));
    smoothValue.textContent = st.sigma + "°";
    plot.view(st.view, st.sigma); pinned.view(st.view, st.sigma);
    smoothBox.classList.toggle("off", !plot.shaped);
    smooth.disabled = !plot.shaped;
  }

  let strip = null, figure = null, chosen = null;    // figure: the density answer on screen; chosen: counts inside the box
  function show() {
    const { frames, N, F, W } = res, most = Math.max(...frames.map(f => f.matches));
    work.hidden = false;
    work.classList.remove("stale");
    const total = frames.reduce((t, f) => t + f.matches, 0);
    say(most ? `${plural(total, "match", "matches")} in ${plural(F, "window")}` : "No matches in any window.");
    const first = Math.max(0, frames.findIndex(f => f.matches));
    if (st.r == null || st.r >= N) { st.f = st.f != null && st.f < F ? st.f : first; st.r = Math.min(N - 1, st.f + Math.floor((W - 1) / 2)); }
    if (!covering(st.r).includes(st.f)) Object.assign(st, target(st.r));
    if (st.pin && st.pin.r >= N) st.pin = null;
    if (st.pin && !st.pin.all && !covering(st.pin.r).includes(st.pin.f)) st.pin = { r: st.pin.r, f: covering(st.pin.r)[0], all: true };
    strip = sequence(res, most, r => pick(r), preview);
    stripBox.replaceChildren(strip.el);
    none.hidden = !!most;
    for (const x of [picker, fig, details, matchesBox]) x.hidden = !most;
    if (!most) { strip.select(-1, -1); document.title = "PDBMine"; return remember(); }
    changed(true);
  }
  function pick(r) { const t = target(r), moved = t.f !== st.f; Object.assign(st, t); go2(moved); }
  function pickWindow(f) { const moved = f != null && f !== st.f; st.all = f == null; if (f != null) st.f = f; go2(moved); }
  function go2(moved) { delta = null; if (moved || st.box) st.offset = 0; changed(moved || !!st.box); }
  function changed(rows) {
    previewing = null;
    strip.select(st.r, st.f, st.pin?.r);
    strip.reveal();
    document.title = who(st) + ", PDBMine";
    remember();
    drawPicker(); drawSelection(); layoutPin(); loadFigure(); loadPinned();
    if (rows) loadMatches(); else if (page) drawMatches();
  }

  // Answers are kept, so going back to a residue is instant
  const density = (s, signal2) => {
    const r = res, key = [selKey(s), st.x, st.y].join();
    if (r.cache.has(key)) return r.cache.get(key);
    return getJson("density", { ...r.body, residue: s.r, ...(s.all ? {} : { frame: s.f }), x: st.x, y: st.y, fine_bins: 180, points: 5000 }, signal2).then(d => {
      r.cache.set(key, d);
      if (r.cache.size > 150) r.cache.delete(r.cache.keys().next().value);
      return d;
    });
  };
  const axes = () => [ANGLES[st.x], ANGLES[st.y]];
  const label = s => `${axes()[0]} and ${axes()[1]} of ${who(s)}, `;
  const paint = (p, s, d) => { p.view(st.view, st.sigma); p.set(d, axes(), label(s) + plural(d.with_angles, "match", "matches")); };
  const heading = (box, s, d, ...buttons) => replace(box, h("h2", {}, who(s)), h("span", { class: "mono" }, s.all ? "all windows" : `window ${s.f + 1}`), d ? h("span", { class: "mono" }, plural(d.matches, "match", "matches")) : null, h("span", { class: "tools" }, buttons));
  const isPinned = () => st.pin && selKey(st.pin) === selKey(st);

  let figCtl = new AbortController(), selCtl = new AbortController(), pinCtl = new AbortController(), matchCtl = new AbortController(), preCtl = new AbortController();
  signal.addEventListener("abort", () => { clearTimeout(timer); clearTimeout(rest); for (const c of [runCtl, figCtl, selCtl, pinCtl, matchCtl, preCtl]) c.abort(); });
  async function loadFigure() {
    figCtl.abort();
    figCtl = new AbortController();
    const mine = figCtl.signal, s = { r: st.r, f: st.f, all: st.all };
    fig.setAttribute("aria-busy", "true"); details.setAttribute("aria-busy", "true");
    chosen = null;
    if (st.box) loadSelected();
    try {
      const d = await density(s, mine);
      if (mine.aborted) return;
      figureError.replaceChildren();
      figure = d;
      if (delta && delta.key !== selKey(s)) delta = null;
      if (delta && delta.from !== d.matches) say(`Matches changed from ${num(delta.from)} to ${num(d.matches)}`);
      if (!previewing) drawFigure();
      drawDetails();
    } catch (e) {
      if (stopped(e)) return;
      figure = delta = null;
      plot.clear();
      heading(name, st, null);
      details.replaceChildren();
      figureError.replaceChildren(problem(e.message, loadFigure));
    }
    fig.removeAttribute("aria-busy"); details.removeAttribute("aria-busy");
  }
  function drawFigure() {
    paint(plot, st, figure);
    plot.box(st.box);
    setView();
    if (marked) plot.mark(marked);
    heading(name, st, figure, h("button", { class: "toggle", "data-key": "pin", "aria-pressed": String(!!isPinned()), "aria-label": `Pin ${who(st)}`, onclick: () => {
      st.pin = isPinned() ? null : { r: st.r, f: st.f, all: st.all };
      strip.select(st.r, st.f, st.pin?.r); remember(); layoutPin(); loadPinned(); drawFigure();
    } }, "Pin"));
  }
  async function loadSelected() {
    selCtl.abort();
    selCtl = new AbortController();
    chosen = null;
    if (!st.box) return drawDetails();
    const mine = selCtl.signal;
    details.setAttribute("aria-busy", "true");
    try {
      const d = await getJson("density", { ...res.body, residue: st.r, ...(st.all ? {} : { frame: st.f }), x: st.x, y: st.y, region: region() }, mine);
      if (mine.aborted) return;
      chosen = d.selected;
      drawDetails();
      say(plural(chosen.matches, "match", "matches") + " in the selection");
    } catch (e) { if (!stopped(e)) details.replaceChildren(problem(e.message, loadSelected)); }
    details.removeAttribute("aria-busy");
  }
  const region = () => ({ residue: st.r, x: st.x, y: st.y, x_range: st.box.slice(0, 2), y_range: st.box.slice(2) });
  function layoutPin() {
    const two = !!st.pin && !isPinned();
    pinBox.hidden = !two;
    work.classList.toggle("pinned", two);
    const cap = two || side.matches ? 7 : 8;
    plot.cap(cap); pinned.cap(cap);
  }
  async function loadPinned() {
    pinCtl.abort();
    pinCtl = new AbortController();
    if (!st.pin || isPinned()) return;
    const mine = pinCtl.signal, s = st.pin;
    const unpin = () => { st.pin = null; strip.select(st.r, st.f); remember(); layoutPin(); if (figure) drawFigure(); name.querySelector("button")?.focus({ preventScroll: true }); };
    try {
      const d = await density(s, mine);
      if (mine.aborted) return;
      paint(pinned, s, d);
      heading(pinName, s, d, pngOf(pinned, () => s), h("button", { class: "btn", "data-key": "unpin", "aria-label": `Unpin ${who(s)}`, onclick: unpin }, "Unpin"));
    } catch (e) { if (!stopped(e)) pinned.clear(e.message); }
  }
  const side = matchMedia("(min-width: 1160px)");
  side.addEventListener("change", () => { if (res) { layoutPin(); if (page) drawMatches(); } }, { signal });

  // Resting on a residue shows its plot; leaving brings the chosen one back
  let previewing = null, rest = 0;
  function preview(r) {
    clearTimeout(rest);
    preCtl.abort();
    if (r == null || r === st.r) { if (previewing) { previewing = null; if (figure) drawFigure(); } return; }
    const s = target(r), draw = d => {
      if (!d.counts) return;
      previewing = s;
      plot.box(null);
      paint(plot, s, d);
      replace(name, h("h2", {}, `Preview ${who(s)}`), h("span", { class: "mono" }, s.all ? "all windows" : `window ${s.f + 1}`), h("span", { class: "mono" }, plural(d.matches, "match", "matches")), h("span", { class: "tools" }, h("button", { class: "toggle", disabled: true }, "Pin")));
    };
    const have = res.cache.get([selKey(s), st.x, st.y].join());
    if (have) return draw(have);
    rest = setTimeout(async () => {
      preCtl = new AbortController();
      const mine = preCtl.signal;
      try { const d = await density(s, mine); if (!mine.aborted) draw(d); } catch { /* the chosen plot stays */ }
    }, 150);
  }

  function drawPicker() {
    const c = covering(st.r), { frames, N, W } = res;
    const windows = W <= 12 ? c.map(k => h("button", { class: "toggle", "aria-pressed": String(!st.all && k === st.f), "data-key": "w" + k, "aria-label": `Window ${k + 1}, ${frames[k].sequence}, ${plural(frames[k].matches, "match", "matches")}`, onclick: () => pickWindow(k) }, `${k + 1} `, h("span", { class: "mono" }, frames[k].sequence))) :
      h("select", { "aria-label": "Window", "data-key": "wsel", onchange: e => pickWindow(e.target.value === "" ? null : +e.target.value) }, h("option", { value: "", selected: st.all }, "Window"),
        c.map(k => h("option", { value: k, selected: !st.all && k === st.f }, `${k + 1}  ${frames[k].sequence.slice(0, 12)}…`)));
    const step = (to, text, arrow) => h("button", { class: "btn step", disabled: to < 0 || to >= N, "aria-label": text, "data-key": text, onclick: () => pick(to) }, arrow);
    replace(picker, h("div", { class: "residue" }, step(st.r - 1, "Previous residue", "←"), h("p", { class: "big" }, who(st)), step(st.r + 1, "Next residue", "→")),
      h("div", { class: "windows", role: "group", "aria-label": "Windows" }, h("button", { class: "toggle", "aria-pressed": String(st.all), "data-key": "wall", onclick: () => pickWindow(null) }, "All windows"), windows));
  }
  function drawSelection() {
    replace(selection, st.box ? [h("span", { class: "mono" }, extent(st.box, axes())), h("button", { class: "btn", "data-key": "clear", onclick: () => { st.box = null; plot.box(null); st.offset = 0; remember(); drawSelection(); loadSelected(); loadMatches(); plot.canvas.focus({ preventScroll: true }); } }, "Clear selection")] : null);
  }
  function drawDetails() {
    if (!figure || (st.box && !chosen)) return;
    const d = figure, s = st.box ? chosen : null, f = res.frames[st.f];
    const count = (n, one, many = one) => h("div", {}, h("b", { class: "mono" }, typeof n === "number" ? num(n) : n), n === 1 ? one : many);
    const shift = !s && delta && delta.from !== d.matches ? h("span", {}, num(delta.from), h("span", { class: "arrow" }, " → "), num(d.matches)) : null;
    replace(details, h("div", { class: "tallies" }, s ? count(`${num(s.matches)} of ${num(d.matches)}`, "matches") : count(shift || d.matches, "match", "matches"),
      s ? [count(s.chains, "chain", "chains"), count(s.entries, "entry", "entries")] : st.all ? null : [count(f.chains, "chain", "chains"), count(f.entries, "entry", "entries")],
      d.with_angles < d.matches && !s ? count(d.with_angles, "with both angles") : null),
    (s || d).matches ? structureBar((s || d).ss, (s || d).ss_missing) : null);
  }

  // ----------------------------------------------------- the matches ---
  let page = null, marked = null;
  async function loadMatches() {
    matchCtl.abort();
    matchCtl = new AbortController();
    const mine = matchCtl.signal;
    matchesBox.setAttribute("aria-busy", "true");
    try {
      const r = await getJson("matches", { ...res.body, frame: st.f, offset: st.offset, limit: PAGE, ...(st.box ? { region: region() } : {}) }, mine);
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
    const frag = page.sequence, short = frag.length > 24 ? `${frag.slice(0, 12)}…${frag.slice(-6)}` : frag, at = Math.max(0, Math.min(res.W - 1, st.r - page.frame));
    marked = null; plot.mark(null);
    const inside = st.box ? ", in selection" : "";
    const scope = h("select", { "aria-label": "Export", "data-key": "scope" }, h("option", { value: "one" }, `Window ${page.frame + 1}${inside}`), h("option", { value: "all" }, `All windows${inside}`));
    const exportError = h("div", {});
    const save1 = format => h("button", { class: "btn", "data-key": format, onclick: async e => {
      const b = e.currentTarget, text = b.textContent;
      b.disabled = true; b.textContent = "Exporting"; say("Exporting"); exportError.replaceChildren();
      try {
        await download(await api("export", { ...res.body, format, ...(scope.value === "one" ? { frame: page.frame } : {}), ...(st.box ? { region: region() } : {}) }, signal), "pdbmine." + (format === "v1" ? "tar" : format));
        say("Exported");
      } catch (x) { if (!stopped(x)) exportError.replaceChildren(problem(x.message)); }
      b.disabled = false; b.textContent = text;
    } }, { csv: "CSV", parquet: "Parquet", v1: "v1 format" }[format]);
    const turn = o => { st.offset = o; loadMatches().then(() => { if (matchesBox.getBoundingClientRect().top < 0) matchesBox.scrollIntoView(); }); };
    const names = [`φ at ${page.frame + at + 1}`, `ψ at ${page.frame + at + 1}`], ens = page.matches.some(m => m.model !== 1);
    const cols = ["Entry", "Chain", ens ? "Model" : null, res.q.conformers !== "first" ? "Conformation" : null, "Organism", "Resolution", "Position", ...names, "Structure"].filter(Boolean);
    const cell = (m, c) => {
      const r = m.residues, mono = x => h("td", { class: "mono", "data-label": c }, x);
      if (c === "Entry") return h("td", { class: "entry" }, h("a", { tabindex: "-1", href: `#/protein/${m.entry}?chain=${encodeURIComponent(m.label_chain)}&at=${r.seq_position[0]}` }, m.entry));
      if (c === "Chain") return h("td", { "data-label": c }, m.chain);
      if (c === "Model") return mono(m.model);
      if (c === "Conformation") return h("td", { "data-label": c }, m.conformation);
      if (c === "Organism") return h("td", { class: "wrap" }, organism(m.organism));
      if (c === "Resolution") return mono(m.resolution == null ? "–" : m.resolution.toFixed(2) + " Å");
      if (c === "Position") return mono(minus(r.author_number[0]) + (r.insertion_code[0] || ""));
      if (c === "Structure") return h("td", { class: "mono break", "data-label": c }, r.ss.map(x => x || "·").join(""));
      return mono(deg((c === names[0] ? r.phi : r.psi)[at]));
    };
    const body = h("tbody", {}, page.matches.map((m, k) => h("tr", { tabindex: k ? "-1" : "0", "data-row": k }, cols.map(c => cell(m, c)))));
    rowKeys(body, k => [page.matches[k].residues[st.x][at], page.matches[k].residues[st.y][at]]);
    replace(matchesBox, h("div", { class: "bar" }, h("h2", { id: "mh" }, `${short}, window ${page.frame + 1}`),
      page.total ? [pager(page.offset, PAGE, page.total, turn), h("span", { class: "tools" }, res.F > 1 ? scope : null, save1("csv"), save1("parquet"), save1("v1"))] : null), exportError,
      page.total ? h("table", { class: "rows" }, h("caption", { class: "sr" }, `Matches for ${short}`), h("thead", {}, h("tr", {}, cols.map(c => h("th", { scope: "col" }, c)))), body) :
        h("p", { class: "pad" }, st.box ? "No matches in the selection." : `No matches for ${short} with these filters.`));
  }
  // Pointing at, focusing or tapping a row marks its angles on the plot
  function rowKeys(body, anglesOf) {
    const rows = [...body.children];
    let kept = null;
    const mark = tr => { marked = tr ? anglesOf(+tr.dataset.row) : null; if (!previewing) plot.mark(marked); };
    const keep = tr => {
      kept?.classList.remove("mark"); kept?.querySelector(".show")?.remove();
      kept = tr === kept ? null : tr;
      if (kept) {
        kept.classList.add("mark");
        if (!side.matches || work.classList.contains("pinned")) kept.querySelector(".entry").append(h("button", { class: "btn show", onclick: () => plot.el.scrollIntoView({ block: "center" }) }, "Show on plot"));
      }
      mark(kept);
    };
    body.addEventListener("pointerover", e => { if (e.pointerType === "mouse") mark(e.target.closest("tr")); });
    body.addEventListener("pointerleave", e => { if (e.pointerType === "mouse") mark(kept); });
    body.addEventListener("click", e => { if (!e.target.closest("a, button") && !String(getSelection())) keep(e.target.closest("tr")); });
    body.addEventListener("focusin", e => { mark(e.target.closest("tr")); });
    body.addEventListener("focusout", e => { if (!body.contains(e.relatedTarget)) mark(kept); });
    body.addEventListener("keydown", e => {
      const tr = e.target.closest("tr"), k = rows.indexOf(tr);
      if (e.key === "Enter" && e.target === tr) { e.preventDefault(); return tr.querySelector("a").click(); }
      if (e.key === "Escape") return kept && keep(kept);
      const to = { ArrowUp: k - 1, ArrowDown: k + 1, Home: 0, End: rows.length - 1, PageUp: Math.max(0, k - 10), PageDown: Math.min(rows.length - 1, k + 10) }[e.key];
      if (to == null) return;
      e.preventDefault();
      if (rows[to]) { tr.tabIndex = -1; rows[to].tabIndex = 0; rows[to].focus(); }
    });
  }
  await run();
}

// The sequence as text: one tab stop, arrows to move. Under each letter, its usual structure and a bar for the window starting there.
function sequence({ q, frames, structure, W }, most, onpick, onpreview) {
  const seq = q.seq, box = h("div", { class: "lines", role: "group", "aria-label": "Residues" });
  const cells = [...seq].map((a, i) => {
    const n = frames[i]?.matches || 0, t = { helix: 0, strand: 0, other: 0 };
    for (const [c, k] of Object.entries(structure[i].ss)) t[groupOf(c)] += k;
    const top = Object.entries(t).sort((x, y) => y[1] - x[1])[0], g = top[1] ? top[0] : null;
    const c = h("button", { tabindex: "-1", "aria-pressed": "false" },
      h("span", { class: "l" }, a), h("span", { class: "ss " + (g || "") }), h("span", { class: "u" }, h("i", n ? { style: { height: Math.max(1, 15 * n / most) + "px" } } : {})));
    c.name = residueName(a, i) + (g ? `, ${g}` : "") + (i < frames.length ? `, window ${i + 1}, ${plural(n, "match", "matches")}` : "");
    c.setAttribute("aria-label", c.name);
    c.i = i;
    return c;
  });
  let per = 0, now = -1, frame = -1, pin = -1;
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
    reveal();
  }
  const jump = h("input", { type: "number", min: 1, max: seq.length, "aria-label": "Residue", placeholder: "Residue" });
  const el = h("div", {},
    h("div", { class: "skey mono" }, h("span", {}, `Bars: matches per window, most ${num(most)}`), h("span", { class: "key" }, GROUPS.map(([k, t]) => h("span", {}, h("i", { class: "ss " + k }), t)))),
    h("form", { class: "jump", onsubmit: e => {
      e.preventDefault();
      const r = jump.valueAsNumber;
      if (r >= 1 && r <= seq.length) onpick(Math.floor(r) - 1);
    } }, jump, h("button", { class: "btn" }, "Go")), box);
  new ResizeObserver(layout).observe(box);
  function reveal() {
    const c = cells[now];
    if (!c || !el.classList.contains("long")) return;
    const a = c.getBoundingClientRect(), b = box.getBoundingClientRect();
    if (a.top < b.top) box.scrollTop -= b.top - a.top; else if (a.bottom > b.bottom) box.scrollTop += a.bottom - b.bottom;
  }
  if (most) {
    box.addEventListener("click", e => { const c = e.target.closest("button"); if (c) onpick(c.i); });
    box.addEventListener("pointerover", e => { if (e.pointerType === "mouse") { const c = e.target.closest("button"); if (c) onpreview(c.i); } });
    box.addEventListener("pointerleave", () => onpreview(null));
    box.addEventListener("focusin", e => { if (e.target.matches(":focus-visible")) onpreview(e.target.i); });
    box.addEventListener("focusout", e => { if (!box.contains(e.relatedTarget)) onpreview(null); });
  }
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
    select(r, f, p = -1) {
      if (now >= 0) { cells[now].classList.remove("on"); cells[now].setAttribute("aria-pressed", "false"); }
      cells.forEach(c => { c.tabIndex = -1; });
      if (f !== frame) {
        for (let i = Math.max(0, frame); frame >= 0 && i < frame + W; i++) cells[i].classList.remove("inw", "w0");
        for (let i = f; f >= 0 && i < f + W; i++) cells[i].classList.add("inw");
        if (f >= 0) cells[f].classList.add("w0");
      }
      if (pin >= 0) { cells[pin].classList.remove("pin"); cells[pin].setAttribute("aria-label", cells[pin].name); }
      if (p >= 0) { cells[p].classList.add("pin"); cells[p].setAttribute("aria-label", cells[p].name + ", pinned"); }
      [now, frame, pin] = [r, f, p];
      if (r >= 0) { cells[r].classList.add("on"); cells[r].setAttribute("aria-pressed", "true"); }
      cells[Math.max(0, r)].tabIndex = 0;
    },
  };
}
