// Routing and the pages.
import { ANGLES, SS, copyText, deg, getJson, groupOf, h, info, methodName, minus, num, organism, pager, plural, problem, replace,
  residueName, save, say, structureBar } from "./ui.js";
import { searchPage } from "./search.js";
import { anglePlot } from "./plot.js";

const main = document.getElementById("main");
const ROWS = 100;
let leave = new AbortController();          // aborted when the page changes

const stopped = e => e.name === "AbortError";
const title = t => { document.title = t ? `${t}, PDBMine` : "PDBMine"; };
const go = hash => { if (location.hash === hash) route(); else location.hash = hash; };

async function route() {
  leave.abort();
  leave = new AbortController();
  document.querySelectorAll("dialog").forEach(d => d.close());
  say("");
  const [path, search] = (location.hash.slice(1) || "/").split("?"), params = new URLSearchParams(search);
  const [, page, raw] = path.split("/");
  document.querySelectorAll("[data-nav]").forEach(a => a.dataset.nav === (page && page !== "results" ? page : "search") ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  try {
    let id = "";
    try { id = decodeURIComponent(raw || ""); } catch { /* not an address of ours */ }
    if (page === "protein" && id) await protein(params, id, leave.signal);
    else if (page === "api") await apiPage();
    else if (page === "about") await about();
    else await searchPage(main, params, leave.signal, go);
  } catch (e) {
    if (!stopped(e)) main.replaceChildren(problem(e.message, route));
  }
}

// ------------------------------------------------------------- protein ---
async function protein(params, id, signal) {
  id = id.toUpperCase();
  title(id);
  const head = h("h1", { tabindex: "-1" }, id), rest = h("div", {});
  main.replaceChildren(h("div", { class: "title" }, head), rest);
  scrollTo(0, 0);
  head.focus({ preventScroll: true });
  let e;
  try { e = await getJson(`protein/${encodeURIComponent(id)}?residues=false`, undefined, signal); }
  catch (x) {
    if (stopped(x)) return;
    return rest.replaceChildren(problem(x.message, x.status === 404 ? null : route), h("a", { href: "#/" }, "Search"));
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
    plot.setResidues(points, ["φ", "ψ"], `φ and ψ of chain ${name(chain)}, ${plural(points.length, "residue")}`);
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
      ["POST /v2/api/matches", "The matches of one window, by page"], ["POST /v2/api/structure", "Secondary structure at every residue"], ["POST /v2/api/density", "Counts over any two angles, and secondary structure"], ["POST /v2/api/export", "All matches as CSV, Parquet or the v1 layout"],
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

function focusSearch(e) { const box = document.getElementById("seq"); if (box) { e.preventDefault(); box.focus(); } }
document.querySelector('[data-nav="search"]').addEventListener("click", focusSearch);
document.querySelector(".top .name").addEventListener("click", focusSearch);
document.querySelector(".skip").addEventListener("click", e => { e.preventDefault(); main.focus(); });
addEventListener("hashchange", route);
route();
