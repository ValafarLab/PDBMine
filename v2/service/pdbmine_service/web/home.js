// The start page: a sequence or a PDB ID in, the results or the protein page out.
import { flag, getJson, h, info, num, plural } from "./ui.js";
import { DEFAULTS, cleanSequence, isPdbId, readFile, toParams } from "./query.js";

const UBIQUITIN = "MQIFVKTLTGKTITLEVEPSDTIENVKAKIQDKEGIPPDQQRLIFAGKQLEDGRTLSDYNIQKESTLHLVLRLRGG";
let typed = "";                             // kept for coming back

export function homePage(main, signal, go) {
  document.title = "PDBMine";
  const box = h("textarea", { id: "start", rows: 1, class: "mono", spellcheck: "false", autocapitalize: "off", autocorrect: "off", autocomplete: "off", value: typed });
  const error = h("p", { id: "start-error", class: "error", role: "alert" });
  const submit = h("button", { class: "btn main", onclick: () => search() }, "Search");
  const file = h("input", { type: "file", class: "sr", tabindex: "-1", "aria-hidden": "true", accept: ".fa,.fasta,.faa,.txt,.seq", onchange: () => { use(file.files); file.value = ""; } });
  const choose = h("button", { class: "btn tall", onclick: () => file.click() }, "Choose file");
  let busy = false;

  function changed() {
    typed = box.value;
    flag(box, error);
    submit.textContent = isPdbId(typed) ? `Open ${typed.trim().toUpperCase()}` : "Search";
    const s = getComputedStyle(box), line = parseFloat(s.lineHeight), rest = box.offsetHeight - box.clientHeight + parseFloat(s.paddingTop) + parseFloat(s.paddingBottom);
    box.style.height = "0";
    const rows = Math.round((box.scrollHeight - parseFloat(s.paddingTop) - parseFloat(s.paddingBottom)) / line);
    box.style.height = Math.max(line < 28 ? 4 : 3, Math.min(8, rows)) * line + rest + "px";
  }
  async function use(files) {
    if (!files.length) return;
    try { box.value = await readFile(files); changed(); box.focus(); }
    catch (e) { flag(box, error, e.message); }
  }
  const leave = to => { main.focus({ preventScroll: true }); go(to); };
  const refuse = message => { flag(box, error, message); box.focus(); };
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
      const max = (await info()).limits.sequence;
      if (signal.aborted) return;
      if (r.seq.length > max) return refuse(`${plural(r.seq.length, "residue")}; the limit is ${num(max)}.`);
      leave("#/?" + toParams({ ...DEFAULTS, seq: r.seq }));
    } catch (e) { if (e.name !== "AbortError") refuse(e.message); }
    finally {
      busy = false;
      submit.removeAttribute("aria-disabled");
      if (submit.textContent === "Opening") submit.textContent = `Open ${box.value.trim().toUpperCase()}`;
    }
  }
  box.addEventListener("input", changed);
  box.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); search(); } });
  box.addEventListener("dragover", e => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); box.classList.add("drop"); } });
  for (const t of ["dragleave", "drop"]) box.addEventListener(t, () => box.classList.remove("drop"));
  box.addEventListener("drop", e => { if (e.dataTransfer.files.length) { e.preventDefault(); use(e.dataTransfer.files); } });

  main.replaceChildren(h("div", { class: "welcome" }, h("div", {}, h("h1", {}, "Welcome to PDBMine"), h("p", {}, "Explore backbone angles across the PDB."))), h("div", { class: "home" },
    h("div", { role: "search" }, h("label", { for: "start" }, "Sequence or PDB ID"), box, error, h("div", { class: "go" }, submit, choose, file)),
    h("div", { class: "examples", role: "group", "aria-labelledby": "examples" }, h("p", { id: "examples", class: "label" }, "Examples"),
      h("div", { class: "tools" }, h("a", { class: "btn tall", href: `#/?seq=${UBIQUITIN}&w=5&r=10` }, "Ubiquitin"), h("a", { class: "btn tall", href: "#/protein/1IRO" }, "1IRO")))));
  changed();
  scrollTo(0, 0);
  // On a phone the focus would open the keyboard over the page
  if (!matchMedia("(pointer: coarse)").matches) { box.focus({ preventScroll: true }); box.select(); }
}
