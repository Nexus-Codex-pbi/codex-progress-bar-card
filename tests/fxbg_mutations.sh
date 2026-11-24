#!/usr/bin/env bash
# Keep report colours / Show Background round: can the fxbg cases fail? Mirrors pbiKpiWall tests/fxbg_mutations.sh.
# Every mutation is named, injected at an anchor that must match EXACTLY once, followed by a successful build, and
# must be CAUGHT by its named case (tests/fxbg_cases.py exits 1) or, for target IDENTITY, by tests/fxbg_identity.py
# (exits 1). A mutation whose target still passes fails this script (exit 1); a build or harness error is exit 2 and
# never counts as caught; every target must pass on the unmutated build first (else exit 2).
# The SYNTAX probe runs first: a TypeScript-only syntax error (a parameter with no type after its colon) must fail
# the build and be scored HARNESS ERROR; if it builds, the runner itself is unsound and the script exits 2.
# Equivalent mutants left out on purpose (each measured or argued in the round's report):
#   (fix round 5 P4: Keep report colours is removed; MK1/MK2 now drop the owner rule's author-set test, MK3 keeps an
#   untouched default under a forced mode. Desktop round 8: guardInk lost its verbatim short-circuit and its isDefault
#   argument; MK1 / MK3 are re-anchored on its one forcedInk call.) fillOff without `&& !this.isHighContrast`: every high-contrast paint path
#   tests isHighContrast before fillOff; MB5 instead lets the toggle override the high-contrast backing.
# Each file is restored with `git checkout -- <file>`; src must be clean before and after.
#   bash tests/fxbg_mutations.sh                     prints FXBG_MUTATIONS_EXIT 0 when every mutation was caught
#   PBC_MUT_ONLY=MK1,MB2 bash tests/fxbg_mutations.sh   a subset (never the final evidence)
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
cd "$REPO"
export PBC_OUT="${PBC_OUT:-/tmp/pbc-padding-harness}"
mkdir -p "$PBC_OUT"
[ -z "$(git status --porcelain -- src)" ] || { echo "REFUSE: src is not clean"; exit 2; }
fail=0
harness=0
caught=0
total=0

V=src/visual.ts
# name @@ file @@ anchor @@ replacement @@ target   (' @@ ' separates)
MUTATIONS=$(sed 's/ @@ /\x1f/g' <<'EOF'
MK1-guardInk-ignores-author-set @@ src/visual.ts @@ return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex); @@ void authorSet; return forcedInk(userHex, modeDefaultHex, codex, true, surfaceHex ?? codex?.surfaceHex); @@ K01
MK2-guardChrome-ignores-keep @@ src/visual.ts @@ private guardChrome(userHex: string, modeTokenHex: string, codex: ResolvedCodexTheme, isDefault: boolean, authorSet = false): string { @@ private guardChrome(userHex: string, modeTokenHex: string, codex: ResolvedCodexTheme, isDefault: boolean, authorSet = false): string { void authorSet; return forcedChrome(userHex, modeTokenHex, codex, isDefault); @@ K02
MK3-untouched-default-kept-in-forced-mode @@ src/visual.ts @@ return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex); @@ if (!authorSet) return userHex; return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex); @@ K01
MK4-title-loses-high-contrast @@ src/visual.ts @@ titleEl.style.color = this.isHighContrast ? this.colorPalette.foreground.value : adaptiveTitle; @@ titleEl.style.color = adaptiveTitle; @@ K01
MK5-pct-skips-keep @@ src/visual.ts @@ : this.guardInk(setValuesColor, this.inkOn(rowSurfaceHex, signalHex), codex, @@ : forcedInk(setValuesColor, this.inkOn(rowSurfaceHex, signalHex), codex, @@ K01
MK6-author-text-verbatim-in-forced-mode @@ src/visual.ts @@ return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex); @@ if (authorSet) return userHex; return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex); @@ K01
MB1-off-still-paints-fill @@ src/visual.ts @@ : fillOff ? "transparent" : toRgba(bgHex, bgTransparencyPct); @@ : toRgba(bgHex, bgTransparencyPct); @@ G01
MB2-saved-colour-steers-ink @@ src/visual.ts @@ const autoBgHex = fillOff ? paletteBg : bgHex; @@ const autoBgHex = bgHex; @@ G03
MB3-forced-off-keeps-codex-inks @@ src/visual.ts @@ let codex: ResolvedCodexTheme = fillOff @@ let codex: ResolvedCodexTheme = false @@ G03
MB4-toggle-ignored @@ src/visual.ts @@ const fillOff = this.formattingSettings.background.fillOff() && !this.isHighContrast; @@ const fillOff = false && this.formattingSettings.background.fillOff() && !this.isHighContrast; @@ G01
MB5-off-overrides-high-contrast-backing @@ src/visual.ts @@ this.container.style.backgroundColor = this.isHighContrast @@ this.container.style.backgroundColor = (this.isHighContrast && !this.formattingSettings.background.fillOff()) @@ G01
MB6-track-floor-removed @@ src/visual.ts @@ && this.offChrome(trackGuarded, rowSurfaceHex)) || trackGuarded; @@ && null) || trackGuarded; @@ G02
MB7-gridline-floor-removed @@ src/visual.ts @@ const held = this.isHighContrast ? null : this.offChrome(border, this.themeBaseHex, 0.7); @@ const held = null; @@ G02
MB8-panel-edge-floor-removed @@ src/visual.ts @@ if (edge) rowEl.style.borderColor = edge; @@ if (false && edge) rowEl.style.borderColor = edge; @@ G02
MB9-chrome-floor-stops-short @@ src/markContrast.ts @@ if (contrastRatio(c, surfaceHex) >= CHROME_TARGET) return c; @@ if (contrastRatio(c, surfaceHex) >= 1.0) return c; @@ G02
MB10-marks-not-adjusted @@ src/visual.ts @@         return holdMarkContrast(hex, behind); @@         return hex; @@ G02
MB11-mark-floor-stops-short @@ src/markContrast.ts @@ if (r >= MARK_TARGET) return c; @@ if (r >= 2) return c; @@ G02
MB12-adjusts-user-band-colour @@ src/visual.ts @@ signalIsDefault = !zoneOverrides?.[bandProperty[rowBand]] && !rowZone; @@ signalIsDefault = true; @@ G04
MB13-adjusts-fx-fixed-colour @@ src/visual.ts @@ signalIsDefault = !zoneOverrides?.fixedColor && !isFxResolved(signalHex, fixedColorDefault); @@ signalIsDefault = !zoneOverrides?.fixedColor; @@ G04
MB14-floors-user-track @@ src/visual.ts @@ const trackColor = (!this.isHighContrast && !barOverrides?.trackColor @@ const trackColor = (!this.isHighContrast @@ G04
MB15-adjusts-user-flare @@ src/visual.ts @@ if (this.lastUpdateOptions?.dataViews?.[0]?.metadata?.objects?.codexTheme?.neonColor) return flareHex; @@ if (false) return flareHex; @@ G04
MB16-mark-floor-with-fill-on @@ src/visual.ts @@ if (!this.fillOff) return hex; @@ if (false) return hex; @@ IDENTITY
MB17-chrome-floor-with-fill-on @@ src/visual.ts @@ if (!this.fillOff) return null; @@ if (false) return null; @@ IDENTITY
EOF
)

run_target() {  # $1 = comma list of case ids, or IDENTITY -> exit code
  if [ "$1" = "IDENTITY" ]; then
    python3 "$HERE/fxbg_identity.py" --jobs "${PBC_JOBS:-6}" > "$PBC_OUT/fxbg-mut-case.log" 2>&1
  else
    python3 "$HERE/fxbg_cases.py" --only "$1" --jobs "${PBC_JOBS:-6}" > "$PBC_OUT/fxbg-mut-case.log" 2>&1
  fi
  return $?
}

mutate() {  # file anchor replacement
  local n; n=$(python3 -c 'import sys; print(open(sys.argv[1]).read().count(sys.argv[2]))' "$1" "$2")
  if [ "$n" != "1" ]; then echo "  anchor matched $n times in $1 (need exactly 1): $2"; return 1; fi
  python3 - "$1" "$2" "$3" <<'PY'
import sys
p, a, r = sys.argv[1:4]
s = open(p).read()
assert s.count(a) == 1
open(p, 'w').write(s.replace(a, r))
PY
  echo "  anchor matched exactly once in $1"
}

# SYNTAX probe: a TypeScript-only syntax error must fail the build (scored HARNESS ERROR, never caught/passed).
echo "SYNTAX probe: 'preferred: ): string' in Visual.inkOn"
if mutate "$V" 'private inkOn(surface: string, preferred: string): string {' 'private inkOn(surface: string, preferred: ): string {'; then
  if node "$HERE/build.cjs" > "$PBC_OUT/build.log" 2>&1; then
    git checkout -- "$V"; echo "SYNTAX probe: BUILT (the build cannot see a TypeScript-only syntax error)"; echo "FXBG_MUTATIONS_EXIT 2"; exit 2
  fi
  git checkout -- "$V"
  echo "SYNTAX probe: $(grep -m1 'TypeScript syntax errors' "$PBC_OUT/build.log") -> scored HARNESS ERROR (required)"
else
  echo "SYNTAX probe: NOT INJECTED"; echo "FXBG_MUTATIONS_EXIT 2"; exit 2
fi
[ -z "$(git status --porcelain -- src)" ] || { echo "SYNTAX probe: tree not clean after revert"; exit 2; }

# Pre-flight: the unmutated build and every target must pass.
node "$HERE/build.cjs" > "$PBC_OUT/build.log" 2>&1 || { cat "$PBC_OUT/build.log"; echo "FXBG_MUTATIONS: base build failed"; echo "FXBG_MUTATIONS_EXIT 2"; exit 2; }
if [ -n "${PBC_MUT_ONLY:-}" ]; then
  MUTATIONS=$(echo "$MUTATIONS" | awk -F$'\x1f' -v only=",$PBC_MUT_ONLY," '{ split($1, a, "-"); if (index(only, "," a[1] ",")) print }')
  [ -n "$MUTATIONS" ] || { echo "FXBG_MUTATIONS: PBC_MUT_ONLY matched nothing"; echo "FXBG_MUTATIONS_EXIT 2"; exit 2; }
  echo "SUBSET: $PBC_MUT_ONLY"
fi
cases=$(echo "$MUTATIONS" | awk -F$'\x1f' '{print $NF}' | grep -v '^IDENTITY$' | sort -u | paste -sd, -)
if [ -n "$cases" ]; then
  run_target "$cases"; rc=$?
  if [ $rc -ne 0 ]; then tail -20 "$PBC_OUT/fxbg-mut-case.log"; echo "FXBG_MUTATIONS: target cases do not pass on the unmutated build (exit $rc)"; echo "FXBG_MUTATIONS_EXIT 2"; exit 2; fi
  echo "BASE: target cases $cases pass on the unmutated build"
fi
if echo "$MUTATIONS" | awk -F$'\x1f' '{print $NF}' | grep -q '^IDENTITY$'; then
  run_target IDENTITY; rc=$?
  if [ $rc -ne 0 ]; then tail -8 "$PBC_OUT/fxbg-mut-case.log"; echo "FXBG_MUTATIONS: identity does not pass on the unmutated build (exit $rc)"; echo "FXBG_MUTATIONS_EXIT 2"; exit 2; fi
  echo "BASE: $(tail -1 "$PBC_OUT/fxbg-mut-case.log" | cut -c1-90)"
fi

while IFS=$'\x1f' read -r name file anchor replacement target; do
  [ -n "$name" ] || continue
  # A malformed row (wrong field count) must never pass as a mutation.
  if [ -z "$target" ] || [ -z "$replacement" ] || [[ "$target" == *" "* ]] || [ "$anchor" = "$replacement" ]; then
    echo "MUTATION $name: MALFORMED ROW"; fail=1; continue
  fi
  total=$((total + 1))
  echo "MUTATION $name -> $target"
  if ! mutate "$file" "$anchor" "$replacement"; then echo "MUTATION $name: NOT INJECTED"; fail=1; continue; fi
  if ! node "$HERE/build.cjs" > "$PBC_OUT/build.log" 2>&1; then
    git checkout -- "$file"
    tail -5 "$PBC_OUT/build.log"
    echo "MUTATION $name: BUILD FAILED (harness error, not caught)"; harness=$((harness + 1)); continue
  fi
  run_target "$target"; rc=$?
  git checkout -- "$file"
  [ -z "$(git status --porcelain -- src)" ] || { echo "MUTATION $name: tree not clean after revert"; fail=1; }
  case $rc in
    1) caught=$((caught + 1)); echo "MUTATION $name: CAUGHT by $target"
       grep -m 2 -E '^    |DIFFERS|FXBG_IDENTITY ' "$PBC_OUT/fxbg-mut-case.log" | cut -c1-200 | sed 's/^/      /' ;;
    0) echo "MUTATION $name: NOT CAUGHT ($target still passes)"; fail=1 ;;
    *) echo "MUTATION $name: HARNESS ERROR in $target (exit $rc), not caught"; tail -3 "$PBC_OUT/fxbg-mut-case.log"; harness=$((harness + 1)) ;;
  esac
done <<< "$MUTATIONS"

# Leave the bundle built from the restored source (the last mutation's build would otherwise remain in $PBC_OUT).
node "$HERE/build.cjs" > "$PBC_OUT/build.log" 2>&1 || { echo "final rebuild failed"; harness=$((harness + 1)); }

[ -z "$(git status --porcelain -- src)" ] && echo "tree clean after mutations" || { echo "TREE DIRTY"; fail=1; }
echo "FXBG_MUTATIONS: $caught/$total mutations caught by their named target; harness errors $harness (syntax probe excluded: it is required to be one)"
code=$fail
[ $harness -ne 0 ] && code=2
echo "FXBG_MUTATIONS_EXIT $code"
exit $code
