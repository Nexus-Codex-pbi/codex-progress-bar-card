# Progress Bar Card test harness

Adapted from the pbiNowVsThen harness (branch `feat/comet-styles`); nothing is imported from it.

Everything here sits outside the product bundle: `tsconfig.json` has one compile root (`src/visual.ts`),
nothing in `src/` imports from `tests/`, and `tests/package_check.sh` greps the unzipped `.pbiviz` for the
sentinel planted in `host.js`. Bundles and receipts are written to `$PBC_OUT` (default
`/tmp/pbc-padding-harness`), never into the repo: a re-run rewrites them, so they are run output, not source.

Prerequisites already on the machine: Node, the global `powerbi-visuals-tools` (found with `npm root -g`),
this repo's installed `node_modules`, Python Playwright, and Google Chrome at `/usr/bin/google-chrome`
(override with `PBC_CHROME`). Nothing is installed by this harness.

## Run

```bash
node tests/build.cjs              # bundle the current source (NOT a typecheck: run `npx tsc --noEmit -p tsconfig.json` too)
bash tests/control.sh             # THE CONTROL: legacy baseline vs contentPadding / fxbg properties absent, explicit default, bogus, segment; then the pane vs main
bash tests/mutation_check.sh      # can the baseline fail? positive control + three source mutations
node tests/schema_check.cjs       # capabilities.json vs main: objects only added, the rest deep-equal, ajv valid
python3 tests/overlap_check.py    # padding 0/8/32: no overlapping text, nothing clipped or cut, no negative/NaN geometry
python3 tests/padding_tests.py    # the 9 named Content padding cases (P01-P09, T1-T7 + pane + content-box layout)
bash tests/padding_mutations.sh   # deliberate padding defects that P02-P06 and P09 must catch (P05/P06 also call src/padding.ts via tests/padding_pure.cjs)
python3 tests/fxbg_identity.py    # defaults (absent + explicit) draw raw-DOM/PNG/host-call identical to e74a81b (--positive must differ)
python3 tests/fxbg_cases.py       # Keep report colours K01-K03, Show Background G01-G04 (measured 4.5 / 1.3 / 3 floors)
bash tests/fxbg_mutations.sh      # syntax probe (must be HARNESS ERROR) + named fxbg mutants, each caught by its case
python3 tests/padding_render.py --out DIR   # captures: 3 modes x light/dark/hc x narrow/wide x padding default/0/32
bash tests/package_check.sh       # pbiviz package in a SCRATCH COPY (git archive HEAD); working-tree dist untouched
rm -rf tests/__pycache__
```

## The legacy baseline (`tests/baselines/`)

70 cases rendered from UNCHANGED `main` (commit in `manifest.json`): fourteen fixtures in `fixtures.json`
x light and dark x narrow (360x520) and wide (1024x560), plus high contrast at wide. The fixtures hold:
List and Grid layouts, quantised mode, fixed colour with explicit saved bar/value/title/axis-title settings,
the category-less fallback, optional Label and Sort Order, custom Goal and Limit thresholds, the 1180.2.4
battery on Current and on Max, extreme finite values (1e308, MAX_VALUE, 1e-300), Category+Current with no
Max (renders the empty state on main), no data, and two Current columns. `dom/*.txt` is the normalised DOM,
`png/*.png` the screenshot.

Two consecutive renders of unchanged source gave identical DOM and identical PNG bytes (70/70), so the PNGs
are control (`pngsAreControl: true`), not just evidence. Rendering uses `reduced_motion: reduce`,
`device_scale_factor=1`, the real `stringResources/en-US/resources.resjson` strings, and a settle rule:
licence resolved, `document.getAnimations()` empty, two animation frames, then 150 ms.

Never re-bless the baseline. If the control moves, that is a finding.

## Normalisation (`normalize.js`)

The page subtree under `#host` is serialised depth-first, one line per element: indentation, lower-case tag,
attributes sorted by name, then trimmed non-empty text nodes. The ONLY transformation is that decimal
literals inside attribute values are rounded to 2 decimal places. Nothing is removed. The half-pixel
`track.style.height` mutation in `mutation_check.sh` proves a 0.5 px geometry move survives it. CSS from
`style/visual.less` is invisible to the DOM text; the PNG comparison is the backstop.

## Mock host (`host.js`)

* `createSelectionIdBuilder` records the category index handed to `withCategory(column, index)` and returns
  an identity whose key is `cat:<index>`; `withMeasure` gives `measure:<queryName>`. `config.constantIdentity`
  makes every identity the same key, for the negative control only.
* `selectCalls` records `{keys, isArray, multi}` so grouped (array) selection is visible.
* The selection manager keeps state (fix round 5): `select` replaces the selection, or with `multi` toggles each id;
  `clear` empties it; `select` resolves with the ids now selected; `getSelectionIds` reads them. `config.selected`
  (category indices) is a selection the host restores at mount; `PBC.hostSelect(hostId, indices)` sets one from the
  host side and calls the visual's `registerOnSelectCallback`.
* Rows may carry `category2` (a second grouping column) and `current2` (a second Current column).
* `fixtures.json` encodes `undefined`, `Infinity`, `NaN`, `MAX_VALUE`, `false` and `true` as tagged strings
  (`@@undef`, `@@Inf`, `@@NaN`, `@@MAX`, `@@false`, `@@true`).
* `config.segment` adds `metadata.segment` (the host's more-data marker); `config.licencePlans` /
  `config.licenceReject` drive the licence gate, `config.noLicenseManager` removes the licence API (a host
  older than it) and `config.licenceDelayMs` delays the plan answer.

## Content padding (`contentPadding`, `tests/padding_tests.py`)

The card insets the content container (`.progress-bar-card-container`), never `options.element`.
Defaults 8/12/8/12 are the container's stylesheet padding on main, measured identical in list, grid and
empty state at narrow and wide; at the defaults nothing is written inline, so the DOM is byte-identical
to a report without the object. P01 compares against main `685abea` (built once into
`$PBC_OUT/pad-base-out`).

Starvation rule (`src/padding.ts`): per axis, padding at or under today's total (24 px across, 16 px
down) is never touched; above it, when the content box would drop under min(120 x 60 px, today's
content box at that size), both sides shrink by one factor (never below today's total; whole px, the
first side rounds down, the second takes the rest). Odd persisted values: rounded, held to 0..64;
missing, NaN, text, booleans and null mean "not set" (today's default for that side).

`pane_check.py` excludes only `contentPadding-card` and prints a `PANE delta` line naming every card
present here and absent on main, so the exclusion is shown to remove exactly that card.

## Show Background (`background.show`); Keep report colours removed

Keep report colours (`codexTheme.keepReportColours`) was removed in fix round 5 (owner ruling 2026-11-21: it was added
in this work, 5b50cfc, never shipped and is not part of the design; an explicit colour is drawn verbatim outside high
contrast under the owner rule, so it needs no toggle). The Codex Theme card is again the certified six: mode,
surfaceTransparency, neon, neonColor, neonScope, glowStrength. A report that saved the property still loads: the
suites that set it (`control.sh` fxdefaults / fxbogus, `fxbg_cases.py`, `fx_rows.py`, `theme_cases.py`,
`signature_neon.py`) now read it as an unknown saved property and expect what keep off draws. Background shown is the
default (today); `fxbg_identity.py` and `control.sh` hold that. Owner rule 2026-11-23 (c27af8b) supersedes the
verbatim reading for TEXT: under a forced mode an author text colour (title, category, values, label; saved at its
default or not) goes through `forcedInk` at 4.5:1 on the surface it sits on, kept where it reads and replaced where it
does not; Automatic draws it as set; per-row fx results and marks/chrome (`guardChrome`) stay as set. `fxbg_cases.py`
K01 and `theme_cases.py` C were restated to that rule in desk18 (mutant MK6 restores the verbatim short-circuit).
Background off (never under high contrast): the container paints transparent and inks resolve as Automatic against
the host page; default marks and chrome are held at 3:1 / 1.3:1 by `src/markContrast.ts` (fill off only). The mock
host's `paletteForeground` and `--extra` (render.py) let the cases set the page ink and a segment.

## Desktop round 1: real scrollbars, whole rows, title, contrast (`integ/desktop1`)

Headless Chromium hides scrollbars by default, so every check above passes an overflowing card. These run
WITHOUT `--hide-scrollbars`:

- `scrollbars.py` (permanent gate): quirks + standards page, 24 sizes 120x80..1280x720 plus 90x60 and 20x20,
  padding 0/16/32, title on/off, sample list (the Desktop sample's 8 rows), 40-row list, grid, LED, a
  22 px title. Rules: S1 no scroll overflow on the root, its ancestors to `<html>` or any
  descendant scroll container, and no `overflow:scroll`, except the one registered list scroller
  `[data-pbc-scroller]`; S2 that scroller scrolls only when its rows exceed it, never sideways, shows a whole
  number of rows at the top, at every row and at the end, paints inside the card, keeps its scrollbar off the
  corner signature's strokes, and its gridlines overlay spans every row; S3 no row or text drawn in part
  vertically (cut by the intersection of all clipping ancestors); S4 the title never breaks mid-word, is
  shortened with an ellipsis and tooltip, or is shed with the card's aria-label. `--plant` runs planted
  overflows (each must be caught); `--bundle main|dist` runs the same matrix on main / the shipped package.
- `legacy_parity.py`: the 70 legacy cases with this branch, main and the shipped 1.0.0.16 package, quirks and
  standards: dist == main, and head == main except the cases in `registered_deltas.json` (each with its reason).
- `pct_contrast.py`: every percentage label >= 4.5:1 against what is behind it (light/dark report x Codex
  Automatic/Light/Dark x background on/off x list/grid/LED).
- `desktop1_mutations.sh`: mutants for items 0-4; harness errors (dead anchor, type error, build failure, a
  crash anywhere in a check's output, a filter matching nothing) are counted apart, never as caught.

ABC classification was removed from this branch (`integ/desktop1-noabc`, owner ruling 2026-11-16: ABC is built on
Time Breakdown, not here); its cases left the scrollbar matrix and the mutants i0-no-abcSettings and
i2-abc-no-scale were retired.

Fit order in `fitProgress` (visual.ts): content that fits is untouched (today's DOM); rows that overflow make the
row list the registered scroller with whole-pixel rows and a height of a whole number of lines; when not one row
fits, the axis caption, axis, header and then the title (kept as aria-label) are shed; when still not one row
fits, the card is drawn at the height that holds one row and scaled down (CSS transform; hit testing follows it).

## Desktop round 2: LED fit, non-chart states, one-row scale, legacy classes, no default unit

- Item 1 (`fitLedStrips`): a strip whose blocks run past its track (high contrast: each unlit block's 1 px border is
  width flex cannot shrink) trades the unlit blocks' border for an inset ring (a baseline when a block is under 3 px).
  A strip that fits keeps today's DOM. Gate rule S5 (every LED block inside its track) over `led-hc-list` /
  `led-hc-grid` (60 rows lit 0/1/all) x padding 0/8/16/32. `python3 tests/hc_led_tolerance.py` checks that
  the wide certified fixture keeps identical DOM and pixels at S5's half-layout-pixel tolerance, and
  disables the production fit in separate renders to show that it still repairs a genuinely overflowing strip.
- Item 2 (`fitEmptyState`): a non-chart state that fits keeps today's DOM. Otherwise it gets `role="note"` and the full
  explanation as its accessible name, then steps until it fits: compact panel, no icon, a one-line short message
  (ellipsis, the full message as tooltip), title shed (card aria-label), panel padding 0, no visible message. Both
  value roles bound and no valid row says "... have no valid values to display." Below the corner signature's size
  (about 52 px) the shed state is scaled down; S6 fails a state scaled while its message shows. Gate rule S6 and S1/S3 over the four
  states (`state-nodataview`, `state-norows`, `state-nomax`, `state-invalid`) x light/dark/hc x padding 0/8/32.
  `nonchart_parity.py`: where main's state fitted, DOM + PNG equal main (no valid values: DOM equal outside the text).
- Item 3: when the fit sheds the list axis, every row's aria-label ends ", scale 0 to 120% of target" and the row
  tooltip gains a Scale item. Gate rule S7. Keeping the axis at 90x60 was measured: one row with header, axis and
  caption needs 156.4 px, a scale of 0.384, which draws the 10.5 px axis text at 4.0 px, so it is shed.
- Item 4 (`legacy_matrix.py`): the review's 480 inputs (5 sizes x 3 themes x 1/4/12/60 rows x list/grid/LED list/LED
  grid x 2 page modes) vs main; every difference must fit a class in `registered_deltas.json` "classes" by its
  mechanical test AND be listed by name; stale entries fail. `--write-registration` refuses on anything unclassed.
- Item 5: a row window that holds every row is not registered (no `data-pbc-scroller`, `overflow-y: hidden`, no
  snapping). Gate rule S2 gains "a registered scroller always has something to scroll".
- Item 6 (owner decision 2026-11-19): Value Unit defaults to no unit (placeholder "No unit"). The legacy suites run
  with `PBC_IMPLICIT_KG=1` (`render.implicit_unit`, `host.js` `PBC_IMPLICIT_UNIT`): a fixture that saved no unit gets
  "kg" saved explicitly, which is what main drew, so they stay DOM + PNG control. `legacy_parity.py` and
  `legacy_matrix.py` also compare head with no unit against main with only its default patched
  (`scrollbars.build_ref('main-nounit')`) and require the same verdict. `unit_cases.py` U01-U05; `pane_check.py`
  normalises only that default and prints `PANE unit`. Normalising " kg" out of main's DOM does NOT make the DOMs equal:
  the value column is sized to the text with its unit (97 px -> 96 px on list light narrow).
- `desktop1_mutations.sh` r2-* mutants; `MUT_ONLY=<regex>` runs a subset.

## Review 2 (fix round 3): formats, unit once, setup text, fx per row, forced themes, fit registrations, axis ticks

- Step 0: `src/shared/numberFormat.ts` and `cardSignature.ts` copied from `_shared/formatting` (no other shared edit).
  `format_parity.py` P: formats with no quoted or escaped text and values below 1e300 print the row pair, accessible
  name and tooltip exactly as 97fe576 (built from git); E: the owner-approved classes (quoted text printed, quoted or
  escaped % is text with no x100, huge finite percentages in full, text-only zero section printed) and finding 2 (a
  saved unit the model already prints is printed once; a unit on a unitless model still prints); M: finding 4, the
  setup message names only the missing field (full at 300x200, short at 90x60 with the full text as tooltip and
  accessible name; neither bound unchanged).
- Finding 5/6 `fx_rows.py`: R every per-row colour picker honours a rule per row (neighbouring rows differ; the card
  colour for a row without one) in Automatic/Dark/Light x Keep report colours off/on x both pages; A an author-set
  colour (title, track, category, values pair and percentage, subtitle, background) survives forced Dark/Light; D every
  colour at default renders DOM + PNG identical to 97fe576. `pane_check.py` takes exactly the wildcard selector off the
  seven newly wired slices and prints `PANE fx-rows`: a model with rows carries it on every one of the seven it shows,
  a model with no row (setup message) carries none, like Fixed Colour and Values Colour; all seven shown somewhere;
  main none.
- Finding 7: `legacy_matrix.py` adds the reviewer's Rail fixture (`rail/` cases) and class `led-strip-edge-overrun`
  (PNG compared outside the union of both renders' tracks and blocks). A difference that fits no class is re-rendered
  alone (fresh page per bundle); if then identical it is counted identical and named on a "differed in the long run
  only" line, otherwise it fails;
  `nonchart_parity.py` checks the states main did NOT fit: identical, or listed in `missing-field-panel-fit` with its
  test (main scrolls, head fits, DOM equal with the message text, the panel's own attributes and the title's
  shortening styles set aside; `--write-registration` prints the candidates, it never writes); a listed case
  main fitted fails. State "Max Value not bound" compares the text-emptied DOM (class `review2-missing-role-text`).
- Finding 8 `axis_ticks.py`: widths 200-700 (5 px) x heights 150/300/420 x 1/4/12/60 rows x both pages; the rendered
  tick count never falls as width grows, and with `--compare main` every differing size is one where main loses ticks.
  `legacy_parity.py` checks each case registered with a `class` against that class's test (`class_holds`).
- `desktop1_mutations.sh` r3-* mutants (`MUT_ONLY='^r3-'`).

## Review 3 (fix round 4): formatter oracle, unit tokens, colour forms, setup prompt, grouping, themes

- Step 0: `src/shared/{numberFormat,cardSignature,…}.ts` re-copied from `_shared/formatting`; then numberFormat at
  eaaa4f22 alone (owner decision 2026-11-20: a thousands separator only where the pattern has a grouping comma).
- `format_parity.py` (replaces the P part and the review2-format-literals class): O takes every expectation from the
  recorded Microsoft oracle (`_shared/tests/numberFormat.placement.oracle.json`, via `format_oracle.cjs`, which runs
  the vendored formatter and the shared `classify()`): 192 cards, 32 per group (exponent, interior, negative, padded,
  rawText, untouched), on both measures and three surfaces (pair, accessible name, tooltip); output is ref-equal or a
  named class. U: the saved unit is dropped only when the model prints it as a whole token (17-case grid). E, M as before.
- `colour_forms.py` (finding 4): CSS names, rgb(), hsl(), 3/4/8-digit and upper-case hex draw DOM-identical to #rrggbb
  for the 9 repeating pickers (continuous/LED x light/dark x static/fx) and 5 single colours.
- `setup_prompt.py` (findings 6, 7): G 1 px width and height ladders 20x20..400x300 x 5 states x title x page: the
  visible prompt never gets shorter as the card grows and is never part drawn. A (CDP accessibility tree): each
  sentence of the explanation is read exactly once, with no short form beside it.
- `grouping.py` + `legacy_parity.py`: class `grouping-follows-pattern` is proven against a counter-reference, head built
  with numberFormat as at f6f61d4 (`scrollbars.build_ref('ref:HEAD+nf:f6f61d4')`; commit first, it builds HEAD): every
  head-vs-counter-reference difference is separators only (`text`), style numbers only (`layout`), or counted
  separately as `fit`; head-vs-main differences outside it must be the counter-reference's own registered verdicts.
- `theme_cases.py` (carried A-D) vs e9c9023: A Automatic on a dark page paints #0d0d24 only when no Background colour
  was saved or rule-resolved (every other arm DOM-identical); B corner accent inside the card at three sizes under
  156 px and the 300x200 brackets identical (its rows were re-laid out on purpose by 32bea52, Fix 2); C a colour saved equal to its default is kept (absent arms identical); D a default bar/LED mark reads >= 3:1
  against the painted track from pixels wherever the Background is painted; at transparency 100 DOM-identical (OPEN
  count printed).
- Item E `legacy_matrix.py`: every differing pair is saved (DOM + PNG) under `$PBC_OUT/legacy-matrix-diffs/` and
  re-rendered once before any verdict. Registered classes also require each row's exact text, accessible name and
  every LED segment's colour to equal main.
- `axis_ticks.py`: the review 2 tick hold is withdrawn (it cost header, gridlines and rows); `--compare main` must be
  identical; without it, sizes where a wider card shows fewer ticks are printed as an OPEN owner question.
- `desktop1_mutations.sh` r4-* mutants (`MUT_ONLY='^r4-'`); r3-f8-* retired with the code they mutated.
- (superseded by the round 4 follow-up, below) `format_oracle.cjs` read the oracle and `classify()` from git at home
  commit eaaa4f22.
- `grouping_cases.py`: the legacy fixtures format with the harness default `#,0`, which groups before and after, so
  the grouping class touches none of them; this matrix (no format, `0`, `0.0`, `#,0`, `$#,0`, `#,0.0%` x list/grid/LED
  x 300x200/360x520/1024x560) counts the renders it does touch against the counter-reference, by verdict, and prints a
  300x200 card's row text before and after. `normalize.js` rounds decimals inside attribute values, so an aria-label
  "2,024.0" serialises as "2,24"; the matrix puts the raw `aria-label` / `title` values back
  (`grouping.with_raw_text_attrs`) before the verdict, or a `0.0` render reads as 'fit' instead of 'text'.
- Item D in the forced themes: `fxbg_identity.py` and `fx_rows.py` D accept a render that differs from its reference
  only through `theme_cases.d_only` (only colour values differ, the card outside its rows is identical, and each row
  whose colours changed had its default band mark raised from under 3:1 to >= 3:1 against the track pixel); class `review3-default-marks-3-to-1`. `fxbg_cases.py`
  K01: inks saved at their defaults are kept with Keep off (item C); the sensitivity arm is the untouched inks.

## Review 3 round 4 follow-up: shared formatter at fa1de0ba, readings that print nothing, non-finite input

- Step S: `src/shared/numberFormat.ts` is a byte copy of `_shared/formatting/numberFormat.ts` (sha256 02b1ab09...,
  home commit fa1de0ba). `format_oracle.cjs` now reads the oracle that belongs to that file from the live home tree,
  read-only: `numberFormat.placement.oracle.json` (grouped rows), `numberFormat.sweep.extra.json` (group `extra`,
  finite values with a format string), every reference from `numberFormat.sweep.oracle.json.gz`, and each named
  class from `expect()` in `numberFormat.sweep.cjs` (sliced from that file's own text). A row is ref-equal, or the
  text its shared class derives; anything else is unnamed and fails FORMAT O. `PBC_NF_SRC=<file>` runs another
  formatter source (control: the eaaa4f22 copy leaves rows unnamed).
- `reading_cases.py --only F1|F2|F3`: F1, a value side its format prints as nothing removes the whole pair (an
  absent target side leaves the value alone) in the drawn text, tooltip and accessible name; F2, NaN / Infinity in
  any number role reads as blank (planted control: a category whose text is "NaN" is caught); F3, a numeric Label
  measure or category prints through its model format.
- `signature_neon.py`: the F3 colour audit's one breaking cell. Under Neon a Corner Accents Custom Color (Auto Color
  off) is painted as set; Auto Color on still takes the flare; high contrast paints the system colour.
- Mutants `r5-*` in `desktop1_mutations.sh` cover the touched code. Not a mutant: the non-finite guard at the top of
  `formatReading`. Current and max reach it only through `safeNumber`, which already drops NaN / Infinity, so
  removing it changes nothing (an equivalent mutant; `r5-F2-infinity-accepted` mutates `safeNumber` instead). Nor is
  the blank-text check in `fieldText` (measured: removing it keeps READING F3 at 42/42): every consumer of
  `row.label` tests it for truth, so an empty label and a null one draw the same. F1 also fails a value line drawn
  with no text (`r5-F1-empty-sub-line` survived until that check was added).

## Fix round 5: selection as Power BI's own visuals (`tests/selection_cases.py`)

Owner ruling 2026-11-21: "follow same actions as power bi visuals do". The reference is Microsoft's sample bar chart
(github.com/microsoft/PowerBI-visuals-sampleBarChart, `src/barChart.ts`): a bar click selects (Ctrl keeps the others),
a click on the background clears, and while a selection exists the selected bars draw at opacity 1 (`solidOpacity`)
and the others at 0.4 (`transparentOpacity`). Here: a left click on empty space or a padding strip calls
`selectionManager.clear()` (the context menu there still opens with no identity); Ctrl or Shift click adds a row; a
plain click on the only selected row clears; unselected rows take opacity 0.4, raised in 0.05 steps where any text
ink on the row would read under 3:1 against its row surface (both seen through the opacity over the card; an ink
already under 3:1 keeps its own contrast). Colours are never changed. High contrast draws no opacity: the selected
rows carry `box-shadow: inset 4px 0 0 0 <system foreground>`. The dimming is re-read from the selection manager on
every update and from `registerOnSelectCallback`, so an update equals a fresh mount that restores the selection. With
no selection nothing is written. Registered class `selection-dims-like-power-bi`; mutants `r6-P6-*`.

## Desktop round 3: the owner's 320x200 List in Desktop's fonts (`tests/desktop3_cases.py`)

Owner report e920983 (Power BI Desktop 2.159). The condition the harness lacked was the font: Desktop draws in Segoe
UI, absent here, whose `normal` line is 1.33 em where the fallback's is 1.15 em. `desktop3_cases.py` stands in for
Segoe UI with Liberation Sans at Segoe UI's digit width and vertical metrics (checked per render: digits 0.565 em,
line box 133 px at 100 px) and mounts the owner's sample objects (title on, centred; visual border; axis titles
off). With it the harness shows Desktop's 3 rows at 320x200 (pitch 49 px; Desktop's screenshot about 48.6 px).
- L1: at least 4 of 8 whole rows at 320x200, quirks and standards mode.
- L2: 320 wide, 200..400 in 10 px steps, every height that draws the short (dense) list: one pitch, no row taller
  than its own content, whole rows never fall, and the height left over shows the next row cut (the scroll cue).
- L3 (needs a ruling, `--only L3`, not in the default run): the same sweep across the height where the headers
  come back with the natural rows. Measured at head: 310 -> 320 whole rows 7 -> 4, pitch 35 -> 56. The short form is
  still entered only while the natural list shows fewer than 4 whole rows, which keeps 760x400 as certified.
- Mutants `r7-*` in `desktop1_mutations.sh`.

## Desktop round 4 (desk6): coordinator rulings, the width sweep (needs a ruling)

Coordinator rulings on Desktop round 3, recorded here:
- Scrollbars (`scrollbars.py` S2/S3): ONE partly cut last row is allowed as the scroll cue (owner rule, as Power BI's
  table): the row just below the last whole row, cut by the window's bottom edge only, its top inside the window. The
  rule changed; no deltas were registered for it. A second cut row, a row cut at the top edge, or a cut by any clip
  other than the window's bottom edge stays an S2/S3 failure. The `half-row-scroller` plant now cuts the TOP row
  (half a row above the window), which the rule still forbids.
- Control: the `extreme__{light,dark}__narrow` move (stretched rows -> natural rows, 265eeba/1732a70) is registered by
  name as the Desktop round 3 item 2 change (`registered_deltas.json`, both reasons name it).

L4 (needs a ruling, `--only L4`, not in the default run): 280..800 wide in 10 px steps at 200, 240, 260, 340 and 400
high, whole rows never fall as the card widens. At 200/240/260 nothing falls at 686a7ed (every width is short there).
The falls are at the stacked-row switch (compactRows, main's switch, about 310 wide): at 340 high 300 -> 320 wide
falls 5 -> 4, at 400 high 6 -> 4, because the stacked list shows fewer than 4 natural rows and goes short while every
wider card shows 4 natural rows. Two rules were built and measured (Segoe stand-in, owner sample), neither committed:
- A (the short form as a height decision, read in the wide row grid): no width falls, 760x400 unchanged, but the
  stacked list then falls with HEIGHT, 4 dense rows at 300x320 -> 2 natural at 300x340 (a new fall, larger).
- B (dense whenever it shows more whole rows than natural, any size): no falls in width or height over 240..800 x
  200..420, but 760x400 moves from 4 natural rows (scrolling, headers and axis) to all 8 dense rows (no scroller,
  headers and axis shed), which the certified look forbids.
No rule keeps 760x400 at 4 natural rows and holds both L3 and L4: a card at 760x310 shows 7 dense rows.

## Desktop 24c: wide List parity

`python3 tests/desktop3_cases.py --only L5` asserts the 320×360 compact / 320×380 full transition,
and one inner scroller with five naturally pitched visible whole rows and the axis below the fold but
reachable at 760×400. L5 also checks explicit `kg` once per visible reading and no implicit unit
in both sizes. If a separate certified 685abea bundle is prepared at
`$PBC_OUT/cert/bundle/visual.js`, L5 compares exact whole-row/cue count and pitch against it on
the same data, fonts and viewport. The test deliberately checks the in-flow axis, not merely
its presence in the DOM. `scrollbars.py` applies the independent clip, one-scrollbar,
reachable-last-row and signature-clearance checks to wider overflowing fixtures.
