#!/usr/bin/env bash
# Desktop round 1 mutants (items 0-4). Each is a one-line deliberate defect; the named check must FAIL with
# the named rule while it is in place. Harness errors are counted apart and never read as "caught":
#   a dead anchor (matches != 1), a mutant that does not type-check (tsc) or build, a check that crashes
#   (a Python traceback anywhere in its output, before or after its verdict line), or a filter matching nothing.
# Every file is restored with `git checkout -- <file>`; the tree must be clean afterwards. Prints
# "MUTATION <name>: <verdict line> -> CAUGHT|SURVIVED|HARNESS ERROR" and the totals.
#   bash tests/desktop1_mutations.sh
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
  local verdict; verdict=$(echo "$out" | grep -E '^(SCROLLBARS|PCT CONTRAST|ajv|added objects|schema)' | head -2 | paste -sd' ' - | cut -c1-200)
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
mutate i1-no-fit $V 'this.fitProgress(rowsWrap, gridlines, [captionEl, axisEl, headerEl]);' 'void rowsWrap;' 'S3 "Standby Node' $SB standards/grid/588x617/pad8/title-on
# item 2: the registered scroller
mutate i2-height-not-whole $V 'rowsWrap.style.height = `${h}px`;
            if (whole()) break;' 'rowsWrap.style.height = `${avail}px`;
            break;' 'S2 at scrollTop' $SB standards/tall-list/400x300/pad8/title-on,standards/grid/400x300/pad8/title-on
mutate i2-fractional-rows $V 'r.style.height = `${h}px`;' 'void h;' 'S2 at scrollTop' $SB standards/sample-list/200x150,standards/tall-list/200x150
mutate i2-strip-over-bracket $V '        keepClear();
' '' 'S2 scrollbar overlaps' $SB standards/tall-list/300x200/pad0,standards/grid/300x200/pad0
mutate i2-short-gridlines $V 'gridlines.style.height = `${rowsWrap.scrollHeight}px`;' 'void 0;' 'S2 overlay' $SB standards/tall-list/588x617/pad8/title-on
mutate i2-scroller-always-paints-track $V 'rowsWrap.style.overflowY = "auto";
        rowsWrap.style.height' 'rowsWrap.style.overflowY = "scroll";
        rowsWrap.style.height' 'S2 scroller uses overflow:scroll' $SB standards/tall-list/400x300/pad8/title-on
mutate i2-no-scale-below-min $V '        if (avail < lines[0].bottom) {
            const needed' '        if (avail < -1e9) {
            const needed' 'S1 |S2 |S3 ' $SB standards/sample-list/20x20,standards/grid/90x60
mutate i2-shed-title-no-aria $V '                c.setAttribute("aria-label", title.textContent || "");' '                void title;' 'S4 title shed' $SB standards/sample-list/120x80/pad8/title-on,standards/grid/120x80/pad8/title-on
mutate i2-title-breaks-mid-word $V 'if (!tooWide) title.style.overflowWrap = "anywhere";' 'title.style.overflowWrap = "anywhere";' 'S4 title word' $SB standards/title-long/120x80,standards/title-long/160x100
mutate i2-title-no-tooltip $V 'title.title = title.textContent || "";' 'void 0;' 'S4 shortened title lost' $SB standards/title-long/120x80,standards/title-long/160x100
# item 4: percentage labels reach 4.5:1
mutate i4-dim-percentage $V '            pv.style.color = pctColor;' '            pv.style.color = "#9a9a9a";' 'PCT CONTRAST .* [1-9][0-9]* under' python3 "$HERE/pct_contrast.py"
node "$HERE/build.cjs" >/dev/null 2>&1
[ -z "$(git status --porcelain -- src capabilities.json style)" ] && echo "tree clean after mutations" || { echo "TREE DIRTY"; harness=$((harness + 1)); }
echo "DESKTOP1 MUTATIONS: $caught/$total caught; $survived survived; harness errors $harness"
[ "$caught" -eq "$total" ] && [ "$harness" -eq 0 ]
