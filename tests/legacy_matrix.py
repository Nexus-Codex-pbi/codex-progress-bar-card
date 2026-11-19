#!/usr/bin/env python3
"""Legacy coverage matrix (Desktop round 2, item 4): the independent review's 480 inputs, registered by class.

The 70 cases in tests/legacy_parity.py are 14 fixtures at two sizes; the review drew 480 more and found 308 that
differ from main, none literally one of the 7 registered cases. This renders that matrix with this branch and main
and requires every difference to be registered in tests/registered_deltas.json under one of its classes, each case
by name, and each case to satisfy its class's mechanical test:

  row-list-scroller        main scrolls the whole card; here the card does not scroll and the row list is the one
                           registered scroller ([data-pbc-scroller])
  item3-one-row-min-size   one row at 90x60: main scrolls the whole card; here no scroller, the card does not
                           scroll, and in the list layout every row's accessible name carries the scale its shed
                           axis drew ("scale 0 to 120% of target")

Anything else is a defect, never a registration. A registered case that no longer differs is stale and fails too.

Matrix: quirks + standards page x 90x60, 110x420, 300x200, 588x617, 1280x720 x light/dark/high contrast x 1/4/12/60
rows x list, grid, LED list, LED grid (2 x 240), Chromium with its real scrollbars (as Desktop paints them), the
review's fixture (Depot 01.., current (47 + 23 i) mod 141, target 100, a subtitle on every third row), all new settings
absent. Head and main both run with the unit saved as "kg" (render.IMPLICIT_KG: main's default; item 6 is held by
legacy_parity.py and unit_cases.py); the class lists name those cases. Head with no unit vs main with only its default
changed (main-nounit) must also have every difference fit a class; the cases that move between the two pairs are
printed (no unit narrows the value column, so a few sizes cross the scroll threshold on both sides).

  python3 tests/legacy_matrix.py [--write-registration]
--write-registration rewrites the class case lists from this run, and refuses when any difference fits no class.
Prints "LEGACY MATRIX <mode>: N/240 identical; per class ...; U unregistered; S stale" and exits 1 on U or S > 0.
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
from scrollbars import build_ref  # noqa: E402

HERE = Path(__file__).resolve().parent
SIZES = [(90, 60), (110, 420), (300, 200), (588, 617), (1280, 720)]
ROWS = (1, 4, 12, 60)
LAYOUTS = ('list', 'grid', 'LED', 'gridLED')
PAGES = {'quirks': '<html><head></head><body style="margin:0"></body></html>',
         'standards': '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0"></body></html>'}
CLASSES = ('row-list-scroller', 'item3-one-row-min-size')
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.settle(); }"""
MEASURE = """() => { const c = document.querySelector('.progress-bar-card-container');
  const rows = Array.from(c.querySelectorAll('.progress-row'));
  return { cardScrolls: c.scrollHeight > c.clientHeight || c.scrollWidth > c.clientWidth, scroller: !!c.querySelector('[data-pbc-scroller]'),
           aria: rows.map(r => r.getAttribute('aria-label') || ''), axisShown: Array.from(c.querySelectorAll('*')).some(e => e.textContent === '% OF TARGET' && e.getClientRects().length) }; }"""


def rows(n):
    return [{'category': f'Depot {i + 1:02}', 'current': (i * 23 + 47) % 141, 'max': 100,
             'label': ('Evening service' if i % 3 == 1 else '')} for i in range(n)]


def cases():
    for size, theme, n, lay in itertools.product(SIZES, render.THEMES, ROWS, LAYOUTS):
        yield f'{size[0]}x{size[1]}/{theme}/{n}/{lay}', size, theme, n, lay


def render_all(browser, bundle, implicit, mode):
    page = browser.new_page(reduced_motion='reduce', viewport={'width': 1280, 'height': 720}, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content(PAGES[mode])
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(HERE / 'host.js'))
    page.add_script_tag(path=str(HERE / 'normalize.js'))
    render.implicit_unit(page, implicit)
    out = {}
    for name, size, theme, n, lay in cases():
        page.set_viewport_size({'width': size[0], 'height': size[1]})
        config = dict(width=size[0], height=size[1], rows=rows(n), strings=render.strings(),
                      objects={'barSettings': {'layout': 'grid' if 'grid' in lay else 'list', 'quantisedMode': 'LED' in lay}},
                      **render.THEMES[theme])
        page.evaluate(MOUNT, config)
        dom = page.evaluate('pbcSerialize()')
        shot = page.screenshot()
        failed = page.evaluate('PBC.instances.host.receipts.failed')
        out[name] = {'dom': hashlib.sha256(dom.encode()).hexdigest(), 'png': hashlib.sha256(shot).hexdigest(),
                     'failed': failed, **page.evaluate(MEASURE)}
    out['__errors__'] = errors
    page.close()
    return out


def fits_class(cls, name, head, main):
    size, n, lay = name.split('/')[0], int(name.split('/')[2]), name.split('/')[3]
    if cls == 'row-list-scroller':
        return main['cardScrolls'] and not head['cardScrolls'] and head['scroller']
    if cls == 'item3-one-row-min-size':
        aria_ok = lay not in ('list', 'LED') or head['axisShown'] or all('scale 0 to 120% of target' in a for a in head['aria'])
        return size == '90x60' and n == 1 and main['cardScrolls'] and not head['cardScrolls'] and not head['scroller'] and aria_ok
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--write-registration', action='store_true')
    args = ap.parse_args()
    head = render.OUT_ROOT / 'bundle' / 'visual.js'
    bundles = {'head': (head, True), 'main': (build_ref('main'), True), 'head-nounit': (head, False), 'main-nounit': (build_ref('main-nounit'), False)}
    reg_path = HERE / 'registered_deltas.json'
    reg_doc = json.loads(reg_path.read_text())
    classes = reg_doc['classes']
    res = {}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                         ignore_default_args=['--hide-scrollbars'])
        for mode in PAGES:
            for which, (bundle, implicit) in bundles.items():
                res[(mode, which)] = render_all(browser, bundle, implicit, mode)
        browser.close()
    status = 0
    found = {cls: [] for cls in CLASSES}
    for mode in PAGES:
        verdicts = {}
        for a, b in (('head', 'main'), ('head-nounit', 'main-nounit')):
            A, Bm = res[(mode, a)], res[(mode, b)]
            same, per, unregistered, stale, defects, findings = 0, {cls: 0 for cls in CLASSES}, [], [], [], []
            diffs = []
            for name, *_ in cases():
                key = f'{mode}/{name}'
                for r in (A[name], Bm[name]):
                    if r['failed']:
                        findings.append(key)
                if A[name]['dom'] == Bm[name]['dom'] and A[name]['png'] == Bm[name]['png']:
                    same += 1
                    stale += [f'{key} ({cls})' for cls in CLASSES if key in classes[cls].get('cases', [])]
                    continue
                diffs.append(name)
                fitting = [cls for cls in CLASSES if fits_class(cls, name, A[name], Bm[name])]
                if not fitting:
                    defects.append(key)
                    continue
                found[fitting[0]].append(key) if a == 'head' else None
                listed = [cls for cls in CLASSES if key in classes[cls].get('cases', [])]
                if fitting[0] in listed:
                    per[fitting[0]] += 1
                else:
                    unregistered.append(f'{key} (fits {fitting[0]}, listed {listed})')
            errors = A['__errors__'] + Bm['__errors__']
            print(f'LEGACY MATRIX {mode} {a} vs {b}: {same}/{same + len(diffs)} identical; registered by class {per}; '
                  f'{len(defects)} fit no class; {len(unregistered)} unregistered; {len(stale)} stale; {len(findings)} render findings; {len(errors)} page errors')
            for d in (defects + (unregistered + stale if a == 'head' else []) + findings)[:12]:
                print('  ', d)
            strict = a == 'head'  # the class lists name the kg pair's cases; the no-unit pair must only fit a class
            if defects or findings or errors or (strict and not args.write_registration and (unregistered or stale)):
                status = 1
            verdicts[a] = (same, diffs)
        ka, kb = set(verdicts['head'][1]), set(verdicts['head-nounit'][1])
        print(f'LEGACY MATRIX {mode} item6: head-nounit vs main-nounit {verdicts["head-nounit"][0]} identical vs {verdicts["head"][0]} with kg saved; '
              f'differing only with kg {sorted(ka - kb)}; only without {sorted(kb - ka)} (every one fits a class above)')
    if args.write_registration:
        if status:
            print('REFUSED: --write-registration with a difference that fits no class (or a render finding)')
            sys.exit(1)
        for cls in CLASSES:
            classes[cls]['cases'] = sorted(found[cls])
        reg_path.write_text(json.dumps(reg_doc, indent=1) + '\n')
        print('WROTE', {cls: len(found[cls]) for cls in CLASSES})
    sys.exit(status)


if __name__ == '__main__':
    main()
