---
version: 2
name: PDBMine
description: "Browser interface for PDBMine v2: search a protein sequence and read the backbone angles its fragments take across the PDB. Set like a journal page: the query is an editable sentence, the sequence is text, the Ramachandran plot is the figure. One live search page. A band of University of South Carolina garnet holds the query; everything below is white paper with black rules. No boxes, no shadows, square corners."

colors:
  bg: "#FFFFFF"
  surface: "#F2F2F2"
  text: "#111111"
  muted: "#5C5C5C"
  border: "#C7C7C7"
  border-input: "#767676"
  accent: "#73000A"
  on-accent: "#FFFFFF"
  selected: "#FFF2E3"
  error: "#B3261E"
  helix: "#466A9F"
  strand: "#65780B"
  other: "#5C5C5C"
  heat: ["#FFE9D6", "#F5BDA6", "#E07A72", "#CC2E40", "#73000A", "#2B0004"]
  region: { r95: "#F8DDD2", r80: "#E8968F", r50: "#CC2E40" }

typography:
  residue-name: { fontFamily: STIX Two Text, fontSize: 56px, lineHeight: 60px, fontWeight: 500 }
  page-title: { fontFamily: STIX Two Text, fontSize: 34px, lineHeight: 40px, fontWeight: 500 }
  section: { fontFamily: STIX Two Text, fontSize: 24px, lineHeight: 30px, fontWeight: 500 }
  plot-title: { fontFamily: STIX Two Text, fontSize: 24px, lineHeight: 30px, fontWeight: 500 }
  sentence: { fontFamily: STIX Two Text, fontSize: 23px, lineHeight: 38px, fontWeight: 400 }
  body: { fontFamily: Libre Franklin, fontSize: 16px, lineHeight: 25px, fontWeight: 400 }
  control: { fontFamily: Libre Franklin, fontSize: 14px, lineHeight: 20px, fontWeight: 600 }
  table: { fontFamily: Libre Franklin, fontSize: 14px, lineHeight: 20px, fontWeight: 400 }
  number: { fontFamily: Source Code Pro, fontSize: 14px, lineHeight: 20px, fontWeight: 400 }
  count: { fontFamily: Source Code Pro, fontSize: 20px, lineHeight: 28px, fontWeight: 600 }
  sequence: { fontFamily: Source Code Pro, fontSize: 20px, lineHeight: 28px, fontWeight: 400 }
  tick: { fontFamily: Source Code Pro, fontSize: 13px, lineHeight: 16px, fontWeight: 400 }

rounded: { all: 0px }
spacing: { "1": 4px, "2": 8px, "3": 12px, "4": 16px, "5": 20px, "6": 24px, "7": 28px, "10": 40px, "12": 48px, "16": 64px }
breakpoints: { phone: "max-width 700px", stacked: "max-width 1159px" }
---

# PDBMine design

## Overview

One live page. The garnet band on top is the query: sequence, window size, filter sentence. Below it, the sequence strip, the residue and window picker, the tallies and the matches run down the left; the plot stays in view at the right. There is no Search button and no separate results page: the page updates as the query changes. It opens already showing a real example.

- Hierarchy comes from the band, from type and from 2px black rules above sections. There are no cards, panels or shadows.
- Below the band, garnet means "selected" or "you can act on this". It is never decoration.
- Serif for headings and the sentence, sans for controls and tables, mono for every sequence and number.
- The filter sentence is both the summary of the query and the way to change it. Changed phrases carry a remove control, so there is no separate row of tags.
- The plot stays in view beside the matches on wide screens, because hovering a match marks it there.

## Colors

The palette is the University of South Carolina's (sc.edu, Communications toolbox, Colors). Garnet, black and white lead. Accents (Rose, Atlantic, Horseshoe) appear only in data. Never use Dark Garnet in place of Garnet.

```css
:root {
  color-scheme: light;
  --bg: #FFFFFF;
  --sf: #F2F2F2;      /* button fill */
  --tx: #111111;      /* text, section rules, plot outlines */
  --mu: #5C5C5C;      /* secondary text (70% black) */
  --bd: #C7C7C7;      /* row hairlines, decorative only (30% black) */
  --bi: #767676;      /* control borders, plot frame, count bars */
  --ac: #73000A;      /* garnet: the band, links, selection, focus */
  --on-ac: #FFFFFF;
  --sel: #FFF2E3;     /* sandstorm: selected window, marked row */
  --err: #B3261E;
  --he: #466A9F;      /* atlantic, helix: H G I */
  --st: #65780B;      /* horseshoe, strand: E B */
  --ot: #5C5C5C;      /* other: T S P - */
  --r50: #CC2E40; --r80: #E8968F; --r95: #F8DDD2;   /* density regions; r50 is rose */
}
```

Counts run through `#FFE9D6 #F5BDA6 #E07A72 #CC2E40 #73000A #2B0004` (in `plot.js`).

| Color | on `--bg` | on `--sf` | on `--sel` |
|---|---|---|---|
| `--tx` | 18.88 | 16.87 | 17.14 |
| `--mu` | 6.69 | 5.97 | 6.07 |
| `--ac` | 12.12 | 10.82 | 11.00 |
| `--err` | 6.54 | 5.84 | 5.93 |
| `--bi` (graphics, 3:1 needed) | 4.54 | 4.06 | 4.12 |
| `--he` / `--st` / `--ot` (graphics) | 5.49 / 4.95 / 6.69 | 4.91 / 4.42 / 5.97 | 4.99 / 4.49 / 6.07 |

The outline `--tx` is 14.6 on `--r95`, 8.3 on `--r80` and 3.6 on `--r50`.

**On the band** everything is white (12.12 on garnet): text, button borders, the slider, the 2px underline of sentence values and the focus ring. Fields keep a white fill with `--tx` text. Errors are `--err` on a white strip. Structure colors and the plot are never drawn on the band: blue and green do not read on garnet.

`--bd` is too light to carry meaning. Structure colors always appear with a word, a DSSP letter or a pattern; residue letters are never colored by structure.

Anything drawn on the plot that must stay visible over any fill (cursor, marker, selection rectangle) is a line with a 2px white casing under it, so it keeps 3:1 against whatever lies behind it.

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
| Residue name ("Gly 10") | serif | 56/60, phone 48/56 | 500 |
| Page title (Protein, API, About) | serif | 34/40 | 500 |
| Wordmark | serif | 30/36 | 500 |
| Section heading | serif | 24/30 | 500 |
| Plot title ("Gly 10") | serif | 24/30 | 500 |
| Filter sentence | serif | 23/38, phone 21/38, values 600 | 400 |
| Body, inputs | sans | 16/25 | 400 |
| Buttons, field labels | sans | 14/20 | 600 |
| Tables | sans, numbers mono | 14/20, headers 600 | 400 |
| Counts | mono | 20/28 | 600 |
| Sequence letters | mono | 20/28 | 400 |
| Axis ticks, color bar, legend, readout, key, line numbers, smoothing value | mono | 13/16 | 400 |

- Nothing is smaller than 13px. Inputs stay at 16px so iOS does not zoom.
- Set φ, ψ, χ and ω in `--mono` or `--serif`, including in table headers.
- Use a true minus (U+2212) and an en dash for missing values. Angles on screen are whole degrees; exports keep two decimals.
- Counts use thousands separators.

### Font loading

Self-host woff2, and never load fonts from a CDN. Files: STIX Two Text 400, 500, 600; Libre Franklin 400, 600; Source Code Pro 400, 600 (or one variable file each). All three are under the SIL Open Font License; ship its text beside the files.

Subset to Latin plus `φ ψ χ ω α π σ ° Å − – · × ← → ₀ ₁ ₃`, and check that each glyph comes from the intended font. Use `font-display: swap`, and preload STIX 500 and Source Code Pro 400. Redraw nothing on font load except canvas text, if any.

## Layout

Content is at most 1232px wide, centered, with 24px side padding (12px on phones). The header and the band run the full width of the window.

1. Header, garnet: wordmark left, `Search  API  About` right.
2. Band, garnet, search page only: two equal columns with a 48px gap. Left: the sequence box with `Choose file` on its label row, then the window size. Right: the filter sentence, `All filters`, `Copy`, and the status line. One column on phones.
3. White, from 1160px two columns with a 40px gap:
   - left: strip key and sequence strip; picker (Previous, residue name, Next, then the window buttons); tallies beside the structure bar and table; 2px rule, matches.
   - right, 552px: plot title, plot, legend, readout, selection line, controls. `position: sticky; top: 12px` when the window is at least 740px high.
4. Below 1160px, one column: strip, picker, plot, details, matches. The DOM is in this order at every width.

**The picker belongs directly under the strip,** next to the plot. Choosing a residue and one of its windows is the main action on the page, and its effect on the plot must be visible at once.

| | 1440 | 768 | 375 | 320 |
|---|---|---|---|---|
| Residues per line | 30 | 30 | 20 | 10 |
| Residue cell | 17 x 54 | 17 x 54 | 15 x 54 | 15 x 54 |
| Plot, one | 504px | 576px | 288px | 216px |
| Results | two columns | one column | one column | one column |
| Matches | table | table | stacked rows | stacked rows |
| Filter editor | popover | popover | bottom sheet | bottom sheet |

**Residues per line** follows the width of the strip: 60 from 1110px, 40 from 752px, 30 from 574px, 20 from 338px, otherwise 10. Recompute on resize and keep the selection.

**Plot size:** 72 times the smaller of the cap and floor((column width − 46) / 72), at least 3. The cap is 8 for one plot below 1160px, otherwise 7.

**When two plots are pinned,** the page becomes one column at every width: strip, picker, the two plots in a row (stacked on phones), details, matches. The plot is not sticky then.

## Shapes and depth

- Radius 0 everywhere. No shadows, gradients or blurs. The color bar is the only gradient.
- 2px `--tx` rule above a section, 1px `--bd` between rows, 1px `--bi` around controls and the plot.
- Popovers and sheets are separated by a 2px `--tx` border. The sheet's backdrop is `rgba(17,17,17,.4)`; the popover's is transparent.
- A section whose content is being replaced has a dashed 2px `--tx` top rule in place of the solid one. That is its busy mark; nothing else about it changes.
- Motion: see Motion. There is none except the plot cross-fade.

## Motion

One transition exists: the plot's drawing cross-fades from the old image to the new one in 150ms, linear, when the residue, window, angle pair, view or pinned/preview plot changes. It shows what changed. Smoothing, selection and hover redraw at once, without a fade.

- Build it with a second canvas holding the old image above the live one, with a class that sets `opacity` and `transition: opacity 150ms linear`; remove it on `transitionend`. No inline styles in HTML.
- Under `prefers-reduced-motion: reduce`, do not create the second canvas; the new image replaces the old one at once. Add `@media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition: none !important; animation: none !important; } }`.
- Nothing else moves: no entrance effects, no spinners, no skeletons, no progress bars, no toasts, no smooth scrolling. Dialogs open at once.

## Components

### Buttons

| Type | Style | Use |
|---|---|---|
| Primary | `--ac` fill, white text, 12px 20px padding, 44px min height | Apply, Upload, Open {ID} |
| Default | `--sf` fill, 1px `--bi`, 6px 10px padding, 34px tall | CSV, Parquet, PNG, Choose file, All filters, Copy, pager, Pin, Unpin |
| Toggle | white, 1px `--bi`; pressed: `--ac` fill, white text, `aria-pressed` | window buttons, Density and Counts, Select area, Pin |
| Step | 44 x 44, `--sf`, 1px `--bi` | Previous and Next residue |
| Remove | 24 x 24 hit area inside the sentence, glyph `×` (U+00D7), no fill | remove a changed filter phrase |

Hover: border becomes `--tx`. Disabled: `--mu` text on `--sf`, using the `disabled` attribute. On phones, default and toggle buttons are at least 44px tall; the Remove button is 28 x 34 there.

### Focus

```css
:focus-visible { outline: 3px solid var(--ac); outline-offset: 2px; }
.ln button:focus-visible { outline-offset: 1px; position: relative; z-index: 1; }
```

Never remove it. On an accent-filled control the 2px white gap keeps the ring visible. The selected residue letter is filled garnet, so its ring needs the raised `z-index` to clear its neighbors.

### Fields

White, 1px `--bi`, 9px 12px padding, 16px text, label above in 14/20 600. Invalid: 2px `--err` border, `aria-invalid="true"`, and the message directly below in `--err` at 14/20, linked by `aria-describedby`. Placeholders are not labels.

### Input block

Label "Sequence or PDB ID", then one textarea: 3 lines, mono 16/24, `resize: vertical`, no autocorrect, autocapitalize or spellcheck, with the example sequence already in it. On the label's row, at the right: `Choose file`, and when the box holds a PDB ID, `Open 1IRO`. Under the box, the window size.

**One height, always.** The textarea is 3 lines in every state: at the start, with results, after an error. Longer text scrolls inside it; the sequence strip below shows the whole sequence. Because it never changes size, nothing jumps when results appear. A visitor may drag it taller; that is the visitor's change and is kept.

**What the box takes.** It accepts, after trimming:

| Content | Action |
|---|---|
| A PDB ID: 4 characters, the first a digit (`^[0-9][A-Za-z0-9]{3}$`) | Nothing runs while typing. `Open 1IRO` appears; Enter or that button opens `#/protein/1IRO`. IDs are upper-cased. |
| Anything else | A sequence: plain letters, one FASTA record, or three-letter codes. Cleaned as before. |
| A dropped or chosen file | Read as text, then handled as a sequence. |

A digit is never valid in a sequence, so an ID cannot be mistaken for one. An unknown ID shows the server's message under the box (`role="alert"`) and keeps the results. Dropping or choosing a file: over 1 MB gives "The file is larger than 1 MB."; more than one file gives "Drop one file."; text containing NUL bytes gives "That file is not text." A file with more than one FASTA record gives "There is more than one sequence. Enter one at a time." A successful file replaces the box content with the sequence and updates at once.

**Drop target.** The textarea. While a file is dragged over it, it gets a 2px `--ac` outline with 2px offset; no text. The keyboard and touch equivalent is `Choose file` (a native file input behind a default button, 44px on phones).

**Enter.** Enter in the box, the window number or the slider applies at once, skipping the debounce. In the textarea, Shift+Enter inserts a line break; Enter does not. Ignore Enter while an IME is composing. Handle it in `keydown`: the page has several fields and no submit button, so implicit form submission is not reliable. Pasting or dropping applies at once.

**Window size.** Label "Window, residues", a range input and a number input sharing one value, one line. Range 1 to the smaller of `limits.window` and the sequence length; step 1. The slider is named "Window, residues, slider"; the thumb is 28px, the row 44px. If the sequence becomes shorter than the window, the window drops to the length and the status says "Window set to 12." The number field accepts typing; anything outside the range or not a whole number shows "Enter a whole number from 1 to 100." under it (the real maximum), keeps the old results and does not update. The sentence no longer holds a window phrase.

**Updating.** After any change, wait, then start a request; a newer change cancels the older request and its wait.

| Change | Wait |
|---|---|
| Typing in the box, window 4 or more | 400ms after the last key |
| Window slider or number, window 4 or more | 300ms after the last change |
| Any of the above while the window is 1 to 3 | 1,000ms after the last change |
| Paste, drop, chosen file, Enter, a filter applied in a dialog or removed with ×, a residue or window picked | none |

Windows of 1 to 3 read the most fragments, so they wait until the user has stopped adjusting; Enter overrides.

**Errors while typing.** Check the sequence when the wait ends, not on each key. An empty box reports "Enter a sequence." only on Enter or blur. Other messages (below, under States) show when the wait ends. An invalid box shows its error and keeps the old results; the address keeps the last valid query.

### Status line

A reserved 36px line at the foot of the band's right column, so nothing moves. It is white, 14/20, and is empty at rest. It reads "Waiting" during a wait, "Updating" while a request runs, and after a failure the server's message with a `Try again` button (`role="alert"`). It is the only text that announces busy state; the screen-reader status also says, when a request ends, "313 matches in 12 windows". Do not announce while typing.

### Filter sentence

Values are real `<button>`s inside a paragraph: weight 600, 2px `--ac` underline, 28px tall including the underline, on 34px lines. Each has an accessible name with its field, such as "Resolution, up to 2.5 Å".

| Phrase | Set | Not set |
|---|---|---|
| Date | Entries released before **2022-05-01**, (or "deposited before") | Entries released **on any date**, |
| Method | by **X-ray**, / by **X-ray or electron microscopy**, / by **3 methods**, | by **any method**, |
| Resolution | resolution up to **2.5 Å**, | **any resolution**, |
| Organism | from **Homo sapiens**, / from **3 organisms**, | from **any organism**, |
| Redundancy | one chain per **90%** cluster, | **every chain**, |
| Conformation | **major** conformation, / **all** conformations, | **first** conformation, |
| Targets | **3 targets excluded at 30%**. | **no targets excluded**. |

The window is not in the sentence; it has its own control. These seven always show, in this order, and the sentence starts "Entries". Other filters are inserted before the targets phrase only when set: R-free up to **0.25**; only **12 entries**; **5 entries excluded** (add "and their 90% clusters" when `exclude_identity` is set); UniProt **P69905**; B-factor up to **60**; occupancy from **0.5**; **first model** only; **modified residues excluded**.

**Removing a filter.** Every phrase that differs from its default (the "Set" column, except the always-present conformation default) is followed by a `×` Remove button with the name "Remove resolution filter" (field name in lower case). It resets that field to its default at once, with no wait and no confirmation. Removing targets clears the uploaded set. The phrase goes back to its "Not set" form. Focus: if that phrase is still in the sentence, to its value button; if it disappeared (an optional filter), to the next value button, or to `All filters` when none follows. The `×` is not a tab stop of its own beyond normal order: it follows its value in the tab order. There is no separate tag row and no "Clear all" beside the sentence; `Clear all` lives in All filters.

**Count change.** After every change from a dialog or from `×`, the matches count in the residue details shows the old and the new figure, for example `2,337 → 29`, and the screen-reader status says "Matches changed from 2,337 to 29." See Residue details.

After the full stop come two default buttons: `All filters` and `Copy`.

- `Copy` has the accessible name "Copy filter sentence". It writes the sentence as plain text, with the window phrase first ("Windows of 7 residues, in entries released…"), every method, organism and ID list written out, followed by "PDBMine release {release}." The label becomes "Copied" for 2 seconds, and the status region says the same. If the clipboard is refused, select the sentence text instead.
- Map method names for display (`X-RAY DIFFRACTION` to X-ray, `ELECTRON MICROSCOPY` to electron microscopy, `SOLUTION NMR` to solution NMR). Show any other method as the API gives it, in lower case with NMR kept in capitals. Always send the API's own string.

### Filter editors

One native `<dialog>` opened with `showModal()`, holding the one field that was clicked, plus `Apply` and `Clear`. The browser then handles focus, Escape and return of focus. Clicking the backdrop closes it without applying.

- **Desktop and tablet:** 320px wide, 16px padding, placed 6px under the value, flipped above or shifted to stay on screen.
- **Phone:** full-width sheet at the bottom, 16px padding, at most 85% of the height, scrolling inside, field name as heading, `Apply` full width.

Apply runs the update at once. Enter applies.

| Editor | Control |
|---|---|
| Date | presets, date input, then radios Release (default) and Deposition |
| Method | checkboxes from `/info` `options.methods` |
| Resolution, R-free, B-factor, occupancy | number with unit; `inputmode="decimal"` |
| Organism | name search; one or more |
| Redundancy | radios: every chain, then `options.identity_levels` |
| Conformation | radios: First, Major (highest occupancy), All |
| Targets | see Target upload |

**Date presets.** Above the date input, toggle buttons (wrapping; 44px on phones), "Before CASP13" to "Before CASP17". Pressing one sets the date field to that CASP season's first target-release date; it is shown pressed while the date field equals it, and editing the date by hand unpresses it. The sentence shows the date, not the label.

| Preset | First targets released |
|---|---|
| CASP13 | 2018-05-01 |
| CASP14 | 2020-05-18 |
| CASP15 | 2022-05-02 |
| CASP16 | 2024-05-01 |
| CASP17 | 2026-04-27 (first week, April 27 to May 1) |

From the timetables on predictioncenter.org. Entries of that day and later are left out.

Organisms are found by name, common name or taxonomy ID through `/organisms`; each hit shows its taxonomy ID and chain count.

### All filters

The same dialog, holding every filter except the window: 640px wide and centered on desktop, full screen on phones. Two columns above 700px, one below. Groups separated by a 1px rule with 14/20 600 headings: Entries (date, method, resolution, R-free, include IDs, exclude IDs, cluster identity for excluded entries), Chains (organism, UniProt, redundancy, targets), Residues (conformations, models, B-factor, occupancy, modified residues). `Apply` and `Clear all` stay at the bottom, always visible. Clear all restores the API defaults.

### Sequence

Above the strip, one key line: "Bars: matches per window, most 313" at the left, then the structure key at the right: three swatches of the structure band (see below) each with its word, "Helix", "Strand", "Other". On phones the key wraps to two lines. The 313 is the largest bar's count.

Lines of buttons in groups of 10 with a 10px gap, first position of each line in the left column. Each cell is, top to bottom: the letter (28px), the structure band (6px), a 2px gap, and the bar (up to 15px).

- **A bar counts the matches of the window that starts at that residue.** Height is linear, 15px at the largest count in the sequence, 1px at least when the count is above zero, no bar at zero. The last `window - 1` residues start no window and have no bar.
- **The structure band** shows the most common structure at that residue, across every match of every window that covers it. It is 6px high and the full cell width, minus 2px each side. Three patterns, so color is never the only cue: helix is a solid `--he` band; strand is `--st` with 45-degree stripes (2px on, 2px off); other is `--ot`, a 2px line centered in the band. Residues with no assigned structure have no band. Patterns are CSS classes using `repeating-linear-gradient`; they are not inline styles.
- The selected window has a `--sel` background across all its residues. The selected residue's letter is white on `--ac`.
- **A pinned residue** (see Plots) has a 2px `--tx` outline inside its letter cell, and its accessible name ends ", pinned".
- only the bar at the selected window's start is `--ac`. Bars elsewhere in the window keep the normal color.
- normal bars are `--bi`, not `#B9B9B3`, which is 1.97:1 on white and fails the 3:1 needed for graphics.

```css
.u i    { display: block; background: var(--bi); }
.inw    { background: var(--sel); }
.w0 .u i { background: var(--ac); }     /* w0 = first residue of the selected window */
.on .l  { background: var(--ac); color: var(--on-ac); }
.ss-h   { background: var(--he); }
.ss-e   { background: repeating-linear-gradient(135deg, var(--st) 0 2px, transparent 2px 4px); }
.ss-o   { background: linear-gradient(var(--ot), var(--ot)) center / 100% 2px no-repeat; }
```

Each button is named "Gly 10, helix, window 10, 313 matches" (without the window part for the last residues, without the structure word when none), with `aria-pressed` on the selected one.

**Keyboard:** the sequence is one tab stop. Left and Right move one residue, Up and Down one line, Home and End to the ends of the line; Enter or Space selects. Use roving `tabindex`. Moving focus previews that residue's plot (see Preview); Enter selects.

**Target size:** cells are 17 or 15px wide, under the 24px minimum. The 44px Previous and Next buttons do the same job, which satisfies WCAG 2.5.8 by the equivalent-control exception. They must therefore exist at every width.

### Selection

State is a residue, a window, and whether all windows are pooled.

- **First load:** the first window with matches, its middle residue, All windows. The ubiquitin example opens on Gly 10.
- **Clicking a residue:** if the current window covers it, keep the window and the mode. Otherwise take the first window covering it and switch to All windows.
- **Clicking a window button:** pools off, that window.
- The matches table always shows the current window, named in its heading, even in All windows mode.
- A new sequence resets all of this, and drops the pin and the plot selection. A changed window size or filter keeps the residue where it still exists, keeps the plot selection and the pin (a pinned window that no longer exists becomes All windows), and otherwise follows the first-load rule.

### Window control

`All windows`, then one button per window covering the residue: number in sans, fragment in mono. For windows of up to 12 residues use buttons. For longer ones use the `All windows` button and a native `<select>` labeled "Window" with entries like "12  AKYVCKICGYIY…".

### Plots

One plot component draws the selected residue, the optional pinned residue and the strip preview. Each plot is a title row, a `<canvas>` with a 1px `--bi` frame, axis labels in HTML, a legend line, and a reserved 20px readout line.

**Title row.** Serif 19/26 residue name ("Gly 10"), then mono 13/16 "all windows" or "window 10", then "1,231 matches", wrapping on narrow screens. At the right, a `Pin` toggle (`aria-pressed`, named "Pin Gly 10") on the selected plot, or a default `Unpin` button (named "Unpin Gly 10") on the pinned plot. The title keeps the plot self-labelled when the large residue name has scrolled away.

**Controls**, shared by both plots, in rows below the plots (below the pinned pair when there are two): the "x" and "y" selects (options from `options.angles`, defaults φ and ψ; labels, readout and accessible name follow the choice); `Density` and `Counts` as two toggle buttons; "Smoothing" as a range input, 5 to 30, step 1, default 9, followed by its value in mono, "9°"; the `Select area` toggle; `PNG`. In the Counts view the smoothing control is hidden but its row keeps its height. If `with_angles` is lower than `matches`, add "with both angles" count next to the matches count.

**Views.** Both views read the same data, and both work for every pair in `options.angles`, including ω and χ1 to χ4: every axis runs −180 to 180 and is periodic.

#### Density (default)

A kernel density estimate that wraps at ±180° on both axes, with the matches as dots on top.

- **Estimate:** Gaussian, standard deviation = the smoothing value in degrees, computed in the browser from counts the server sends with the 5° ones, wrapped on both axes, on a 180 x 180 grid (2° cells, `fine_counts`). Changing smoothing redraws at once from the same counts, with no request. This is `web/kde.js` (`smooth`, `levels`, `outline`).
- **Regions:** three nested filled regions, each the smallest area holding 50%, 80% and 95% of the density. Fills `--r95` (outer), `--r80`, `--r50` (inner), drawn outer first. Each region is outlined 1.5px `--tx` along its contour, which gives every boundary at least 4.3:1. Contours that reach an edge continue on the opposite edge; no outline is drawn along the frame.
- **Dots:** one per match with both angles, at its exact angles: 3px diameter, `--tx` fill, 1px white ring. Drawn when there are 5,000 or fewer; none above that. They come from the server as exact values (see API needs), not from the bins.
- **Fewer than 30 matches with both angles:** dots only, no regions (the smoothing control is hidden as in Counts). Zero: the empty frame.
- **Legend line** (13/16 mono, wraps): three 14px swatches, each with a 1px `--tx` border, labelled "50%", "80%", "95% of density" (the regions hold shares of the density, not of the matches); and, when dots are drawn, a dot swatch labelled "match".
- Guide lines at −90, 0 and 90 in `rgba(0,0,0,.18)`, drawn under the regions.

#### Counts

The 5° squares: 72 x 72 bins, whole-pixel bins, drawn at `devicePixelRatio`. `counts[0]` is the bin at -180, so draw it at the bottom. Empty bins are white. Others use `log(n) / log(max)` interpolated through the six counts colors; when the maximum is 1, use the last. Legend: the 160 x 12 color bar with "1" and "{max} per 5° bin". Counts is available for any number of matches.

#### Both views

- Ticks at −180, −90, 0, 90, 180 on both axes; axis names in 600 between 0 and 90.
- Readout on hover, tap and keyboard, in both views, from the 5° bins: "φ 80 to 85, ψ 0 to 5: 32". The canvas is focusable; arrow keys move a 2px `--tx` cell outline (with white casing), starting at the densest bin; Shift+arrow moves 6 bins. The readout is `aria-live="polite"` for keyboard use only.
- `role="img"` replaced by `role="application"` with `aria-roledescription="plot"` and a name carrying the data: "φ and ψ of Gly 10, 1,231 matches, density view, densest at φ 80 to 85, ψ 0 to 5". An `sr`-only description lists the keys: arrows move, Enter sets a selection corner, Escape clears.
- `touch-action: pan-y` by default, so the plot never traps scrolling. With `Select area` on it is `none`.
- **PNG matches the view.** Density: regions, outlines, dots and a legend row with the three swatches, plus "Smoothing 9°". Counts: bins and the color bar. Title, ticks and axis names as now. Hover marker, cursor and selection rectangle are not drawn. Each plot has its own `PNG`: in the main controls for one plot, in its title row for a pinned pair.
- The cross-fade of Motion applies to both views and between them.

#### Selecting an area

A rectangle on the plot narrows the matches table, the tallies, the structure bar and the exports to matches whose angles for the selected residue lie inside it. The plot itself keeps showing every match.

- **Mouse and pen:** press on the plot, drag, release. The pointer is captured, so the drag continues outside the plot. Under 4px of movement is a click, not a selection. The rectangle snaps to the 5° bins, covering the first and last bin touched.
- **Crossing ±180°:** drag past an edge and keep going: the pointer position wraps (up to one plot width past the edge). The rectangle is the arc traversed in the direction of the drag, at most 360° on each axis. It is drawn in two or four pieces when it crosses. A selection is stored as lo and hi per axis running east; hi below lo means it crosses ±180°.
- **Touch:** `Select area` pressed makes a drag on the plot draw the rectangle instead of scrolling (and may be dragged off an edge to cross it). Not pressed, a drag scrolls the page. The button is 44px on phones.
- **Keyboard:** on the focused plot, Enter sets one corner at the cursor; arrows move the opposite corner and the rectangle follows, wrapping at the edges; Enter again applies; Escape cancels the draft, and Escape with no draft clears the selection. The readout says the draft's extent.
- **Drawn as** a 2px `--ac` line with 2px white casing, no fill. While a drag is in progress the matches do not update; they update on release or on the applying Enter.
- **Selection line** (reserved 34px under the readout): mono 13/16 "φ −90 to −30, ψ −70 to −10" and a default `Clear selection` button. Empty when there is none.
- **Kept** when the residue, window, filters or window size change; **cleared** when the sequence changes or either angle select changes. It is not drawn on a pinned plot or a preview.
- **Address:** `box=−90,−30,−70,−10` as lo and hi of x then of y, in whole degrees. Shared URLs restore it.
- **In the details:** the matches tally reads "312 of 1,231 matches"; the structure bar, DSSP table and tallies of chains and entries describe the 312. The matches heading and pager count the 312. An empty selection: "No matches in the selection." with `Clear selection`. The exports' scope select reads "Window 7, in selection" and "All windows, in selection". No count change arrow is shown while a selection is active.

#### Pinning and comparing

`Pin` pins the selected residue and its window mode. Selecting another residue then shows two plots, the pinned one first (left, or above on phones), each with its own title row and legend; the main controls apply to both. They have independent scales and independent regions, since each describes its own residue. The pinned plot has no selection, readout marker or hover marker. `Unpin` removes it and returns to one plot. The `Pin` toggle on the selected plot is pressed when the selected residue and window equal the pinned ones; then there is one plot. A pinned residue shows its marker in the strip. Address: `pin=23` (1-based), and `pinw=21` when it is one window; absent means all windows.

#### Preview

Hovering a residue in the strip, or moving keyboard focus onto one, previews its plot in the main plot position. The title row reads "Preview Gly 12" (the word is the cue, not color); the pin toggle is disabled; the hover marker and selection rectangle are hidden; the details, tallies and matches do not change. The preview uses the window rule of a click. Use the cached data at once if there is any; otherwise start the request after the pointer or focus has rested 150ms, so a sweep across the strip sends nothing, and abort it on leave. Leaving the strip restores the selected plot. Touch has no preview: a tap selects, which is the equivalent.

#### Linked hover from the matches

Hovering or focusing a matches row, or tapping one (see Matches), marks that match's angles for the selected residue on the plot of the current angle pair, as a 6px ring: `--tx`, 2px, with 2px white casing. It is not shown for a match lacking the plotted angles. It works in both views, and is removed when the pointer leaves or focus moves. On the pinned plot there is none.

### Residue details

The counts, and beside them the structure bar, its key and the DSSP table. The residue name row (Previous, "Gly 10", Next, 14px apart) and the window control are in the picker above.

- Counts: matches always. Chains and entries only for a single window, since the API cannot count them across pooled windows.
- **Count change:** after a filter changes, the matches count reads `2,337 → 29` in its usual count style (the same number is not repeated). It holds until anything else changes: a residue, window, mode, selection, sequence, window size or another filter replaces it. If the earlier figure is not for the same residue and mode, show the plain number.
- Structure bar: 16px tall, full width, in the order helix, strand, other. Key below it with 10px squares and whole percentages. The key squares use the same three patterns as the strip band.
- DSSP table: letter, name, count, largest first: H α helix, G 3₁₀ helix, I π helix, P PPII helix, E strand, B bridge, T turn, S bend, - none. Add "not assigned" when `ss_missing` is above zero.
- Unknown residues are "X 10". Previous is disabled at the first residue, Next at the last.

### Matches

Columns: Entry, Chain, Organism, Resolution, Position, φ, ψ, Structure. Rows have 9px vertical padding and a 1px `--bd` rule. Entry links to the protein page, on that chain.

- φ and ψ show the selected residue only, with headers "φ at 10" and "ψ at 10" (the full-width list of every residue's angles is gone, since the column is 560px). When the plotted pair is not φ and ψ, the table still shows φ and ψ.
- Resolution is an en dash when missing.
- Organism wraps. If the stored name is all capitals, show it in sentence case, leaving anything in parentheses as stored.
- Below 701px each match is a block: entry, chain and resolution, then organism, then position and structure, then φ and ψ.
- 50 per page. Pager: `Previous`, "51–100 of 313", `Next`. The API cannot sort, so headers are plain text without arrows.
- Heading: "TLTG, window 7". For fragments over 24 residues show the first 12, an ellipsis and the last 6; the full fragment is in the sequence above.
- A select, "Window 7" or "All windows", then `CSV`, `Parquet` and `v1 format` (the tar of PDBMine 1). All three follow the filters and the selection.

**Row marking.**

- **Keyboard:** the table body is one tab stop (roving `tabindex` on rows). Up and Down move between rows, Home and End to the first and last, Page Up and Page Down by 10. The focused row shows a 3px `--ac` outline and marks the plot. Enter on the focused row follows its Entry link; the link is a tab stop only in the focused row, and others have `tabindex="-1"`.
- **Pointer:** hovering a row gives it a `--sel` background and marks the plot.
- **Touch and phone:** tapping a row (not its link) marks it: `--sel` background, a 2px `--ac` left edge, and the plot marker. Tapping it again, another row, or pressing Escape, unmarks. A marked row on a phone, tablet or pinned layout, where the plot is not in view, gains a `Show on plot` button (44px) that scrolls the plot into view at once, without smooth scrolling.
- Marking never moves focus, scrolls the page, or changes the URL.

## States

Every status is text in place, with no spinner, shimmer or progress bar. Set `aria-busy` on the region that is loading and announce through the one `role="status"` element. Errors use `role="alert"`.

**Old results stay.** On any update, the previous results stay visible and readable, `aria-busy="true"`, with the dashed rule on each region that is being replaced and "Updating" in the status line. Do not dim or cover them. When the answer arrives, replace in place; the plot cross-fades. Replace the whole page content only for the first load, or for a new sequence whose strip has a different length. Nothing under a busy region changes size; it is reserved or replaced with equal size.

| State | What shows |
|---|---|
| Start | The input block holding the ubiquitin example (`MQIFVKTLTGKTITLEVEPSDTIENVKAKIQDKEGIPPDQQRLIFAGKQLEDGRTLSDYNIQKESTLHLVLRLRGG`), window 5, default filters, and the real results for it: strip, plot, details, matches. Nothing else, and no label calls it an example. The address is `#/`. `/info` supplies the limits. |
| Waiting, Updating | As above. A filter, window or sequence change; "Waiting" while the debounce runs, "Updating" while the request runs. |
| Loading a residue, a window, a page, a preview or an export | The same: old content stays, the section's rule is dashed, "Updating" in the status line. A pager shows "Loading" after 300ms, in place. |
| No matches in this window | The matches section says "No matches for TLTG with these filters." Counts read 0, the plot is an empty frame, structure bar and DSSP table are left out. The other windows stay selectable. |
| No matches at all | Below the strip: "No matches in any window." The plot and matches sections are left out. |
| No angles | The empty frame, with "No values for these angles" in the readout line. |
| Invalid sequence | Under the box: "The sequence may only contain letters. Found 7 at position 12." Shown when the wait ends. Whitespace, line breaks and a FASTA header line are removed silently. Old results stay; the address keeps the last valid query. |
| Empty, too long, or shorter than the window | "Enter a sequence." (on Enter or blur only) / "3,412 residues; the limit is 3,000." Shorter than the window cannot happen: the window drops to the length. |
| Window out of range | Under the window: "Enter a whole number from 1 to 100." Old results stay. |
| Too many fragments | "This would read 41,200,000 fragments; use a longer window." under the window size. Old results stay, marked stale (below). |
| PDB ID not found | The server's message under the box. Old results stay. |
| File problems | The messages above, under the box. Old results stay. |
| Export too large | The server's message beside the export buttons. |
| Request failed: busy (503), server error (500), no connection | In the status line, the message and `Try again`. See below. |
| Targets expired, or release changed | In the status line, the server's message and `Upload again`, which opens the targets editor. |
| Start page cannot load | The same message and `Try again` in place of the results; the input block stays. |

Server errors arrive as `{"error": "..."}`. Show that text with a capital and a full stop.

**When an update fails after results exist,** the old results stay, because the visitor asked for that, but they no longer match the controls. Mark them: the results' top rule stays dashed, and the status line reads "Showing the previous results. {message}" with `Try again`. The address keeps describing the results on screen; Try again runs the query in the controls. They are cleared the next time any update succeeds.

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

Protein pages stay, but there is no Protein link in the header and no ID field on the page. They are reached from the PDB ID in the search box, from a match's Entry link, or from an address. `#/protein` with no ID goes to `#/`. An unknown ID in an address shows the server's message (`role="alert"`) and a link, "Search". No nav item is current on a protein page.

For an entry:

1. Page title: the ID, for example "1IRO". A link beside it: "RCSB PDB".
2. Facts as a definition list in up to three columns: Method, Resolution, R-free, Released, Deposited, Models, Chains. The API gives no entry title, so none is shown.
3. 2px rule, "Chains": one toggle button per chain. Show 12, then `Show all 60`.
4. 2px rule, one Ramachandran plot for the pressed chain, the size of the main plot, with the chain name, organism, UniProt, residue count, Conformations and Models selects, and structure counts beside it. Chains load one at a time, because some entries have hundreds.
5. 2px rule, "Residues": the per-residue table for that chain. The link from a match opens the chain, scrolled to the matched residue.

**Points, not a heatmap**, since each residue is one value. Shape and color both carry structure: helix is a filled `--he` circle, strand a filled `--st` square, other an open `--ot` diamond, each 6px. One key above the grid. Hover, tap or arrow keys give "Gly 47, φ 82, ψ 7, turn". This plot has no view toggle, smoothing, area selection, pin or preview.

**Per-residue table:** Position, Author number (with insertion code), Residue, Conformation (only when present), φ, ψ, ω, χ1 to χ4, Structure, Relative accessibility, B-factor, Occupancy. Numbers are right-aligned. The header row is sticky. 100 rows per page. A jump in `seq_position` gets its own row in `--mu`: "46–52 missing". Below 1100px the table scrolls sideways in a focusable, labeled region with Position and Residue fixed; this is the only place sideways scrolling is allowed.

## API and About pages

One text column, at most 720px, in body type with 24/30 section headings.

- **API:** a table of the v2 endpoints (method, path, purpose), one example request with its response, the limits from `/info`, a link to the interactive reference at `docs`, and v1. Code is mono 14/22 on `--sf` with 12px 16px padding and a `Copy` button, wrapping rather than scrolling on phones.
- **About:** citation with `Copy` for text and BibTeX, database release with its counts from `/info`, software versions, source code, license, contact. Take the citation from the authors. Do not write numbers into the page.

## Implementation

- Plain HTML, CSS and JavaScript modules. No framework, no build step, no third-party requests. The query service serves the files. Strict CSP: no inline `<style>`, `style=""` attributes or inline scripts in HTML; styles set from JS properties (`el.style.setProperty`) are fine, and so is drawing on canvas.
- **Path prefix:** the site runs under one such as `/PDBMine`, so every URL is relative (`web/app.js`, `v2/api/search`). Redirect the prefix without a slash to the one with it.
- **Address:** one search page. The route and the whole query follow the `#`: `#/` is the start state; any change gives `#/?seq=…&w=7&r=10&window=6&box=…&pin=…`, plus `x`, `y`, `view=counts`, `sm=12` when they differ from φ, ψ, density and 9. `#/results?…` is accepted forever, and rewritten to `#/?…` with `replaceState`. Protein pages are `#/protein/1IRO?chain=A`. This part is never sent to the server. A PDB ID is not stored in the search address; it opens the protein page.
- **History:** a pushed entry for a new sequence (Enter, paste, drop, chosen file, or a typing pause that produces a different valid sequence), for a filter applied in a dialog or removed with `×`, and for opening a protein. Everything else replaces the current entry: window size, residue, window, mode, selection, pin, view, smoothing and angle pair. Back therefore does not step through slider values. After Back, restore the controls and the results from the address.
- `Search` and the wordmark in the header go to the current query on the search page (the last query when coming from another page); on the search page itself they focus the box.
- **Requests:** one controller per kind of request (search, density, matches, preview, points); a newer one aborts the older. Cache `/density` and points responses in memory by residue, window and angles; pin, preview and the selected plot share the cache. Request only what is on screen: the server handles few heavy requests at once. Only one preview request at a time.
- Insert all API and user text (organisms, target names, errors) with `textContent`. Never use `innerHTML`. Files read for the sequence box are text only; check size and NUL bytes before use.
- Each page has one `h1`. On the search page it is screen-reader-only: "Search". The residue name and matches heading are `h2`. Include a skip link and `lang="en"`.
- Never move focus because results updated: the user may be typing. Selecting a residue leaves focus where it is.
- Set `document.title` to the state: "Gly 10, PDBMine".
- In `forced-colors` mode, give selected items a 2px `Highlight` outline, and set `forced-color-adjust: none` on the structure bar, strip band, region swatches and color bar.
- Test at 1440, 768, 375 and 320px, at 200% zoom, by keyboard alone, with `prefers-reduced-motion`, and with a 3,000-residue sequence at windows of 1, 7 and 100.

For interaction and accessibility detail use the `ui-ux-pro-max` skill. This file decides the look.

## Do

- Put a number on screen only if it came from the API. The 50, 80 and 95% regions and the smoothing default are settings, not data.
- Keep the sentence, the URL and the results in step at all times.
- Use a 2px black rule to start a section, and white space inside it.
- Below the band, keep garnet for selection, links, focus and the primary button.
- Give every hover readout a tap and a keyboard equivalent.
- Leave old results on screen while new ones load.

## Don't

- No subtitles, intro lines, taglines, helper captions, how-to text or "how to read this" notes. Headings, content and control labels only.
- No annotations, tags or callouts on charts: axis ticks, axis names, counts, legends, the color bar and the marks above only.
- No animation, spinners, skeletons or toasts. The one transition is the 150ms plot cross-fade, and not under reduced motion. No entrance effects.
- No cards, shadows, rounded corners, glass effects or gradient backgrounds, purple-to-blue heroes included.
- No centered hero with two buttons, three-column feature grid, logo strip, testimonials or pricing table.
- No emoji or decorative icons. The arrows on Previous and Next, and the `×` that removes a filter phrase, are the only symbols used as buttons.
- No system font or single sans for everything: the serif, sans and mono roles are fixed.
- No stock phrases: "Supercharge", "Unlock", "Seamless", "Revolutionize", "at the speed of thought".
- No sort arrows or entry titles until the API provides them.
- No university logos, and nothing that imitates RCSB PDB.
- Don't use color alone for structure, selection, regions or errors.
- Don't hide results or empty them while an update runs.
