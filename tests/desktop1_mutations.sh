#!/usr/bin/env bash
# Desktop round 1 mutants (items 0-4). Each is a one-line deliberate defect; the named check must FAIL with
# the named rule while it is in place. Harness errors are counted apart and never read as "caught":
#   a dead anchor (matches != 1), a mutant that does not type-check (tsc) or build, a check that crashes
#   (a Python traceback anywhere in its output, before or after its verdict line), or a filter matching nothing.
# Every file is restored with `git checkout -- <file>`; the tree must be clean afterwards. Prints
# "MUTATION <name>: <verdict line> -> CAUGHT|SURVIVED|HARNESS ERROR" and the totals.
#   bash tests/desktop1_mutations.sh            (MUT_ONLY=<regex> keeps only mutants whose name matches)
# Desktop round 2 (items 1, 2, 3, 5, 6 and gate rules S2-added, S5, S6, S7, U01-U05) appended below as r2-*.
# Review 2 (findings 1-8 and the gates format_parity P/E/M, fx_rows R/A/D, axis_ticks, legacy_parity class_holds,
# legacy_matrix led-strip-edge-overrun, nonchart missing-field-panel-fit, pane_check fx-rows) appended as r3-*.
# Review 3 (fix round 4: findings 3, 4, 6, 7, the axis-tick tightening, items A, C, D) appended as r4-*.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
cd "$REPO"
export PBC_OUT="${PBC_OUT:-/tmp/pbc-padding-harness}"
mkdir -p "$PBC_OUT"
[ -z "$(git status --porcelain -- src capabilities.json style)" ] || { echo "REFUSE: src/capabilities/style not clean"; exit 2; }
caught=0; survived=0; harness=0; total=0
mutate() {  # name file anchor replacement rule-prefix check-command...
  local name="$1" file="$2" anchor="$3" replacement="$4" rule="$5"; shift 5
  if [ -n "${MUT_ONLY:-}" ] && ! echo "$name" | grep -qE "$MUT_ONLY"; then return; fi
  total=$((total + 1))
  local n; n=$(python3 -c 'import sys; print(open(sys.argv[1]).read().count(sys.argv[2]))' "$file" "$anchor")
  if [ "$n" != "1" ]; then echo "MUTATION $name: anchor matched $n times -> HARNESS ERROR (dead anchor)"; harness=$((harness + 1)); return; fi
  python3 - "$file" "$anchor" "$replacement" <<'PY'
import sys
p, a, r = sys.argv[1:4]
s = open(p).read()
open(p, 'w').write(s.replace(a, r))
PY
  if [ "${file##*.}" = "ts" ] && ! npx tsc --noEmit -p . > "$PBC_OUT/d1-mutation-tsc.log" 2>&1; then
    git checkout -- "$file"; head -2 "$PBC_OUT/d1-mutation-tsc.log"
    echo "MUTATION $name: does not type-check -> HARNESS ERROR"; harness=$((harness + 1)); return
  fi
  if ! node "$HERE/build.cjs" > "$PBC_OUT/d1-mutation-build.log" 2>&1; then
    git checkout -- "$file"; tail -2 "$PBC_OUT/d1-mutation-build.log"
    echo "MUTATION $name: BUILD FAILED -> HARNESS ERROR"; harness=$((harness + 1)); return
  fi
  local out rc; out=$("$@" 2>&1); rc=$?
  git checkout -- "$file"
  local verdict; verdict=$(echo "$out" | grep -E '^(DESKTOP3 |SCROLLBARS|PCT CONTRAST|ajv|added objects|schema|UNIT CASES|FORMAT [OUEM]|FXROWS|ACCENT RESIZE|SELECTION |AXIS TICKS|PARITY .*head vs|NONCHART vs main,|LEGACY MATRIX .* head vs main|PANE|COLOUR FORMS|SETUP [GA]|THEME [ABCD]:|READING F[123]|SIGNATURE NEON)' | head -2 | paste -sd' ' - | cut -c1-200)
  if echo "$out" | grep -q 'Traceback\|matched no case'; then
    echo "$out" | grep -A2 'Traceback\|matched no case' | tail -3
    echo "MUTATION $name: check crashed -> HARNESS ERROR"; harness=$((harness + 1))
  elif [ "$rc" -ne 0 ] && echo "$out" | grep -qE "$rule"; then
    echo "MUTATION $name: $verdict -> CAUGHT ($rule)"; caught=$((caught + 1))
  else
    echo "MUTATION $name: $verdict (exit $rc) -> SURVIVED (expected $rule)"; survived=$((survived + 1))
  fi
  [ -z "$(git status --porcelain -- src capabilities.json style)" ] || { echo "MUTATION $name: tree not clean after revert"; harness=$((harness + 1)); }
}
V=src/visual.ts
SB="python3 $HERE/scrollbars.py --jobs 1 --cases"
# item 0: the capabilities keep the content-padding object (two mutants retired: tests/README.md)
mutate i0-no-contentPadding capabilities.json '"contentPadding": {' '"contentPaddingX": {' 'added objects exactly .*: false' node "$HERE/schema_check.cjs"
# item 1: grid at the Desktop default 588x617 draws Standby Node half
mutate i1-no-fit $V 'this.fitProgress(rowsWrap, gridlines, [captionEl, axisEl, headerEl]);' 'void rowsWrap;' 'S3 "Standby Node' $SB standards/grid/588x617/pad16/title-on
# item 2: the registered scroller
mutate i2-height-not-whole $V 'rowsWrap.style.height = `${h}px`;
            set = h;
            if (whole(h)) break;' 'rowsWrap.style.height = `${avail}px`;
            set = avail;
            break;' 'S2 at scrollTop' $SB standards/tall-list/400x300/pad16/title-on,standards/grid/400x300/pad16/title-on
mutate i2-fractional-rows $V 'r.style.height = `${h}px`;' 'void h;' 'S2 at scrollTop|S3 ' $SB standards/grid --quick
mutate i2-strip-over-bracket $V 'room = avail - keepClear();' 'room = avail; void keepClear;' 'S2 scrollbar overlaps' $SB standards/tall-list/300x200/pad0,standards/grid/300x200/pad0
mutate i2-short-gridlines $V 'gridlines.style.height = `${scrollHeight}px`;' 'void 0;' 'S2 overlay' $SB standards/tall-list/588x617/pad16/title-on
mutate i2-scroller-always-paints-track $V 'rowsWrap.style.overflowY = "auto";
            rowsWrap.style.height' 'rowsWrap.style.overflowY = "scroll";
            rowsWrap.style.height' 'S2 scroller uses overflow:scroll' $SB standards/tall-list/400x300/pad16/title-on
mutate i2-no-scale-below-min $V 'const scaleTo = (needed: number): void => {
            const scale = Math.min(1, boxH / needed);' 'const scaleTo = (needed: number): void => {
            const scale = 1;' 'S1 |S2 |S3 ' $SB standards/sample-list/20x20,standards/grid/90x60
mutate i2-shed-title-no-aria $V 'if (e === title) {
                c.setAttribute("aria-label", title.textContent || "");' 'if (e === title) {
                void title;' 'S4 title shed' $SB standards/sample-list/120x80/pad16/title-on,standards/grid/120x80/pad16/title-on
mutate i2-title-breaks-mid-word $V 'if (!tooWide) title.style.overflowWrap = "anywhere";' 'if (tooWide || !tooWide) title.style.overflowWrap = "anywhere";' 'S4 title word' $SB standards/title-long/110x420
mutate i2-title-no-tooltip $V '            title.style.textOverflow = "ellipsis";
            title.title = title.textContent || "";' '            title.style.textOverflow = "ellipsis";
            void 0;' 'S4 shortened title lost' $SB standards/title-long/110x420
# item 4: percentage labels reach 4.5:1
mutate i4-dim-percentage $V '            pv.style.color = pctColor;' '            pv.style.color = "#9a9a9a";' 'PCT CONTRAST .* [1-9][0-9]* under' python3 "$HERE/pct_contrast.py"
# ---- Desktop round 2 ----
S=src/settings.ts
# item 1: every LED block inside its track (S5)
mutate r2-i1-no-led-fit $V '        this.fitLedStrips();' '        void this.ledStrips;' 'S5 LED' $SB standards/led-hc-list/110x420/pad16/title-off/hc,quirks/led-hc-grid/110x420/pad8/title-on/hc
mutate r2-i1-border-kept $V 'ringed.forEach((b) => b.style.removeProperty("border"));' 'void ringed;' 'S5 LED' $SB standards/led-hc-list/110x420/pad16/title-off/hc,quirks/led-hc-grid/110x420/pad8/title-on/hc
# item 2: non-chart states fit the card (S1), name the state (S6), keep the full message (S6)
mutate r2-i2-no-empty-fit $V '            if (fits()) break;
            step();' '            if (fits() || !fits()) break;
            step();' 'S6 state scaled' $SB standards/state-norows/90x60/pad8/title-off,quirks/state-invalid/90x60/pad8/title-off
mutate r2-i2-short-no-tooltip $V 'textEl.title = message;' 'void message;' 'S6 shortened message|S6 message cut' $SB standards/state-norows/120x80/pad8,standards/state-invalid/120x80/pad8
mutate r2-i2-invalid-says-add $V 'if (!noValidValues) textEl.appendChild' 'if (noValidValues || !noValidValues) textEl.appendChild' 'S6 bound fields' $SB standards/state-invalid/588x617/pad8/title-on
mutate r2-i2-missing-says-novalid $V 'this.renderEmptyState(hc, this.rolesBound);' 'this.renderEmptyState(hc, true);' 'S6 unbound fields' $SB standards/state-nomax/588x617/pad8/title-on
mutate r2-i2-empty-title-no-aria $V 'if (!title) return;
                c.setAttribute("aria-label", title.textContent || "");' 'if (!title) return;
                void c;' 'S4 title shed without' $SB standards/state-norows/120x80/pad32/title-on,standards/state-invalid/90x60/pad0/title-on
mutate r2-i2-no-aria $V 'empty.setAttribute("aria-label", explanation);' 'void explanation;' 'S6 shortened state lost' $SB standards/state-norows/90x60/pad8/title-off,standards/state-invalid/90x60/pad8/title-off
# item 3: a shed axis keeps its scale in the accessible name and tooltip (S7)
mutate r2-i3-no-aria-scale $V 'r.setAttribute("aria-label", `${r.getAttribute("aria-label") || ""}, ${this.scaleText()}`);' 'void r;' 'S7 axis shed but [0-9]+ rows' $SB standards/one-row/90x60/pad0/title-off,quirks/one-row/90x60/pad16/title-on
mutate r2-i3-no-tooltip-scale $V 'tooltipItems.push({ displayName: "Scale", value: `0 to ${SCALE}% of target` });' 'void 0;' 'S7 axis shed but the row tooltip' $SB standards/one-row/90x60/pad0/title-off,quirks/one-row/90x60/pad16/title-on
# item 5: a window holding every row is not the registered scroller (S2, added rule)
mutate r2-i5-registration-kept $V 'rowsWrap.removeAttribute("data-pbc-scroller");' 'void 0;' 'S2 registered scroller has nothing' $SB standards/one-row/300x200/pad32/title-on,quirks/one-row/300x200/pad32/title-on
# item 6: no default unit; a saved unit still drawn (unit_cases U01-U05)
mutate r2-i6-kg-default $S 'value: "",
        placeholder: "No unit"' 'value: "kg",
        placeholder: "No unit"' 'UNIT U01: FAIL' python3 "$HERE/unit_cases.py"
mutate r2-i6-kg-placeholder $S 'placeholder: "No unit"' 'placeholder: "kg"' 'UNIT U05: FAIL' python3 "$HERE/unit_cases.py"
mutate r2-i6-saved-unit-ignored $V 'const unit = includeUnit ? settings.valueUnit.value : "";' 'const unit = "";' 'UNIT U02: FAIL|UNIT U04: FAIL' python3 "$HERE/unit_cases.py"
# ---- Review 2 (fix round 3) ----
FP="python3 $HERE/format_parity.py"
FX="python3 $HERE/fx_rows.py"
# findings 1 and 3 (Step 0 formatter, reached through formatReading) and the P prediction
mutate r3-f1-quotes-dropped $V 'const formatted = formatModelNumber(value, format, this.host.locale);' 'const formatted = formatModelNumber(value, format?.replace(/"/g, ""), this.host.locale);' 'MISS E .*quoted percent is text' $FP
mutate r3-f3-huge-is-infinite $V 'const formatted = formatModelNumber(value, format, this.host.locale);' 'const formatted = formatModelNumber(Math.abs(value) > 1e300 ? value * Infinity : value, format, this.host.locale);' 'MISS E .*huge finite' $FP
# (re-targeted in review 3: the P prediction against 97fe576 is replaced by the recorded oracle, O)
mutate r3-p-plain-format-changed $V '        let text = formatted;' '        let text = formatted.replace(/,/g, "");' 'MISS O ' $FP
# finding 2: the unit once, and still on a unitless model
mutate r3-f2-unit-twice $V 'return (body.endsWith(u) && bound(body[body.length - u.length - 1]))' 'return false && (body.endsWith(u) && bound(body[body.length - u.length - 1]))' 'MISS E .*: once' $FP
mutate r3-f2-unit-never $V 'return unit && !modelPrintsUnit(formatted, unit) ?' 'return unit && false ?' 'MISS E .*explicit unit on a unitless model' $FP
# finding 4: only the missing role, full and short
mutate r3-f4-names-both $V 'const missingOne = !noValidValues && this.currentBound !== this.maxBound' 'const missingOne = false && this.currentBound !== this.maxBound' 'MISS M .*only bound 300x200' $FP
mutate r3-f4-short-names-both $V 'missingOne ? `${t("Visual_EmptyState_Prefix")}${missingOne}` :' 'missingOne ? t("Visual_EmptyState_Short") :' 'MISS M .*only bound 90x60' $FP
# finding 5: each per-row resolution, and the pane wiring (pane_check fx-rows)
mutate r3-f5-rowcolor-null $V 'return typeof color === "string" && color ? color : null;' 'return null && color;' 'FAIL R .*/trackColor/' $FX --only R
mutate r3-f5-track $V 'const rowTrack = this.rowColor(row, "barSettings", "trackColor");' 'const rowTrack: string | null = null;' 'FAIL R .*/trackColor/' $FX --only R
mutate r3-f5-rowbg $V ': (this.rowColor(row, "barSettings", "rowBackground") ??' ': (null ??' 'FAIL R .*/rowBackground/' $FX --only R
mutate r3-f5-category $V ': this.rowColor(row, "valueSettings", "categoryColor") ??' ': null ??' 'FAIL R .*/categoryColor/' $FX --only R
mutate r3-f5-label $V ': this.rowColor(row, "valueSettings", "labelColor") ??' ': null ??' 'FAIL R .*/labelColor/' $FX --only R
mutate r3-f5-zone $V 'const rowZone = this.rowColor(row, "zoneSettings", bandProperty[rowBand]);' 'const rowZone: string | null = null;' 'FAIL R .*/(safe|warning|danger)Color/' $FX --only R
mutate r3-f5-pane-unwired $V '                slice.altConstantSelector = undefined;
            }' '                slice.altConstantSelector = undefined;
                delete (slice as { selector?: unknown }).selector;
            }' 'PANE fx-rows: .*[(]0/[1-9]' python3 "$HERE/pane_check.py"
# finding 6: author colours survive (A), defaults untouched (D)
mutate r3-f6-authorset-false $V 'return !!saved && !!value;' 'return false && !!saved && !!value;' 'FAIL A .*/(title|track|category|label|values-pair)/' $FX --only A
mutate r3-f6-background-replaced $V 'if (codex.mode !== "auto" && this.authorSet("background", "backgroundColor", bgHex, "#ffffff")) {' 'if (false && this.authorSet("background", "backgroundColor", bgHex, "#ffffff")) {' 'FAIL A .*/background/' $FX --only A
mutate r3-f6-background-invisible $V 'const pct = savedPct ? bgTransparencyPct : codex.transparencyPct;' 'const pct = savedPct ? bgTransparencyPct : bgTransparencyPct;' 'FAIL A .*/background-unsaved-transparency/' $FX --only A
mutate r3-f6-defaults-raw $V '        return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex);' '        if (true || authorSet) return userHex;
        return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex);' 'DIFFERS D ' $FX --only D
# finding 8: retired in review 3 (r3-f8-no-hold, r3-f8-always-compact): the tick hold is withdrawn; r4-ticks-cost-row below
# finding 7: the registered corrections go stale when the fix is undone (and nothing else may differ)
# review 3: with the fit undone the overrun cases also fit corner-accent-small-cards (small cards), unlisted there -> unregistered
mutate r3-f7-led-fit-undone $V '        this.fitLedStrips();' '        void this.ledStrips;' '[1-9][0-9]* stale|[1-9][0-9]* fit no class|head vs main: .* [1-9][0-9]* unregistered' python3 "$HERE/legacy_matrix.py"
# (the whole fit undone: breaking only the step loop still scales the panel into the card, which IS the fit)
mutate r3-f7-panel-fit-undone $V '        if (cardFits()) return;' '        if (cardFits() || !cardFits()) return;' 'stale [1-9]|unregistered [1-9]' python3 "$HERE/nonchart_parity.py"
# ---- Review 3 (fix round 4): one or more per item, touched code only ----
CF="python3 $HERE/colour_forms.py"
SP="python3 $HERE/setup_prompt.py"
TC="python3 $HERE/theme_cases.py"
# finding 3: unit dedupe by substring (a model "kg" swallows a saved "g")
mutate r4-f3-unit-substring $V 'const bound = (ch: string | undefined): boolean => ch === undefined || /[\s\d]/.test(ch);' 'const bound = (ch: string | undefined): boolean => ch === undefined || ch.length > 0;' 'MISS U .*unit=.(g|m|t|h).' $FP
# finding 4: colour names left unresolved
mutate r4-f4-names-unresolved $V '        options = withResolvedColours(options);' '        void withResolvedColours;' 'COLOUR FORMS: .*cases with a difference: [1-9]' $CF
# finding 6: the prompt fit read from the card only
mutate r4-f6-fit-from-card $V 'const fits = (): boolean => cardFits() && whole(textEl) && whole(iconEl);' 'const fits = (): boolean => cardFits() || !whole(textEl);' 'SETUP G: .*(shorter at [1-9]|part drawn at [1-9])' $SP --only G
# finding 7: the prompt read twice (visible text not hidden from assistive technology)
mutate r4-f7-read-twice $V '        textEl.setAttribute("aria-hidden", "true");' '        void textEl;' '  READ ' $SP --only A
# axis-ticks tightening: the tick hold restored (costs the header, gridlines and rows; head must equal main)
mutate r4-ticks-cost-row $V 'this.compactRows = rowWidth - 118 - this.valuesWidth < MIN_TRACK_WIDTH;' 'this.compactRows = rowWidth - 118 - this.valuesWidth < MIN_TRACK_WIDTH || (layout === "list" && rowWidth - 118 - this.valuesWidth < 180 && rowWidth >= 180);' 'AXIS TICKS head vs main: counts differ at [1-9]' python3 "$HERE/axis_ticks.py" --compare main
# item A: autoBgIsUnset omitted / always true / a resolved (rule) colour treated as unset
mutate r4-A-omitted $V '                behindHex: paletteBg, autoBgIsUnset,' '                behindHex: paletteBg,' 'FAIL A dark page, unset' $TC --only A
mutate r4-A-always $V 'const autoBgIsUnset = !fillOff && !this.isHighContrast && bgTransparencyPct < 100' 'const autoBgIsUnset = true || !fillOff && !this.isHighContrast && bgTransparencyPct < 100' 'FAIL A (dark page, (#ffffff|resolved|forced|Show|transparency)|light page|high)' $TC --only A
mutate r4-A-rule-as-unset $V '&& backgroundColorIsUnset(options.dataViews?.[0]?.metadata?.objects);' '&& backgroundColorIsUnset(undefined);' 'FAIL A dark page, (#ffffff|resolved)' $TC --only A
# item C: equality with the default restored
mutate r4-C-equality $V 'return !!saved && !!value;' 'return !!saved && !!value && value.toLowerCase() !== defaultHex.toLowerCase();' 'FAIL C saved-at-default not kept' $TC --only C
# item D: the default-bar guard skipped when the Background is painted
mutate r4-D-guard-skipped $V 'this.barGuard = fillOff || (!this.isHighContrast && paintedPct < 100);' 'this.barGuard = fillOff;' 'FAIL D .*transparency (0|30|70) ' $TC --only D
# Round 4 follow-up (F1, F2, F3 and the colour audit), appended as r5-*. Two equivalent mutants are not listed
# (tests/README.md): the formatReading non-finite guard (current and max reach it only through safeNumber, which
# already drops NaN / Infinity) and fieldText's blank-text check (every consumer of row.label tests it for truth, so
# "" and null draw the same).
RC="python3 $HERE/reading_cases.py"
mutate r5-F1-empty-text-kept $V '        if (!formatted.trim()) return "";' '        void 0;' 'MISS F1 ' $RC --only F1
mutate r5-F1-absent-target-pair $V 'return max ? `${current} / ${max}` : this.formatReading(row.currentValue, row.currentFormat, true);' 'return `${current} / ${max}`;' 'MISS F1 ' $RC --only F1
mutate r5-F1-absent-value-pair $V '        if (!current) return "";' '        void 0;' 'MISS F1 ' $RC --only F1
mutate r5-F1-empty-sub-line $V 'if (valueSettings.showValues.value && pairText) {' 'if (valueSettings.showValues.value) {' 'MISS F1 ' $RC --only F1
mutate r5-F2-label-nonfinite $V '        if (!Number.isFinite(value)) return null;' '        void 0;' 'MISS F2 ' $RC --only F2
mutate r5-F2-infinity-accepted src/utils.ts 'return Number.isFinite(n) ? n : null;' 'return Number.isNaN(n) ? null : n;' 'MISS F2 ' $RC --only F2
mutate r5-F3-label-format-bypassed $V 'const text = formatModelNumber(value, format, this.host.locale);' 'const text = format === "never-a-format" ? formatModelNumber(value, format, this.host.locale) : String(value);' 'MISS F3 ' $RC --only F3
mutate r5-colour-flare-over-custom $V 'flareHex: this.formattingSettings.cardSignature.autoColor.value
                    ? this.offFlare(flareHexFor(codex), paletteBg) : undefined,' 'flareHex: this.offFlare(flareHexFor(codex), paletteBg),' 'MISS (quirks|standards) neon/' python3 "$HERE/signature_neon.py"
# P1: the fit's row grouping, the whole-line search and the LED strip check
# P1 mutants left out as equivalent (fix round 5, measured): r6-P1-measure-first-line (a row matched against the first
# line, not the last: after the pass every row has one height, so the extra lines repeat an existing top and bottom and
# every chosen height is the same; DOM identical to head on legacy + fixtures, 1100/1100) and r6-P1-client-extra-off
# (clientExtra + 1: no candidate height reads as whole, so the last candidate is kept, which is the one head keeps;
# 1100/1100 identical). r6-P1-whole-any-line is caught by the S2 scroll-end rule added in fix round 5.
mutate r6-P1-whole-any-line $V 'return lo < lines.length && lines[lo].top < end + 1;' 'return lo < lines.length;' 'S2 |S3 ' $SB standards/grid --quick
mutate r6-P1-led-strip-middle-only $V 'if (!outside(blocks[0]) && !outside(blocks[blocks.length - 1])) continue;' 'if (!outside(blocks[1])) continue;' 'S5 LED' $SB standards/led-hc-list/110x420/pad16/title-off/hc,quirks/led-hc-grid/110x420/pad8/title-on/hc
# P5: the corner accent styled again after the fit
mutate r6-P5-accent-not-settled $V 'if (this.settleAccent(options, signatureParams)) return;' 'if (false && this.settleAccent(options, signatureParams)) return;' 'differing: ' python3 "$HERE/accent_resize.py"
# P6: selection as Power BI's own visuals
mutate r6-P6-empty-click-ignored $V '        if (e.button !== 0) return;
        void this.selectionManager.clear();' '        if (e.button !== 0 || e.button === 0) return;
        void this.selectionManager.clear();' 'MISS S1 ' python3 "$HERE/selection_cases.py"
mutate r6-P6-no-dimming $V 'r.el.style.opacity = String(a);' 'void a;' 'MISS S2 ' python3 "$HERE/selection_cases.py"
mutate r6-P6-host-selection-ignored $V 'this.selectionManager.registerOnSelectCallback(() => this.applySelection());' 'this.selectionManager.registerOnSelectCallback(() => undefined);' 'MISS S3 ' python3 "$HERE/selection_cases.py"
mutate r6-P6-update-forgets-selection $V '            // the selection manager'"'"'s state on every frame (a fresh mount with a restored selection draws the same)
            this.applySelection();' '            void 0;' 'MISS S3 ' python3 "$HERE/selection_cases.py"
mutate r6-P6-no-toggle-off $V 'if (!multi && ids.length === 1 && ids[0]?.equals?.(id)) {' 'if (!multi && ids.length === 99) {' 'MISS S4 ' python3 "$HERE/selection_cases.py"
mutate r6-P6-shift-not-multi $V 'if (row.selectionId) this.selectRow(row.selectionId, e.ctrlKey || e.metaKey || e.shiftKey);
            e.stopPropagation();' 'if (row.selectionId) this.selectRow(row.selectionId, e.ctrlKey || e.metaKey);
            e.stopPropagation();' 'MISS S4 ' python3 "$HERE/selection_cases.py"
mutate r6-P6-contrast-not-raised $V 'if (inks.every((ink) => contrastRatio(seen(ink), back) >= Math.min(3, contrastRatio(ink, surface)))) return a;' 'return a;' 'MISS S5 ' python3 "$HERE/selection_cases.py"
mutate r6-P6-hc-opacity $V '            if (cue) {
                if (selected)' '            if (cue && !cue) {
                if (selected)' 'MISS S5 ' python3 "$HERE/selection_cases.py"
# Fix round 5 (r6-*). P8: review 4's surviving mutants m2, m4, m5, now each with a catcher (READING F2 category arm,
# SIGNATURE NEON Background off arm, FORMAT O cards with different formats on Current and Max Value)
mutate r6-m2-F2-category-infinity $V 'category: this.fieldText(categories[i], catColumn?.source.format) ?? "",' 'category: (typeof categories[i] === "number" && !Number.isFinite(categories[i] as number) ? String(categories[i]) : this.fieldText(categories[i], catColumn?.source.format)) ?? "",' 'MISS F2 ' $RC --only F2
mutate r6-m4-neon-accent-fill-off $V 'flareHex: this.formattingSettings.cardSignature.autoColor.value
                    ? this.offFlare' 'flareHex: (this.formattingSettings.cardSignature.autoColor.value || this.fillOff)
                    ? this.offFlare' 'MISS (quirks|standards) neon/' python3 "$HERE/signature_neon.py"
mutate r6-m5-max-wired-to-current-format $V 'const max = this.formatReading(row.maxValue, row.maxFormat, true);' 'const max = this.formatReading(row.maxValue, row.currentFormat, true);' 'MISS O ' $FP
# Desktop round 3 (r7-*, owner report e920983): tests/desktop3_cases.py L1 (4 rows at 320x200 in Segoe UI metrics)
# and L2 (the short list keeps its rows' own pitch; the next row shows cut)
D3="python3 $HERE/desktop3_cases.py --only"
# r7-D3-1 reverts both parts. Measured: the line spacing alone survives (36.4 px rows, 4 x 37 = 148 px in a 149 px
# window); it is kept as margin for the stand-in's approximation of Segoe UI
mutate r7-D3-1-dense-row-as-before $V '                r.style.paddingTop = "3px";
                r.style.paddingBottom = "3px";
                r.style.lineHeight = "1.2";' '                void 0;' 'L1 FAIL' $D3 L1
mutate r7-D3-2-rows-share-height $V '        if (shareRows && k < lines.length && room > set) {' '        if (shareRows) for (const r of rows) r.style.height = `${Math.floor(room / Math.min(SHORT_ROWS, lines.length))}px`;
        if (shareRows && k < lines.length && room > set) {' 'L2 FAIL' $D3 L2
# r7-D3-3: the short list's full-height window may run past the card (S1 at title-long 320x240, 12 px)
mutate r7-D3-3-window-past-card $V '            if (over > 0) {
                set = Math.max(wholeSet, set - over);' '            if (over > 0 && !over) {
                set = Math.max(wholeSet, set - over);' 'S1 div' $SB title-long/320x240
# ---- Desktop round 8 (owner rule 2026-11-23 and the List switch point, owner 2026-11-24) ----
mutate d8-author-verbatim-restored $V '        return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex);' '        if (authorSet) return userHex;
        return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex);' 'I1 FAIL' $D3 I1
mutate d8-list-floor-removed $V 'const shortCard = cardH < LIST_FULL_MIN_H && hasChrome' 'const shortCard = false && cardH < LIST_FULL_MIN_H && hasChrome' 'L5 FAIL' $D3 L5
node "$HERE/build.cjs" >/dev/null 2>&1
[ -z "$(git status --porcelain -- src capabilities.json style)" ] && echo "tree clean after mutations" || { echo "TREE DIRTY"; harness=$((harness + 1)); }
echo "DESKTOP1 MUTATIONS: $caught/$total caught; $survived survived; harness errors $harness"
[ "$caught" -eq "$total" ] && [ "$harness" -eq 0 ]
