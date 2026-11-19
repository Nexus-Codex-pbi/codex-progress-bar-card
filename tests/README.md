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

## Keep report colours / Show Background (`codexTheme.keepReportColours`, `background.show`)

Both default to today (keep off, background shown); `fxbg_identity.py` and `control.sh` hold that. Keep on: under a
forced mode every explicit colour (swatch or fx rule result) is painted verbatim through `guardInk`/`guardChrome`.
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
