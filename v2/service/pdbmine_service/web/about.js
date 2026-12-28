// The About page. Its three figures use one stretch of a plant ferredoxin and real answers of the API.
import { copier, facts, getJson, h, info, link, num, organism, plural, problem, residueName } from "./ui.js";
import { anglePlot } from "./plot.js";

const DOI = "10.1109/CSCI49370.2019.00272", REPO = "https://github.com/ValafarLab/PDBMine";
const CITE = `Cole C, Ott C, Valdes D, Valafar H. PDBMine: A Reformulation of the Protein Data Bank to Facilitate Structural Data Mining. 2019 International Conference on Computational Science and Computational Intelligence (CSCI), 2019, pp. 1458–1463. doi:${DOI}`;
const BIBTEX = `@inproceedings{cole2019pdbmine,
  author    = {Cole, Casey and Ott, Christopher and Valdes, Diego and Valafar, Homayoun},
  title     = {{PDBMine}: A Reformulation of the {Protein Data Bank} to Facilitate Structural Data Mining},
  booktitle = {2019 International Conference on Computational Science and Computational Intelligence (CSCI)},
  year      = {2019},
  pages     = {1458--1463},
  publisher = {IEEE},
  doi       = {${DOI}}
}
`;

const SEQ = "YILDAAEEAGLDLPYSCRAG", W = 7, START = 11, WINDOW = SEQ.slice(START, START + W), QUERY = { sequence: SEQ, window: W };
const CHAINS = [["6LK1", "A"], ["9GYD", "A"], ["5H57", "A"], ["1CZP", "A"]];
const species = o => organism(o).replace(/\s*\(.*$/, "").replaceAll("'", "").replace(/^(\S+ sp\.).*/, "$1") || "Unknown organism";
const number = (label, value) => h("div", {}, h("dt", {}, label), h("dd", { class: "mono" }, value));

// A figure loads by itself: the rest of the page does not wait for it, and a failure stays inside it
function figure(name, title, sentence, load, signal) {
  const body = h("div", { class: "fbody " + name, "aria-busy": "true" });
  const start = async () => {
    body.setAttribute("aria-busy", "true");
    body.replaceChildren();
    try { const kids = await load(signal); if (!signal.aborted) body.replaceChildren(...kids); }
    catch (e) { if (e.name === "AbortError") return; body.replaceChildren(problem(e.message, start)); }
    body.removeAttribute("aria-busy");
  };
  return { el: h("section", { class: "afig" }, h("h2", {}, title), h("p", {}, sentence), body), start };
}

// ------------------------------------------------- windows and matches ---
async function windows(signal) {
  const [found, ...entries] = await Promise.all([getJson("search", QUERY, signal), ...CHAINS.map(([e, c]) => getJson(`protein/${e}?chain=${c}`, undefined, signal))]);
  const rows = entries.map(e => {
    const c = e.chains[0], { aa, seq_position: at } = c.residues;
    let best = 0, most = -1;                       // where the chain lines up with the query, without gaps
    for (let o = 0; o + SEQ.length <= aa.length; o++) {
      let n = 0;
      for (let k = 0; k < SEQ.length; k++) n += aa[o + k] === SEQ[k];
      if (n > most) [best, most] = [o, n];
    }
    const cells = [...SEQ].map((_, k) => h("span", {}, aa[best + k])), note = h("b"), sr = h("span", { class: "sr" });
    return { id: `${e.entry} chain ${c.chain}`, aa: aa.slice(best, best + SEQ.length), at: at.slice(best, best + SEQ.length), cells, note, sr,
      el: h("div", { class: "arow" }, h("div", { class: "who" }, h("span", {}, species(c.organism)), h("span", { class: "mono" }, `${e.entry} ${c.chain} `, note)), h("div", { class: "cells mono", "aria-hidden": "true" }, cells), sr) };
  });
  const last = SEQ.length - W, query = [...SEQ].map(a => h("span", {}, a)), box = h("div", { class: "awin", role: "slider", tabindex: "0", "aria-label": "Window", "aria-valuemin": "1", "aria-valuemax": String(last + 1) });
  const track = h("div", { class: "cells mono track" }, query, box), shown = h("dd", { class: "mono" }), count = h("dd", { class: "mono" });
  const step = (label, text, by) => h("button", { class: "btn step", "aria-label": label, onclick: () => set(at + by) }, text);
  const back = step("Previous window", "←", -1), next = step("Next window", "→", 1);
  let at = START;
  function set(to) {
    at = Math.max(0, Math.min(last, to));
    const word = SEQ.slice(at, at + W), n = found.frames[at].matches, hits = [];
    query.forEach((c, k) => c.classList.toggle("in", k >= at && k < at + W));
    box.style.setProperty("--at", at);
    for (const r of rows) {
      let same = 0;
      r.cells.forEach((c, k) => {
        const inside = k >= at && k < at + W, equal = r.aa[k] === SEQ[k];
        same += inside && equal;
        c.className = inside ? equal ? "in" : "in no" : "";
      });
      const hit = same === W && r.at[at + W - 1] - r.at[at] === W - 1;
      if (hit) hits.push(r.id);
      r.el.classList.toggle("hit", hit);
      r.note.textContent = hit ? "Match" : "";
      r.sr.textContent = hit ? "" : `${same} of ${W} residues the same`;
    }
    shown.textContent = word;
    count.textContent = num(n);
    back.setAttribute("aria-disabled", String(at === 0));
    next.setAttribute("aria-disabled", String(at === last));
    box.setAttribute("aria-valuenow", String(at + 1));
    box.setAttribute("aria-valuetext", `Window ${at + 1}, ${word}, ${plural(n, "match", "matches")} in the PDB; ${hits.length ? "matches " + hits.join(", ") : "none of the chains below matches"}`);
  }
  let grip = null, touch = null;           // touch: where a finger came down beside the box, which may be a scroll
  const cell = e => { const r = track.getBoundingClientRect(); return (e.clientX - r.left) / r.width * SEQ.length; };
  track.addEventListener("pointerdown", e => {
    if (e.button) return;
    const x = cell(e);
    grip = x >= at && x < at + W ? x - at : W / 2;       // taken where it was touched, or brought to the pointer
    if (e.pointerType === "touch" && grip === W / 2) { touch = e.clientX; return; }
    track.setPointerCapture(e.pointerId);
    set(Math.round(x - grip));
    box.focus({ preventScroll: true });
    e.preventDefault();
  });
  track.addEventListener("pointermove", e => {
    if (touch != null && Math.abs(e.clientX - touch) > 6) touch = null;
    if (grip != null && touch == null) set(Math.round(cell(e) - grip));
  });
  track.addEventListener("pointerup", e => { if (touch != null) set(Math.round(cell(e) - grip)); grip = touch = null; });
  track.addEventListener("pointercancel", () => { grip = touch = null; });
  box.addEventListener("keydown", e => {
    const to = { ArrowLeft: at - 1, ArrowDown: at - 1, ArrowRight: at + 1, ArrowUp: at + 1, Home: 0, End: last }[e.key];
    if (to == null) return;
    set(to);
    e.preventDefault();
  });
  set(at);
  return [h("div", { class: "arow query" }, h("div", { class: "who" }, h("span", {}, "Query")), track), rows.map(r => r.el),
    h("div", { class: "abar" }, h("div", { class: "tools" }, back, next), h("dl", { class: "nums" }, h("div", {}, h("dt", {}, "Window"), shown), h("div", {}, h("dt", {}, "Matches in the PDB"), count)))].flat();
}

// --------------------------------------------------- what gets counted ---
async function counted(signal) {
  const d = await getJson("matches", { ...QUERY, frame: START, limit: 1000 }, signal), groups = new Map();
  for (const m of d.matches) {
    const k = m.cluster_90 ?? `${m.entry} ${m.label_chain}`;      // in no cluster: a protein of its own
    if (!groups.has(k)) groups.set(k, []);
    groups.get(k).push(m);
  }
  const read = h("p", { class: "readout mono" }), marks = [], nmr = m => /NMR/.test(m.method || "");
  const name = m => `${m.entry} chain ${m.chain}${nmr(m) ? `, model ${m.model}` : ""}, ${species(m.organism)}`;
  // A cluster can hold more than one species, and a species can have more than one protein
  const kinds = g => [...new Set(g.map(m => species(m.organism)))].join(", "), titles = [...groups.values()].map(kinds);
  const rows = [];
  const list = [...groups.values()].sort((a, b) => b.length - a.length).map(g => {
    g.sort((a, b) => nmr(a) - nmr(b) || a.entry.localeCompare(b.entry) || a.chain.localeCompare(b.chain) || a.model - b.model);
    const who = kinds(g), id = g.find(m => m.uniprot)?.uniprot, row = [];
    rows.push(row);
    return h("li", {}, h("div", { class: "who" }, h("span", {}, who, id && titles.filter(t => t === who).length > 1 ? ` ${id}` : ""), h("span", { class: "mono" }, num(g.length))), h("div", { class: "marks" }, g.map(m => {
      const b = h("button", { class: nmr(m) ? "mk nmr" : "mk", tabindex: "-1", "aria-label": name(m), onfocus: () => { marks.forEach(x => { x.tabIndex = -1; }); b.tabIndex = 0; read.textContent = name(m); }, onpointerenter: () => { read.textContent = name(m); }, onclick: () => { read.textContent = name(m); } }, h("i"));
      marks.push(b);
      row.push(b);
      return b;
    })));
  });
  if (marks.length) marks[0].tabIndex = 0;
  const all = h("ul", { class: "copies", "aria-label": "Matches by protein" }, list);
  all.addEventListener("keydown", e => {
    const i = marks.indexOf(document.activeElement), r = rows.findIndex(x => x.includes(marks[i])), up = { ArrowUp: -1, ArrowDown: 1 }[e.key];
    const to = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: marks.length - 1 }[e.key];
    if (i < 0 || (to == null && !up)) return;
    const row = up && rows[Math.max(0, Math.min(rows.length - 1, r + up))];
    (row ? row[Math.min(row.length - 1, rows[r].indexOf(marks[i]))] : marks[Math.max(0, Math.min(marks.length - 1, to))]).focus();
    e.preventDefault();
  });
  all.addEventListener("pointerleave", () => { read.textContent = marks.includes(document.activeElement) ? document.activeElement.getAttribute("aria-label") : ""; });
  return [h("dl", { class: "nums" }, number("Window", WINDOW), number("Matches", num(d.total)), number("Distinct proteins", num(groups.size))),
    h("div", { class: "legend mono" }, h("span", {}, h("i", { class: "sq" }), "chain"), h("span", {}, h("i", { class: "sq nmr" }), "NMR model")), h("div", {}, all, read)];
}

// --------------------------------------------- from matches to density ---
async function density(signal) {
  const d = await getJson("density", { ...QUERY, frame: START, residue: START, fine_bins: 180, points: 5000 }, signal);
  const plot = anglePlot(), value = h("output", { class: "mono" }), who = residueName(SEQ[START], START);
  const slide = h("input", { type: "range", min: 0, max: 20, step: 1, value: 9, oninput: () => show() });
  const show = () => { const s = slide.valueAsNumber; plot.view("density", s); value.textContent = s + "°"; slide.setAttribute("aria-valuetext", s ? plural(s, "degree") : "0 degrees, matches only"); };
  plot.cap(6);
  plot.set(d, ["φ", "ψ"], `${who} in ${WINDOW}, ${plural(d.matches, "match", "matches")}`, false);
  show();
  return [h("dl", { class: "nums" }, number("Window", [h("b", {}, WINDOW[0]), WINDOW.slice(1)]), number("Residue", who), number("Matches", num(d.matches))), h("label", { class: "aslide" }, "Smoothing", slide, value), plot.el];
}

export async function aboutPage(main, signal) {
  const i = await info();
  const part = (name, ...body) => h("section", {}, h("h2", {}, name), body);
  const figures = [
    figure("fwin", "Windows and matches", "A match is a stretch of a PDB chain with exactly the same residues, in the same order, as one window of the query.", windows, signal),
    figure("fcount", "What gets counted", "Every chain and every NMR model is a match. Chains that are at least 90% identical count as one distinct protein.", counted, signal),
    figure("fden", "From matches to density", "The density spreads each match over nearby angles, and wraps at ±180°. Every match weighs the same.", density, signal)];
  main.replaceChildren(h("div", { class: "doc about" }, h("h1", {}, "About"), h("div", { class: "pair2" },
    h("div", {},
      h("p", { class: "lead" }, "PDBMine searches the Protein Data Bank for short stretches of a protein sequence, and shows the backbone angles those stretches take in known structures."),
      figures.map(f => f.el)),
    h("div", {},
      part("Citation", h("p", {}, CITE), h("div", { class: "tools" }, copier(CITE, "Copy citation"), copier(BIBTEX, "Copy BibTeX"), link("https://doi.org/" + DOI, "DOI"))),
      part("Database", facts([["Release", i.release], ["Newest entry", i.latest_release_date], ["Entries", num(i.entries)], ["Protein chains", num(i.chains)], ["Residues", num(i.residues)], ["Alternate conformations", num(i.alternate_conformations)]])),
      part("Sources", facts([["Structures", [link("https://www.wwpdb.org/", "wwPDB"), ", CC0 1.0"]], ["Sequence clusters", link("https://www.rcsb.org/", "RCSB PDB")], ["Angles", link("https://gemmi.readthedocs.io/", "Gemmi")], ["Secondary structure", link("https://github.com/PDB-REDO/dssp", "DSSP 4")],
        ["Relative accessibility", link("https://doi.org/10.1371/journal.pone.0080635", "Tien et al. 2013")], ["Similarity search", link("https://github.com/soedinglab/MMseqs2", "MMseqs2")]])),
      part("Code", facts([["Repository", link(REPO, "ValafarLab/PDBMine")], ["License", link(REPO + "/blob/main/LICENSE", "MIT")], ["Questions and problems", link(REPO + "/issues", "GitHub issues")]]))))));
  figures.reduce((before, f) => before.then(f.start), Promise.resolve());      // one after another
}
