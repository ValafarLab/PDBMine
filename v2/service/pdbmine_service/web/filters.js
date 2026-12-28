// The filter sentence and the editors behind it.
import { copyText, getJson, h, info, methodName, num, organism, plural, problem, say } from "./ui.js";
import { DEFAULTS, changes, copy, methodParts, sentence } from "./query.js";

const IDENTITY = [100, 95, 90, 70, 50, 30];
let uid = 0;

const field = (label, input, hint) => {
  input.id ||= "f" + ++uid;
  return h("div", { class: "field" }, h("label", { for: input.id }, label), input, hint ? h("p", { class: "hint" }, hint) : null);
};
const numeric = (d, key, label, attrs) => field(label, h("input", { type: "number", step: "any", ...attrs, value: d[key] ?? "",
  oninput: e => { d[key] = e.target.value === "" ? DEFAULTS[key] : e.target.valueAsNumber; } }));
const choice = (d, key, legend, options) => {
  const name = "r" + ++uid;
  return h("fieldset", {}, h("legend", {}, legend), options.map(([v, text]) => h("label", { class: "check" },
    h("input", { type: "radio", name, checked: d[key] === v, onchange: () => { d[key] = v; } }), text)));
};
const list = (d, key, label, tidy = x => x.toUpperCase()) => field(label, h("textarea", { rows: 3, class: "mono", spellcheck: "false", value: d[key].join(" "),
  oninput: e => { d[key] = [...new Set(e.target.value.split(/[\s,;]+/).filter(Boolean).map(tidy))]; } }));

// key -> [title, function(draft, info) -> elements]
export const EDITORS = {
  date: ["Date", d => [
    field("Before", h("input", { type: "date", value: d.before, oninput: e => { d.before = e.target.value; } })),
    choice(d, "date_field", "Date used", [["release", "Release"], ["deposition", "Deposition"]])]],
  method: ["Method", (d, i) => {
    const all = i.options.methods, on = new Set(d.methods);
    return [h("fieldset", {}, h("legend", {}, "Any of"), methodParts(all).map(m => h("label", { class: "check" },
      h("input", { type: "checkbox", checked: on.has(m), onchange: e => {
        e.target.checked ? on.add(m) : on.delete(m);
        d.methods = [...on];
      } }), h("span", {}, methodName(m)))))];
  }],
  resolution: ["Resolution", d => [numeric(d, "max_resolution", "At most, Å", { min: 0.1, max: 100 })]],
  rfree: ["R-free", d => [numeric(d, "max_r_free", "At most", { min: 0.01, max: 1 })]],
  organism: ["Organism", d => [organismPicker(d)]],
  cluster: ["Redundancy", d => [choice(d, "nonredundant", "Keep", [[null, "Every chain"], ...IDENTITY.map(x => [x, `One per ${x}% identity cluster`])])]],
  conformers: ["Conformation", d => [choice(d, "conformers", "Alternate conformations", [["first", "First listed"], ["major", "Highest occupancy"], ["all", "All"]])]],
  models: ["Models", d => [choice(d, "models", "Models of an NMR ensemble", [["all", "All"], ["first", "First"]])]],
  quality: ["Residue quality", d => [
    numeric(d, "max_bfactor", "B-factor at most", { min: 0 }), numeric(d, "min_occupancy", "Occupancy at least", { min: 0, max: 1 }),
    h("label", { class: "check" }, h("input", { type: "checkbox", checked: d.exclude_modified, onchange: e => { d.exclude_modified = e.target.checked; } }), "No modified residues")]],
  uniprot: ["UniProt", d => [list(d, "uniprot", "Accessions")]],
  entries: ["Entries", d => [list(d, "include_ids", "Only these PDB IDs"), list(d, "exclude_ids", "Exclude these PDB IDs"),
    choice(d, "exclude_identity", "Also exclude chains similar to those excluded", [[null, "No"], ...IDENTITY.map(x => [x, `${x}% identity`])])]],
  targets: ["Exclude similar chains", (d, i) => [targetPicker(d, i)]],
};

function organismPicker(d) {
  const box = h("div", {}), hits = h("ul", { class: "hits" }), chosen = h("ul", { class: "chosen" });
  let timer, ctl;
  const input = h("input", { type: "search", autocomplete: "off", placeholder: "Homo sapiens", oninput: () => { clearTimeout(timer); timer = setTimeout(look, 200); } });
  async function look() {
    ctl?.abort();
    ctl = new AbortController();
    const text = input.value.trim();
    if (text.length < 2) return hits.replaceChildren();
    try {
      const r = await getJson("organisms?" + new URLSearchParams({ q: text, limit: 8 }), undefined, ctl.signal);
      const left = r.organisms.filter(o => !d.organisms.some(x => x.id === o.taxonomy_id));
      hits.replaceChildren(...left.map(o => h("li", {}, h("button", { type: "button", onclick: () => {
        d.organisms.push({ id: o.taxonomy_id, name: organism(o.name) });
        input.value = ""; hits.replaceChildren(); show(); input.focus();
      } }, h("span", {}, organism(o.name)), h("span", { class: "muted mono" }, `${o.taxonomy_id}, ${plural(o.chains, "chain")}`)))));
      if (!left.length) hits.replaceChildren(h("li", { class: "muted" }, "No organism found"));
      say(left.length ? plural(left.length, "organism") : "No organism found");
    } catch (e) { if (e.name !== "AbortError") hits.replaceChildren(h("li", { class: "error" }, e.message)); }
  }
  function show() {
    chosen.replaceChildren(...d.organisms.map(o => h("li", {}, h("span", {}, o.name, " ", h("span", { class: "muted mono" }, o.id)),
      h("button", { type: "button", class: "btn", "aria-label": "Remove " + o.name, onclick: () => { d.organisms = d.organisms.filter(x => x !== o); show(); input.focus(); } }, "Remove"))));
  }
  show();
  box.append(field("Name or taxonomy ID", input), hits, chosen);
  return box;
}

function targetPicker(d, i) {
  if (!i.options.target_search) return h("p", {}, "Similarity search is not available on this server.");
  const out = h("div", { "aria-live": "polite" });
  const text = h("textarea", { rows: 6, class: "mono", spellcheck: "false", placeholder: ">my protein\nMQIFVKTLTGKTI…" });
  const file = h("input", { type: "file", accept: ".fa,.fasta,.faa,.txt,.seq", onchange: async () => { if (file.files[0]) text.value = await file.files[0].text(); } });
  const identity = h("input", { type: "number", min: 20, max: 100, value: 30, step: 1 });
  const coverage = h("input", { type: "number", min: 0.1, max: 1, value: 0.5, step: "any" });
  // Apply waits for this, so a pasted sequence is never dropped
  let sent = "";
  async function upload() {
    if (!identity.reportValidity() || !coverage.reportValidity()) return false;
    const now = key();
    go.disabled = true;
    out.replaceChildren(h("p", {}, "Searching for similar chains"));
    try {
      d.targets = await getJson("targets", { fasta: text.value, identity: identity.valueAsNumber, coverage: coverage.valueAsNumber });
      sent = now;
      show();
      return true;
    } catch (e) { out.replaceChildren(problem(e.message)); return false; } finally { go.disabled = false; }
  }
  const key = () => [text.value.trim(), identity.value, coverage.value].join("|");
  d.pending = () => text.value.trim() && key() !== sent ? upload : null;
  const go = h("button", { type: "button", class: "btn", onclick: upload }, "Upload");
  const stop = h("button", { type: "button", class: "btn", onclick: () => { d.targets = null; text.value = ""; show(); text.focus(); } }, "Stop excluding");
  function show() {
    const t = d.targets;
    stop.hidden = !t;
    if (!t) return out.replaceChildren();
    out.replaceChildren(
      h("p", {}, t.targets ? `${plural(t.excluded_chains, "chain")} in ${plural(t.excluded_entries, "entry", "entries")} excluded, at ${t.identity}% identity or more` : "Similar chains excluded"),
      t.targets ? h("table", {}, h("thead", {}, h("tr", {}, ["Sequence", "Length", "Entries", "Closest"].map(x => h("th", { scope: "col" }, x)))),
        h("tbody", {}, t.targets.map(x => h("tr", {}, h("td", {}, x.name), h("td", { class: "mono" }, num(x.length)), h("td", { class: "mono" }, num(x.entries)),
          h("td", { class: "mono" }, x.closest[0] ? `${x.closest[0].entry} ${Math.round(x.closest[0].identity)}%` : "–"))))) : null);
    out.scrollIntoView({ block: "nearest" });

  }
  show();
  return h("div", {}, field("FASTA", text), field("File", file), h("div", { class: "pair" }, field("Identity, %", identity), field("Coverage", coverage)), h("div", { class: "tools" }, go, stop), out);
}

const wide = () => matchMedia("(min-width: 701px)").matches;

// A small dialog under its button, their right edges in line; on phones a sheet
export function popover(title, body, anchor) {
  const id = "d" + ++uid;
  const dialog = h("dialog", { class: "one", "aria-labelledby": id, onclose: () => { dialog.remove(); if (anchor.isConnected) anchor.focus({ preventScroll: true }); },
    onclick: e => { if (e.target === dialog && e.detail < 2) dialog.close(); } },
    h("div", { class: "sheet" }, h("div", { class: "head" }, h("h2", { id }, title), h("button", { type: "button", class: "btn", onclick: () => dialog.close() }, "Close")), body));
  document.body.append(dialog);
  dialog.showModal();
  if (wide()) {
    const a = anchor.getBoundingClientRect(), r = dialog.getBoundingClientRect();
    dialog.style.left = Math.max(12, Math.min(a.right - r.width, innerWidth - r.width - 12)) + "px";
    dialog.style.top = Math.max(12, Math.min(a.bottom + 8, innerHeight - r.height - 12)) + "px";
  }
  return dialog;
}

// Opens one editor, or all of them; calls done(newQuery) on Apply
export async function openEditor(keys, q, done, anchor) {
  let i;
  try { i = await info(); } catch (e) { say(e.message); return; }
  const all = !keys, draft = copy(q), id = "d" + ++uid;
  const build = () => (keys || Object.keys(EDITORS)).map(k => h("section", {}, all ? h("h3", {}, EDITORS[k][0]) : null, EDITORS[k][1](draft, i)));
  const groups = h("div", { class: "groups" }, build()), body = h("div", { class: "body" }, groups);
  const close = () => dialog.close();
  const apply = h("button", { class: "btn main" }, "Apply");
  const form = h("form", { novalidate: true, onsubmit: async e => {
    e.preventDefault();
    const bad = [...form.elements].find(x => x.willValidate && !x.checkValidity());
    if (bad) return bad.reportValidity();
    const upload = draft.pending?.();
    if (upload) {
      apply.disabled = true;
      const ok = await upload();
      apply.disabled = false;
      if (!ok || !dialog.open) return;
    }
    delete draft.pending;
    close();
    done(draft);
  } },
    h("div", { class: "head" }, h("h2", { id }, all ? "Filters" : EDITORS[keys[0]][0]), h("button", { type: "button", class: "btn", onclick: close }, "Close")),
    body,
    h("div", { class: "foot" }, apply,
      h("button", { type: "button", class: "btn", onclick: () => {
        const { seq, w } = draft;
        Object.assign(draft, copy(DEFAULTS), all ? { seq, w } : Object.fromEntries(Object.entries(q).filter(([k]) => !FIELDS[keys[0]].includes(k))));
        groups.replaceChildren(...build());
      } }, all ? "Clear all" : "Clear"),
      all ? h("button", { type: "button", class: "btn", "data-key": "copy", onclick: e => copyText(`${sentence(draft, i.options.methods, { full: true }).map(x => x[0]).join("")} PDBMine release ${i.release}.`, e.currentTarget) }, "Copy as text") : null));
  const dialog = h("dialog", { class: all ? "all" : "one", "aria-labelledby": id, onclose: () => {
    dialog.remove();
    const back = anchor?.isConnected ? anchor : document.querySelector(`[data-key="${CSS.escape(anchor?.dataset.key || "all")}"]`) || document.querySelector('[data-key="all"]');
    back?.focus({ preventScroll: true });
  },
    onclick: e => { if (e.target === dialog && e.detail < 2) close(); } }, form);
  document.body.append(dialog);
  dialog.showModal();
  if (!all && anchor && wide()) {
    const a = anchor.getBoundingClientRect(), r = dialog.getBoundingClientRect();
    dialog.style.left = Math.max(12, Math.min(a.left, innerWidth - r.width - 12)) + "px";
    dialog.style.top = Math.max(12, Math.min(a.bottom + 8, innerHeight - r.height - 12)) + "px";
  }
  (body.querySelector("input:checked, input, textarea, button") || form.querySelector("button")).focus();
}
const FIELDS = { date: ["before", "date_field"], method: ["methods"], resolution: ["max_resolution"], rfree: ["max_r_free"],
  organism: ["organisms"], cluster: ["nonredundant"], conformers: ["conformers"], models: ["models"], quality: ["max_bfactor", "min_occupancy", "exclude_modified"],
  uniprot: ["uniprot"], entries: ["include_ids", "exclude_ids", "exclude_identity"], targets: ["targets"] };

// The filters in use, each with its editor and a remove button. onchange(newQuery, next) follows an applied dialog or a
// removed filter; next is then the field that takes the focus, or "" for none.
export function filterSentence(q, i, onchange) {
  const set = changes(q, i.options.methods);
  if (!set.length) return null;
  const capital = t => t && t[0].toUpperCase() + t.slice(1);
  return h("p", {}, set.map(([before, t, key, name, keys], k) => {
    const text = before ? t : capital(t);
    return [h("span", { class: "set" }, capital(before),
      h("button", { class: "edit", "data-key": "edit-" + name, "aria-haspopup": "dialog", "aria-label": `${name}: ${t}`, onclick: e => openEditor([key], q, onchange, e.currentTarget) }, text),
      h("button", { class: "remove", "aria-label": `Remove ${name} filter`, onclick: () => {
        onchange({ ...copy(q), ...copy(Object.fromEntries(keys.map(x => [x, DEFAULTS[x]]))) }, (set[k + 1] || set[k - 1])?.[3] || "");
      } }, "×")), " "];
  }));
}
