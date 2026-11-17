#!/usr/bin/env bash
# Can the named Content padding cases fail? Each mutation is a one-line deliberate defect in the padding
# source; the named cases that guard it must FAIL while it is in place. Every file is restored with
# `git checkout -- <file>` and the tree must be clean afterwards. Prints
# "MUTATION <name>: <headline> -> failed [cases] (exit N)" or a finding.
#   bash tests/padding_mutations.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
cd "$REPO"
export PBC_OUT="${PBC_OUT:-/tmp/pbc-padding-harness}"
[ -z "$(git status --porcelain -- src)" ] || { echo "REFUSE: src is not clean"; exit 2; }
fail=0
harness=0
caught=0
total=0
mutate() {  # name file anchor replacement cases-that-must-fail
  local name="$1" file="$2" anchor="$3" replacement="$4" cases="$5"
  total=$((total + 1))
  local n; n=$(python3 -c 'import sys; print(open(sys.argv[1]).read().count(sys.argv[2]))' "$file" "$anchor")
  if [ "$n" != "1" ]; then echo "MUTATION $name: anchor matched $n times (need exactly 1)"; fail=1; return; fi
  python3 - "$file" "$anchor" "$replacement" <<'PY'
import sys
p, a, r = sys.argv[1:4]
s = open(p).read()
assert s.count(a) == 1
open(p, 'w').write(s.replace(a, r))
PY
  if ! node "$HERE/build.cjs" > "$PBC_OUT/pad-mutation-build.log" 2>&1; then
    # a mutant that does not build is a harness error, never "caught" (the cases would read the previous bundle)
    git checkout -- "$file"
    tail -3 "$PBC_OUT/pad-mutation-build.log"
    echo "MUTATION $name: BUILD FAILED (harness error, not caught)"; fail=1; harness=$((harness + 1)); return
  fi
  out=$(python3 "$HERE/padding_tests.py" --only "$cases" 2>&1); rc=$?
  git checkout -- "$file"
  failed=$(echo "$out" | sed -n 's/^FAIL \(P[0-9]*\) .*/\1/p' | paste -sd, -)
  echo "MUTATION $name: $(echo "$out" | tail -1) -> failed [${failed}] (exit $rc)"
  for c in ${cases//,/ }; do
    echo "$out" | grep -q "^FAIL $c " || { echo "MUTATION $name: named case $c did NOT fail"; fail=1; }
  done
  if [ "$rc" -eq 0 ]; then echo "MUTATION $name: CASES CANNOT SEE THIS DEFECT"; fail=1; else caught=$((caught + 1)); fi
  [ -z "$(git status --porcelain -- src)" ] || { echo "MUTATION $name: tree not clean after revert"; fail=1; }
}
V=src/visual.ts
P=src/padding.ts
APPLY='this.container.style.padding = `${pad.top}px ${pad.right}px ${pad.bottom}px ${pad.left}px`;'
# T2: a side lands on the wrong edge / is dropped
mutate t2-left-right-swapped $V "$APPLY" 'this.container.style.padding = `${pad.top}px ${pad.left}px ${pad.bottom}px ${pad.right}px`;' P02
mutate t2-bottom-dropped $V "$APPLY" 'this.container.style.padding = `${pad.top}px ${pad.right}px 0px ${pad.left}px`;' P02
# T3: layout arithmetic keeps today's constants, so content is sized for a box the padding no longer leaves
mutate t3-width-ignores-padding $V 'const availableWidth = Math.max(0, this.container.clientWidth - (this.pad.left + this.pad.right) - yGutter);' 'const availableWidth = Math.max(0, this.container.clientWidth - 24 - yGutter);' P09
# T4: the padding lands outside the content container (on the root, or as a margin that uncovers the root)
mutate t4-padding-on-root $V "$APPLY" 'this.target.style.padding = `${pad.top}px ${pad.right}px ${pad.bottom}px ${pad.left}px`;' P04
mutate t4-margin-not-padding $V "$APPLY" 'this.container.style.margin = `${pad.top}px ${pad.right}px ${pad.bottom}px ${pad.left}px`;' P04
# T5: the starvation rule never yields / yields below today's total
mutate t5-never-yields $P '    if (total <= allowed) return [a, b];' '    if (total <= allowed || total > 0) return [a, b];' P05
mutate t5-yields-below-today $P '    const allowed = Math.max(today, space - floor);' '    const allowed = Math.max(0, space - floor);' P05
# T6: clamping
mutate t6-no-max-clamp $P '    return Math.min(PADDING_MAX, Math.max(PADDING_MIN, n)) + 0; // + 0 folds -0 to 0' '    return Math.max(PADDING_MIN, n) + 0;' P06
mutate t6-nan-passes $P '    if (typeof value !== "number" || Number.isNaN(value)) return fallback;' '    if (typeof value !== "number") return fallback;' P06
# leave the bundle matching the (restored) source
node "$HERE/build.cjs" >/dev/null 2>&1
[ -z "$(git status --porcelain -- src)" ] && echo "tree clean after mutations" || { echo "TREE DIRTY"; fail=1; }
echo "PADDING MUTATIONS: $caught/$total caught; harness errors $harness"
exit $fail
