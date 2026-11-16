#!/usr/bin/env bash
# Can the baseline fail? One formatting-object POSITIVE control plus one-line source mutations to legacy
# code; each must make the control report a NON-zero difference count. Each source file is restored with
# `git checkout -- <file>` and the tree must be clean afterwards.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
cd "$REPO"
[ -z "$(git status --porcelain -- src)" ] || { echo "REFUSE: src is not clean"; exit 2; }
F=src/visual.ts
fail=0
count_changed() {  # $1 = control output, $2 = variant
  local same total
  same=$(echo "$1" | sed -n "s/^CONTROL $2: \([0-9]*\)\/\([0-9]*\) identical.*/\1/p")
  total=$(echo "$1" | sed -n "s/^CONTROL $2: \([0-9]*\)\/\([0-9]*\) identical.*/\2/p")
  echo $(( total - same )) "$total"
}
# P0: formatting-object positive control (barSettings.barHeight 12 -> 13), no source change
out=$(bash "$HERE/control.sh" positive); rc=$?
read changed total <<< "$(count_changed "$out" positive)"
echo "POSITIVE barHeight=13: $changed/$total cases changed (control exit $rc)"
[ "$changed" -gt 0 ] || { echo "POSITIVE: BASELINE CANNOT SEE A FORMATTING-OBJECT CHANGE"; fail=1; }
run_mutation() {
  local name="$1" anchor="$2" replacement="$3"
  local n; n=$(grep -cF -- "$anchor" "$F")
  if [ "$n" != "1" ]; then echo "$name: anchor matched $n times (need exactly 1)"; fail=1; return; fi
  python3 - "$F" "$anchor" "$replacement" <<'PY'
import sys
p, a, r = sys.argv[1:4]
s = open(p).read()
assert s.count(a) == 1
open(p, 'w').write(s.replace(a, r))
PY
  out=$(bash "$HERE/control.sh" absent); rc=$?
  git checkout -- "$F"
  read changed total <<< "$(count_changed "$out" absent)"
  echo "MUTATION $name: $changed/$total cases changed (control exit $rc)"
  if [ "$changed" -eq 0 ]; then echo "MUTATION $name: BASELINE CANNOT SEE THIS CHANGE"; fail=1; fi
  [ -z "$(git status --porcelain -- src)" ] || { echo "MUTATION $name: tree not clean after revert"; fail=1; }
}
run_mutation M1-geometry 'track.style.height = `${barHeight}px`;' 'track.style.height = `${barHeight + 0.5}px`;'
run_mutation M2-text 'cap.textContent = "% OF TARGET";' 'cap.textContent = "% of target";'
run_mutation M3-empty-state 'iconEl.textContent = "☰";' 'iconEl.textContent = "≡";'
# leave the bundle matching the (restored) source
node "$HERE/build.cjs" >/dev/null 2>&1
[ -z "$(git status --porcelain -- src)" ] && echo "tree clean after mutations" || { echo "TREE DIRTY"; fail=1; }
exit $fail
