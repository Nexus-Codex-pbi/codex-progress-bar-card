#!/usr/bin/env python3
"""Review 2 finding 8 (owner rule: a larger card never shows less): list-axis tick labels never fall as the card widens.

Sweep: width 200..700 px in 5 px steps x height 150/300/420 x 1/4/12/60 rows x quirks/standards page, list layout,
light report, the legacy matrix's Depot rows, Chromium with real scrollbars. The count is the visible axis tick
labels (0, 20, ... 120) laid out after update() and its fit, whether or not scrolled into view. A failure is a width whose count is below the count at any
narrower width of the same height, row count and page (running maximum, stricter than step to step).

  python3 tests/axis_ticks.py [--bundle head|main|ref:<commit>] [--compare main]
Prints the bundle path and sha256, "AXIS TICKS <bundle>: F failing of N" and, with --compare, every size where the
two bundles' counts differ, which must all be sizes where the compared bundle loses ticks (and the bundle under test
shows more). Exits 1 when the bundle under test has a failure or a difference falls outside those sizes.
"""
import argparse
import hashlib
import itertools
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import scrollbars  # noqa: E402

HERE = Path(__file__).resolve().parent
PAGES = {'quirks': '<html><head></head><body style="margin:0"></body></html>',
         'standards': '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0"></body></html>'}
WIDTHS = list(range(200, 701, 5))
HEIGHTS = (150, 300, 420)
ROWS = (1, 4, 12, 60)
# rendered tick labels (laid out, non-zero box), wherever the card's scroll position leaves them: main scrolls the
# whole card, so its axis is often below the fold while still drawn; scroll position is not what this rule measures
TICKS = """() => { const c = document.querySelector('.progress-bar-card-container'); if (!c) return -1;
  const labels = new Set(['0','20','40','60','80','100','120']);
  let n = 0;
  for (const s of c.querySelectorAll('span')) {
    if (!labels.has(s.textContent) || s.children.length) continue;
    const r = s.getBoundingClientRect(); if (!r.width || !r.height) continue;
    n++; }
  return n; }"""


def rows(n):
    return [{'category': f'Depot {i + 1:02}', 'current': (i * 23 + 47) % 141, 'max': 100,
             'label': ('Evening service' if i % 3 == 1 else '')} for i in range(n)]


def sweep(browser, bundle):
    out = {}
    for mode in PAGES:
        page = browser.new_page(reduced_motion='reduce', viewport={'width': 720, 'height': 440}, device_scale_factor=1)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.set_content(PAGES[mode])
        page.add_script_tag(path=str(bundle))
        page.add_script_tag(path=str(HERE / 'host.js'))
        for h, n in itertools.product(HEIGHTS, ROWS):
            page.evaluate("""async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c);
                             await PBC.settle(); }""", dict(width=WIDTHS[0], height=h, rows=rows(n), objects={}, strings=render.strings(),
                                                            **render.THEMES['light']))
            for w in WIDTHS:
                page.evaluate("""async s => { PBC.updateVisual('host', s); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }""",
                              {'width': w, 'height': h})
                out[(mode, h, n, w)] = page.evaluate(TICKS)
        if errors:
            raise SystemExit(f'page errors {mode}: {errors[:3]}')
        page.close()
    return out


def failures(res):
    bad = []
    for mode, h, n in itertools.product(PAGES, HEIGHTS, ROWS):
        best, at = -1, None
        for w in WIDTHS:
            t = res[(mode, h, n, w)]
            if t < best:
                bad.append((mode, h, n, w, t, best, at))
            if t > best:
                best, at = t, w
    return bad


def bundle_for(kind):
    return render.OUT_ROOT / 'bundle' / 'visual.js' if kind == 'head' else scrollbars.build_ref(kind)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default='head')
    ap.add_argument('--compare', default='')
    args = ap.parse_args()
    kinds = [args.bundle] + ([args.compare] if args.compare else [])
    res = {}
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for k in kinds:
            b = bundle_for(k)
            print(f'BUNDLE {k} {b} sha256 {hashlib.sha256(b.read_bytes()).hexdigest()}')
            res[k] = sweep(browser, b)
        browser.close()
    total = len(PAGES) * len(HEIGHTS) * len(ROWS) * len(WIDTHS)
    for k in kinds:
        bad = failures(res[k])
        print(f'AXIS TICKS {k}: {len(bad)} failing of {total} (widths whose tick count is below a narrower width\'s)')
        for mode, h, n, w, t, best, at in bad[:12]:
            print(f'   {k} {mode} h{h} rows{n} w{w}: {t} ticks < {best} at w{at}')
    if args.compare:
        a, b = res[args.bundle], res[args.compare]
        diff = sorted(key for key in a if a[key] != b[key])
        print(f'AXIS TICKS {args.bundle} vs {args.compare}: counts differ at {len(diff)} of {total} sizes')
        by = {}
        for mode, h, n, w in diff:
            by.setdefault((mode, h, n), []).append((w, b[(mode, h, n, w)], a[(mode, h, n, w)]))
        for key, ws in sorted(by.items()):
            print(f'   {key}: w{ws[0][0]}..w{ws[-1][0]} ({len(ws)} widths) {args.compare} {sorted(set(x[1] for x in ws))} -> {args.bundle} {sorted(set(x[2] for x in ws))}')
        # registered narrowly (class review2-axis-ticks-kept): a size may differ from the reference only where the
        # reference itself loses ticks against a narrower width, and only by showing more
        lost = {(m, h, n, w) for m, h, n, w, *_ in failures(b)}
        outside = [k for k in diff if k not in lost or a[k] < b[k]]
        print(f'AXIS TICKS {args.bundle} vs {args.compare}: {len(diff) - len(outside)} of {len(diff)} differing sizes are ones where '
              f'{args.compare} loses ticks and {args.bundle} shows more; {len(outside)} outside that')
        for k in outside[:12]:
            print('   OUTSIDE', k, b[k], '->', a[k])
        if outside:
            sys.exit(1)
    sys.exit(1 if failures(res[args.bundle]) else 0)


if __name__ == '__main__':
    main()
