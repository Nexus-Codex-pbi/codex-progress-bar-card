#!/usr/bin/env bash
# THE CONTROL. Rebuild from the current source, render the legacy cases (tests/fixtures.json x light/dark
# x narrow/wide + high contrast wide) once per variant and diff each against tests/baselines (DOM, and PNG
# when manifest.json says the PNGs are control).
#   absent   no contentPadding object (every saved report from before Content padding)
#   default  contentPadding written explicitly at today's spacing 8/12/8/12 (must render as absent)
#   fxdefaults  codexTheme.keepReportColours false and background.show true written explicitly (must render as absent)
#   fxbogus  keepReportColours "true" (a string) and background.show 0: not booleans, so today's behaviour
#   segment  no objects added; the host sends dataView.metadata.segment (the more-data marker)
# Desktop round 2 item 6 (owner decision 2026-11-19): the Value Unit default is no unit. Every variant here runs with
# PBC_IMPLICIT_KG=1 (a report that saved no unit saves "kg", what main drew by default; see tests/host.js), so the
# baselines stay control. The no-unit default itself is held by tests/legacy_parity.py (head vs main with only its
# default changed) and tests/unit_cases.py.
#   positive barSettings.barHeight = 13   (POSITIVE CONTROL: must DIFFER, proves the diff can see a
#            formatting-object change; used by tests/mutation_check.sh, never part of the default run)
# Prints "CONTROL <variant>: N/M identical" and, on the default run, "PANE: N/M ..." (tests/pane_check.py:
# the formatting model vs main's). Exits 1 on any difference.
# Usage: bash tests/control.sh [variant ...]   (default: absent default fxdefaults fxbogus segment)
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PBC_OUT="${PBC_OUT:-/tmp/pbc-padding-harness}"
mkdir -p "$PBC_OUT"
VARIANTS=("$@"); [ ${#VARIANTS[@]} -eq 0 ] && VARIANTS=(absent default fxdefaults fxbogus segment)
node "$HERE/build.cjs" > "$PBC_OUT/build.log" 2>&1 || { cat "$PBC_OUT/build.log"; echo "CONTROL: build failed"; exit 2; }
echo "CONTROL source: $(git -C "$HERE/.." rev-parse --short HEAD) worktree-dirty-src=$( [ -n "$(git -C "$HERE/.." status --porcelain -- src capabilities.json style)" ] && echo yes || echo no)"
status=0
for v in "${VARIANTS[@]}"; do
  extra='{}'
  case "$v" in
    absent)   overlay='{}' ;;
    default)  overlay='{"contentPadding":{"top":8,"right":12,"bottom":8,"left":12}}' ;;
    fxdefaults) overlay='{"codexTheme":{"keepReportColours":false},"background":{"show":true}}' ;;
    fxbogus)  overlay='{"codexTheme":{"keepReportColours":"true"},"background":{"show":0}}' ;;
    segment)  overlay='{}'; extra='{"segment":true}' ;;
    positive) overlay='{"barSettings":{"barHeight":13}}' ;;
    *) echo "unknown variant $v"; exit 2 ;;
  esac
  rm -rf "$PBC_OUT/control-$v"
  PBC_IMPLICIT_KG=1 python3 "$HERE/render.py" --out "$PBC_OUT/control-$v" --overlay "$overlay" --extra "$extra" > "$PBC_OUT/control-$v.log" 2>&1
  python3 - "$HERE/baselines" "$PBC_OUT/control-$v" "$v" <<'PY' || status=1
import json, sys
from pathlib import Path
base, run, variant = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
manifest = json.loads((base / 'manifest.json').read_text())
png_control = manifest.get('pngsAreControl', False)
names = sorted(p.stem for p in (base / 'dom').glob('*.txt'))
results = {r['case']: r for r in json.loads((run / 'results.json').read_text())}
identical, different, findings = 0, [], []
for n in names:
    a = (base / 'dom' / f'{n}.txt')
    b = (run / 'dom' / f'{n}.txt')
    ok = b.exists() and a.read_bytes() == b.read_bytes()
    if ok and png_control:
        pa, pb = base / 'png' / f'{n}.png', run / 'png' / f'{n}.png'
        ok = pb.exists() and pa.read_bytes() == pb.read_bytes()
    r = results.get(n, {})
    if r.get('exception') or r.get('pageErrors') or r.get('renderingFailed'):
        findings.append(n)
    if ok: identical += 1
    else: different.append(n)
# Desktop round 1: cases registered in tests/registered_deltas.json may differ (never under the positive
# control, which must differ everywhere); a registered case that no longer differs is stale and fails.
registered = {} if variant == 'positive' else json.loads((base.parent / 'registered_deltas.json').read_text())['cases']
reg = [n for n in different if n in registered]
different = [n for n in different if n not in registered]
stale = [n for n in registered if n in names and n not in reg and variant in registered[n].get('variants', [variant])]
print(f'CONTROL {variant}: {identical}/{len(names)} identical, {len(reg)} registered deltas, {len(stale)} stale (png compared: {png_control}; render findings: {len(findings)})')
for n in different: print('  DIFFERS', n)
for n in reg: print('  REGISTERED', n, '::', registered[n]['reason'])
for n in stale: print('  STALE', n)
for n in findings: print('  FINDING', n)
sys.exit(0 if not different and not findings and not stale else 1)
PY
done
# Format pane vs main (default run only; the positive control is about rendering)
if [ "$#" -eq 0 ]; then python3 "$HERE/pane_check.py" || status=1; fi
exit $status
