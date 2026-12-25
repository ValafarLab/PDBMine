---
version: 2
name: PDBMine
description: "Browser interface for PDBMine v2: search a protein sequence and read the backbone angles its fragments take across the PDB. The site opens on one field for a sequence or PDB ID. Results open on the whole protein: every residue is a column showing how often each φ and ψ occurs. Below it, one residue in detail. A slim band of University of South Carolina garnet holds the query; everything below is white paper with black rules. No boxes, no shadows, square corners, except on the start page, which is one rounded search box."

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
  residue-name: { fontFamily: STIX Two Text, fontSize: 34px, lineHeight: 40px, fontWeight: 500 }
  page-title: { fontFamily: STIX Two Text, fontSize: 34px, lineHeight: 40px, fontWeight: 500 }
  section: { fontFamily: STIX Two Text, fontSize: 24px, lineHeight: 30px, fontWeight: 500 }
  plot-title: { fontFamily: STIX Two Text, fontSize: 24px, lineHeight: 30px, fontWeight: 500 }
  sentence: { fontFamily: Libre Franklin, fontSize: 16px, lineHeight: 28px, fontWeight: 400 }
  body: { fontFamily: Libre Franklin, fontSize: 16px, lineHeight: 25px, fontWeight: 400 }
  control: { fontFamily: Libre Franklin, fontSize: 14px, lineHeight: 20px, fontWeight: 600 }
  table: { fontFamily: Libre Franklin, fontSize: 14px, lineHeight: 20px, fontWeight: 400 }
  number: { fontFamily: Source Code Pro, fontSize: 14px, lineHeight: 20px, fontWeight: 400 }
  count: { fontFamily: Source Code Pro, fontSize: 20px, lineHeight: 28px, fontWeight: 600 }
  sequence: { fontFamily: Source Code Pro, fontSize: 20px, lineHeight: 28px, fontWeight: 400 }
  tick: { fontFamily: Source Code Pro, fontSize: 13px, lineHeight: 16px, fontWeight: 400 }

rounded: { all: 0px, start-box: 28px, start-pill: 22px, start-tray: 24px, start-dialog: 20px, start-field: 12px }
spacing: { "1": 4px, "2": 8px, "3": 12px, "4": 16px, "5": 20px, "6": 24px, "7": 28px, "10": 40px, "12": 48px, "16": 64px }
breakpoints: { phone: "max-width 700px", stacked: "max-width 1159px" }
---

# PDBMine design

## Overview

A researcher arrives with a protein and asks what the PDB says about its backbone. The page answers that first, for every residue at once, and then for one residue in detail.

1. **The query** is one line in the garnet header: sequence, window size, filters. The start page has one box: the sequence, the window size and a Search button, with the filters under it. On the results there is no button: the page updates as the query changes.
2. **The landscape** is the picture of the whole sequence: structure, φ, ψ and match counts, one column per residue. Flat bands are helices; two bands in a column mean the PDB is undecided.
3. **One residue**, chosen in the landscape, fills three columns: the residue and its numbers, its Ramachandran plot, its matches.

- Hierarchy comes from size, type and 2px black rules above sections. There are no cards, panels or shadows; the start page's box, tray and dialogs are the one exception.
- Below the header, garnet means "selected", "you can act on this" or, in the landscape and plots, "dense". It is never decoration.
- Serif for headings, sans for controls and tables, mono for every sequence and number.
- Anything used less often sits behind a disclosure button, closed at first. Defaults are never written out: only what a visitor has changed appears.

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
  --ac: #73000A;      /* garnet: the header, links, selection, focus */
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

**On the header** everything is white (12.12 on garnet): text, button borders, the 2px underline of filter values and the focus ring. Fields keep a white fill with `--tx` text. Errors are `--err` on a white strip. Structure colors and the plot are never drawn on the band: blue and green do not read on garnet.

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
| Residue name ("Gly 10") | serif | 34/40 | 500 |
| Page title (start, Protein, API, About) | serif | 34/40; start page on phones 28/34 | 500 |
| Wordmark | serif | 30/36 | 500 |
| Section heading | serif | 24/30 | 500 |
| Plot title ("Ramachandran plot") | serif | 24/30 | 500 |
| Filters in use | serif | 23/38, phone 21/38, values 600 | 400 |
| Body, inputs | sans | 16/25 | 400 |
| Start field | mono | 18/28, phone 16/24 | 400 |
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

Content is at most 1232px wide, centered, with 24px side padding (12px on phones). The header runs the full width of the window and scrolls away with the page. Nothing is sticky.

1. **Header**, garnet: wordmark, query bar, `API  About`. Under 1160px the bar takes a row of its own. Pages without a query add `Search` to the links; the start page does not.
2. **Landscape**, full width.
3. **One residue**, three regions side by side, in this DOM order: residue, plot, matches.

| Window | Columns | Gap | Plot |
|---|---|---|---|
| 1280 and up | 264, 406, rest | 32 | 360 |
| 1160 to 1279 | 232, 352, rest | 24 | 288 |
| 701 to 1159 | 264, rest; matches across the full width below | 32 | 360, or what fits |
| up to 700 | one column | | 288; 216 at 320 |

Each of the three starts with a 2px `--tx` rule, 12px above its heading; 32px separates them when stacked (28px on phones). Inside a region the steps are 4, 8, 12 and 16px.

**Plot size:** 72 times the smaller of the cap and floor((column width − 46) / 72), at least 3. The cap is 5, and 4 from 1160 to 1279px.

**When two plots are pinned,** the pair takes the plot and matches columns and the matches move below at full width. Under 1160px the pair takes a full row; on phones the two are stacked.

## Shapes and depth

- Radius 0 and no shadows everywhere but the start page (see Start page). No gradients or blurs. The color bar is the only gradient.
- 2px `--tx` rule above a section, 1px `--bd` between rows, 1px `--bi` around controls and the plot.
- Popovers and sheets are separated by a 2px `--tx` border, except those opened from the start page. The sheet's backdrop is `rgba(17,17,17,.4)`; the popover's is transparent.
- A section whose content is being replaced has a dashed 2px `--tx` top rule in place of the solid one. That is its busy mark; nothing else about it changes.
- Motion: see Motion. There is none except the plot cross-fade and the download bar.

## Motion

One transition exists, and one animation, the download bar (see Download). The transition: the plot's drawing cross-fades from the old image to the new one in 150ms, linear, when the residue, window, angle pair, view or pinned/preview plot changes. It shows what changed. Smoothing, match dots, selection and hover redraw at once, without a fade.

- Build it with a second canvas holding the old image above the live one, with a class that sets `opacity` and `transition: opacity 150ms linear`; remove it on `transitionend`. No inline styles in HTML.
- Under `prefers-reduced-motion: reduce`, do not create the second canvas; the new image replaces the old one at once. Add `@media (prefers-reduced-motion: reduce) { *, *::before, *::after { transition: none !important; animation: none !important; } }`.
- Nothing else moves: no entrance effects, no spinners, no skeletons, no progress bars except the download bar (see Download), no toasts, no smooth scrolling. Dialogs open at once.

## Components

### Buttons

| Type | Style | Use |
|---|---|---|
| Primary | `--ac` fill, white text, 12px 20px padding, 44px min height | Apply, Upload, Open {ID}, Search on the start page, Download, CSV in its dialog |
| Default | `--sf` fill, 1px `--bi`, 6px 10px padding, 34px tall | CSV, Parquet, PNG, Choose file, Filters, Copy as text, pager, Unpin |
| Toggle | white, 1px `--bi`; pressed: `--ac` fill, white text, `aria-pressed` | window buttons, Density and Counts, Select area, Pin to compare |
| Disclosure | as Toggle, filled when open, `aria-expanded` and `aria-controls`, no chevron | Plot options, DSSP codes |
| Step | 44 x 44, `--sf`, 1px `--bi` | Previous and Next residue |
| Remove | 24 x 24 hit area after a filter value, glyph `×` (U+00D7), no fill | remove a changed filter phrase |

A disclosure shows and hides the panel after it (`hidden`), without moving focus. Escape in the panel or on the button closes it and returns focus to the button. It stays open when the residue, window or page changes.

Hover: border becomes `--tx`. Disabled: `--mu` text on `--sf`, using the `disabled` attribute. On phones, default and toggle buttons are at least 44px tall; the Remove button is 28 x 34 there.

### Focus

```css
:focus-visible { outline: 3px solid var(--ac); outline-offset: 2px; }
.ln button:focus-visible { outline-offset: 1px; position: relative; z-index: 1; }
```

Never remove it. On an accent-filled control the 2px white gap keeps the ring visible. The selected residue letter is filled garnet, so its ring needs the raised `z-index` to clear its neighbors.

### Fields

White, 1px `--bi`, 9px 12px padding, 16px text, label above in 14/20 600. Invalid: 2px `--err` border, `aria-invalid="true"`, and the message directly below in `--err` at 14/20, linked by `aria-describedby`. Placeholders are not labels; the start page's one field repeats its hidden label as a placeholder.

### Start page

White, one centred column, 720px at most, anchored from the top a little above the middle, so nothing moves when the field grows: `clamp(24px, 40vh - 180px, 240px)` above it, up to 520px wide `clamp(16px, 30vh - 130px, 160px)`. No band, artwork, examples or other text. It should feel like the start of a chat: one box, and everything else quiet.

1. `h1` **Welcome to PDBMine**, centred, `--tx`; 24px below it, phones 20px.
2. **The box:** white, 1px `--bi`, radius 28, 10px padding, no shadow. In it a borderless mono field (18/28, phones 16/24, 2 to 8 rows, then scrolling), placeholder "Sequence or PDB ID" with the same hidden label.
3. **Under the field,** in the box: at the left a round 44px button with a paperclip, named "Choose file". At the right, beside `Search`, the window size as quiet text: "Window size" in `--mu` regular, `−`, the number in 600 (it can be typed; it shows a `--sf` field on hover and focus), `+`; default 5, from 1 to 100. No fill or border around it. `Search` is a garnet pill.
4. **The tray:** `--sf`, radius 24, tucked under the box and 18px narrower at each side. `Date`, `Resolution`, `Method`, and at the right `All filters`: a small line icon (18px, `--mu`) and 14px regular text, no border.
5. **A filter in use** shows in its own button, which becomes a white pill with a `×`: "Before 2020-01-01" or "Deposited before 2020-01-01", "Up to 2.5 Å", "X-ray" or "2 methods". `×` is named "Remove Resolution filter" and leaves the focus on that filter's button. `All filters, 2` counts every filter in use; the others are seen and cleared in its dialog. There is no second list.
6. **Dialogs** opened here are the results' filter dialogs, softer: 1px `--bi` border, radius 20 (a phone sheet rounds its top corners only; the full-screen dialog none), a `0 12px 32px rgba(17,17,17,.12)` shadow, a sans 16/24 600 title, pill buttons, 12px fields without number spinners. On the results they are unchanged. Apply stores the choice, and nothing is searched until `Search`.

Up to 520px wide, `Search` takes a row of its own under the paperclip and window size, the window size's controls are 44px wide, and the tray's buttons are 44px high and wrap, `All filters` at the right.

- Enter in either field or `Search` submits; Shift+Enter breaks the line. Paste, drop and a chosen file only fill the field.
- A PDB ID turns the button into `Open 1IRO` and disables the window size and the filters; the ID is checked first, so an unknown one is answered here.
- A sequence shorter than the window is searched with a window of its own length; the results say "Window set to 4."
- The box carries the field's states: focus is a 2px `--ac` border, an error a 2px `--err` border, a file dragged over it a 3px dashed `--ac` outline. Other focus rings here are 2px. Errors stand centred below the tray and go at the next change to their field. `Search` is never disabled.
- The sequence field has the focus on load, except on touch screens, where that would open the keyboard.
- Back returns here with the sequence, window size and filters as left.

### Query bar

Three white controls on the header, 44px high, 8px apart, at every width above 700px:

1. **Sequence:** the label "Sequence or PDB ID", the sequence in a one-line mono `<textarea>` (15px, no wrapping), and a 64px place for the busy word. Takes the remaining width.
2. **Window size:** 236px. The label, `−`, a number field (48px, no native spinners), `+`. Changed in place; there is no other way in.
3. **`Filters`**, or "Filters, 2".

From 1160px the bar stands between the wordmark and the links. Below that it has a row of its own; at 900px and under the sequence takes a full row, with the other two under it. On phones the labels stand above the controls, the boxes are 72px high, the buttons 44px, the text 16px, and `Filters` fills its row.

- **The sequence opens where it is.** On focus its box grows over the page, so nothing below moves: 3 to 8 wrapped lines, then scrolling, a 2px `--tx` border, and under the text `Choose file`, with `Open 1IRO` before it when the field holds a PDB ID.
- **It is there to be replaced.** Entering it from rest selects everything, so a newcomer pastes over the example; a second click places the caret. Paste, drop and Enter apply at once, and the field then shows the sequence that was read.
- **Closing:** Enter (when the sequence is good), Escape, or leaving the box. Closing never applies or loses anything. Escape keeps the focus in the field, and puts back what the results are for if the sequence or window was refused. A message with a button closes it too, or it would be covered.
- `Choose file` and `Open` do not take the focus from the field when pressed, or the box would close before the click arrives.
- **Errors** stand in the control's own box, under the control, and grow over the page in the same way.
- **`−` and `+`** are named "Decrease window size" and "Increase window size", stop at 1 and at the smaller of the limit and the sequence length (`aria-disabled`, so they keep the focus), and the screen-reader status says "Window size 6".
- **The filters in use** are listed under the bar, because they change every result.

**What the box takes.** It accepts, after trimming:

| Content | Action |
|---|---|
| A PDB ID: 4 characters, the first a digit (`^[0-9][A-Za-z0-9]{3}$`) | Nothing runs while typing. `Open 1IRO` appears; Enter or that button opens `#/protein/1IRO`. IDs are upper-cased. |
| Anything else | A sequence: plain letters, one FASTA record, or three-letter codes. Cleaned as before. |
| A dropped or chosen file | Read as text, then handled as a sequence. |

A digit is never valid in a sequence, so an ID cannot be mistaken for one. An unknown ID shows the server's message under the box (`role="alert"`) and keeps the results. Dropping or choosing a file: over 1 MB gives "The file is larger than 1 MB."; more than one file gives "Drop one file."; text containing NUL bytes gives "That file is not text." A file with more than one FASTA record gives "There is more than one sequence. Enter one at a time." A successful file replaces the box content with the sequence and updates at once.

**Drop target.** The textarea. While a file is dragged over it, the box shows a 2px `--ac` outline; no text. The keyboard and touch equivalent is `Choose file` (a native file input behind a default button, 44px on phones).

**Enter.** Enter in the box or the window number applies at once, skipping the debounce. In the textarea, Shift+Enter inserts a line break; Enter does not. Ignore Enter while an IME is composing. Handle it in `keydown`: the page has several fields and no submit button, so implicit form submission is not reliable. Pasting or dropping applies at once.

**Window size.** Whole numbers from 1 to `limits.window`. If the sequence is shorter than the window, the window drops to its length and a line under the bar says "Window set to 12." Anything outside the range shows "Enter a whole number from 1 to 100." (the real maximum), keeps the old results and does not update.

**Updating.** After any change, wait, then start a request; a newer change cancels the older request and its wait.

| Change | Wait |
|---|---|
| Typing in the box, window 4 or more | 400ms after the last key |
| Window size, window 4 or more | 300ms after the last change |
| Any of the above while the window is 1 to 3 | 1,000ms after the last change |
| Paste, drop, chosen file, Enter, a filter applied in a dialog or removed with ×, a residue or window picked | none |

Windows of 1 to 3 read the most fragments, so they wait until the user has stopped adjusting; Enter overrides.

**Errors while typing.** Check the sequence when the wait ends, not on each key. An empty box reports "Enter a sequence." only on Enter or blur. Other messages (below, under States) show when the wait ends. An invalid box shows its error and keeps the old results; the address keeps the last valid query.

### Status line

The busy word has its own place in the sequence box: "Waiting" during a wait, "Updating" while a request runs, empty at rest. Anything longer goes on a white line under the bar, 14/20: "Window set to 12.", or after a failure the server's message with `Try again` (`role="alert"`). The screen-reader status also says, when a request ends, "313 matches in 12 windows". Do not announce while typing.

### Filters in use

`Filters` opens the dialog, and reads "Filters, 2" when two are set. Under the bar, only the filters that differ from their defaults are listed. With none set there is no text. Defaults ("any method", "first conformation") appear only inside Filters.

Each filter is a phrase, sans 16/28, 12px apart, without commas or a full stop: words, the value as a real `<button>` (weight 600, 2px white underline), then a `×` Remove button. Each value has an accessible name with its field, such as "Resolution: 2.5 Å". Clicking it opens that one editor.

Phrases, in this order: Released before **2022-05-01** (or "Deposited before"); By **X-ray**; Resolution up to **2.5 Å**; From **Homo sapiens**; One chain per **90% cluster**; **Major conformation** or **All conformations**; R-free up to **0.25**; Only **12 entries**; **5 entries excluded**; UniProt **P69905**; B-factor up to **60**; Occupancy from **0.5**; **First model only**; **Modified residues excluded**; **Chains similar to 3 sequences excluded at 30%**; With their **90% clusters**.

**Removing a filter.** `×` is named "Remove Resolution filter". It resets that field at once, with no confirmation. Removing similar chains clears the uploaded set. Focus goes to the next value button, or the one before it, or to `Filters` when none is left.

**Count change.** After every change from a dialog or from `×`, the matches count in the residue details shows the old and the new figure, for example `2,337 → 29`, and the screen-reader status says "Matches changed from 2,337 to 29." See Residue details.

- `Copy as text`, at the foot of the Filters dialog, writes every setting as a sentence, defaults included, with the window first ("Windows of 7 residues, in entries released…"), every method, organism and ID list written out, followed by "PDBMine release {release}." The label becomes "Copied" for 2 seconds, and the status region says the same.
- Map method names for display (`X-RAY DIFFRACTION` to X-ray, `ELECTRON MICROSCOPY` to electron microscopy, `SOLUTION NMR` to solution NMR). Show any other method as the API gives it, in lower case with NMR kept in capitals. Always send the API's own string.

### Filter editors

One native `<dialog>` opened with `showModal()`, holding the one field that was clicked, plus `Apply` and `Clear`. The browser then handles focus, Escape and return of focus. Clicking the backdrop closes it without applying.

- **Desktop and tablet:** 320px wide, 16px padding, placed 6px under the value, flipped above or shifted to stay on screen.
- **Phone:** full-width sheet at the bottom, 16px padding, at most 85% of the height, scrolling inside, field name as heading, `Apply` full width.

Apply runs the update at once. Enter applies.

| Editor | Control |
|---|---|
| Date | date input, then radios Release (default) and Deposition |
| Method | checkboxes from `/info` `options.methods` |
| Resolution, R-free, B-factor, occupancy | number with unit; `inputmode="decimal"` |
| Organism | name search; one or more |
| Redundancy | radios: every chain, then `options.identity_levels` |
| Conformation | radios: First, Major (highest occupancy), All |
| Similar chains | see Similar chains |

Organisms are found by name, common name or taxonomy ID through `/organisms`; each hit shows its taxonomy ID and chain count.

### Filters dialog

The same dialog, holding every filter except the window: 640px wide and centered on desktop, full screen on phones. Two columns above 700px, one below. Groups separated by a 1px rule with 14/20 600 headings: Entries (date, method, resolution, R-free, include IDs, exclude IDs, cluster identity for excluded entries), Chains (organism, UniProt, redundancy, similar chains), Residues (conformations, models, B-factor, occupancy, modified residues). `Apply`, `Clear all` and `Copy as text` stay at the bottom, always visible. Clear all restores the API defaults.

### Landscape

Heading "Backbone angles along the sequence", with a reserved mono 13/20 readout at its right (below it on phones). Then one key line: Helix, Strand, Other; "Density 0", an 80 x 12 color bar, "residue maximum"; a `--bi` bar and "Matches per window".

`Download` (Primary) stands at the right of the heading, the readout between them. Up to 900px wide the readout drops below; up to 700px the heading is 22/28 and wraps beside the button.

Every residue is a column. Top to bottom:

| Track | Height | Shows |
|---|---|---|
| Position | 16 | 1 and every tenth, mono 13 `--mu` |
| Letter | 28 | a button, mono 16 (13 when columns are under 14px) |
| Structure | 24, 16 on phones | shares of helix (`--he`), strand (`--st`, striped) and other (`#D9D9D9`), stacked from the top |
| φ, then ψ | 150 each; 112 when the window is under 960px high; 110 on phones | how often each angle occurs, −180 at the bottom to 180 at the top, with a line at 0 |
| Matches | 24 | the window that starts at this residue, linear, with 0 and the maximum beside it |

- **Data:** `/structure` with `angles: ["phi", "psi"]`: counts in 5° bins over every window that covers the residue, for matches that have both angles. The landscape always shows φ and ψ and all windows, whatever the plot below shows.
- **Density:** the counts smoothed around the circle with the plot's smoothing value; as counted under 30 matches. Each column is scaled to its own maximum, so columns compare in shape and not in amount. Values under 3% are white; the rest run through `#FFFFFF #F8DDD2 #E8968F #CC2E40 #73000A` at the power 0.7.
- **φ and ψ are separate here.** Two bands in each do not say which belong together; the Ramachandran plot does. Never pair the two peaks of a column as one conformation.
- **Marks:** the selected column has a 2px `--ac` outline with a white casing and its letter is white on `--ac`; a pinned one has a dashed `--tx` outline and an outlined letter. The selected window has `--sel` behind its letters, and its bar is `--ac`.
- **Width:** a column is the space divided by the residues, at most 26px and at least 12 (14 on phones), or a tenth less where that avoids scrolling. Past that the landscape scrolls sideways; the angle axis stays. Above it then appears an overview of the whole sequence, 40px high, with a `--tx` box around the part in view (click or drag to move), and a "Residue" field with `Go`. Selecting scrolls only when the residue is out of view.
- **Drawing:** one canvas, as wide as the view, redrawn on scroll: a long sequence is wider than a canvas can be. The letters are real buttons; the canvases are `aria-hidden`.

**Pointing:** letters and columns are one target. Hovering previews the residue's plot and reads out what is under the pointer: "Gly 35, φ 75 to 80: 5,120", "Window 35: 5,483 matches", or the structure shares. Clicking or tapping selects; a tap leaves its readout.

**Keyboard:** the letters are one tab stop (roving `tabindex`). Left and Right move one residue, Page Up and Page Down ten, Home and End to the ends; Enter or Space selects. Focus previews, and reads out the two peaks.

Each button is named "Gly 10, helix 0%, strand 1%, other 99%, φ peak 85 to 90, ψ peak 0 to 5, window 10, 5,960 matches" (without the window part for the last residues, "no φ, ψ values" when there are none), with `aria-pressed` on the selected one.

**Target size:** columns are under the 24px minimum. The 44px Previous and Next buttons do the same job, which satisfies WCAG 2.5.8 by the equivalent-control exception. They must therefore exist at every width.

### Selection

State is a residue, a window, and whether all windows are pooled.

- **First load:** the first window with matches, its middle residue, All windows.
- **Clicking a residue:** if the current window covers it, keep the window and the mode. Otherwise take the first window covering it and switch to All windows.
- **Clicking a window button:** pools off, that window.
- The matches table always shows the current window, named in its heading, even in All windows mode.
- A new sequence resets all of this, and drops the pin and the plot selection. A changed window size or filter keeps the residue where it still exists, keeps the plot selection and the pin (a pinned window that no longer exists becomes All windows), and otherwise follows the first-load rule.

### Window control

Directly under the residue name, because the numbers below depend on it. Under the label "Window": `All windows`, then one button per window covering the residue: number in sans, fragment in mono, with the selected residue's letter bold and white on `--ac` as in the landscape (`--ac` on white in the pressed button). For windows of up to 7 residues use buttons. For longer ones use the `All windows` button and a native `<select>` labeled "Window" with entries like "30  …IPPDQ[Q]RL", the letters near the residue and the residue in brackets.

### Plots

One plot component draws the selected residue, the optional pinned residue and the landscape preview. Each plot is a title row, a `<canvas>` with a 1px `--bi` frame, axis labels in HTML, a legend line, and a reserved 20px readout line.

**Title.** One serif 24/30 heading, "Ramachandran plot", with `Pin to compare` at its right (`aria-pressed`, named "Pin to compare, Gly 10"). For any other pair of angles it names them: "χ1 and χ2 plot". Under it each plot has one mono 13/16 line, "Gly 10, all windows" or "Gly 10, window 7". The matches count is added only for a preview or a pinned pair, where the tallies do not give it. A pinned plot has `PNG` and `Unpin` (named "Unpin Gly 10") on that line.

**Toolbar**, below the plot or the pinned pair: `Density` and `Counts` as two toggle buttons, `Select area` (touch screens only), `PNG`, `Plot options`. **Plot options** opens the "x" and "y" selects (options from `options.angles`, defaults φ and ψ; title, readout and accessible name follow the choice) and "Smoothing", a range input, 5 to 30, step 1, default 9, followed by its value in mono, "9°". In the Counts view the smoothing control is hidden but its row keeps its height. Under it a checkbox, "Show each match as a dot", off by default; in Counts it is hidden and its row keeps its height. It is disabled outside 30 to 5,000 matches, and then checked when dots are drawn; above 5,000 the label adds "(only for 5,000 matches or fewer)". With a pinned pair it applies to both plots and is enabled if either is in that range. A preview follows it and does not change it. If `with_angles` is lower than `matches`, add a "with both angles" count next to the matches count.

**Views.** Both views read the same data, and both work for every pair in `options.angles`, including ω and χ1 to χ4: every axis runs −180 to 180 and is periodic.

#### Density (default)

A kernel density estimate that wraps at ±180° on both axes, with the matches as dots on top when they are turned on.

- **Estimate:** Gaussian, standard deviation = the smoothing value in degrees, computed in the browser from counts the server sends with the 5° ones, wrapped on both axes, on a 180 x 180 grid (2° cells, `fine_counts`). Changing smoothing redraws at once from the same counts, with no request. This is `web/kde.js` (`smooth`, `levels`, `outline`).
- **Regions:** three nested filled regions, each the smallest area holding 50%, 80% and 95% of the density. Fills `--r95` (outer), `--r80`, `--r50` (inner), drawn outer first. Each region is outlined 1.5px `--tx` along its contour, which gives every boundary at least 4.3:1. Contours that reach an edge continue on the opposite edge; no outline is drawn along the frame.
- **Dots:** one per match with both angles, at its exact angles: 3px diameter, `--tx` fill, 1px white ring. Drawn when there are 5,000 or fewer and "Show each match as a dot" is checked; under 30, always. They come from the server as exact values (see API needs), not from the bins.
- **Fewer than 30 matches with both angles:** dots only, no regions (the smoothing control is hidden as in Counts). Zero: the empty frame.
- **Legend line** (13/16 mono, wraps): three 14px swatches, each with a 1px `--tx` border, labelled "50%", "80%", "95% of density" (the regions hold shares of the density, not of the matches); and, when dots are drawn, a dot swatch labelled "match". It keeps its place, unseen, while the dots are turned off.
- Guide lines at −90, 0 and 90 in `rgba(0,0,0,.18)`, drawn under the regions.

#### Counts

The 5° squares: 72 x 72 bins, whole-pixel bins, drawn at `devicePixelRatio`. `counts[0]` is the bin at -180, so draw it at the bottom. Empty bins are white. Others use `log(n) / log(max)` interpolated through the six counts colors; when the maximum is 1, use the last. Legend: the 160 x 12 color bar with "1" and "{max} per 5° bin". Counts is available for any number of matches.

#### Both views

- Ticks at −180, −90, 0, 90, 180 on both axes; axis names in 600 between 0 and 90.
- Readout on hover, tap and keyboard, in both views, from the 5° bins: "φ 80 to 85, ψ 0 to 5: 32". The canvas is focusable; arrow keys move a 2px `--tx` cell outline (with white casing), starting at the densest bin; Shift+arrow moves 6 bins. The readout is `aria-live="polite"` for keyboard use only.
- `role="img"` replaced by `role="application"` with `aria-roledescription="plot"` and a name carrying the data: "φ and ψ of Gly 10, 1,231 matches, density view, densest at φ 80 to 85, ψ 0 to 5". An `sr`-only description lists the keys: arrows move, Enter sets a selection corner, Escape clears.
- `touch-action: pan-y` by default, so the plot never traps scrolling. With `Select area` on it is `none`.
- **PNG matches the view.** Density: regions, outlines, dots when shown and a legend row with the three swatches, plus "Smoothing 9°". Counts: bins and the color bar. Title, ticks and axis names as now. Hover marker, cursor and selection rectangle are not drawn. Each plot has its own `PNG`: in the main controls for one plot, in its title row for a pinned pair.
- The cross-fade of Motion applies to both views and between them.

#### Selecting an area

A rectangle on the plot narrows the matches table, the numbers in the residue region and the exports to matches whose angles for the selected residue lie inside it. The plot itself keeps showing every match.

- **Mouse and pen:** press on the plot, drag, release. The pointer is captured, so the drag continues outside the plot. Under 4px of movement is a click, not a selection. The rectangle snaps to the 5° bins, covering the first and last bin touched.
- **Crossing ±180°:** drag past an edge and keep going: the pointer position wraps (up to one plot width past the edge). The rectangle is the arc traversed in the direction of the drag, at most 360° on each axis. It is drawn in two or four pieces when it crosses. A selection is stored as lo and hi per axis running east; hi below lo means it crosses ±180°.
- **Double-click** (mouse) anywhere on the plot clears the selection.
- **Touch:** `Select area`, shown only where there is a touch screen, pressed makes a drag on the plot draw the rectangle instead of scrolling (and may be dragged off an edge to cross it). Not pressed, a drag scrolls the page. The button is 44px on phones.
- **Keyboard:** on the focused plot, Enter sets one corner at the cursor; arrows move the opposite corner and the rectangle follows, wrapping at the edges; Enter again applies; Escape cancels the draft, and Escape with no draft clears the selection. The readout says the draft's extent.
- **Drawn as** a 2px `--ac` line with 2px white casing, no fill. While a drag is in progress the matches do not update; they update on release or on the applying Enter.
- **Degree fields** (last in the plot column, only while an area is being drawn or is selected; they follow the drag): "φ [−150] to [−25]" and under it "ψ [70] to [175]", named "φ from, degrees" and so on after the plotted angles, then `Clear selection`. Typing applies on Enter or on leaving the group. 64 x 34px, mono, 44px high on phones; text fields, because number keypads on iPhones lack a minus.
  - Typed values are used exactly, to 0.01°; only dragging snaps to 5°.
  - One angle alone is enough: the other becomes −180 to 180. A second number below the first crosses ±180°. All four empty clears the selection, and the focus goes to the plot.
  - "Enter a number from −180 to 180." or "The two ends must differ." stands under the fields, and the old selection stays. Escape puts back the values in use.
- **Kept** when the residue, window, filters or window size change; **cleared** when the sequence changes or either angle select changes. It is not drawn on a pinned plot or a preview.
- **Address:** `box=−90,−30,−70,−10` as lo and hi of x then of y, in degrees. Shared URLs restore it.
- **In the details:** Matches reads "312 of 1,231"; chains, entries, the structure shares and the DSSP table describe the 312. The matches heading and pager count the 312. An empty selection: "No matches in the selection." with `Clear selection`. Download's options read "Windows covering Gly 10, in selection" and "Window 7, KTLTG, in selection". No count change arrow is shown while a selection is active.

#### Pinning and comparing

`Pin to compare` pins the selected residue and its window mode. Selecting another residue then shows two plots, the pinned one first (left, or above on phones), each with its own title row and legend; the main controls apply to both. They have independent scales and independent regions, since each describes its own residue. The pinned plot has no selection, readout marker or hover marker. `Unpin` removes it and returns to one plot. The `Pin to compare` toggle is pressed when the selected residue and window equal the pinned ones; then there is one plot. A pinned residue shows its marker in the landscape. Address: `pin=23` (1-based), and `pinw=21` when it is one window; absent means all windows.

#### Preview

Hovering a residue in the landscape, or moving keyboard focus onto one, previews its plot in the main plot position. The line above the plot reads "Preview Gly 12, all windows, 29,501 matches" (the word is the cue, not color); the pin toggle is disabled; the hover marker and selection rectangle are hidden; the details, tallies and matches do not change. The preview uses the window rule of a click. Use the cached data at once if there is any; otherwise start the request after the pointer or focus has rested 150ms, so a sweep across the landscape sends nothing, and abort it on leave. Leaving the landscape restores the selected plot. Touch has no preview: a tap selects, which is the equivalent.

#### Linked hover from the matches

Hovering or focusing a matches row, or tapping one (see Matches), marks that match's angles for the selected residue on the plot of the current angle pair, as a 6px ring: `--tx`, 2px, with 2px white casing. It is not shown for a match lacking the plotted angles. It works in both views, and is removed when the pointer leaves or focus moves. On the pinned plot there is none.

### Residue details

Previous, "Gly 10" (`h2`) and Next, 16px apart; the window control; then one row per number, 14/20 with a 1px `--bd` rule: name left, value right in mono. Then `DSSP codes`, which opens the DSSP table.

- **Density peak φ, ψ:** the top of the smoothed density in the plot, in whole degrees. It follows the smoothing and the plotted angles. An en dash under 30 matches; left out while an area is selected. It is a peak of a density, so do not call it "most likely".
- **Matches** always. **Chains** and **Entries** only for a single window or an area, since the API cannot count them across pooled windows. **With both angles** when that is fewer than the matches.
- **Distinct proteins (90% clusters)** always: how many proteins the matches come from when chains at least 90% identical count once. It stands beside Matches because the PDB holds many copies of the same protein; every copy is counted by default, as in PDBMine 1.
- **Helix, Strand, Other:** whole percentages, with the landscape's swatches. Left out when there are no matches.
- **Count change:** after a filter changes, the matches count reads `2,337 → 29` (the same number is not repeated). It holds until anything else changes: a residue, window, mode, selection, sequence, window size or another filter replaces it. If the earlier figure is not for the same residue and mode, show the plain number.
- DSSP table: letter, name, count, largest first: H α helix, G 3₁₀ helix, I π helix, P PPII helix, E strand, B bridge, T turn, S bend, - none. Add "not assigned" when `ss_missing` is above zero.
- Unknown residues are "X 10". Previous is disabled at the first residue, Next at the last.

### Matches

Columns: Entry (with its chain, "10RT A"), Organism, Å (resolution), Position, φ, ψ, DSSP. Rows have 7px vertical padding and a 1px `--bd` rule. Entry links to the protein page, on that chain.

- φ and ψ show the selected residue only, with headers "φ at 10" and "ψ at 10". When the plotted pair is not φ and ψ, the table still shows φ and ψ.
- Resolution is an en dash when missing.
- Organism wraps. If the stored name is all capitals, show it in sentence case, leaving anything in parentheses as stored.
- Below 701px each match is a block: entry, chain and resolution, then organism, then position and structure, then φ and ψ.
- 10 per page. Pager, under the table: `Previous`, "11–20 of 313", `Next`. The API cannot sort, so headers are plain text without arrows.
- Heading: "Matches", then "TLTG, window 7" in mono beside it. For fragments over 24 residues show the first 12, an ellipsis and the last 6; the full fragment is in the landscape above.
- A Model column appears when a match is not from model 1, a Conformation column when all conformations are searched. With either, the table may scroll sideways in its own box.

**Row marking.**

- **Keyboard:** the table body is one tab stop (roving `tabindex` on rows). Up and Down move between rows, Home and End to the first and last, Page Up and Page Down by 10. The focused row shows a 3px `--ac` outline and marks the plot. Enter on the focused row follows its Entry link; the link is a tab stop only in the focused row, and others have `tabindex="-1"`.
- **Pointer:** hovering a row gives it a `--sel` background and marks the plot.
- **Touch and phone:** tapping a row (not its link) marks it: `--sel` background, a 2px `--ac` left edge, and the plot marker. Tapping it again, another row, or pressing Escape, unmarks. A marked row on a phone, tablet or pinned layout, where the plot is not in view, gains a `Show on plot` button (44px) that scrolls the plot into view at once, without smooth scrolling.
- Marking never moves focus, scrolls the page, or changes the URL.

### Download

A dialog like the filter editors, titled "Download", under its button with their right edges in line; a sheet on phones. "Include": "Whole sequence, 47 windows" (first, as in PDBMine 1) or "Window 7, KTLTG", the fragment in mono and shortened as in the matches heading. "Format", three equal buttons: `CSV` (Primary), `Parquet` and `v1 format` (the tar of PDBMine 1); a click starts the download. All follow the filters and the selection.

- With one window "Include" is left out, unless an area is selected. A window without matches cannot be chosen. The last choice is kept.
- Every download shows its progress under Format, in space kept for it: a line of text and an 8px square `--ac` bar, with `Cancel`. While the server prepares the file no percentage exists: a segment crosses the bar (hidden under reduced motion) and the text counts seconds. During the transfer the bar and the text show the bytes received, never an estimate. It ends as "CSV downloaded, 371 MB", and the dialog stays until closed.
- When the server is busy with other downloads, the page asks again for a minute before it shows the server's message. The text is then "Waiting for the server, 4 s", the button "Waiting".
- Closing the dialog, a new search or another page of the site does not stop it; only `Cancel` does. The button stays while it runs, also when a new search has no matches. When it ends, "Include" follows the results on screen again. The page's button shows "Preparing", then the percentage, then "Done", at a fixed width, and reopens the dialog.
- Hidden when no window has matches.

## States

Every status is text in place, with no spinner, shimmer or progress bar. The one exception is a file download. Set `aria-busy` on the region that is loading and announce through the one `role="status"` element. Errors use `role="alert"`.

**Old results stay.** On any update, the previous results stay visible and readable, `aria-busy="true"`, with the dashed rule on each region that is being replaced and "Updating" in the status line. Do not dim or cover them. When the answer arrives, replace in place; the plot cross-fades. Replace the whole page content only for the first load, or for a new sequence of a different length. Nothing under a busy region changes size; it is reserved or replaced with equal size.

| State | What shows |
|---|---|
| Start | The start page: heading, empty box, window size 5, the filter tray. Drawing it needs no request. |
| Waiting, Updating | As above. A filter, window or sequence change; "Waiting" while the debounce runs, "Updating" while the request runs. |
| Loading a residue, a window, a page or a preview | The same: old content stays, the section's rule is dashed, "Updating" in the status line. A pager shows "Loading" after 300ms, in place. |
| No matches in this window | The matches section says "No matches for TLTG with these filters.", or "No matches for TLTG." when none is set. Counts read 0, the plot is an empty frame, the structure rows and the DSSP table are left out. The other windows stay selectable. |
| No matches at all | The letters, then "No matches in any window." The tracks and the three regions are left out. |
| No angles | The empty frame, with "No values for these angles" in the readout line. |
| Invalid sequence | Under the box: "The sequence may only contain letters. Found 7 at position 12." Shown when the wait ends. Whitespace, line breaks and a FASTA header line are removed silently. Old results stay; the address keeps the last valid query. |
| Empty, too long, or shorter than the window | "Enter a sequence." (on Enter or blur only) / "3,412 residues; the limit is 3,000." Shorter than the window cannot happen: the window drops to the length. |
| Window out of range | In the window size's box: "Enter a whole number from 1 to 100." Old results stay. |
| Too many fragments | "This would read 41,200,000 fragments; use a longer window." in the window size's box. Old results stay, marked stale (below). |
| PDB ID not found | The server's message under the box. Old results stay. |
| File problems | The messages above, on the line under the bar. The sequence in the field is still good and is not marked. Old results stay. |
| Export too large | The server's message in the Download dialog, under the formats; above the landscape if the dialog was closed. |
| Request failed: busy (503), server error (500), no connection | In the status line, the message and `Try again`. See below. |
| Uploaded sequences expired, or release changed | In the status line, the server's message and `Upload again`, which opens that editor. |
| Results cannot load | The same message and `Try again` in place of the results; the query bar stays. |

Server errors arrive as `{"error": "..."}`. Show that text with a capital and a full stop.

**When an update fails after results exist,** the old results stay, because the visitor asked for that, but they no longer match the controls. Mark them: the results' top rule stays dashed, and the status line reads "Showing the previous results. {message}" with `Try again`. The address keeps describing the results on screen; Try again runs the query in the controls. They are cleared the next time any update succeeds.

## Similar chains

In its own editor and in the Filters dialog. A textarea labeled "FASTA", a `Choose file` button that fills it, "Identity, %" (20 to 100, default 30) and "Coverage" (0.1 to 1, default 0.5), then `Upload`. Limits: 200 sequences, 10,000 residues each, 1 MB in all.

While it runs: "Searching for similar chains", with `Upload` and `Apply` disabled. `Apply` with sequences not yet uploaded uploads them first.

Result, in the same dialog:

- One line: "1,204 chains in 611 entries excluded".
- A table: sequence, length, entries, closest entry with its identity.
- `Stop excluding` clears it; the dialog's `Apply` applies it.

If `options.target_search` is false, the editor says "Similarity search is not available on this server." and has no form.

## Protein page

Protein pages stay, but there is no Protein link in the header and no ID field on the page. They are reached from the PDB ID in the search box, from a match's Entry link, or from an address. `#/protein` with no ID goes to `#/`. An unknown ID in an address shows the server's message (`role="alert"`) and a link, "Search". No nav item is current on a protein page.

For an entry:

1. Page title: the ID, for example "1IRO". A link beside it: "RCSB PDB".
2. Facts as a definition list in up to three columns: Method, Resolution, R-free, Released, Deposited, Models, Chains. The API gives no entry title, so none is shown.
3. 2px rule, "Chains": one toggle button per chain. Show 12, then `Show all 60`.
4. 2px rule, one Ramachandran plot for the pressed chain, the size of the main plot, with the chain name, organism, UniProt, residue count, Conformations and Models selects, and structure counts beside it. Chains load one at a time, because some entries have hundreds.
5. 2px rule, "Residues": the per-residue table for that chain. The link from a match opens the chain, scrolled to the matched residue.

**Points, not a heatmap**, since each residue is one value. Shape and color both carry structure: helix is a filled `--he` circle, strand a filled `--st` square, other an open `--ot` diamond, each 6px. One key above the grid. Hover, tap or arrow keys give "Gly 47, φ 82, ψ 7, turn". This plot has no view toggle, smoothing, area selection, pin or preview.

**Per-residue table:** Position, Author number (with insertion code), Residue, Conformation (only when present), φ, ψ, ω, χ1 to χ4, Structure, Relative accessibility, B-factor, Occupancy. Numbers are right-aligned. The header row is sticky. 100 rows per page. A jump in `seq_position` gets its own row in `--mu`: "46–52 missing". Below 1100px the table scrolls sideways in a focusable, labeled region with Position and Residue fixed; this and the widest matches table are the only places sideways scrolling is allowed.

## API and About pages

Both use the full content width from 1160px and one column, at most 720px, below it.

- **API:** the base URL with `Copy` and the link to the interactive reference at `docs`; a table of the endpoints (name linking to its section, method and path, purpose); then a section per endpoint under a 2px `--tx` rule, with its fields on the left and an example on the right. Filters have one section, after Search, since every search takes them; the other requests list only what they add. Errors and limits from `/info` come last. Nothing is sticky.
- **Fields** are a `dl`: mono name, then type and default in `--mu`, and the meaning below. A test compares them with the fields the server accepts.
- **Examples:** `curl`, `Python`, `R` (one choice for the whole page), `Copy`, `Run`. `Run` sends the example and shows the status, the time and the answer, with long lists cut to "… 18 more"; a refusal shows its message in `--err`. While running, the button says "Running" and keeps focus. Similar chains has no `Run`, as it starts a job. Code is mono 14/22 on `--sf`, wrapping, without syntax colors.
- `#/api/search` goes to a section, moves focus to its heading and keeps the answers on the page.
- **About:** one lead sentence, and three figures on the left; citation with `Copy citation` and `Copy BibTeX`, database release and counts from `/info`, sources, code, license and the issues page on the right (below on narrow screens). No database counts written into the page.

### Figures on the About page

Each has a 2px `--tx` rule, a heading, at most two short sentences, and the figure. They use real answers of the API for one stretch of a plant ferredoxin, change only when the reader changes them, and load one after another; a failure stays in its own figure with `Try again`.

- **Windows and matches:** the query above four chains, lined up. The window is a 2px `--ac` box, dragged, stepped with ← and →, or moved with the arrow keys (`role="slider"`). Where all seven residues agree the chain gets `--sel` with `--ac` rules and the word "Match"; a residue that differs is white on `--tx`.
- **What gets counted:** one 14px square per match, filled for a chain, open for an NMR model, in one row per 90% cluster (`cluster_90` in `/matches`), largest first. A row names every species in it, with the UniProt accession when two rows would read the same. Hover, tap or arrow keys name the entry, chain, model and species in a line that stays in view. One tab stop; ↑ and ↓ change row.
- **From matches to density:** the search page's plot, with Smoothing from 0° (matches only) to 20°, starting at 9°. The window's residue in question is underlined in `--ac`.

## Implementation

- Plain HTML, CSS and JavaScript modules. No framework, no build step, no third-party requests. The query service serves the files. Strict CSP: no inline `<style>`, `style=""` attributes or inline scripts in HTML; styles set from JS properties (`el.style.setProperty`) are fine, and so is drawing on canvas.
- **Path prefix:** the site runs under one such as `/PDBMine`, so every URL is relative (`web/app.js`, `v2/api/search`). Redirect the prefix without a slash to the one with it.
- **Address:** one search page. The route and the whole query follow the `#`: `#/`, or any address without a sequence, is the start page; results are `#/?seq=…&w=7&r=10&window=6&box=…&pin=…`, plus `x`, `y`, `view=counts`, `sm=12`, `dots=1` when they differ from φ, ψ, density, 9 and no dots. `#/results?…` is accepted forever, and rewritten to `#/?…` with `replaceState`. Protein pages are `#/protein/1IRO?chain=A`. This part is never sent to the server. A PDB ID is not stored in the search address; it opens the protein page.
- **History:** a pushed entry for a search from the start page, for a new sequence (Enter, paste, drop, chosen file, or a typing pause that produces a different valid sequence), for a filter applied in a dialog or removed with `×`, and for opening a protein. Everything else replaces the current entry: window size, residue, window, mode, selection, pin, view, smoothing and angle pair. Back therefore does not step through slider values. After Back, restore the controls and the results from the address.
- The wordmark goes to the start page, where it focuses the field. `Search` on the other pages goes to the last results, or to the start page if there are none.
- **Requests:** one controller per kind of request (search, density, matches, preview, points); a newer one aborts the older. Cache `/density` and points responses in memory by residue, window and angles; pin, preview and the selected plot share the cache. Request only what is on screen: the server handles few heavy requests at once. Only one preview request at a time.
- Insert all API and user text (organisms, sequence names, errors) with `textContent`. Never use `innerHTML`. Files read for the sequence box are text only; check size and NUL bytes before use.
- Each page has one `h1`. On the results it is screen-reader-only: "Search"; on the start page it is visible. The landscape's heading, the residue name, the plot title and "Matches" are `h2`. Include a skip link and `lang="en"`.
- Never move focus because results updated: the user may be typing. Selecting a residue leaves focus where it is.
- Set `document.title` to the state: "Gly 10, PDBMine".
- In `forced-colors` mode, give selected items a 2px `Highlight` outline, and set `forced-color-adjust: none` on the landscape, the structure swatches, region swatches and color bars.
- Test at 1440, 768, 375 and 320px, at 200% zoom, by keyboard alone, with `prefers-reduced-motion`, and with a 3,000-residue sequence at windows of 1, 7 and 100.

For interaction and accessibility detail use the `ui-ux-pro-max` skill. This file decides the look.

## Do

- Put a number on screen only if it came from the API or, like the density peak, is computed from its counts. The 50, 80 and 95% regions and the smoothing default are settings, not data.
- Keep the filters in use, the URL and the results in step at all times.
- Use a 2px black rule to start a section, and white space inside it.
- Below the header, keep garnet for selection, links, focus, the primary button and density.
- Give every hover readout a tap and a keyboard equivalent.
- Leave old results on screen while new ones load.

## Don't

- No subtitles, intro lines, taglines, helper captions, how-to text or "how to read this" notes. Headings, content and control labels only.
- No annotations, tags or callouts on charts: axis ticks, axis names, counts, legends, the color bar and the marks above only.
- No animation, spinners, skeletons or toasts, beyond the 150ms plot cross-fade and the download bar; neither moves under reduced motion. No entrance effects.
- No cards, shadows, rounded corners, glass effects or gradient backgrounds, purple-to-blue heroes included. The start page's rounded box, tray, pills and dialogs are the only exception.
- No centered hero with two buttons, three-column feature grid, logo strip, testimonials or pricing table.
- No emoji or decorative icons. The arrows on Previous and Next, `−` and `+` on the window size, and the `×` that removes a filter phrase are the only symbols used as buttons, together with the start page's paperclip and its `×` on a filter in use. The start page's filter icons stand beside words, never alone.
- No system font or single sans for everything: the serif, sans and mono roles are fixed.
- No stock phrases: "Supercharge", "Unlock", "Seamless", "Revolutionize", "at the speed of thought".
- No sort arrows or entry titles until the API provides them.
- No university logos, and nothing that imitates RCSB PDB.
- Don't use color alone for structure, selection, regions or errors.
- Don't hide results or empty them while an update runs.
