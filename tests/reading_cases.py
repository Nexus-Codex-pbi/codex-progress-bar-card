#!/usr/bin/env python3
"""Readings that print nothing and non-finite input (review 3 round 4 follow-up, items F1 and F2).

  F1  a model format that prints nothing for the number (`#` with 0, a section of spaces, an empty quoted section)
      leaves no Value Prefix or Value Unit standing alone: an absent value side removes the whole pair, an absent
      target side leaves the value alone (with the unit the pair would have closed with), on the drawn text, the
      accessible name and the tooltip; no dangling separator. Arms: value absent / target absent / both / a section
      of spaces / the planted control (both present, which must print the full pair) x prefix set / unit set / both /
      neither x list, grid, LED list, LED grid, compact list (narrow card) x both pages.
  F2  NaN, Infinity and -Infinity in Current Value, Max Value, Sort Order, Label and Category (fix round 5) are treated
      exactly as a blank
      (the DOM equals the same card with that field null) and the strings "NaN" / "Infinity" / an infinity sign
      never reach drawn text, an accessible name or a tooltip. Planted control: a card whose category is the text
      "NaN" must be flagged by the text check (proves the check reads the surfaces).

  python3 tests/reading_cases.py [--bundle PATH] [--only F1|F2]
  F3  a numeric Label measure or category value prints through its column's model format (it printed String(value));
      one that prints nothing is blank. Control: a text label and category print as before.
Prints the bundle path and sha256, "READING F1/F2/F3" lines; exits 1 on any miss.
"""
import argparse
import hashlib
import itertools
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import scrollbars  # noqa: E402

HERE = Path(__file__).resolve().parent
PAGES = {'quirks': scrollbars.QUIRKS, 'standards': scrollbars.STANDARDS}
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.instances.host.receipts.licence; }"""
# Every row: leaf texts (elements without element children), the accessible name and the tooltip items.
READ = """() => Array.from(document.querySelectorAll('.progress-row')).map(r => {
  const leaves = Array.from(r.querySelectorAll('*')).filter(e => !e.children.length && e.textContent.trim()).map(e => e.textContent);
  r.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX: 5, clientY: 5 }));
  const tip = PBC.instances.host.receipts.tooltipShows.slice(-1)[0];
  // a value line (percentage or sub-value, both tabular figures) drawn with no text: a blank line in the value column
  const blankValueLines = Array.from(r.querySelectorAll('div')).filter(e => e.style.fontFeatureSettings && !e.children.length && !e.textContent.trim()).length;
  return { leaves, blankValueLines, aria: r.getAttribute('aria-label'), tip: (tip && tip.items || []).map(i => i[0] + '=' + i[1]) }; })"""
SURFACES = """() => { const host = document.getElementById('host') || document.body; const out = [];
  const w = document.createTreeWalker(host, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) out.push(n.textContent);
  for (const e of host.querySelectorAll('*')) for (const a of ['aria-label', 'title']) if (e.hasAttribute(a)) out.push(e.getAttribute(a));
  for (const t of PBC.instances.host.receipts.tooltipShows) for (const i of (t.items || [])) out.push(String(i[1]));
  return out; }"""
LAYOUTS = {  # name -> (objects.barSettings, width)
    'list': ({'layout': 'list', 'quantisedMode': False}, 600),
    'grid': ({'layout': 'grid', 'quantisedMode': False}, 760),
    'led-list': ({'layout': 'list', 'quantisedMode': True}, 600),
    'led-grid': ({'layout': 'grid', 'quantisedMode': True}, 760),
    'compact-list': ({'layout': 'list', 'quantisedMode': False}, 300),
}
# F1 arms: (name, current, current format, max, max format, value side prints?, target side prints?)
F1_ARMS = [
    ('value absent (# with 0)', 0, '#', 100, '#,0', False, True),
    ('target absent (empty quoted section)', 40, '#,0', 100, '"";', True, False),
    ('both absent', 0, '#', 100, '"";', False, False),
    ('value a section of spaces', 7, ' ;', 100, '#,0', False, True),
    ('control: both print', 40, '#,0', 100, '#,0', True, True),
]
PREFIX_UNIT = [('', ''), ('$', ''), ('', 'kg'), ('$', 'kg')]
NONFINITE = ['@@NaN', '@@Inf', '@@-Inf']
BAD_TEXT = ('NaN', 'Infinity', '∞')


def cfg(rows, objects, width=600, height=240, formats=None):
    c = dict(width=width, height=height, rows=rows, strings=render.strings(), objects=objects, **render.THEMES['light'])
    if formats:
        c['formats'] = formats
    return c


def f1_expect(cur, mx, prefix, unit, cur_prints, max_prints):
    tail = f' {unit}' if unit else ''
    cur_t, max_t = f'{prefix}{cur}', f'{prefix}{mx}'
    if cur_prints and max_prints:
        pair = f'{cur_t} / {max_t}{tail}'
    elif cur_prints:
        pair = f'{cur_t}{tail}'
    else:
        pair = None
    tip = ['Category=A'] + ([f'Current={cur_t}{tail}'] if cur_prints else []) + ([f'Max={max_t}{tail}'] if max_prints else [])
    return pair, tip


def f1(page, lines):
    ok = total = 0
    for (lay, (bar, width)), (prefix, unit), arm in itertools.product(LAYOUTS.items(), PREFIX_UNIT, F1_ARMS):
        name, cur, cf, mx, mf, cp, mp = arm
        objects = {'barSettings': bar, 'valueSettings': {'valuePrefix': prefix, 'valueUnit': unit}}
        page.set_viewport_size({'width': width, 'height': 240})
        page.evaluate(MOUNT, cfg([{'category': 'A', 'current': cur, 'max': mx}], objects, width, formats={'current': cf, 'max': mf}))
        rows = page.evaluate(READ)
        texts = page.evaluate(SURFACES)
        pct = f'{round(cur / mx * 100)}%'
        pair, tip = f1_expect(cur, mx, prefix, unit, cp, mp)
        r = rows[0] if rows else None
        problems = []
        if not r:
            problems.append('no row drawn')
        else:
            pairs = [t for t in r['leaves'] if t not in ('A', pct)]
            if pair is None and pairs:
                problems.append(f'leaves beside category and percentage {pairs}')
            if r['blankValueLines']:
                problems.append(f'{r["blankValueLines"]} blank value line(s) drawn')
            if pair is not None and pairs != [pair]:
                problems.append(f'pair {pairs} != [{pair!r}]')
            want_aria = f'A: {pair}, {pct}' if pair else f'A: {pct}'
            if r['aria'] != want_aria:
                problems.append(f'aria {r["aria"]!r} != {want_aria!r}')
            got_tip = [t for t in r['tip'] if not t.startswith('Progress=')]
            if got_tip != tip:
                problems.append(f'tooltip {got_tip} != {tip}')
        for t in texts:
            s = t.strip()
            if s and (s in {prefix, unit, '/'} or s.endswith(' /') or s.startswith('/ ') or ' /,' in s or ': ,' in s or s.endswith('=')):
                problems.append(f'dangling text {t!r}')
        total += 1
        if problems:
            lines.append(f'  MISS F1 {lay} prefix={prefix!r} unit={unit!r} {name}: {problems[:3]}')
        else:
            ok += 1
    return ok, total


def bad(texts):
    return [t for t in texts if any(b in t for b in BAD_TEXT)]


def f2(page, lines):
    ok = total = 0
    planted_caught = planted_total = 0
    fields = {
        'current': lambda x: [{'category': 'A', 'current': x, 'max': 100}, {'category': 'B', 'current': 40, 'max': 100}],
        'max': lambda x: [{'category': 'A', 'current': 30, 'max': x}, {'category': 'B', 'current': 40, 'max': 100}],
        'sortOrder': lambda x: [{'category': 'A', 'current': 30, 'max': 100, 'sortOrder': x}, {'category': 'B', 'current': 40, 'max': 100, 'sortOrder': 1}],
        'label': lambda x: [{'category': 'A', 'current': 30, 'max': 100, 'label': x}, {'category': 'B', 'current': 40, 'max': 100, 'label': 'ok'}],
        # fix round 5 P7/P8 (review 4 L6, mutant m2): a numeric non-finite category reads as a blank category
        'category': lambda x: [{'category': x, 'current': 30, 'max': 100}, {'category': 'B', 'current': 40, 'max': 100}],
    }
    for lay in ('list', 'grid', 'led-list'):
        bar, width = LAYOUTS[lay]
        objects = {'barSettings': bar}
        page.set_viewport_size({'width': width, 'height': 240})
        for field, make in fields.items():
            page.evaluate(MOUNT, cfg(make(None), objects, width))
            blank = page.evaluate('pbcSerialize()')
            for x in NONFINITE:
                page.evaluate(MOUNT, cfg(make(x), objects, width))
                dom = page.evaluate('pbcSerialize()')
                texts = page.evaluate(SURFACES)
                total += 1
                problems = []
                if dom != blank:
                    problems.append('DOM differs from the blank arm')
                if bad(texts):
                    problems.append(f'non-finite text {bad(texts)[:3]}')
                if problems:
                    lines.append(f'  MISS F2 {lay} {field}={x}: {problems}')
                else:
                    ok += 1
        # planted control: a category whose TEXT is "NaN" is legitimate data, and the text check must see it
        page.evaluate(MOUNT, cfg([{'category': 'NaN', 'current': 30, 'max': 100}], objects, width))
        planted_total += 1
        if bad(page.evaluate(SURFACES)):
            planted_caught += 1
    return ok, total, planted_caught, planted_total


# F3: (name, category value, category format, label value, label format, category text, label text or None)
F3_ARMS = [
    ('numeric label with #,0.0', 'A', None, 1234.5678, '#,0.0', 'A', '1,234.6'),
    ('numeric label with 0%', 'A', None, 0.5, '0%', 'A', '50%'),
    ('numeric label that prints nothing', 'A', None, 0, '#', 'A', None),
    ('numeric label, no format', 'A', None, 1234.56789, None, 'A', '1234.568'),
    ('numeric category with #,0', 1234.5, '#,0', None, None, '1,235', None),
    ('numeric category with 0', 2024, '0', None, None, '2024', None),
    ('control: text label and category', 'A', None, 'ok', None, 'A', 'ok'),
]


def f3(page, lines):
    ok = total = 0
    for lay in ('list', 'grid', 'led-list'):
        bar, width = LAYOUTS[lay]
        page.set_viewport_size({'width': width, 'height': 240})
        for name, cat, cf, lab, lf, cat_t, lab_t in F3_ARMS:
            row = {'category': cat, 'current': 30, 'max': 100}
            if lab is not None:
                row['label'] = lab
            formats = {k: v for k, v in (('category', cf), ('label', lf)) if v is not None}
            page.evaluate(MOUNT, cfg([row], {'barSettings': bar}, width, formats=formats or None))
            r = (page.evaluate(READ) or [None])[0]
            labels = page.evaluate("() => Array.from(document.querySelectorAll('.progress-label')).map(e => e.textContent)")
            total += 1
            want_aria = f'{cat_t}: 30 / 100, 30%' + (f', {lab_t}' if lab_t else '')
            want_tip = [f'Category={cat_t}', 'Current=30', 'Max=100', 'Progress=30%'] + ([f'Label={lab_t}'] if lab_t else [])
            problems = []
            if not r or cat_t not in r['leaves']:
                problems.append(f'category leaf {cat_t!r} not in {r and r["leaves"]}')
            if labels != ([lab_t] if lab_t else []):
                problems.append(f'label {labels} != {[lab_t] if lab_t else []}')
            if r and r['aria'] != want_aria:
                problems.append(f'aria {r["aria"]!r} != {want_aria!r}')
            if r and r['tip'] != want_tip:
                problems.append(f'tooltip {r["tip"]} != {want_tip}')
            if problems:
                lines.append(f'  MISS F3 {lay} {name}: {problems}')
            else:
                ok += 1
    return ok, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default=str(render.OUT_ROOT / 'bundle' / 'visual.js'))
    ap.add_argument('--only', choices=['F1', 'F2', 'F3'])
    args = ap.parse_args()
    bundle = Path(args.bundle)
    print(f'BUNDLE {bundle} sha256 {hashlib.sha256(bundle.read_bytes()).hexdigest()}')
    res = {}
    lines, errors = [], []
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for mode, html in PAGES.items():
            page = browser.new_page(reduced_motion='reduce', viewport={'width': 600, 'height': 240}, device_scale_factor=1)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(html)
            page.add_script_tag(path=str(bundle))
            page.add_script_tag(path=str(HERE / 'host.js'))
            page.add_script_tag(path=str(HERE / 'normalize.js'))
            render.implicit_unit(page, False)
            if args.only in (None, 'F1'):
                a, b = f1(page, lines)
                res.setdefault('F1', [0, 0])
                res['F1'][0] += a
                res['F1'][1] += b
            if args.only in (None, 'F2'):
                a, b, c, d = f2(page, lines)
                res.setdefault('F2', [0, 0, 0, 0])
                for i, v in enumerate((a, b, c, d)):
                    res['F2'][i] += v
            if args.only in (None, 'F3'):
                a, b = f3(page, lines)
                res.setdefault('F3', [0, 0])
                res['F3'][0] += a
                res['F3'][1] += b
            page.close()
        browser.close()
    if 'F1' in res:
        print(f'READING F1: {res["F1"][0]}/{res["F1"][1]} cards print no lone prefix, unit or separator and the pair, '
              f'accessible name and tooltip expected ({len(F1_ARMS)} arms x {len(PREFIX_UNIT)} prefix/unit x {len(LAYOUTS)} layouts x 2 pages)')
    if 'F2' in res:
        a, b, c, d = res['F2']
        print(f'READING F2: {a}/{b} non-finite cards equal the blank card and print no NaN/Infinity (3 values x 5 fields x 3 layouts x 2 pages); '
              f'planted text check caught {c}/{d}')
    if 'F3' in res:
        print(f'READING F3: {res["F3"][0]}/{res["F3"][1]} numeric Label / category cards print through the model format '
              f'on the row, the accessible name and the tooltip ({len(F3_ARMS)} arms x 3 layouts x 2 pages)')
    print(f'READING page errors: {len(errors)}')
    for line in lines[:40]:
        print(line)
    good = all(v[0] == v[1] for v in res.values()) and ('F2' not in res or res['F2'][2] == res['F2'][3]) and not errors
    sys.exit(0 if good else 1)


if __name__ == '__main__':
    main()
