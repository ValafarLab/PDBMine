// The Download button, its dialog and the download under way. They outlive the page: a download goes on wherever the visitor goes.
import { api, bytes, download, h, problem, say } from "./ui.js";
import { popover } from "./filters.js";

const FORMATS = [["csv", "CSV"], ["parquet", "Parquet"], ["v1", "v1 format"]];
const BUSY = 60000;                         // how long a busy server is asked again
const phone = matchMedia("(max-width: 700px)");
let onScreen = () => null;                  // what the results page shows now, or null when it has no matches
let oneWindow = false;                      // the last choice
let job = null, view = null, settle = 0;    // job: the download under way; view: the open dialog

export const downloadButton = h("button", { class: "btn main", "data-key": "download", "aria-haspopup": "dialog", onclick: () => open() }, "Download");
export const downloadError = h("div", {});
export function downloadsFrom(what) {
  onScreen = what;
  drawButton();
}

const announce = text => { if (view) view.live.textContent = text; else say(text); };
function drawButton(done) {
  const share = job?.total ? Math.floor(100 * job.got / job.total) + "%" : "";
  downloadButton.hidden = !job && !done && !onScreen();
  downloadButton.textContent = done ? "Done" : !job ? "Download" : !job.sending ? job.waiting ? "Waiting" : "Preparing" : phone.matches ? share || "Loading" : `Downloading ${share}`.trim();
}

async function answerTo(mine, body, stop) {
  for (let wait = 1000; ; wait = Math.min(4000, 2 * wait)) {
    // A refusal comes at once, so a second without one means that the server is at work
    const asked = Date.now(), taken = setTimeout(() => { if (mine.waiting) { mine.waiting = false; announce("Preparing the file"); mine.draw(); } }, 1000);
    try {
      return await api("export", body, stop).finally(() => clearTimeout(taken));
    } catch (x) {
      // Busy: with other people's files, or with one cancelled here, which it finishes first. A late refusal is not repeated
      if (x.status !== 503 || Date.now() > asked + 5000 || Date.now() > mine.began + BUSY) throw x;
      if (!mine.waiting) { mine.waiting = true; announce("Waiting for the server"); mine.draw(); }
      await new Promise(next => { const t = setTimeout(next, wait + 500 * Math.random()); stop.addEventListener("abort", () => { clearTimeout(t); next(); }, { once: true }); });
    }
  }
}

async function run(what, format, name, one) {
  const ctl = new AbortController(), draw = () => { drawButton(); view?.draw(); };
  const mine = job = { what, format, one, draw, began: Date.now(), waiting: false, sending: false, got: 0, total: 0, cancel: () => ctl.abort() };
  const clock = setInterval(() => { if (!mine.sending) draw(); }, 1000);
  let drawn = 0, spoken = 0, text = "", error = "";
  downloadError.replaceChildren();
  clearTimeout(settle);
  announce("Preparing the file");
  draw();
  try {
    const answer = await answerTo(mine, { ...what.body, format, ...(one ? { frame: what.f } : {}) }, ctl.signal);
    const size = await download(answer, "pdbmine." + (format === "v1" ? "tar" : format), (got, total) => {
      const now = Date.now();
      if (!mine.sending) { spoken = now; announce(total ? `Downloading ${bytes(total)}` : "Downloading"); }
      else if (total && got < total && now - spoken > 10000) { spoken = now; announce(`${Math.floor(100 * got / total)} percent`); }
      Object.assign(mine, { sending: true, got, total });
      if (!got || got === total || now - drawn > 100) { drawn = now; draw(); }
    });
    text = `${name} downloaded, ${bytes(size)}`;
  } catch (x) { error = x.name === "AbortError" ? "" : x.message; }
  clearInterval(clock);
  job = null;
  if (!error) announce(text || "Download cancelled");
  if (view) view.end(format, text, error);
  else if (error) downloadError.replaceChildren(problem(error));
  drawButton(!!text && !view);
  if (text && !view) settle = setTimeout(() => drawButton(), 4000);
}

function open() {
  const holder = h("div", {}), live = h("p", { class: "sr", role: "status" });
  let draw, buttons;
  downloadError.replaceChildren();
  // `what` is a copy of the results on screen, or of those already on their way: the file has to be what the labels say
  function fill(what, picked, gone) {
    const change = on => { oneWindow = on; draw(); };
    const some = h("input", { type: "radio", name: "include", checked: !picked, onchange: () => change(false) });
    const one = h("input", { type: "radio", name: "include", checked: what.single || picked, onchange: () => change(true) });
    const include = what.single && !what.area ? null : h("fieldset", {}, h("legend", {}, "Include"),
      what.single ? null : h("label", { class: "check" }, some, what.whole),
      h("label", { class: "check" }, one, h("span", {}, `Window ${what.f + 1}, `, h("span", { class: "mono" }, what.fragment), what.inside)));
    buttons = FORMATS.map(([format, name]) => h("button", { type: "button", class: format === "csv" ? "btn main" : "btn", "data-key": format,
      onclick: () => { if (!job && !gone) run(what, format, name, one.checked && !what.single); } }, name));
    const line = h("p", {}), bar = h("i", {}), track = h("div", { class: "track2", "aria-hidden": "true" }, bar), failed = h("div", {});
    const cancel = h("button", { type: "button", class: "btn", "data-key": "cancel-download", onclick: () => job?.cancel() }, "Cancel");
    const status = h("div", { class: "progress" }, h("div", {}, line, track), cancel);
    draw = (done = "", error = "") => {
      some.disabled = !!job || gone; one.disabled = !!job || gone || (!what.single && what.empty);
      for (const b of buttons) job || gone ? b.setAttribute("aria-disabled", "true") : b.removeAttribute("aria-disabled");
      cancel.style.visibility = job ? "" : "hidden";
      status.classList.toggle("idle", !job && !done);
      status.hidden = !!error;
      failed.replaceChildren(...(error ? [problem(error)] : []));
      const seconds = job ? Math.floor((Date.now() - job.began) / 1000) : 0;
      if (job || done) line.textContent = done || (job.sending ? `Downloading, ${bytes(job.got, job.total)}` : (job.waiting ? "Waiting for the server" : "Preparing the file") + (seconds ? `, ${seconds} s` : ""));
      track.classList.toggle("moving", !!job && !job.total);
      bar.style.width = done ? "100%" : job?.total ? 100 * job.got / job.total + "%" : "";
    };
    holder.replaceChildren(...[include, h("fieldset", {}, h("legend", {}, "Format"), h("div", { class: "formats" }, buttons)), status, failed].filter(Boolean));
    draw();
    return job ? cancel : holder.querySelector("input:checked") || buttons[0];
  }
  // Afterwards the choices are those of the page again, which can have changed meanwhile
  function end(format, text, error) {
    const now = onScreen(), at = document.activeElement, inside = !at || at === document.body || holder.contains(at);
    fill(now || mineWas, now ? oneWindow && !now.empty : oneWindow, !now);
    draw(text, error);
    if (inside) buttons[FORMATS.findIndex(x => x[0] === format)].focus();
  }
  const now = job?.what || onScreen();
  if (!now) return;
  const mineWas = now;
  const first = fill(now, job ? job.one : oneWindow && !now.empty, false);
  const dialog = popover("Download", h("div", { class: "body download" }, holder, live), downloadButton);
  const me = view = { draw: () => draw(), end, live };
  dialog.addEventListener("close", () => { if (view === me) view = null; });
  first.focus();
}
