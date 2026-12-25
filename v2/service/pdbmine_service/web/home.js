// The start page: a sequence or a PDB ID in, the results or the protein page out.
import { flag, getJson, h, info, methodName, num, plural, say } from "./ui.js";
import { DEFAULTS, changes, cleanSequence, copy, isPdbId, readFile, toParams } from "./query.js";
import { openEditor } from "./filters.js";

// Small line icons, drawn here: the page loads no icon files
const ICONS = {
  file: "M21 11.5l-8.6 8.6a5 5 0 0 1-7.1-7.1l9-9a3.3 3.3 0 0 1 4.7 4.7l-9 9a1.7 1.7 0 0 1-2.4-2.4l8.3-8.3",
  date: "M4 6h16v14H4z M4 10h16 M8 3v4 M16 3v4",
  resolution: "M12 4a8 8 0 1 0 0 16 8 8 0 1 0 0-16 M12 9a3 3 0 1 0 0 6 3 3 0 1 0 0-6",
  method: "M9 3h6 M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3 M8 15h8",
  all: "M4 7h10 M18 7h2 M16 5v4 M4 17h4 M12 17h8 M10 15v4",
};
function icon(name) {
  const make = (tag, attrs) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); return e; };
  const svg = make("svg", { viewBox: "0 0 24 24", class: "icon", "aria-hidden": "true", focusable: "false" });
  svg.append(make("path", { d: ICONS[name] }));
  return svg;
}

// The filters with a button of their own: its name, what it clears, and what it reads once set
const capital = t => t[0].toUpperCase() + t.slice(1);
const OWN = [
  ["date", "Date", ["before", "date_field"], q => q.before && `${q.date_field === "release" ? "Before" : "Deposited before"} ${q.before}`],
  ["resolution", "Resolution", ["max_resolution"], q => q.max_resolution != null && `Up to ${q.max_resolution} \u00c5`],
  ["method", "Method", ["methods"], q => q.methods.length > 1 ? plural(q.methods.length, "method") : q.methods.length && capital(methodName(q.methods[0]))],
];

const WIDEST = 100;                         // as in the address; the server's own limit is checked on Search
let typed = "", size = String(DEFAULTS.w), filters = copy(DEFAULTS);  // kept for coming back

export function homePage(main, signal, go) {
  document.title = "PDBMine";
  const box = h("textarea", { id: "start", rows: 1, class: "mono", spellcheck: "false", autocapitalize: "off", autocorrect: "off", autocomplete: "off", placeholder: "Sequence or PDB ID", value: typed });
  const error = h("p", { id: "start-error", class: "error", role: "alert" });
  const submit = h("button", { class: "btn main pill", onclick: () => search() }, "Search");
  const file = h("input", { type: "file", class: "sr", tabindex: "-1", "aria-hidden": "true", accept: ".fa,.fasta,.faa,.txt,.seq", onchange: () => { use(file.files); file.value = ""; } });
  const choose = h("button", { class: "attach", "aria-label": "Choose file", title: "Choose file", onclick: () => file.click() }, icon("file"));
  const w = h("input", { id: "size", type: "number", inputmode: "numeric", min: 1, max: WIDEST, step: 1, value: size, class: "mono" });
  const wError = h("p", { id: "size-error", class: "error", role: "alert" });
  const step = (d, sign, name) => h("button", { class: "qstep", "aria-label": name, onclick: () => stepBy(d) }, sign);
  const less = step(-1, "−", "Decrease window size"), more = step(1, "+", "Increase window size");
  let busy = false;

  const filterError = h("p", { class: "error", role: "alert" });
  const query = () => ({ ...filters, seq: "", w: w.validity.valid && w.value ? w.valueAsNumber : DEFAULTS.w });
  async function edit(keys, button) {
    filterError.textContent = "";
    try { await info(); } catch (e) { filterError.textContent = e.message; return; }
    if (!signal.aborted) openEditor(keys, query(), filtered, button);
  }
  // The buttons are made once and only relabelled, so a dialog can hand the focus back to its button
  const opener = (key, name) => {
    const text = h("span", {}, name);
    const button = h("button", { class: "opener", "data-key": key === "all" ? key : "open-" + key, "aria-haspopup": "dialog",
      onclick: e => edit(key === "all" ? null : [key], e.currentTarget) }, icon(key), text);
    return { button, text, el: h("div", { class: "filter" }, button) };
  };
  const own = OWN.map(([key, name, keys, read]) => {
    const o = opener(key, name);
    const clear = h("button", { class: "clear", "data-key": "clear-" + key, hidden: true, "aria-label": `Remove ${name} filter`, onclick: () => {
      filtered({ ...query(), ...copy(Object.fromEntries(keys.map(k => [k, DEFAULTS[k]]))) });
      o.button.focus({ preventScroll: true });
    } }, "×");
    o.el.append(clear);
    return { ...o, name, read, clear };
  });
  const all = opener("all", "All filters");
  const count = () => changes(query(), filters.methods).length;
  // Only stored here: nothing is searched until Search
  function filtered(q) {
    const { seq, w: _, ...rest } = q;
    filters = rest;
    drawFilters();
    say(count() ? `${plural(count(), "filter")} set` : "No filters set");
  }
  function drawFilters() {
    for (const o of own) {
      const value = o.read(filters) || "";
      o.text.textContent = value || o.name;
      o.el.classList.toggle("in-use", !!value);
      o.clear.hidden = !value;
      if (value) o.button.setAttribute("aria-label", `${o.name}: ${value}`); else o.button.removeAttribute("aria-label");
    }
    all.text.textContent = count() ? `All filters, ${count()}` : "All filters";
  }
  const usable = () => { for (const o of [...own, all]) { o.button.disabled = isPdbId(box.value); if (o.clear) o.clear.disabled = o.button.disabled; } };

  // A PDB ID opens an entry, where the window size and the filters mean nothing
  function sized() {
    size = w.value;
    flag(w, wError);
    w.disabled = isPdbId(box.value);
    less.setAttribute("aria-disabled", String(w.disabled || Number(size) <= 1));
    more.setAttribute("aria-disabled", String(w.disabled || Number(size) >= WIDEST));
    usable();
  }
  function stepBy(d) {
    if (w.disabled) return;
    const to = Math.max(1, Math.min(WIDEST, (Number.isInteger(w.valueAsNumber) ? w.valueAsNumber : DEFAULTS.w) + d));
    if (to === w.valueAsNumber) return;
    w.value = to;
    sized();
    say(`Window size ${to}`);
  }

  function changed() {
    typed = box.value;
    flag(box, error);
    if (w.disabled !== isPdbId(typed)) sized();
    submit.textContent = isPdbId(typed) ? `Open ${typed.trim().toUpperCase()}` : "Search";
    const s = getComputedStyle(box), line = parseFloat(s.lineHeight), rest = box.offsetHeight - box.clientHeight + parseFloat(s.paddingTop) + parseFloat(s.paddingBottom);
    box.style.height = "0";
    const rows = Math.round((box.scrollHeight - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom)) / line);
    box.style.height = Math.max(2, Math.min(8, rows)) * line + rest + "px";
  }
  async function use(files) {
    if (!files.length) return;
    try { box.value = await readFile(files); changed(); box.focus(); }
    catch (e) { flag(box, error, e.message); }
  }
  const leave = to => { main.focus({ preventScroll: true }); go(to); };
  const refuse = (message, field = box, under = error) => { flag(field, under, message); field.focus(); };
  async function search() {
    if (busy) return;
    const text = box.value;
    busy = true;
    submit.setAttribute("aria-disabled", "true");
    try {
      if (isPdbId(text)) {
        const id = text.trim().toUpperCase();
        submit.textContent = "Opening";
        await getJson(`protein/${encodeURIComponent(id)}?residues=false`, undefined, signal);
        return leave("#/protein/" + encodeURIComponent(id));
      }
      if (!text.trim()) return refuse("Enter a sequence.");
      const r = cleanSequence(text);
      if (r.error) return refuse(r.error);
      const { sequence: max, window: widest } = (await info()).limits, wide = w.valueAsNumber;
      if (signal.aborted) return;
      if (r.seq.length > max) return refuse(`${plural(r.seq.length, "residue")}; the limit is ${num(max)}.`);
      if (!Number.isInteger(wide) || wide < 1 || wide > widest) return refuse(`Enter a whole number from 1 to ${widest}.`, w, wError);
      leave("#/?" + toParams({ ...filters, seq: r.seq, w: wide }));
    } catch (e) { if (e.name !== "AbortError") refuse(e.message); }
    finally {
      busy = false;
      submit.removeAttribute("aria-disabled");
      if (submit.textContent === "Opening") submit.textContent = `Open ${box.value.trim().toUpperCase()}`;
    }
  }
  box.addEventListener("input", changed);
  w.addEventListener("input", sized);
  for (const field of [box, w]) field.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); search(); } });
  const files = e => e.dataTransfer.types.includes("Files");
  const card = h("div", { class: "composer",
    ondragover: e => { if (files(e)) { e.preventDefault(); card.classList.add("drop"); } },
    ondragleave: e => { if (!card.contains(e.relatedTarget)) card.classList.remove("drop"); },
    ondrop: e => { card.classList.remove("drop"); if (files(e)) { e.preventDefault(); use(e.dataTransfer.files); } } },
    h("label", { for: "start", class: "sr" }, "Sequence or PDB ID"), box,
    h("div", { class: "row" }, choose, h("div", { class: "size", role: "group", "aria-label": "Window size" }, h("label", { for: "size" }, "Window size"), less, w, more), submit, file));

  main.replaceChildren(h("div", { class: "home", role: "search" }, h("h1", {}, "Welcome to PDBMine"), card,
    h("div", { class: "tray", role: "group", "aria-label": "Filters" }, own.map(o => o.el), all.el), error, wError, filterError));
  drawFilters();
  sized();
  changed();
  scrollTo(0, 0);
  // On a phone the focus would open the keyboard over the page
  if (!matchMedia("(pointer: coarse)").matches) { box.focus({ preventScroll: true }); box.select(); }
}
