// The query: its defaults, its address-bar form, its API form and its sentence.
import { METHOD_ORDER, THREE, methodName, plural } from "./ui.js";

export const DEFAULTS = {
  seq: "", w: 5, before: "", date_field: "release", methods: [], max_resolution: null, organisms: [], nonredundant: null,
  conformers: "first", targets: null, max_r_free: null, max_bfactor: null, min_occupancy: null, exclude_modified: false,
  models: "all", uniprot: [], include_ids: [], exclude_ids: [], exclude_identity: null,
};
const LISTS = ["methods", "uniprot", "include_ids", "exclude_ids"];
const NUMBERS = ["w", "max_resolution", "nonredundant", "max_r_free", "max_bfactor", "min_occupancy", "exclude_identity"];
export const copy = q => structuredClone(q);

// The query lives after the "#", so it is never sent to a server as part of an address
export function toParams(q) {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(q)) {
    if (JSON.stringify(v) === JSON.stringify(DEFAULTS[k]) && k !== "seq" && k !== "w") continue;
    if (k === "organisms") p.set("taxonomy", v.map(o => o.id).join(","));
    else if (k === "targets") p.set("targets", v.id);
    else if (LISTS.includes(k)) p.set(k, v.join(","));
    else p.set(k, v === true ? "1" : v);
  }
  return p;
}
const LEVELS = [100, 95, 90, 70, 50, 30];
const VALID = {
  before: v => /^\d{4}-\d\d-\d\d$/.test(v) && !Number.isNaN(Date.parse(v)), date_field: v => ["release", "deposition"].includes(v),
  conformers: v => ["first", "major", "all"].includes(v), models: v => ["first", "all"].includes(v),
  nonredundant: v => LEVELS.includes(v), exclude_identity: v => LEVELS.includes(v), w: v => Number.isInteger(v) && v >= 1 && v <= 100,
  max_resolution: v => v > 0, max_r_free: v => v > 0, max_bfactor: v => v >= 0, min_occupancy: v => v >= 0 && v <= 1,
};
// Anything in the address that is not a valid value is left out
export function fromParams(p) {
  const q = read(p);
  for (const [k, ok] of Object.entries(VALID)) if (q[k] !== DEFAULTS[k] && !ok(q[k])) q[k] = DEFAULTS[k];
  q.organisms = q.organisms.filter(o => /^\d+$/.test(o.id));
  return q;
}
function read(p) {
  const q = copy(DEFAULTS);
  for (const [k, v] of p) {
    if (k === "taxonomy") q.organisms = v.split(",").filter(Boolean).map(id => ({ id, name: "taxonomy " + id, unnamed: true }));
    else if (k === "targets") q.targets = { id: v };
    else if (!Object.hasOwn(DEFAULTS, k) || k === "organisms") continue;
    else if (LISTS.includes(k)) q[k] = v.split(",").filter(Boolean);
    else if (NUMBERS.includes(k)) q[k] = v.trim() && Number.isFinite(Number(v)) ? Number(v) : DEFAULTS[k];
    else if (k === "exclude_modified") q[k] = v === "1";
    else q[k] = v;
  }
  return q;
}

export const isPdbId = text => /^[0-9][A-Za-z0-9]{3}$/.test(text.trim());

export function toBody(q, allMethods) {
  const f = { date_field: q.date_field, conformers: q.conformers, models: q.models, exclude_modified: q.exclude_modified, methods: methodsWith(allMethods, q.methods),
    uniprot: q.uniprot, include_ids: q.include_ids, exclude_ids: q.exclude_ids, taxonomy_ids: q.organisms.map(o => o.id) };
  for (const k of ["max_resolution", "max_r_free", "nonredundant", "max_bfactor", "min_occupancy"]) if (q[k] != null) f[k] = q[k];
  if (q.exclude_identity != null && (q.targets || q.exclude_ids.length)) f.exclude_identity = q.exclude_identity;
  if (q.before) f.before = q.before;
  if (q.targets) f.exclude_targets = q.targets.id;
  return { sequence: q.seq, window: q.w, filters: f };
}

// Accepts plain letters, one FASTA record, or three-letter codes separated by spaces or dashes
export function cleanSequence(text) {
  const lines = text.trim().split(/\r?\n/);
  if (lines.filter(l => l.startsWith(">")).length > 1) return { error: "There is more than one sequence. Enter one at a time." };
  const body = lines.filter(l => !l.startsWith(">")).join(" ").trim();
  if (!body) return { error: "Enter a sequence." };
  // "MetGlnIle" is three residues; "METGLNILE" could be nine, and is read as nine
  const spaced = /^(?:[A-Z][a-z]{2}[\s-]*)+$/.test(body) ? body.replace(/[A-Z]/g, " $&") : body;
  const words = spaced.toUpperCase().split(/[\s-]+/).filter(Boolean);
  const three = Object.fromEntries(Object.entries(THREE).map(([k, v]) => [v.toUpperCase(), k]));
  if ((words.length > 1 || spaced !== body) && words.every(w => three[w])) return { seq: words.map(w => three[w]).join("") };
  const seq = body.replace(/\s+/g, "").replace(/\*$/, "").toUpperCase();
  const bad = seq.search(/[^A-Z]/);
  if (bad >= 0) return { error: `The sequence may only contain letters. Found ${seq[bad]} at position ${bad + 1}.` };
  if (!seq) return { error: "Enter a sequence." };
  return { seq };
}

// An entry can combine methods ("ELECTRON MICROSCOPY;SOLUTION NMR"); choosing one includes its combinations
// The sequence in a chosen or dropped file
export async function readFile(files) {
  if (files.length > 1) throw new Error("Drop one file.");
  if (files[0].size > 1_000_000) throw new Error("The file is larger than 1 MB.");
  const text = await files[0].text();
  if (text.includes("\0")) throw new Error("That file is not text.");
  const r = cleanSequence(text);
  if (r.error) throw new Error(`The file was not used. ${r.error}`);
  return r.seq;
}

export const methodParts = all => {
  const parts = [...new Set(all.flatMap(m => m.split(";").map(x => x.trim())))];
  const rank = m => (METHOD_ORDER.indexOf(m) + 1) || 99;
  return parts.sort((a, b) => rank(a) - rank(b));
};
const methodsWith = (all, chosen) => chosen.length ? all.filter(m => m.split(";").some(x => chosen.includes(x.trim()))) : [];
const and = (l, w = "or") => l.length < 2 ? l.join("") : l.slice(0, -1).join(", ") + ` ${w} ` + l.at(-1);
const some = (l, unit, units, full, w) => full || l.length <= 2 ? and(l, w) : plural(l.length, unit, units);

export const isSet = (q, k) => JSON.stringify(q[k]) !== JSON.stringify(DEFAULTS[k]);

// Only what differs from the defaults: [words before, value, editor, field name, query keys]
export function changes(q, allMethods) {
  let before = "";
  const out = [];
  for (const [text, key, name, keys] of sentence(q, allMethods)) {
    if (!key) { before += text; continue; }
    if (keys?.some(k => isSet(q, k))) out.push([before.replace(/^(Entries|[,.])? */, ""), text, key, name, keys]);
    before = "";
  }
  return out;
}

// [text] or [text, editor, field name, query keys behind it]. `full` writes every list out, for copying.
export function sentence(q, allMethods, { full = false } = {}) {
  const parts = [], add = (...x) => parts.push(...x);
  const methods = methodParts(allMethods).filter(m => q.methods.includes(m)).map(methodName);
  if (full) add([`Windows of ${plural(q.w, "residue")}, in entries `]);
  else add(["Entries "]);
  if (q.before) add([`${q.date_field === "release" ? "released" : "deposited"} before `], [q.before, "date", "Date", ["before", "date_field"]]);
  else add(["released "], ["on any date", "date", "Date"]);
  add([", by "], [methods.length ? some(methods, "method", "methods", full) : "any method", "method", "Method", ["methods"]], [", "]);
  if (q.max_resolution != null) add(["resolution up to "], [`${q.max_resolution} \u00c5`, "resolution", "Resolution", ["max_resolution"]]);
  else add(["any resolution", "resolution", "Resolution"]);
  add([", from "], [q.organisms.length ? some(q.organisms.map(o => o.name), "organism", "organisms", full) : "any organism", "organism", "Organism", ["organisms"]], [", "]);
  if (q.nonredundant) add(["one chain per "], [`${q.nonredundant}% cluster`, "cluster", "Redundancy", ["nonredundant"]], [", "]);
  else add(["every chain", "cluster", "Redundancy"], [", "]);
  add([q.conformers === "all" ? "all conformations" : `${q.conformers} conformation`, "conformers", "Conformation", ["conformers"]], [", "]);
  if (q.max_r_free != null) add(["R-free up to "], [`${q.max_r_free}`, "rfree", "R-free", ["max_r_free"]], [", "]);
  if (q.include_ids.length) add(["only "], [some(q.include_ids, "entry", "entries", full, "and"), "entries", "Entries", ["include_ids"]], [", "]);
  if (q.exclude_ids.length) add([`${some(q.exclude_ids, "entry", "entries", full, "and")} excluded`, "entries", "Excluded entries", ["exclude_ids"]], [", "]);
  if (q.uniprot.length) add(["UniProt "], [some(q.uniprot, "accession", "accessions", full), "uniprot", "UniProt", ["uniprot"]], [", "]);
  if (q.max_bfactor != null) add(["B-factor up to "], [`${q.max_bfactor}`, "quality", "B-factor", ["max_bfactor"]], [", "]);
  if (q.min_occupancy != null) add(["occupancy from "], [`${q.min_occupancy}`, "quality", "Occupancy", ["min_occupancy"]], [", "]);
  if (q.models === "first") add(["first model only", "models", "Models", ["models"]], [", "]);
  if (q.exclude_modified) add(["modified residues excluded", "quality", "Modified residues", ["exclude_modified"]], [", "]);
  const t = q.targets;
  add([!t ? "no similar chains excluded" : t.targets ? `chains similar to ${plural(t.targets.length, "sequence")} excluded at ${t.identity}%` : "similar chains excluded", "targets", "Similar chains", ["targets"]]);
  if (q.exclude_identity != null && (t || q.exclude_ids.length)) add([" with their "], [`${q.exclude_identity}% clusters`, "entries", "Excluded clusters", ["exclude_identity"]]);
  add(["."]);
  return parts;
}
