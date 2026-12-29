// The API page.
import { api, copier, facts, h, info, num, plural, say } from "./ui.js";

const to = (id, text) => h("a", { href: "#/api/" + id, onclick: e => { if (location.hash === "#/api/" + id) { e.preventDefault(); jump(id); } } }, text);

// ----------------------------------------------------------------- API ---
const SEQ = "MQIFVKTLTGKTITLEVEPSD", BODY = { sequence: SEQ, window: 7 };
const ANGLE = "phi, psi, omega or chi1 to chi4";
// name, type and default, meaning. The tests compare the names with the ones the server accepts.
const FILTERS = lv => [
  ["Entries", [
    ["before", "date", "Entries from before this day, as 2022-05-01"],
    ["date_field", "release or deposition; default release", "The date that before compares"],
    ["methods", "list", ["Experimental methods, as listed by ", to("info", "Info")]],
    ["max_resolution", "number", "In Å; leaves out entries without a resolution"],
    ["max_r_free", "number", "Leaves out entries without an R-free"],
    ["include_ids", "list", "Only these PDB IDs"],
    ["exclude_ids", "list", "All but these PDB IDs"],
    ["exclude_identity", lv, "Also leaves out chains in the same sequence cluster as an excluded entry, at this % identity; needs exclude_ids or exclude_targets"]]],
  ["Chains", [
    ["taxonomy_ids", "list", ["Source organisms, by NCBI taxonomy ID; see ", to("organisms", "Organisms")]],
    ["uniprot", "list", "UniProt accessions, as deposited; of a fusion, only the first"],
    ["nonredundant", lv, "One chain per sequence cluster, at this % identity"],
    ["exclude_targets", "text", ["The id that ", to("similar", "Similar chains"), " returned"]]]],
  ["Residues", [
    ["conformers", "first, major or all; default first", "Alternate conformations: the first listed, the one with the highest occupancy, or every one"],
    ["models", "all or first; default all", "Models of an NMR ensemble"],
    ["max_bfactor", "number", "For every residue of the match"],
    ["min_occupancy", "number", "For every residue of the match"],
    ["exclude_modified", "true or false; default false", "Leaves out matches with a modified residue"]]]];
const REGION = () => ["region", "object", ["Only matches in a rectangle of the plot; see ", to("matches", "Matches")]];
const ENDPOINTS = [
  { id: "search", name: "Search", post: "search", purpose: "Matches, chains and entries per window", example: { ...BODY, filters: { max_resolution: 2.5, nonredundant: 90 } },
    fields: i => [["sequence", "text, required", `Up to ${plural(i.limits.sequence, "residue")}`], ["code_length", "1 or 3; default 1", "One-letter or three-letter codes"],
      ["window", `1 to ${i.limits.window}; default 5`, "Residues per window"], ["filters", "object", ["See ", to("filters", "Filters")]]],
    more: [["Answer", [["frames", "list", "Per window: its number, its sequence, and how many matches, chains and entries it has"], ["unknown_ids", "list", "IDs in include_ids or exclude_ids that are not in this release; also in the answers of Matches, Density and Structure"]]]] },
  { id: "matches", name: "Matches", post: "matches", purpose: "The matches of one window, with every value per residue", example: { ...BODY, frame: 6, limit: 2 },
    fields: () => [["frame", "number; default 0", "The window, counted from 0"], ["offset", "number; default 0", "Matches to skip"], ["limit", "1 to 1,000; default 50", "Matches to return"],
      ["region", "object", "Only matches whose angles at one residue lie in a rectangle"]],
    more: [["Region", [["residue", "number, required", "The residue of the sequence, counted from 0"], ["x, y", `${ANGLE}; default phi, psi`, "The two angles"],
      ["x_range, y_range", "two numbers, required", "From and up to, in degrees; 170 to −170 crosses 180"]]],
    ["Per match", [["entry, chain, model", "text, text, number", "Where it is"], ["cluster_90", "number", "Sequence cluster at 90% identity, or null; chains with the same number count as one distinct protein"]]],
    ["Values per residue", [["aa, name", "text", "One-letter code, and the name in the entry"], ["phi to chi4", "degrees", "null where the angle does not exist"], ["ss", "letter", "DSSP code"], ["acc, rsa", "Å², share", "Accessible surface, and its share of the residue's maximum"],
      ["bfactor, occupancy", "number", "As deposited"], ["altloc, conformation_occupancy", "text, number", "The alternate conformation"], ["seq_position", "number", "Position in the deposited sequence"], ["author_number, insertion_code", "number, text", "The author's numbering"]]]] },
  { id: "density", name: "Density", post: "density", purpose: "Counts over two angles at one residue", example: { ...BODY, residue: 9 },
    fields: () => [["residue", "number, required", "The residue of the sequence, counted from 0"], ["frame", "number", "One window; without it, all windows that cover the residue, and a residue found through several counts once for each"], ["x, y", `${ANGLE}; default phi, psi`, "The two angles"],
      ["bins", "4 to 360; default 72", "Bins per axis; must divide 360"], ["fine_bins", "4 to 360", "A second grid with this many bins"], ["points", "0 to 5,000; default 0", "Also the angle pairs, when there are at most this many; null when there are more"], ["region", "object", ["Also describes the matches in a rectangle, as selected; everything else stays over all matches. See ", to("matches", "Matches")]]],
    more: [["Answer", [["matches, clusters_90", "number", "All matches, and distinct proteins at 90% identity"], ["counts", "list of rows", "A row per bin of y, a column per bin of x, both from −180"], ["ss", "object", "Matches per DSSP code"], ["selected", "object", "Inside the region only: matches, chains, entries, clusters_90, counts and ss"]]]] },
  { id: "structure", name: "Structure", post: "structure", purpose: "Secondary structure and angle profiles along the sequence", example: { ...BODY, angles: ["phi", "psi"] },
    fields: () => [["angles", "list of two", `Also count these at every residue: ${ANGLE}`], ["bins", "4 to 360; default 72", "Bins per angle; must divide 360"]],
    more: [["Answer", [["residues", "list", "Per residue: matches per DSSP code, and the counts of each angle from −180"]]]] },
  { id: "export", name: "Export", post: "export", purpose: "All matches as a file", file: "pdbmine.csv", example: { ...BODY, filters: { nonredundant: 90 }, frame: 6, format: "csv" },
    fields: () => [["frame", "number", "One window, counted from 0; without it, the whole sequence"], ["format", "csv, parquet or v1; default csv", "v1 is the archive of small files that PDBMine 1 returned"], REGION()] },
  { id: "similar", name: "Similar chains", post: "targets", purpose: "An id that leaves similar proteins out of a search", norun: true, own: true, example: { fasta: ">my protein\n" + SEQ, identity: 30 },
    fields: () => [["fasta", "text, required", "Up to 200 sequences; below about 18 residues, only exact copies are found"], ["identity", "20 to 100; default 30", "Lowest % identity that counts as similar"], ["coverage", "0.1 to 1; default 0.5", "Lowest share of the sequence that must align"]],
    more: [["Later", [["GET targets/{id}", "", "The same answer again, for a week"]]]] },
  { id: "protein", name: "Protein", get: "protein/1IRO", path: "protein/{id}", purpose: "One entry, residue by residue", query: { chain: "A" },
    fields: () => [["chain", "text", "One chain, by the author's name"], ["label_chain", "text", "One chain, by the name in label_chain"], ["conformers", "first, major or all; default first", "Alternate conformations"], ["models", "first or all; default first", "Models of an NMR ensemble"],
      ["coordinates", "true or false; default false", "Also the backbone atoms"], ["residues", "true or false; default true", "false lists the chains only"]] },
  { id: "organisms", name: "Organisms", get: "organisms", purpose: "Taxonomy IDs by organism name", query: { q: "human", limit: 3 },
    fields: () => [["q", "text", "Part of a name"], ["taxonomy_id", "text", "One or more IDs, separated by commas"], ["limit", "1 to 100; default 20", "Organisms to return"]] },
  { id: "info", name: "Info", get: "info", whole: true, purpose: "Release, counts, options and limits", fields: () => [] }];

const py = (v, d = 0) => v === true ? "True" : v === false ? "False" : v === null ? "None" : Array.isArray(v) ? `[${v.map(x => py(x)).join(", ")}]` :
  typeof v === "object" ? `{${Object.entries(v).map(([k, x]) => `"${k}": ${py(x)}`).join(", ")}}` : JSON.stringify(v);
const r = v => v === true ? "TRUE" : v === false ? "FALSE" : Array.isArray(v) ? `list(${v.map(r).join(", ")})` :
  typeof v === "object" ? `list(${Object.entries(v).map(([k, x]) => `${k} = ${r(x)}`).join(", ")})` : JSON.stringify(v);
const lines = (o, f, sep) => Object.entries(o).map(([k, v]) => `  ${f(k, v)}`).join(sep);
const LANGUAGES = {
  curl: (e, url) => e.post ? `curl ${e.file ? "--fail-with-body " : ""}${url} \\\n  -H 'content-type: application/json' \\\n${e.file ? `  -o ${e.file} \\\n` : ""}  -d '{\n${lines(e.example, (k, v) => `  ${JSON.stringify(k)}: ${JSON.stringify(v)}`, ",\n")}\n  }'` : `curl '${url}'`,
  Python: (e, url) => `import requests\n\nr = requests.${e.post ? `post("${url}", json={\n${lines(e.example, (k, v) => `  "${k}": ${py(v)}`, ",\n")},\n})` : `get("${url}")`}\nr.raise_for_status()\n${e.file ? `open("${e.file}", "wb").write(r.content)` : "data = r.json()"}`,
  R: (e, url) => `library(httr2)\n\n${e.file ? "" : "data <- "}request("${url}") |>\n${e.post ? `  req_body_json(list(\n${lines(e.example, (k, v) => `  ${k} = ${r(v)}`, ",\n")}\n  )) |>\n` : ""}  ${e.file ? `req_perform(path = "${e.file}")` : "req_perform() |>\n  resp_body_json()"}` };
let language = "curl";

// JSON with long lists cut short
function show(v, pad = "", whole = false) {
  const flat = x => x === null || typeof x !== "object";
  const more = (n, k) => n > k ? [`… ${num(n - k)} more`] : [];
  if (flat(v)) return JSON.stringify(v);
  const next = pad + "  ";
  if (Array.isArray(v)) {
    if (!v.length) return "[]";
    if (v.every(flat)) return `[${[...v.slice(0, whole ? v.length : 8).map(x => JSON.stringify(x)), ...more(v.length, whole ? v.length : 8)].join(", ")}]`;
    const k = Array.isArray(v[0]) ? 1 : 2;
    return `[\n${[...v.slice(0, k).map(x => next + show(x, next, whole)), ...more(v.length, k).map(x => next + x)].join(",\n")}\n${pad}]`;
  }
  const e = Object.entries(v);
  if (!e.length) return "{}";
  const one = `{${e.map(([k, x]) => `"${k}": ${flat(x) ? JSON.stringify(x) : "\n"}`).join(", ")}}`;
  return !one.includes("\n") && one.length + pad.length < 64 ? one : `{\n${e.map(([k, x]) => `${next}"${k}": ${show(x, next, whole)}`).join(",\n")}\n${pad}}`;
}

// Back and forward, and a reload, return to where the page was left: its place is kept in the history entry
let settle;
addEventListener("scroll", () => {
  clearTimeout(settle);
  if (!document.getElementById("api")) return;
  const at = location.hash;
  settle = setTimeout(() => { if (location.hash === at && document.getElementById("api")) history.replaceState({ y: scrollY }, ""); }, 150);
}, { passive: true });

function jump(id) {
  const head = id && document.getElementById("api-" + id);
  if (!head) return scrollTo(0, 0);
  head.scrollIntoView();
  head.focus({ preventScroll: true });
}
const arrive = id => history.state?.y != null ? scrollTo(0, history.state.y) : jump(id);
// False when the page is not on screen yet
export function apiJump(id) {
  if (!document.getElementById("api")) return false;
  arrive(id);
  return true;
}

export async function apiPage(main, id, signal) {
  const i = await info(), base = new URL("v2/api/", location.href.split("#")[0]).href;
  const levels = i.options.identity_levels.join(", ");
  const fields = list => h("dl", { class: "fields" }, list.map(([n, type, text]) => h("div", {}, h("dt", {}, h("code", {}, n), type ? h("span", {}, type) : null), h("dd", {}, text))));
  const group = ([name, list]) => h("div", {}, h("h3", {}, name), fields(list));
  const head = (key, text, ...rest) => h("div", { class: "ehead" }, h("h2", { id: "api-" + key, tabindex: "-1" }, text), rest);
  const drawn = [];
  function example(e) {
    const path = (e.post || e.get) + (e.query ? "?" + new URLSearchParams(e.query) : ""), text = h("code", {}), answer = h("div", { class: "answer" });
    const source = () => LANGUAGES[language](e, base + path);
    const choice = Object.keys(LANGUAGES).map(k => h("button", { class: "toggle", onclick: () => { const top = choice[0].getBoundingClientRect().top; language = k; drawn.forEach(f => f()); scrollBy(0, choice[0].getBoundingClientRect().top - top); } }, k));
    drawn.push(() => { text.textContent = source(); choice.forEach(b => b.setAttribute("aria-pressed", String(b.textContent === language))); });
    const run = e.norun ? null : h("button", { class: "btn", "aria-label": `Run ${e.name} example`, onclick: async () => {
      if (run.getAttribute("aria-disabled")) return;
      run.setAttribute("aria-disabled", "true");
      run.textContent = "Running";
      answer.setAttribute("aria-busy", "true");
      const t = performance.now(), print = (status, body, bad) => {
        answer.replaceChildren(h("div", { class: "ehead" }, h("h3", {}, "Response"), h("span", { class: "mono" }, status)), h("pre", { class: bad ? "bad" : null, role: bad ? "alert" : null }, h("code", {}, body)));
        say(`${e.name}: ${status}`);
      };
      try {
        const x = await api(path, e.post ? e.example : undefined, signal), body = await x.text(), took = `${x.status}, ${((performance.now() - t) / 1000).toFixed(1)} s`;
        if (e.file) { const all = body.trimEnd().split("\n"); print(took, [...all.slice(0, 6), `… ${num(all.length - 6)} more lines`].join("\n")); }
        else print(took, show(JSON.parse(body), "", e.whole));
      } catch (x) { if (x.name !== "AbortError") print(x.status ? String(x.status) : "No answer", x.message, true); }
      answer.removeAttribute("aria-busy");
      run.removeAttribute("aria-disabled");
      run.textContent = "Run";
    } }, "Run");
    return h("div", { class: "example" }, h("div", { class: "tools" }, h("div", { class: "seg", role: "group", "aria-label": "Language" }, choice), copier(source, "Copy", `Copy ${e.name} example`), run), h("pre", {}, text), answer);
  }
  const route = e => `${e.post ? "POST" : "GET"} /v2/api/${e.path || e.post || e.get}`;
  const section = e => h("section", { class: "endpoint" }, head(e.id, e.name, h("code", {}, route(e))), h("div", { class: "pair2" },
    h("div", {}, e.post && !e.own && e.id !== "search" ? h("p", {}, "The fields of ", to("search", "Search"), ", and:") : null, fields(e.fields(i)), (e.more || []).map(group)), example(e)));
  const filters = h("section", { class: "endpoint" }, head("filters", "Filters"), h("div", { class: "pair2" },
    (([a, b, c]) => [h("div", {}, group(a)), h("div", {}, group(b), group(c))])(FILTERS(levels))));
  const small = (key, name, body) => h("section", { class: "endpoint" }, head(key, name), body);
  main.replaceChildren(h("div", { class: "doc", id: "api" }, h("h1", {}, "API"),
    h("div", { class: "tools base" }, h("span", { class: "label" }, "Base URL"), h("code", {}, base), copier(base, "Copy", "Copy base URL"), h("a", { href: "docs" }, "Interactive reference")),
    h("table", { class: "plain ends-list" }, h("caption", { class: "sr" }, "Endpoints"), h("tbody", {}, ENDPOINTS.map(e => h("tr", {}, h("th", { scope: "row" }, to(e.id, e.name)), h("td", {}, h("code", {}, route(e))), h("td", {}, e.purpose))))),
    section(ENDPOINTS[0]), filters, ENDPOINTS.slice(1).map(section),
    h("div", { class: "pair2" },
      small("errors", "Errors", h("div", {}, h("p", {}, "The answer is ", h("code", {}, '{"error": "…"}'), " with one of these codes:"), fields([["400", "", "Something in the request is wrong; the message says what"], ["404", "", "No such entry"], ["413", "", "The request is too large"], ["429", "", "Too many requests at once from one address"], ["503", "", "The server is busy; try again in a moment"]]))),
      small("limits", "Limits", facts([["Sequence", plural(i.limits.sequence, "residue")], ["Window", plural(i.limits.window, "residue")], ["Residues in one answer", num(i.limits.page_residues)], ["Export", plural(i.limits.export_rows, "row")], ["Request", `${num(i.limits.body_bytes / 1e6)} MB`]])))));
  drawn.forEach(f => f());
  arrive(id);
}
