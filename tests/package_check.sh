#!/usr/bin/env bash
# Package check in SCRATCH COPIES only (never `pbiviz package` in the working tree):
#   1. record the working-tree dist/ sha256 of the shipped 1.0.0.16 package
#   2. git archive HEAD -> $PBC_OUT/pkg/head, git archive main -> $PBC_OUT/pkg/main (node_modules symlinked)
#   3. pbiviz package in each copy; unzip the HEAD package and grep it:
#      contentPadding + keepReportColours/show present, the licence calls (getAvailableServicePlans,
#      notifyLicenseRequired) present, the Desktop-round-1 list scroller present; displayMode, abcSettings,
#      pbc-abc, harness sentinel and test files absent
#   4. print both package sizes; re-check the working-tree dist sha256 and a clean tracked tree
# Exit 1 on any failed assertion. If a run is interrupted, do not kill pbiviz: `pgrep -f pbiviz`, wait,
# then compare the dist sha256 with the value printed in step 1.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
export PBC_OUT="${PBC_OUT:-/tmp/pbc-padding-harness}"
cd "$REPO"
SHIPPED=$(ls dist/*1.0.0.16.pbiviz 2>/dev/null | head -1)
fail=0
say() { echo "PACKAGE_CHECK $*"; }
bad() { echo "PACKAGE_CHECK FAIL $*"; fail=1; }

[ -n "$SHIPPED" ] || { bad "no dist/*1.0.0.16.pbiviz in the working tree"; exit 1; }
BEFORE=$(sha256sum "$SHIPPED" | cut -d' ' -f1)
say "working-tree $(basename "$SHIPPED") sha256 before: $BEFORE"

PKG="$PBC_OUT/pkg"
rm -rf "$PKG" && mkdir -p "$PKG"
build_copy() {  # name ref
  local dir="$PKG/$1"
  mkdir -p "$dir"
  git archive "$2" | tar -x -C "$dir"
  ln -s "$REPO/node_modules" "$dir/node_modules"
  ( cd "$dir" && pbiviz package > "$PKG/$1-package.log" 2>&1 )
  local rc=$?
  say "$1 ($2 $(git rev-parse --short "$2")): pbiviz package exit $rc"
  tail -3 "$PKG/$1-package.log" | sed "s/^/PACKAGE_CHECK   $1 log: /"
  [ $rc -eq 0 ] || bad "$1 package failed"
}
build_copy head HEAD
build_copy main main

HEAD_FILE=$(ls "$PKG"/head/dist/*.pbiviz 2>/dev/null | head -1)
MAIN_FILE=$(ls "$PKG"/main/dist/*.pbiviz 2>/dev/null | head -1)
if [ -n "$HEAD_FILE" ]; then
  mkdir -p "$PKG/unzipped"
  python3 - "$HEAD_FILE" "$PKG/unzipped" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
for i in z.infolist():
    print('PACKAGE_CHECK   entry:', i.filename, i.file_size)
z.extractall(sys.argv[2])
PY
  RES=$(ls "$PKG"/unzipped/resources/*.pbiviz.json 2>/dev/null | head -1)
  [ -n "$RES" ] || bad "no resources/*.pbiviz.json in the package"
  for must in '"contentPadding"' 'ContentPadding_Card' 'ContentPadding_Top' 'ContentPadding_Left' '"keepReportColours"' '"show"' getAvailableServicePlans notifyLicenseRequired data-pbc-scroller; do
    n=$(grep -o -- "$must" "$RES" | wc -l); [ "$n" -ge 1 ] && say "present: $must ($n occurrences)" || bad "missing from package: $must"
  done
  for mustnot in displayMode abcSettings pbc-abc Abc_ renderAbc PBC_HARNESS_SENTINEL_4e7a padding_tests fxbg_cases scrollbars.py pbcSerialize fixtures.json pct_contrast legacy_parity; do
    n=$(grep -rlF -- "$mustnot" "$PKG/unzipped" | wc -l)
    [ "$n" -eq 0 ] && say "absent: $mustnot (files containing it: 0)" || bad "found in package: $mustnot ($n files)"
  done
  # content.css (fxbg round): a sibling visual's package shipped with NO stylesheet while its harness injected one.
  # Assert the packaged css is non-empty, carries every class selector in style/visual.less, and carries the
  # rules the fxbg code paints against: the grid panel (#faf9f6 fill, 1px #eee9dc edge that the fill-off chrome
  # floor holds at 1.3:1) and the container/track/fill selectors the inline colours land on. This round adds
  # no stylesheet selectors (all its colours are inline), so these are the selectors its behaviour depends on.
  python3 - "$RES" "$REPO/style/visual.less" <<'PY' || bad "content.css assertions failed"
import json, re, sys
css = json.load(open(sys.argv[1]))['content'].get('css') or ''
less = open(sys.argv[2]).read()
ok = True
def check(cond, text):
    global ok
    print(f'PACKAGE_CHECK {"" if cond else "FAIL "}content.css {text}')
    ok = ok and cond
check(len(css.strip()) > 0, f'non-empty: {len(css)} chars')
sels = sorted(set(re.findall(r'\.[a-z][a-z0-9_-]+', less)))
missing = [s for s in sels if s not in css]
check(not missing, f'holds all {len(sels)} class selectors of style/visual.less; missing {missing}')
grid = re.search(r'\.layout-grid \.progress-row \{([^}]*)\}', css)
check(bool(grid) and '#faf9f6' in grid.group(1) and '1px solid #eee9dc' in grid.group(1),
      'grid panel rule .layout-grid .progress-row has background #faf9f6 and border 1px solid #eee9dc')
for s in ('.progress-bar-card-container {', '.progress-track', '.progress-fill', '.ptick', '.codex-card-signature'):
    check(s in css, f'holds {s}')
sys.exit(0 if ok else 1)
PY
  HEAD_BYTES=$(stat -c %s "$HEAD_FILE")
else
  bad "no HEAD package to inspect"; HEAD_BYTES=0
fi
MAIN_BYTES=$( [ -n "$MAIN_FILE" ] && stat -c %s "$MAIN_FILE" || echo 0)
say "package bytes: HEAD=$HEAD_BYTES main=$MAIN_BYTES difference=$((HEAD_BYTES - MAIN_BYTES))"
[ "$MAIN_BYTES" -gt 0 ] || bad "main scratch copy produced no package"

AFTER=$(sha256sum "$SHIPPED" | cut -d' ' -f1)
say "working-tree $(basename "$SHIPPED") sha256 after:  $AFTER"
[ "$AFTER" = "$BEFORE" ] || bad "working-tree dist changed"
[ -z "$(git status --porcelain --untracked-files=no)" ] && say "git tracked files clean" || { bad "git tracked files changed"; git status --short; }
rm -f "$PKG/head/node_modules" "$PKG/main/node_modules"
[ $fail -eq 0 ] && say "ALL OK" || say "FAILED"
exit $fail
