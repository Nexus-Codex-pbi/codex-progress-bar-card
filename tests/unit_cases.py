#!/usr/bin/env python3
"""Value Unit default (Desktop round 2 item 6, owner decision 2026-11-19: the default is no unit).

  U01  unit absent: visible value pair, tooltip and accessible name show no unit, no trailing space or separator
  U02  unit saved as "kg": " kg" after the pair, on Current and Max in the tooltip and in the accessible name, and the
       render is DOM + PNG identical to main with no unit saved (main's default was "kg")
  U03  unit saved as "": identical (DOM + PNG) to unit absent
  U04  unit saved as "units": " units" on all three surfaces
  U05  the format pane: Value Unit's value is "" when absent (main: "kg") and its placeholder no longer says "kg"

List and grid, 360x520, light. Prints "UNIT Uxx: PASS|FAIL ..." and "UNIT CASES: N/5 pass"; exits 1 on any failure.
  python3 tests/unit_cases.py        (needs node tests/build.cjs; builds main via scrollbars.build_ref)
"""
import hashlib
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
from scrollbars import build_ref  # noqa: E402

HERE = Path(__file__).resolve().parent
ROWS = [{'category': 'Depot 01', 'current': 47, 'max': 100}, {'category': 'Depot 02', 'current': 1300, 'max': 2000}]
READ = """() => { const out = [];
  for (const r of document.querySelectorAll('.progress-row')) {
    const pair = Array.from(r.querySelectorAll('div')).find(d => !d.children.length && d.textContent.includes(' / '));
    const tips = PBC.instances.host.receipts.tooltipShows, n = tips.length;
    r.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX: 2, clientY: 2 }));
    const tip = tips.length > n ? tips[tips.length - 1] : null;
    out.push({ pair: pair ? pair.textContent : null, aria: r.getAttribute('aria-label'), tip: tip ? JSON.stringify(tip.items || tip) : null });
  }
  return out; }"""
SLICE = """() => { const m = PBC.instances.host.visual.getFormattingModel(); let found = null;
  const visit = v => { if (!v || typeof v !== 'object' || found) return;
    if (v.descriptor && v.descriptor.objectName === 'valueSettings' && v.descriptor.propertyName === 'valueUnit') { found = { value: v.value, placeholder: v.placeholder }; return; }
    for (const c of Object.values(v)) visit(c); };
  visit(m); return found; }"""


def render_one(browser, bundle, layout, unit):
    objects = {'barSettings': {'layout': layout}}
    if unit is not None:
        objects['valueSettings'] = {'valueUnit': unit}
    ctx, page, errors = render.make_page(browser, 360, 520, bundle)
    try:
        page.evaluate('c => PBC.mountVisual(c)', render.deep_merge({'width': 360, 'height': 520, 'rows': ROWS, 'objects': objects,
                                                                   'strings': render.strings()}, render.THEMES['light']))
        page.evaluate('PBC.settle()')
        dom = page.evaluate('pbcSerialize()')
        png = page.screenshot()
        read = page.evaluate(READ)
        pane = page.evaluate(SLICE)
    finally:
        ctx.close()
    return {'domText': dom, 'dom': hashlib.sha256(dom.encode()).hexdigest(), 'png': hashlib.sha256(png).hexdigest(), 'read': read, 'pane': pane, 'errors': errors}


def surfaces_ok(read, unit):
    suffix = f' {unit}' if unit else ''
    want = [('47', '100', '47%'), ('1,300', '2,000', '65%')]
    bad = []
    for r, (cur, mx, pct) in zip(read, want):
        pair = r['pair'] or ''
        if pair != f'{cur} / {mx}{suffix}':
            bad.append(f'pair {pair!r}')
        if pair != pair.strip() or pair.endswith('/') or (not unit and 'kg' in pair):
            bad.append(f'pair stray text {pair!r}')
        tip = json.loads(r['tip'] or '[]')
        tipd = {k: v for k, v in tip}
        for key in ('Current', 'Max'):
            v = tipd.get(key, '')
            if (unit and not v.endswith(suffix)) or (not unit and (v != v.strip() or 'kg' in v)):
                bad.append(f'tooltip {key} {v!r}')
        aria = r['aria'] or ''
        if f'{cur} / {mx}{suffix}, {pct}' not in aria or (not unit and ' kg' in aria) or '  ' in aria:
            bad.append(f'aria {aria!r}')
    return bad


def main():
    head = render.OUT_ROOT / 'bundle' / 'visual.js'
    mainb = build_ref('main')
    res = {}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for layout in ('list', 'grid'):
            for unit in (None, 'kg', '', 'units'):
                res[('head', layout, unit)] = render_one(browser, head, layout, unit)
            res[('main', layout, None)] = render_one(browser, mainb, layout, None)
        browser.close()
    results = []

    def case(cid, ok, detail):
        results.append(ok)
        print(f'UNIT {cid}: {"PASS" if ok else "FAIL"} {detail}')

    for cid, unit in (('U01', None), ('U04', 'units')):
        bad = [f'{lay}: {b}' for lay in ('list', 'grid') for b in surfaces_ok(res[('head', lay, unit)]['read'], unit)]
        first = res[('head', 'list', unit)]['read'][0]
        case(cid, not bad, f'unit {unit!r}: pair {first["pair"]!r}, aria {first["aria"]!r}, tooltip {first["tip"]} {bad[:3]}')
    bad = [f'{lay}: {b}' for lay in ('list', 'grid') for b in surfaces_ok(res[('head', lay, 'kg')]['read'], 'kg')]
    same = [lay for lay in ('list', 'grid') if res[('head', lay, 'kg')]['dom'] == res[('main', lay, None)]['dom']
            and res[('head', lay, 'kg')]['png'] == res[('main', lay, None)]['png']]
    # review 2 finding 8: at 360 px the list is a width where main loses axis ticks; there the difference must be
    # exactly that registered class (legacy_parity.class_holds 'review2-axis-ticks-kept'), nothing else
    from legacy_parity import class_holds
    by_class = [lay for lay in ('list', 'grid') if lay not in same
                and class_holds('review2-axis-ticks-kept', res[('head', lay, 'kg')]['domText'], res[('main', lay, None)]['domText'])]
    case('U02', not bad and len(same) + len(by_class) == 2, f'unit "kg": pair {res[("head", "list", "kg")]["read"][0]["pair"]!r}; DOM+PNG identical to main (no unit saved) in {len(same)}/2 layouts, '
         f'differing only by class review2-axis-ticks-kept in {by_class} {bad[:3]}')
    same = [lay for lay in ('list', 'grid') if res[('head', lay, '')]['dom'] == res[('head', lay, None)]['dom']
            and res[('head', lay, '')]['png'] == res[('head', lay, None)]['png']]
    case('U03', len(same) == 2, f'unit "": DOM+PNG identical to unit absent in {len(same)}/2 layouts')
    hp, mp = res[('head', 'list', None)]['pane'], res[('main', 'list', None)]['pane']
    case('U05', bool(hp) and hp.get('value') == '' and 'kg' not in str(hp.get('placeholder')) and bool(mp) and mp.get('value') == 'kg',
         f'pane Value Unit here {hp}, main {mp}')
    errs = [k for k, r in res.items() if r['errors']]
    if errs:
        results.append(False)
        print('UNIT page errors in', errs)
    print(f'UNIT CASES: {sum(results)}/{len(results)} pass')
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    main()
