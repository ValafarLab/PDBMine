// The search page: one live page. The query is in the header; everything below follows it.
import { ANGLES, GROUPS, api, deg, disclosure, download, getJson, h, info, minus, num, organism, pager, plural, problem, replace, residueName, save, say, structureTable } from "./ui.js";
import { changes, cleanSequence, copy, fromParams, isPdbId, toBody, toParams } from "./query.js";
import { filterSentence, openEditor } from "./filters.js";
import { anglePlot, extent, MIN_SHAPE } from "./plot.js";
import { smooth as spread } from "./kde.js";
import { landscape } from "./landscape.js";

const PAGE = 10, EXAMPLE = { seq: "MQIFVKTLTGKTITLEVEPSDTIENVKAKIQDKEGIPPDQQRLIFAGKQLEDGRTLSDYNIQKESTLHLVLRLRGG", w: 5, r: 10 };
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
  const boxOf = t => { const v = (t || "").split(",").map(Number); return v.length === 4 && v.every(x => Number.isFinite(x) && Math.abs(x) <= 180) && v[0] !== v[1] && v[2] !== v[3] ? v : null; };
  const sm = Number(params.get("sm"));
  const st = { r: example ? EXAMPLE.r - 1 : whole("r"), f: whole("window"), all: !params.has("only"), x: angle("x", "phi"), y: angle("y", "psi"), box: boxOf(params.get("box")), offset: 0,
    view: params.get("view") === "counts" ? "counts" : "density", sigma: Number.isInteger(sm) && sm >= 5 && sm <= 30 ? sm : 9,
    pin: whole("pin") == null ? null : { r: whole("pin"), f: whole("pinw"), all: whole("pinw") == null } };
  let start = null;
  let res = null;                           // the results on screen: { q, body, frames, N, W, F, cache }

  // ------------------------------------------------------- the query ---
  const seq = h("textarea", { id: "seq", rows: 1, class: "mono", spellcheck: "false", autocapitalize: "off", autocorrect: "off", autocomplete: "off", value: q.seq });
  const w = h("input", { id: "w", type: "number", inputmode: "numeric", min: 1, max: 100, step: 1, value: want, class: "mono", "aria-label": "Window size, residues" });
  const seqError = h("p", { id: "seq-error", class: "error", role: "alert" }), wError = h("p", { id: "w-error", class: "error", role: "alert" });
  const file = h("input", { type: "file", class: "sr", tabindex: "-1", "aria-hidden": "true", accept: ".fa,.fasta,.faa,.txt,.seq", onchange: () => { readFiles(file.files); file.value = ""; } });
  const open = h("button", { class: "btn main", hidden: true, onmousedown: e => e.preventDefault(), onclick: () => openEntry() });
  const sentenceBox = h("div", { class: "sentence" }), busy = h("span", { class: "status" }), notice = h("div", { class: "notice" });
  const step = (d, sign, name) => h("button", { class: "qstep", "data-step": d, "aria-label": name, onclick: () => stepBy(d) }, sign);
  const less = step(-1, "−", "Decrease window size"), more = step(1, "+", "Increase window size");
  const ends = () => {
    less.setAttribute("aria-disabled", String(Number(w.value) <= 1));
    more.setAttribute("aria-disabled", String(Number(w.value) >= Math.min(i.limits.window, q.seq.length)));
  };
  function stepBy(d) {
    const from = Number.isInteger(w.valueAsNumber) ? w.valueAsNumber : q.w, to = Math.max(1, Math.min(i.limits.window, q.seq.length, from + d));
    if (to === w.valueAsNumber) return;
    want = to; w.value = to;
    flag(w, wError); ends();
    say(`Window size ${to}`);
    if (!isPdbId(seq.value)) pause(300);
  }
  // The sequence: one line at rest; while it is being edited, several lines over the page, so nothing below moves.
  // Pressing its buttons leaves the focus where it is, or the box would close before the click arrives.
  const choose = h("button", { class: "btn", "data-key": "file", onmousedown: e => e.preventDefault(), onclick: () => file.click() }, "Choose file");
  const extra = h("div", { class: "qmore", hidden: true }, open, choose, file);
  const qbox = h("div", { class: "qbox" }, h("label", { for: "seq" }, "Sequence or PDB ID"), seq, busy, seqError, extra);
  const isOpen = () => !extra.hidden;
  function grow() {
    seq.style.height = "";
    if (isOpen()) seq.style.height = Math.max(3, Math.min(8, Math.round((seq.scrollHeight - 10) / 24))) * 24 + 10 + "px";
  }
  function expand(on) {
    extra.hidden = !on;
    qbox.classList.toggle("open", on);
    grow();
    if (!on) seq.scrollTop = seq.scrollLeft = 0;
  }
  const flag = (input, box, message) => {
    box.textContent = message || "";
    if (message) { input.setAttribute("aria-invalid", "true"); input.setAttribute("aria-describedby", box.id); }
    else { input.removeAttribute("aria-invalid"); input.removeAttribute("aria-describedby"); }
    return !!message;
  };
  // Waiting and Updating have a place of their own in the header; anything else goes on a line under it
  const tell = (text, button) => {
    const short = text === "Waiting" || text === "Updating";
    if (button !== undefined) shut();       // or the open box would cover the message
    busy.textContent = short ? text : "";
    notice.replaceChildren(...text && !short ? [h("span", button !== undefined ? { role: "alert" } : {}, text)] : [], ...button ? [button] : []);
  };

  let quiet = false;                        // the field takes the focus without opening
  const shut = () => { if (qbox.contains(document.activeElement)) { quiet = true; seq.focus(); quiet = false; } expand(false); };
  let tidy = false;                         // replace what was pasted by the sequence read from it
  let timer = 0, runCtl = new AbortController(), push = false, delta = null;
  const filtered = (n, next) => {
    delta = res && !st.box && figure ? { key: selKey(st), from: figure.matches } : null;
    q = { ...n, seq: q.seq, w: q.w };
    drawSentence();
    if (next != null) (sentenceBox.querySelector(`[data-key="${CSS.escape("edit-" + next)}"]`) || filters).focus({ preventScroll: true });
    update(0);
  };
  const filters = h("button", { class: "btn", "data-key": "all", "aria-haspopup": "dialog", onclick: () => openEditor(null, q, filtered, filters) }, "Filters");
  const drawSentence = () => {
    replace(sentenceBox, filterSentence(q, i, filtered));
    const n = changes(q, i.options.methods).length;
    filters.textContent = n ? `Filters, ${n}` : "Filters";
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
    if (tidy) { tidy = false; if (seq.value !== r.seq) seq.value = r.seq; }
    if (document.activeElement !== w) w.value = q.w;
    ends(); grow();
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
      const [found, structure] = await Promise.all([getJson("search", body, mine), getJson("structure", { ...body, angles: ["phi", "psi"] }, mine)]);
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
    if (/upload them again/.test(e.message) && q.targets) {
      return tell(prefix + e.message, h("button", { class: "btn", onclick: ev => openEditor(["targets"], { ...q, targets: null }, n => { q = { ...n, seq: q.seq, w: q.w }; drawSentence(); update(0); }, ev.currentTarget) }, "Upload again"));
    }
    tell(prefix + e.message, e.status >= 400 && e.status < 500 ? null : h("button", { class: "btn", onclick: () => run() }, "Try again"));
  }

  async function readFiles(files) {
    if (!files.length) return;
    const bad = m => tell(m, null);     // the sequence in the field is still good
    if (files.length > 1) return bad("Drop one file.");
    if (files[0].size > MAX_FILE) return bad("The file is larger than 1 MB.");
    const text = await files[0].text();
    if (text.includes("\0")) return bad("That file is not text.");
    const r = cleanSequence(text);
    if (r.error) return bad(`The file was not used. ${r.error}`);
    seq.value = r.seq;
    grow(); typed();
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
  seq.addEventListener("input", e => { if (isOpen()) grow(); else expand(true); if (!typed()) { if (/^insertFrom(Paste|Drop)/.test(e.inputType)) { tidy = true; update(0); } else pause(400); } });
  // Entering the field from rest selects everything: it is there to be replaced
  const enter = () => { if (!quiet && !isOpen()) { expand(true); seq.select(); } };
  seq.addEventListener("focus", enter);
  seq.addEventListener("mousedown", e => { if (!isOpen() && !e.button) { e.preventDefault(); seq.focus(); enter(); } });
  qbox.addEventListener("focusout", e => {
    // Another window or the file picker in front keeps the focus here
    if (qbox.contains(e.relatedTarget) || qbox.contains(document.activeElement)) return;
    expand(false);
    if (!seq.value.trim()) flag(seq, seqError, "Enter a sequence.");
  });
  seq.addEventListener("keydown", e => {
    if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
    e.preventDefault();
    if (isPdbId(seq.value)) return openEntry();
    clearTimeout(timer); tidy = true; run(true);
    if (!seq.hasAttribute("aria-invalid") && !w.hasAttribute("aria-invalid")) expand(false);
  });
  for (const x of [qbox, w]) x.addEventListener("keydown", e => {
    if (e.key !== "Escape") return;
    if (x === qbox && isOpen()) { e.preventDefault(); shut(); }
    undo();
  });
  // What was refused goes back to what the results are for
  function undo() {
    const s = seq.hasAttribute("aria-invalid"), n = w.hasAttribute("aria-invalid");
    if (!res || !(s || n)) return;
    if (s) { seq.value = res.q.seq; flag(seq, seqError); }
    if (n) { want = res.W; w.value = want; flag(w, wError); ends(); }
    update(0);
  }
  seq.addEventListener("dragover", e => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); seq.classList.add("drop"); } });
  for (const t of ["dragleave", "drop"]) seq.addEventListener(t, () => seq.classList.remove("drop"));
  seq.addEventListener("drop", e => { if (e.dataTransfer.files.length) { e.preventDefault(); readFiles(e.dataTransfer.files); } });
  w.addEventListener("input", () => {
    if (!Number.isInteger(w.valueAsNumber) || w.valueAsNumber < 1 || w.valueAsNumber > i.limits.window) {
      clearTimeout(timer); runCtl.abort(); work.removeAttribute("aria-busy"); tell("");
      return flag(w, wError, `Enter a whole number from 1 to ${i.limits.window}.`);
    }
    flag(w, wError);
    want = w.valueAsNumber; ends();
    if (!isPdbId(seq.value)) pause(300);
  });
  w.addEventListener("blur", () => { if (!w.hasAttribute("aria-invalid") && res) { w.value = q.w; ends(); } });
  w.addEventListener("keydown", e => { if (e.key === "Enter") { clearTimeout(timer); run(true); } });

  // ----------------------------------------------------- the results ---
  const stripBox = h("section", { class: "sequence", "aria-labelledby": "sh" }), picker = h("section", { class: "picker", "aria-label": "Residue and window" });
  const tally = h("div", {}), matchesBox = h("section", { class: "matches", "aria-labelledby": "mh mw" });
  const plot = anglePlot({ ondraft: b => drawSelection(b || st.box), onselect: b => { st.box = b; st.offset = 0; delta = null; remember(); drawSelection(); loadSelected(); loadMatches(); } });
  const pinned = anglePlot(), name = h("div", { class: "ptitle" }), pinName = h("div", { class: "ptitle" }), plotTitle = h("h2", {}), pinTools = h("div", {});
  const pinBox = h("div", { class: "one", hidden: true }, pinName, pinned.el), figureError = h("div", {}), selection = h("div", { class: "selection", role: "group", "aria-label": "Selected area" });
  const axis = k => h("label", {}, k, h("select", { onchange: e => { st[k] = e.target.value; st.box = null; plot.box(null); st.offset = 0; delta = null; remember(); drawTitle(); drawSelection(); loadFigure(); loadPinned(); loadMatches(); } },
    i.options.angles.map(a => h("option", { value: a, selected: a === st[k] }, ANGLES[a]))));
  const kinds = [["density", "Density"], ["counts", "Counts"]].map(([k, t]) => h("button", { class: "toggle", onclick: () => { st.view = k; setView(); remember(); } }, t));
  const smoothValue = h("output", { class: "mono" }), smooth = h("input", { type: "range", min: 5, max: 30, value: st.sigma, oninput: () => { st.sigma = smooth.valueAsNumber; setView(); strip?.smooth(st.sigma); drawDetails(); remember(); } });
  const smoothBox = h("label", { class: "smooth" }, "Smoothing", smooth, smoothValue);
  const area = h("button", { class: "toggle touch", "aria-pressed": "false", onclick: () => { const on = area.getAttribute("aria-pressed") !== "true"; area.setAttribute("aria-pressed", String(on)); plot.touchSelect(on); } }, "Select area");
  const pngOf = (p, s) => h("button", { class: "btn", onclick: async () => save(await p.png(`${who(s())}, ${s().all ? "all windows" : "window " + (s().f + 1)}`), `pdbmine_${res.q.seq[s().r]}${s().r + 1}_${st.x}_${st.y}_${st.view}.png`) }, "PNG");
  const options = h("div", { class: "options" }, h("div", { class: "tools" }, axis("x"), axis("y")), smoothBox);
  const fig = h("section", { class: "fig", "aria-label": "Plot" }, h("div", { class: "figtop" }, plotTitle, pinTools), h("div", { class: "plots" }, pinBox, h("div", { class: "one" }, name, plot.el)), figureError,
    h("div", { class: "axes" }, h("div", { class: "seg", role: "group", "aria-label": "View" }, kinds), area, pngOf(plot, () => st), disclosure("options", "Plot options", options, false)), options, selection);
  const drawTitle = () => { plotTitle.textContent = st.x === "phi" && st.y === "psi" ? "Ramachandran plot" : `${ANGLES[st.x]} and ${ANGLES[st.y]} plot`; };
  const none = h("p", { class: "pad", hidden: true }, "No matches in any window.");
  const work = h("div", { class: "work", hidden: true }, stripBox, none, h("div", { class: "lower" }, picker, fig, matchesBox));

  const bar = h("div", { class: "qbar" }, h("div", { class: "qseq" }, qbox),
    h("div", { class: "qwin" }, h("div", { class: "qbox", role: "group", "aria-label": "Window size" }, h("label", { for: "w" }, "Window size"), h("div", { class: "stepper" }, less, w, more), wError)), filters);
  const slot = document.getElementById("query");
  slot.replaceChildren(h("section", { "aria-label": "Query" }, bar, notice, sentenceBox));
  slot.parentElement.classList.add("searching");
  signal.addEventListener("abort", () => strip?.stop());
  ends();
  main.replaceChildren(h("h1", { class: "sr" }, "Search"), work);
  scrollTo(0, 0);
  drawSentence();
  drawTitle();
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
    strip?.stop();
    strip = landscape(res, most, st.sigma, r => pick(r), preview);
    stripBox.replaceChildren(strip.el);
    none.hidden = !!most;
    for (const x of [picker, fig, matchesBox]) x.hidden = !most;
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
  // The count is added where the counts under the picker are not this plot's
  const heading = (box, s, d, word = "", ...buttons) => replace(box, h("p", { class: "mono" }, `${word}${who(s)}, ${s.all ? "all windows" : "window " + (s.f + 1)}${d ? ", " + plural(d.matches, "match", "matches") : ""}`), buttons.length ? h("span", { class: "tools" }, buttons) : null);
  const pinButton = off => replace(pinTools, h("button", { class: "toggle", "data-key": "pin", disabled: off, "aria-pressed": String(!!isPinned()), "aria-label": `Pin to compare, ${who(st)}`, onclick: () => {
    st.pin = isPinned() ? null : { r: st.r, f: st.f, all: st.all };
    strip.select(st.r, st.f, st.pin?.r); remember(); layoutPin(); loadPinned(); drawFigure();
  } }, "Pin to compare"));
  const isPinned = () => st.pin && selKey(st.pin) === selKey(st);

  let figCtl = new AbortController(), selCtl = new AbortController(), pinCtl = new AbortController(), matchCtl = new AbortController(), preCtl = new AbortController();
  signal.addEventListener("abort", () => { clearTimeout(timer); clearTimeout(rest); for (const c of [runCtl, figCtl, selCtl, pinCtl, matchCtl, preCtl]) c.abort(); });
  async function loadFigure() {
    figCtl.abort();
    figCtl = new AbortController();
    const mine = figCtl.signal, s = { r: st.r, f: st.f, all: st.all };
    fig.setAttribute("aria-busy", "true"); picker.setAttribute("aria-busy", "true");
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
      tally.replaceChildren();
      figureError.replaceChildren(problem(e.message, loadFigure));
    }
    fig.removeAttribute("aria-busy"); picker.removeAttribute("aria-busy");
  }
  function drawFigure() {
    paint(plot, st, figure);
    plot.box(st.box);
    setView();
    if (marked) plot.mark(marked);
    heading(name, st, pinBox.hidden ? null : figure);
    pinButton(false);
  }
  async function loadSelected() {
    selCtl.abort();
    selCtl = new AbortController();
    chosen = null;
    if (!st.box) return drawDetails();
    const mine = selCtl.signal;
    picker.setAttribute("aria-busy", "true");
    try {
      const d = await getJson("density", { ...res.body, residue: st.r, ...(st.all ? {} : { frame: st.f }), x: st.x, y: st.y, region: region() }, mine);
      if (mine.aborted) return;
      chosen = d.selected;
      drawDetails();
      say(plural(chosen.matches, "match", "matches") + " in the selection");
    } catch (e) { if (!stopped(e)) tally.replaceChildren(problem(e.message, loadSelected)); }
    picker.removeAttribute("aria-busy");
  }
  const region = () => ({ residue: st.r, x: st.x, y: st.y, x_range: st.box.slice(0, 2), y_range: st.box.slice(2) });
  function layoutPin() {
    const two = !!st.pin && !isPinned();
    pinBox.hidden = !two;
    work.classList.toggle("pinned", two);
    const cap = side.matches && !full.matches && !two ? 4 : 5;
    plot.cap(cap); pinned.cap(cap);
  }
  async function loadPinned() {
    pinCtl.abort();
    pinCtl = new AbortController();
    if (!st.pin || isPinned()) return;
    const mine = pinCtl.signal, s = st.pin;
    const unpin = () => { st.pin = null; strip.select(st.r, st.f); remember(); layoutPin(); if (figure) drawFigure(); pinTools.querySelector("button")?.focus({ preventScroll: true }); };
    try {
      const d = await density(s, mine);
      if (mine.aborted) return;
      paint(pinned, s, d);
      heading(pinName, s, d, "", pngOf(pinned, () => s), h("button", { class: "btn", "data-key": "unpin", "aria-label": `Unpin ${who(s)}`, onclick: unpin }, "Unpin"));
    } catch (e) { if (!stopped(e)) pinned.clear(e.message); }
  }
  const side = matchMedia("(min-width: 1160px)");
  const full = matchMedia("(min-width: 1280px)");
  full.addEventListener("change", () => { if (res) layoutPin(); }, { signal });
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
      heading(name, s, d, "Preview ");
      pinButton(true);
    };
    const have = res.cache.get([selKey(s), st.x, st.y].join());
    if (have) return draw(have);
    rest = setTimeout(async () => {
      preCtl = new AbortController();
      const mine = preCtl.signal;
      try { const d = await density(s, mine); if (!mine.aborted) draw(d); } catch { /* the chosen plot stays */ }
    }, 150);
  }

  // A long window in a menu, where nothing can be colored: the letters near the residue, which is in brackets
  const around = (s, at) => `${at > 5 ? "…" : ""}${s.slice(Math.max(0, at - 5), at)}[${s[at]}]${s.slice(at + 1, at + 6)}${at + 6 < s.length ? "…" : ""}`;
  function drawPicker() {
    const c = covering(st.r), { frames, N, W } = res;
    const windows = W <= 7 ? c.map(k => h("button", { class: "toggle", "aria-pressed": String(!st.all && k === st.f), "data-key": "w" + k, "aria-label": `Window ${k + 1}, ${frames[k].sequence}, ${plural(frames[k].matches, "match", "matches")}`, onclick: () => pickWindow(k) }, `${k + 1} `, h("span", { class: "mono" }, frames[k].sequence.slice(0, st.r - k), h("span", { class: "here" }, frames[k].sequence[st.r - k]), frames[k].sequence.slice(st.r - k + 1)))) :
      h("select", { "aria-label": "Window", "data-key": "wsel", onchange: e => pickWindow(e.target.value === "" ? null : +e.target.value) }, h("option", { value: "", selected: st.all }, "Window"),
        c.map(k => h("option", { value: k, selected: !st.all && k === st.f }, `${k + 1}  ${around(frames[k].sequence, st.r - k)}`)));
    const step = (to, text, arrow) => h("button", { class: "btn step", disabled: to < 0 || to >= N, "aria-label": text, "data-key": text, onclick: () => pick(to) }, arrow);
    replace(picker, h("div", { class: "residue" }, step(st.r - 1, "Previous residue", "←"), h("h2", { class: "big" }, who(st)), step(st.r + 1, "Next residue", "→")),
      h("p", { class: "label", id: "wl" }, "Window"), h("div", { class: "windows", role: "group", "aria-labelledby": "wl" }, h("button", { class: "toggle", "aria-pressed": String(st.all), "data-key": "wall", onclick: () => pickWindow(null) }, "All windows"), windows), tally);
  }
  // The selected area in degrees: filled by dragging on the plot, or typed. "To" below "from" crosses 180.
  const ends4 = ["from", "to", "from", "to"].map((t, k) => h("input", { type: "text", class: "mono", "data-end": k, autocomplete: "off", spellcheck: "false", maxlength: 7 }));
  const endName = [h("b", { class: "mono" }), h("b", { class: "mono" })], endError = h("p", { id: "area-error", class: "error", role: "alert" });
  const clear = h("button", { class: "btn", "data-key": "clear", onmousedown: e => e.preventDefault(), onclick: () => { setBox(null); plot.canvas.focus({ preventScroll: true }); } }, "Clear selection");
  replace(selection, [0, 1].map(k => h("div", { class: "ends" }, endName[k], ends4[2 * k], "to", ends4[2 * k + 1], k ? clear : null)), endError);
  function setBox(b) { st.box = b; plot.box(b); st.offset = 0; delta = null; remember(); drawSelection(); loadSelected(); loadMatches(); }
  // The fields are there only while an area is drawn or selected
  function drawSelection(box = st.box) {
    selection.hidden = !box;
    axes().forEach((a, k) => { endName[k].textContent = a; ends4[2 * k].setAttribute("aria-label", `${a} from, degrees`); ends4[2 * k + 1].setAttribute("aria-label", `${a} to, degrees`); });
    ends4.forEach((e, k) => { e.value = box ? minus(box[k]) : ""; wrongEnd(e, false); });
    endError.textContent = "";
  }
  const wrongEnd = (e, on) => { for (const [k, v] of [["aria-invalid", "true"], ["aria-describedby", endError.id]]) on ? e.setAttribute(k, v) : e.removeAttribute(k); };
  function applyEnds() {
    const text = ends4.map(e => e.value.trim().replace(/[−–]/g, "-").replace(/°$/, ""));
    ends4.forEach(e => wrongEnd(e, false));
    endError.textContent = "";
    if (text.every(t => !t)) { const inside = selection.contains(document.activeElement); setBox(null); if (inside) plot.canvas.focus({ preventScroll: true }); return; }
    const box = text.map((t, k) => !text[k - k % 2] && !text[k - k % 2 + 1] ? [-180, 180][k % 2] : /^[-+]?\d{1,3}(\.\d{1,2})?$/.test(t) && Math.abs(t) <= 180 ? Number(t) : NaN);
    const bad = box.map((v, k) => Number.isNaN(v) ? k : -1).filter(k => k >= 0), same = [0, 2].filter(k => box[k] === box[k + 1] || (box[k] === 180 && box[k + 1] === -180));
    if (bad.length || same.length) {
      (bad.length ? bad : same.flatMap(k => [k, k + 1])).forEach(k => wrongEnd(ends4[k], true));
      endError.textContent = bad.length ? "Enter a number from −180 to 180." : "The two ends must differ.";
    } else if (String(box) !== String(st.box)) setBox(box.map(v => v + 0));
    else drawSelection();
  }
  selection.addEventListener("keydown", e => {
    if (!e.target.matches("input")) return;
    if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); applyEnds(); }
    if (e.key === "Escape") { e.preventDefault(); drawSelection(); }
  });
  selection.addEventListener("focusout", e => { if (e.target.matches("input") && !selection.contains(e.relatedTarget) && !selection.contains(document.activeElement)) applyEnds(); });
  let codesOpen = false, exportOpen = false, exportOne = false;
  const codes = d => {
    const panel = h("div", {}, structureTable(d.ss, d.ss_missing));
    return [disclosure("codes", "DSSP codes", panel, codesOpen, on => { codesOpen = on; }), panel];
  };
  // The top of the smoothed density, in whole degrees
  function peak(d) {
    if (!d.fine_counts || d.with_angles < MIN_SHAPE) return null;
    if (d.peak?.sigma !== st.sigma) {
      const z = spread(d.fine_counts, st.sigma), n = d.fine_counts.length, k = z.indexOf(z.reduce((a, b) => Math.max(a, b), 0));
      d.peak = { sigma: st.sigma, at: [k % n, Math.floor(k / n)].map(b => Math.round((b + 0.5) * 360 / n - 180)) };
    }
    return d.peak.at;
  }
  function drawDetails() {
    if (!figure || (st.box && !chosen)) return;
    const d = figure, s = st.box ? chosen : null, f = res.frames[st.f], c = s || (st.all ? null : f), ss = (s || d).ss;
    const row = (k, v, mark) => h("div", {}, h("dt", {}, mark ? h("i", { class: "ss " + mark }) : null, k), h("dd", { class: "mono" }, v));
    const top = s ? null : peak(d), all = Object.values(ss).reduce((a, b) => a + b, 0);
    const share = g => { const p = 100 * [...g].reduce((t, k) => t + (ss[k] || 0), 0) / all; return `${p > 0 && p < 1 ? "<1" : Math.round(p)}%`; };
    replace(tally, h("dl", { class: "tallies" },
      s ? null : row(`Density peak ${axes().join(", ")}`, top ? top.map(v => minus(v) + "°").join(", ") : "–"),
      row("Matches", s ? `${num(s.matches)} of ${num(d.matches)}` : delta && delta.from !== d.matches ? h("span", {}, num(delta.from), h("span", { class: "arrow" }, " → "), num(d.matches)) : num(d.matches)),
      c ? [row("Chains", num(c.chains)), row("Entries", num(c.entries))] : null,
      row("Distinct proteins (90% clusters)", num((s || d).clusters_90)),
      d.with_angles < d.matches && !s ? row("With both angles", num(d.with_angles)) : null,
      all ? GROUPS.map(([g, t, k]) => row(t, share(k), g)) : null), all ? codes(s || d) : null);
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
    const scope = h("select", { "aria-label": "Export", "data-key": "scope", onchange: () => { exportOne = scope.value === "one"; } },
      h("option", { value: "all" }, st.box ? `Windows covering ${residueName(res.q.seq[st.r], st.r)}${inside}` : `Whole sequence, ${plural(res.F, "window")}`),
      h("option", { value: "one", selected: exportOne }, `Window ${page.frame + 1}${inside}`));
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
    const panel = h("div", { class: "export" }, h("div", { class: "tools" }, res.F > 1 ? scope : null, ["csv", "parquet", "v1"].map(x => save1(x))), exportError);
    const turn = o => { st.offset = o; loadMatches().then(() => { if (matchesBox.getBoundingClientRect().top < 0) matchesBox.scrollIntoView(); }); };
    const names = [`φ at ${page.frame + at + 1}`, `ψ at ${page.frame + at + 1}`], ens = page.matches.some(m => m.model !== 1);
    const cols = ["Entry", ens ? "Model" : null, res.q.conformers === "all" ? "Conformation" : null, "Organism", "Resolution", "Position", ...names, "Structure"].filter(Boolean);
    const cell = (m, c) => {
      const r = m.residues, mono = x => h("td", { class: "mono", "data-label": c }, x);
      if (c === "Entry") return h("td", { class: "entry" }, h("a", { tabindex: "-1", href: `#/protein/${m.entry}?chain=${encodeURIComponent(m.label_chain)}&at=${r.seq_position[0]}` }, m.entry, h("span", { class: "sr" }, " chain"), " ", m.chain));
      if (c === "Model") return mono(m.model);
      if (c === "Conformation") return h("td", { "data-label": c }, m.conformation);
      if (c === "Organism") return h("td", { class: "wrap" }, organism(m.organism));
      if (c === "Resolution") return mono(m.resolution == null ? "–" : [m.resolution.toFixed(2), h("span", { class: "unit" }, " Å")]);
      if (c === "Position") return mono(minus(r.author_number[0]) + (r.insertion_code[0] || ""));
      if (c === "Structure") return h("td", { class: "mono break", "data-label": c }, r.ss.map(x => x || "·").join(""));
      return mono(deg((c === names[0] ? r.phi : r.psi)[at]));
    };
    const body = h("tbody", {}, page.matches.map((m, k) => h("tr", { tabindex: k ? "-1" : "0", "data-row": k }, cols.map(c => cell(m, c)))));
    rowKeys(body, k => [page.matches[k].residues[st.x][at], page.matches[k].residues[st.y][at]]);
    replace(matchesBox, h("div", { class: "bar" }, h("div", { class: "mhead" }, h("h2", { id: "mh" }, "Matches"), h("span", { class: "mono", id: "mw" }, `${short}, window ${page.frame + 1}`)),
      page.total ? [disclosure("export", "Export", panel, exportOpen, on => { exportOpen = on; })] : null), page.total ? panel : null,
      page.total ? h("div", { class: cols.length > 7 ? "scroll" : null }, h("table", { class: res.W <= 7 ? "rows short" : "rows" }, h("caption", { class: "sr" }, `Matches for ${short}`), h("thead", {}, h("tr", {}, cols.map(c => h("th", { scope: "col" }, c === "Resolution" ? [h("span", { class: "sr" }, "Resolution, "), "Å"] : c === "Structure" ? "DSSP" : c)))), body)) :
        h("p", { class: "pad" }, st.box ? "No matches in the selection." : `No matches for ${short}${changes(q, i.options.methods).length ? " with these filters" : ""}.`), page.total ? h("div", { class: "foot2" }, pager(page.offset, PAGE, page.total, turn)) : null);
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
