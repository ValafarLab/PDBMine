---
version: 1
name: PDBMine
description: "Browser interface for PDBMine v2: search a protein sequence and read the backbone angles its fragments take across the PDB. Set like a journal page: the query is an editable sentence, the sequence is text, the Ramachandran plot is the figure. White paper, black rules, one plum accent, no boxes, no shadows, square corners."

colors:
  bg: "#FFFFFF"
  surface: "#F5F5F2"
  text: "#111111"
  muted: "#595959"
  border: "#D9D9D4"
  border-input: "#7A7A76"
  accent: "#8A1550"
  on-accent: "#FFFFFF"
  selected: "#F6E3EC"
  error: "#B3261E"
  helix: "#1F5FA8"
  strand: "#B35900"
  other: "#767676"
  heat: ["#FBEFE6", "#F6C9B0", "#E88F8A", "#C2527F", "#7E2A74", "#2E1245"]

typography:
  residue-name: { fontFamily: STIX Two Text, fontSize: 72px, lineHeight: 72px, fontWeight: 500 }
  page-title: { fontFamily: STIX Two Text, fontSize: 34px, lineHeight: 40px, fontWeight: 500 }
  section: { fontFamily: STIX Two Text, fontSize: 24px, lineHeight: 30px, fontWeight: 500 }
  sentence: { fontFamily: STIX Two Text, fontSize: 19px, lineHeight: 34px, fontWeight: 400 }
  body: { fontFamily: Libre Franklin, fontSize: 16px, lineHeight: 25px, fontWeight: 400 }
  control: { fontFamily: Libre Franklin, fontSize: 14px, lineHeight: 20px, fontWeight: 600 }
  table: { fontFamily: Libre Franklin, fontSize: 14px, lineHeight: 20px, fontWeight: 400 }
  number: { fontFamily: Source Code Pro, fontSize: 14px, lineHeight: 20px, fontWeight: 400 }
  count: { fontFamily: Source Code Pro, fontSize: 20px, lineHeight: 28px, fontWeight: 600 }
  sequence: { fontFamily: Source Code Pro, fontSize: 20px, lineHeight: 28px, fontWeight: 400 }
  tick: { fontFamily: Source Code Pro, fontSize: 13px, lineHeight: 16px, fontWeight: 400 }

rounded: { all: 0px }
spacing: { "1": 4px, "2": 8px, "3": 12px, "4": 16px, "5": 20px, "6": 24px, "7": 28px, "10": 40px, "12": 48px, "16": 64px }
breakpoints: { phone: "max-width 700px", stacked: "max-width 1100px" }
---

# PDBMine design

## Overview

One page, read top to bottom: filter sentence, sequence, plot with the selected residue beside it, matches. The same order holds on a phone.

- Hierarchy comes from type and from 2px black rules above sections. There are no cards, panels or shadows.
- Plum means "selected" or "you can act on this". It is never decoration.
- Serif for headings and the sentence, sans for controls and tables, mono for every sequence and number.
- The filter sentence is both the summary of the query and the way to change it.

The approved mockup is `.B` and `V.B` in `design/src.html`, kept outside this repository. Sections marked **Differs from mockup** are deliberate corrections.

## Colors

```css
:root {
  color-scheme: light;
  --bg: #FFFFFF;
  --sf: #F5F5F2;      /* button fill, disabled fill */
  --tx: #111111;      /* text, section rules */
  --mu: #595959;      /* secondary text */
  --bd: #D9D9D4;      /* row hairlines, decorative only */
  --bi: #7A7A76;      /* control borders, plot frame, count bars */
  --ac: #8A1550;      /* links, selection, focus, primary button */
  --on-ac: #FFFFFF;
  --sel: #F6E3EC;     /* selected window */
  --err: #B3261E;
  --he: #1F5FA8;      /* helix: H G I */
  --st: #B35900;      /* strand: E B */
  --ot: #767676;      /* other: T S P - */
  --h1: #FBEFE6; --h2: #F6C9B0; --h3: #E88F8A;
  --h4: #C2527F; --h5: #7E2A74; --h6: #2E1245;
}
```

Contrast ratios:

| Color | on `--bg` | on `--sf` | on `--sel` |
|---|---|---|---|
| `--tx` | 18.88 | 17.29 | 15.39 |
| `--mu` | 7.00 | 6.41 | 5.71 |
| `--ac` | 9.12 | 8.35 | 7.43 |
| `--err` | 6.54 | 5.98 | 5.33 |
| `--bi` (graphics, 3:1 needed) | 4.31 | 3.95 | 3.51 |
| `--he` / `--st` / `--ot` (graphics) | 6.44 / 4.83 / 4.54 | 5.90 / 4.42 / 4.16 | not used |

White on `--ac` is 9.12. `--bd` is too light to carry meaning: never use it as the border of a control. Structure colors always appear with a word or a DSSP letter.

## Typography

```css
:root {
  --serif: "STIX Two Text", "Times New Roman", serif;
  --sans: "Libre Franklin", "Helvetica Neue", Arial, sans-serif;
  --mono: "Source Code Pro", ui-monospace, Menlo, Consolas, monospace;
}
body { font: 16px/25px var(--sans); }
```

| Use | Font | Size/line | Weight |
|---|---|---|---|
| Residue name ("Gly 10") | serif | 72/72, phone 52/60 | 500 |
| Page title (Protein, API, About) | serif | 34/40 | 500 |
| Wordmark | serif | 24/32 | 500 |
| Section heading | serif | 24/30 | 500 |
| Filter sentence | serif | 19/34, values 600 | 400 |
| Body, inputs | sans | 16/25 | 400 |
| Buttons, field labels | sans | 14/20 | 600 |
| Tables | sans, numbers mono | 14/20, headers 600 | 400 |
| Counts | mono | 20/28 | 600 |
| Sequence letters | mono | 20/28 | 400 |
| Axis ticks, color bar, readout, line numbers | mono | 13/16 | 400 |

- Nothing is smaller than 13px. Inputs stay at 16px so iOS does not zoom.
- Set φ, ψ, χ and ω in `--mono` or `--serif`, including in table headers.
- Use a true minus (U+2212) and an en dash for missing values. Angles on screen are whole degrees; exports keep two decimals.
- Counts use thousands separators.

### Font loading

Self-host woff2, and never load fonts from a CDN. Files: STIX Two Text 400, 500, 600; Libre Franklin 400, 600; Source Code Pro 400, 600 (or one variable file each). All three are under the SIL Open Font License; ship its text beside the files.

Subset to Latin plus `φ ψ χ ω α π ° Å − – · × ← → ₀ ₁ ₃`, and check that each glyph comes from the intended font. Use `font-display: swap`, and preload STIX 500 and Source Code Pro 400. Redraw nothing on font load except canvas text, if any.

## Layout

```css
.in { max-width: 1200px; margin: auto; padding: 0 24px 64px; }   /* phone: 0 12px 40px */
```

Order on the results page:

1. Header: wordmark left, `Search  Protein  API  About` right, 16px vertical padding.
2. 2px rule, then the filter sentence.
3. Sequence, 28px below it.
4. 2px rule, then plot and residue details. 48px below it.
5. 2px rule, then the matches heading, pager and export buttons on one line, then the matches.

| | 1440 | 768 | 375 |
|---|---|---|---|
| Side padding | centered 1200, 24px inside | 24px | 12px |
| Residues per line | 60 | 30 | 20 |
| Residue cell | 17 x 48 | 17 x 48 | 15 x 48 |
| Line-number column | 40px | 40px | 26px (36px from 1,000 residues) |
| Plot | 9px bins, 648px | 8px bins, 576px | 4px bins, 288px |
| Plot and details | two columns, 40px gap | stacked | stacked |
| Residue name | 72px | 72px | 52px |
| Matches | full table | table, angles of the selected residue only | stacked rows |
| Filter editor | popover | popover | bottom sheet |

**Residues per line** follows the available width, not the viewport: 60 from 1110px, 40 from 750px, 30 from 570px; on phones 20 from 336px (346px with the wider number column), otherwise 10. This keeps a 320px screen free of sideways scrolling. Recompute on resize and keep the selection.

**Plot size:** 9px bins above 1100px, 8px from 701px, 4px on phones, 3px (216px) below 354px.

**Differs from mockup:** at 768px the mockup's 60-residue line and full table run off the page; the rules above fix both. On phones the mockup hides Protein, API and About. Instead, put all four links on their own row under the wordmark, 44px tall.

**The plot is not pinned on phones.** It scrolls with the page at every size. Plot, axes and color bar take about 370px, which leaves too little of a small phone's screen for the details. The Previous/Next buttons sit directly under the plot, so a reader can step through residues with the plot in view.

## Shapes and depth

- Radius 0 everywhere. No shadows, gradients or blurs. The color bar is the only gradient.
- 2px `--tx` rule above a section, 1px `--bd` between rows, 1px `--bi` around controls and the plot.
- Popovers and sheets are separated by a 2px `--tx` border. The sheet's backdrop is `rgba(17,17,17,.4)`; the popover's is transparent.
- No transitions or animation anywhere, including loading.

## Components

### Buttons

| Type | Style | Use |
|---|---|---|
| Primary | `--ac` fill, white text, 12px 20px padding, 44px min height | Search, Apply, Upload |
| Default | `--sf` fill, 1px `--bi`, 6px 10px padding, 34px tall | CSV, Parquet, All filters, pager |
| Toggle | white, 1px `--bi`; pressed: `--ac` fill, white text, `aria-pressed` | window buttons |
| Step | 44 x 44, `--sf`, 1px `--bi` | Previous and Next residue |

Hover: border becomes `--tx`. Disabled: `--mu` text on `--sf`, using the `disabled` attribute. On phones, default and toggle buttons are at least 44px tall.

### Focus

```css
:focus-visible { outline: 3px solid var(--ac); outline-offset: 2px; }
.ln button:focus-visible { outline-offset: 1px; position: relative; z-index: 1; }
```

Never remove it. On an accent-filled control the 2px white gap keeps the ring visible. The selected residue letter is filled plum, so its ring needs the raised `z-index` to clear its neighbors.

### Fields

White, 1px `--bi`, 9px 12px padding, 16px text, label above in 14/20 600. Invalid: 2px `--err` border, `aria-invalid="true"`, and the message directly below in `--err` at 14/20, linked by `aria-describedby`. Placeholders are not labels.

### Filter sentence

Values are real `<button>`s inside a paragraph: weight 600, 2px `--ac` underline, 28px tall including the underline, on 34px lines. Each has an accessible name with its field, such as "Resolution, up to 2.5 Å".

| Phrase | Set | Not set |
|---|---|---|
| Window | Windows of **7 residues**, | always set |
| Date | in entries released before **2022-05-01**, (or "deposited before") | in entries released **on any date**, |
| Method | by **X-ray**, / by **X-ray or electron microscopy**, / by **3 methods**, | by **any method**, |
| Resolution | resolution up to **2.5 Å**, | **any resolution**, |
| Organism | from **Homo sapiens**, / from **3 organisms**, | **any organism**, |
| Redundancy | one chain per **90%** cluster, | **every chain**, |
| Conformation | **first** conformation, / **major** conformation, / **all** conformations, | always set |
| Targets | **3 targets excluded at 30%**. | **no targets excluded**. |

These eight always show, in this order. Other filters are inserted before the targets phrase only when set: R-free up to **0.25**; only **12 entries**; **5 entries excluded** (add "and their 90% clusters" when `exclude_identity` is set); UniProt **P69905**; B-factor up to **60**; occupancy from **0.5**; **first model** only; **modified residues excluded**.

After the full stop come two default buttons: `All filters` and `Copy`.

- `Copy` has the accessible name "Copy filter sentence". It writes the sentence as plain text, with every method, organism and ID list written out, followed by "PDBMine release {release}." The label becomes "Copied" for 2 seconds, and a `role="status"` region says the same. If the clipboard is refused, select the sentence text instead.
- Map method names for display (`X-RAY DIFFRACTION` to X-ray, `ELECTRON MICROSCOPY` to electron microscopy, `SOLUTION NMR` to solution NMR). Show any other method as the API gives it, in lower case with NMR kept in capitals. Always send the API's own string.

### Filter editors

One native `<dialog>` opened with `showModal()`, holding the one field that was clicked, plus `Apply` and `Clear`. The browser then handles focus, Escape and return of focus. Clicking the backdrop closes it without applying.

- **Desktop and tablet:** 320px wide, 16px padding, placed 6px under the value, flipped above or shifted to stay on screen.
- **Phone:** full-width sheet at the bottom, 16px padding, at most 85% of the height, scrolling inside, field name as heading, `Apply` full width.

Apply on the results page runs the search again at once. On the first-visit page it only updates the sentence. Enter applies.

| Editor | Control |
|---|---|
| Window | number, 1 to `limits.window` |
| Date | date input, then radios Release (default) and Deposition |
| Method | checkboxes from `/info` `options.methods` |
| Resolution, R-free, B-factor, occupancy | number with unit; `inputmode="decimal"` |
| Organism | name search; one or more |
| Redundancy | radios: every chain, then `options.identity_levels` |
| Conformation | radios: First, Major (highest occupancy), All |
| Targets | see Target upload |

Organisms are found by name, common name or taxonomy ID through `/organisms`; each hit shows its taxonomy ID and chain count.

### All filters

The same dialog, holding every filter: 640px wide and centered on desktop, full screen on phones. Two columns above 700px, one below. Groups separated by a 1px rule with 14/20 600 headings: Entries (date, method, resolution, R-free, include IDs, exclude IDs, cluster identity for excluded entries), Chains (organism, UniProt, redundancy, targets), Residues (conformations, models, B-factor, occupancy, modified residues). `Apply` and `Clear all` stay at the bottom, always visible. Clear all restores the API defaults.

### Sequence

Lines of buttons in groups of 10 with a 10px gap, first position of each line in the left column. Each cell is a letter with a bar hanging below it.

- **A bar counts the matches of the window that starts at that residue.** Height is linear, 15px at the largest count in the sequence, 1px at least when the count is above zero, no bar at zero. The last `window - 1` residues start no window and have no bar.
- The selected window has a `--sel` background across all its residues. The selected residue's letter is white on `--ac`.
- **Differs from mockup:** only the bar at the selected window's start is `--ac`. Bars elsewhere in the window keep the normal color.
- **Differs from mockup:** normal bars are `--bi`, not `#B9B9B3`, which is 1.97:1 on white and fails the 3:1 needed for graphics.

```css
.u i    { display: block; background: var(--bi); }
.inw    { background: var(--sel); }
.w0 .u i { background: var(--ac); }     /* w0 = first residue of the selected window */
.on .l  { background: var(--ac); color: var(--on-ac); }
```

Each button is named "Gly 10, window 10, 313 matches" (without the window part for the last residues), with `aria-pressed` on the selected one.

**Keyboard:** the sequence is one tab stop. Left and Right move one residue, Up and Down one line, Home and End to the ends of the line; Enter or Space selects. Use roving `tabindex`.

**Target size:** cells are 17 or 15px wide, under the 24px minimum. The 44px Previous and Next buttons do the same job, which satisfies WCAG 2.5.8 by the equivalent-control exception. They must therefore exist at every width.

### Selection

State is a residue, a window, and whether all windows are pooled.

- **First load:** the first window with matches, its middle residue, All windows.
- **Clicking a residue:** if the current window covers it, keep the window and the mode. Otherwise take the first window covering it and switch to All windows.
- **Clicking a window button:** pools off, that window.
- The matches table always shows the current window, named in its heading, even in All windows mode.

### Window control

`All windows`, then one button per window covering the residue: number in sans, fragment in mono. For windows of up to 12 residues use buttons. For longer ones use the `All windows` button and a native `<select>` labeled "Window" with entries like "12  AKYVCKICGYIY…".

### Ramachandran plot

`<canvas>` with a 1px `--bi` frame, axis labels in HTML.

- 72 x 72 bins, whole-pixel bins, drawn at `devicePixelRatio`. `counts[0]` is the bin at -180, so draw it at the bottom.
- Empty bins are white. Others use `log(n) / log(max)` interpolated through `--h1` to `--h6`; when the maximum is 1, use `--h6`.
- Ticks at −180, −90, 0, 90, 180 on both axes; guide lines at −90, 0 and 90 in `rgba(0,0,0,.18)`; axis names in 600 between 0 and 90.
- Below: the color bar, 160 x 12, with "1" and "{max} per 5° bin". Below that, one reserved 20px line for the readout: "φ 80 to 85, ψ 0 to 5: 32".
- Readout on hover, tap and keyboard. The canvas is focusable; arrow keys move a 2px `--tx` cell outline, starting at the densest bin. The readout is `aria-live="polite"` for keyboard use only.
- `role="img"` with a name carrying the data: "φ and ψ of Gly 10, 1,231 matches, densest at φ 80 to 85, ψ 0 to 5".
- `touch-action: pan-y`, so the plot never traps scrolling.
- Two native selects under the readout, "x" and "y", offer `options.angles`; defaults φ and ψ. Labels, readout and accessible name follow the choice.
- If `with_angles` is lower than `matches`, add a count "with both angles" next to the matches count.

### Residue details

Previous, "Gly 10", Next in one row, 14px apart. Then the window control, the counts, the structure bar, its key, and the DSSP table.

- Counts: matches always. Chains and entries only for a single window, since the API cannot count them across pooled windows.
- Structure bar: 16px tall, full width, in the order helix, strand, other. Key below it with 10px squares and whole percentages.
- DSSP table: letter, name, count, largest first: H α helix, G 3₁₀ helix, I π helix, P PPII helix, E strand, B bridge, T turn, S bend, - none. Add "not assigned" when `ss_missing` is above zero.
- Unknown residues are "X 10". Previous is disabled at the first residue, Next at the last.

### Matches

Columns: Entry, Chain, Organism, Resolution, Position, φ, ψ, Structure. Rows have 9px vertical padding and a 1px `--bd` rule. Entry links to the protein page, on that chain.

- φ and ψ list one value per residue in 5-character columns. Show all of them only above 1160px and for windows of up to 7. Otherwise show the selected residue only, with headers "φ at 10" and "ψ at 10".
- Resolution is an en dash when missing.
- Organism wraps. If the stored name is all capitals, show it in sentence case, leaving anything in parentheses as stored. **Differs from mockup**, which turns strain codes such as ATCC into lower case.
- Below 701px each match is a block: entry, chain and resolution, then organism, then position and structure, then φ and ψ.
- 50 per page. Pager: `Previous`, "51–100 of 313", `Next`. The API cannot sort, so headers are plain text without arrows.
- Heading: "TLTG, window 7". For fragments over 24 residues show the first 12, an ellipsis and the last 6; the full fragment is in the sequence above.
- A select, "Window 7" or "All windows", then `CSV` and `Parquet`.

## States

Every status is text in place, with no spinner, shimmer or progress bar. Set `aria-busy` on the region and announce through one `role="status"` element. Errors use `role="alert"`.

| State | What shows |
|---|---|
| First visit | Header, rule, sequence textarea (5 lines, mono 16/24, no autocorrect, autocapitalize or spellcheck), Window field with default 7, the filter sentence, `Search`. Nothing else. The sentence starts at "Entries released…" because the window has its own field. `/info` supplies the limits. |
| Searching | `Search` disabled and reading "Searching"; a `Cancel` button beside it aborts the request. On the results page, the sentence stays and "Searching" replaces everything below it. |
| Loading a residue or page | After 300ms, the readout line or pager says "Loading". The plot empties but keeps its frame, so nothing moves. Abort the request for the previous residue. |
| No matches in this window | The matches section says "No matches for TLTG with these filters." Counts read 0, the plot is an empty frame, structure bar and DSSP table are left out. The other windows stay selectable. |
| No matches at all | Below the sequence: "No matches in any window." The plot and matches sections are left out. |
| No angles | The empty frame, with "No values for these angles" in the readout line. |
| Invalid sequence | Under the textarea: "The sequence may only contain letters. Found 7 at position 12." Checked on Search, not while typing. Whitespace, line breaks and a FASTA header line are removed silently. |
| Empty, too long, or shorter than the window | "Enter a sequence." / "3,412 residues; the limit is 3,000." / "The window is longer than the sequence." |
| Too many fragments | "This would read 41,200,000 fragments; use a longer window." under the Window field on the first-visit page, or under the sentence on results, followed by a `Change window` button that opens that editor. |
| Export too large | The server's message beside the export buttons. |
| Busy (503) or server error (500) | The server's message and `Try again`. |
| No connection | "Could not reach the server." and `Try again`. |
| Targets expired, or release changed | The server's message and `Upload again`. |

Server errors arrive as `{"error": "..."}`. Show that text with a capital and a full stop. When a search fails, remove the old results: they no longer match the sentence.

**Long sequences.** Past 6 lines the sequence scrolls in its own region, 322px high so the seventh line shows cut off, with a 1px `--bd` line at the bottom. It is a labeled `role="region"`; moving the selection scrolls it only as far as needed. Add a "Residue" number field with a `Go` button above it. At 3,000 residues, build the buttons once and change classes; do not re-render on each selection.

**Windows longer than a line.** The `--sel` background simply continues on the next lines, including windows of 100. No brackets or connectors.

## Target upload

In the target editor and in All filters. A textarea labeled "FASTA", a `Choose file` button that fills it, "Identity, %" (20 to 100, default 30) and "Coverage" (0.1 to 1, default 0.5), then `Upload`. Limits: 200 sequences, 10,000 residues each, 1 MB in all.

While it runs: "Searching for similar chains", with `Upload` and `Apply` disabled. `Apply` with sequences not yet uploaded uploads them first.

Result, in the same dialog:

- One line: "1,204 chains in 611 entries excluded".
- A table: target, length, entries, closest entry with its identity.
- `Stop excluding` clears it; the dialog's `Apply` applies it.

If `options.target_search` is false, the editor says "Target search is not available on this server." and has no form.

## Protein page

`Protein` opens a page titled "Protein" with one "PDB ID" field and `Open`. An unknown ID shows the server's message under the field.

For an entry:

1. Page title: the ID, for example "1IRO". A link beside it: "RCSB PDB".
2. Facts as a definition list in up to three columns: Method, Resolution, R-free, Released, Deposited, Models, Chains. The API gives no entry title, so none is shown.
3. 2px rule, "Chains": one toggle button per chain. Show 12, then `Show all 60`.
4. 2px rule, one Ramachandran plot for the pressed chain, the size of the main plot, with the chain name, organism, UniProt, residue count, Conformations and Models selects, and structure counts beside it. Chains load one at a time, because some entries have hundreds.
5. 2px rule, "Residues": the per-residue table for that chain. The link from a match opens the chain, scrolled to the matched residue.

**Points, not a heatmap**, since each residue is one value. Shape and color both carry structure: helix is a filled `--he` circle, strand a filled `--st` square, other an open `--ot` diamond, each 6px. One key above the grid. Hover, tap or arrow keys give "Gly 47, φ 82, ψ 7, turn".

**Per-residue table:** Position, Author number (with insertion code), Residue, Conformation (only when present), φ, ψ, ω, χ1 to χ4, Structure, Relative accessibility, B-factor, Occupancy. Numbers are right-aligned. The header row is sticky. 100 rows per page. A jump in `seq_position` gets its own row in `--mu`: "46–52 missing". Below 1100px the table scrolls sideways in a focusable, labeled region with Position and Residue fixed; this is the only place sideways scrolling is allowed.

## API and About pages

One text column, at most 720px, in body type with 24/30 section headings.

- **API:** a table of the v2 endpoints (method, path, purpose), one example request with its response, the limits from `/info`, a link to the interactive reference at `docs`, and v1. Code is mono 14/22 on `--sf` with 12px 16px padding and a `Copy` button, wrapping rather than scrolling on phones.
- **About:** citation with `Copy` for text and BibTeX, database release with its counts from `/info`, software versions, source code, license, contact. Take the citation from the authors. Do not write numbers into the page.

## Implementation

- Plain HTML, CSS and JavaScript modules. No framework, no build step, no third-party requests. The query service serves the files.
- **Path prefix:** the site runs under one such as `/PDBMine`, so every URL is relative (`web/app.js`, `v2/api/search`). Redirect the prefix without a slash to the one with it.
- **Address:** one page; the route and the whole query follow the `#` (`#/results?seq=…&w=7`, `#/protein/1IRO?chain=A`), so results can be bookmarked and shared, and Back works. This part is never sent to the server. New searches add a history entry; selecting a residue replaces the current one.
- `Search` in the header returns to the first-visit form with the current query filled in.
- Insert all API and user text (organisms, target names, errors) with `textContent`. The mockup's `innerHTML` templates are not safe for this.
- Cache `/density` responses in memory by residue, window and angles. Request only what is on screen: the server handles few heavy requests at once.
- Each page has one `h1`. On results it is screen-reader-only: "Results". The residue name and matches heading are `h2`. Include a skip link and `lang="en"`.
- After a search, move focus to the results `h1`. After selecting a residue, leave focus where it is.
- Set `document.title` to the state: "Gly 10, PDBMine".
- In `forced-colors` mode, give selected items a 2px `Highlight` outline, and set `forced-color-adjust: none` on the structure bar and color bar.
- Test at 1440, 768, 375 and 320px, at 200% zoom, by keyboard alone, and with a 3,000-residue sequence at windows of 1, 7 and 100.

For interaction and accessibility detail use the `ui-ux-pro-max` skill. This file decides the look.

## Do

- Put a number on screen only if it came from the API.
- Keep the sentence, the URL and the results in step at all times.
- Use a 2px black rule to start a section, and white space inside it.
- Keep plum for selection, links, focus and the primary button.
- Give every hover readout a tap and a keyboard equivalent.

## Don't

- No subtitles, intro lines, taglines, helper captions, how-to text or "how to read this" notes.
- No annotations, tags or callouts on charts: axis ticks, axis names, counts and the color bar only.
- No animation, transitions, spinners, skeletons or toasts.
- No cards, shadows, rounded corners, glass effects or gradient backgrounds, purple-to-blue heroes included.
- No centered hero with two buttons, three-column feature grid, logo strip, testimonials or pricing table.
- No emoji or decorative icons. The arrows on Previous and Next are the only symbols used as buttons.
- No system font or single sans for everything: the serif, sans and mono roles are fixed.
- No stock phrases: "Supercharge", "Unlock", "Seamless", "Revolutionize", "at the speed of thought".
- No sort arrows or entry titles until the API provides them.
- No university logos, and nothing that imitates RCSB PDB.
- Don't use color alone for structure, selection or errors.
