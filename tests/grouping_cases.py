#!/usr/bin/env python3
"""Registered class grouping-follows-pattern: the renders it touches, counted (review 3, owner decision 2026-11-20).

The legacy fixtures all format their measures with the harness default '#,0', which groups before and after the
decision, so tests/legacy_parity.py finds 0 renders the class touches there. This matrix exercises the formats the
decision changes: the head bundle vs the counter-reference (this head built with src/shared/numberFormat.ts as at
f6f61d4, scrollbars.build_ref('ref:HEAD+nf:f6f61d4')), so the formatter change is the only difference by construction.

  formats   no format string, '0', '0.0' (change: no separator any more), '#,0', '$#,0' (unchanged: must be
            DOM-identical), '#,0.0%' (now groups: separators added, allowed by the class)
  values    2024 / 3000, 999 / 1000, 1234567 / 2000000, 12.5 / 20, -3050 / 5000 (Current / Max, one card)
  layouts   list, grid, LED (quantised) x sizes 300x200, 360x520, 1024x560, light page, standards mode

Every render gets grouping.verdict(): same / text / layout / fit / added. Pass: the unchanged formats are all 'same';
the changing formats are never 'same' and never 'added'; '#,0.0%' is never 'same' (its separators are added; its
verdict is counted with the class's allowance for that pattern); every 'fit' is printed with its first differing line. Also prints the 300x200 list card's row text before and after.

  python3 tests/grouping_cases.py        needs node tests/build.cjs first
Prints both bundle paths and sha256s and "GROUPING CASES: ..." and exits 1 on any failure.
"""
import hashlib
import itertools
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grouping  # noqa: E402
import render  # noqa: E402
import scrollbars  # noqa: E402
import theme_cases  # noqa: E402

COUNTER = 'ref:HEAD+nf:f6f61d4'
ROWS = [{'category': 'North', 'current': 2024, 'max': 3000}, {'category': 'South', 'current': 999, 'max': 1000},
        {'category': 'East', 'current': 1234567, 'max': 2000000}, {'category': 'West', 'current': 12.5, 'max': 20},
        {'category': 'Central', 'current': -3050, 'max': 5000}]
FORMATS = {'none': None, '0': '0', '0.0': '0.0', '#,0': '#,0', '$#,0': '$#,0', '#,0.0%': '#,0.0%'}
CHANGING, UNCHANGED, PCT = ('none', '0', '0.0'), ('#,0', '$#,0'), ('#,0.0%',)
LAYOUTS = {'list': {}, 'grid': {'barSettings': {'layout': 'grid'}}, 'LED': {'barSettings': {'quantisedMode': True}}}
SIZES = [(300, 200), (360, 520), (1024, 560)]
ROW_TEXT = """() => Array.from(document.querySelectorAll('.progress-row')).slice(0, 3).map(r => r.innerText.replace(/\\s+/g, ' ').trim())"""


def main():
    head = render.OUT_ROOT / 'bundle' / 'visual.js'
    counter = scrollbars.build_ref(COUNTER)
    for k, b in (('head', head), ('counter-reference ' + COUNTER, counter)):
        print(f'BUNDLE {k} {b} sha256 {hashlib.sha256(Path(b).read_bytes()).hexdigest()[:16]}')
    counts = {f: {} for f in FORMATS}
    fails, fits, sample = [], [], {}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                    ignore_default_args=['--hide-scrollbars'])
        H, R = theme_cases.Renderer(browser, head), theme_cases.Renderer(browser, counter)
        for (fname, fmt), (lay, lobj), (w, h) in itertools.product(FORMATS.items(), LAYOUTS.items(), SIZES):
            cfg = theme_cases.config(ROWS, dict(lobj), w=w, h=h)
            cfg['formats'] = {'current': fmt, 'max': fmt}
            hd, rd = H(cfg), R(cfg)
            if not hd or not rd:
                fails.append(f'{fname}/{lay}/{w}x{h}: no card')
                continue
            hd['dom'] = grouping.with_raw_text_attrs(hd['dom'], H.page.evaluate(grouping.TEXT_ATTRS_JS))
            rd['dom'] = grouping.with_raw_text_attrs(rd['dom'], R.page.evaluate(grouping.TEXT_ATTRS_JS))
            v = grouping.verdict(hd['dom'], rd['dom'], pct_grouping_pattern=fname in PCT)
            counts[fname][v] = counts[fname].get(v, 0) + 1
            name = f'{fname}/{lay}/{w}x{h}'
            if v == 'fit':
                fits.append(f'{name}: {grouping.first_difference(hd["dom"], rd["dom"])}')
            if fname in UNCHANGED and v != 'same':
                fails.append(f'{name}: {v}, want same (the pattern groups before and after)')
            if fname in CHANGING and v in ('same', 'added'):
                fails.append(f'{name}: {v}, want the separators gone')
            if fname in PCT and v == 'same':
                fails.append(f'{name}: same, want separators added (the pattern has a grouping comma)')
            if (lay, w, h) == ('list', 300, 200) and fname in ('0', 'none'):
                H(cfg)
                after = H.page.evaluate(ROW_TEXT)
                R(cfg)
                before = R.page.evaluate(ROW_TEXT)
                sample[fname] = (before, after)
        errors = H.errors + R.errors
        browser.close()
    for f in FORMATS:
        print(f'GROUPING format {f!r}: ' + ', '.join(f'{k} {n}' for k, n in sorted(counts[f].items())))
    for f, (before, after) in sample.items():
        print(f'GROUPING 300x200 list, format {f!r}: before {before} | after {after}')
    for line in fits:
        print('  FIT', line)
    for line in fails[:40]:
        print('  FAIL', line)
    changed = sum(n for f in CHANGING for k, n in counts[f].items() if k != 'same')
    total = sum(sum(c.values()) for c in counts.values())
    print(f'GROUPING CASES: {total} renders; formats that change: {changed} renders differ '
          f'(text {sum(counts[f].get("text", 0) for f in CHANGING)}, layout {sum(counts[f].get("layout", 0) for f in CHANGING)}, '
          f'fit {sum(counts[f].get("fit", 0) for f in CHANGING)}); #,0.0% added {counts["#,0.0%"].get("added", 0)}; '
          f'unchanged formats same {sum(counts[f].get("same", 0) for f in UNCHANGED)}/{sum(sum(counts[f].values()) for f in UNCHANGED)}; '
          f'{len(fails)} failing; {len(errors)} page errors')
    sys.exit(1 if fails or errors else 0)


if __name__ == '__main__':
    main()
