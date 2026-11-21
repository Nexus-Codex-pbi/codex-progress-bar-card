#!/usr/bin/env python3
"""Fix round 5 P5: after an in-place update the corner accent is drawn as a fresh mount of the same state draws it.

Review 4 (L4) found the accent sized for the previous update: 120x80 updated in place to 1280x720 kept a 36 px arm
where a fresh mount draws 52. The check is review 4's task 6 matrix: 13 states (list, a small list, grid, LED, title,
no max, empty, no data view, dark page, high contrast, Neon with formats, padding 32 with 40 rows, fixed zones), every
ordered pair on the same host page and palette (110 pairs: the mock host fixes both at mount, so the dark-page and
high-contrast states pair only with a fresh mount): mount state a, update in place to state b, then compare the two accent elements (markup, styles, arm
size) with a fresh mount of b. Also the review's four probe sizes, printed as arm before / after / fresh.

  python3 tests/accent_resize.py [--bundle PATH]
Prints the bundle path and sha256, one "ACCENT RESIZE" line per page and the probe lines; exits 1 on any pair that
differs, a control the check misses, or a page error.
Control: a planted 1 px change to the top-left arm after the update must count as a difference.
"""
import argparse
import hashlib
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import scrollbars  # noqa: E402

HERE = Path(__file__).resolve().parent
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.settle(); }"""
UPD = """async c => { PBC.updateVisual('host', c); await PBC.settle(); }"""
ACCENT = """() => Array.from(document.querySelectorAll('.codex-card-signature')).map(e => e.outerHTML).join('\\n')"""
ARM = """() => { const e = document.querySelector('.codex-card-signature-tl'); return e ? e.style.width : null; }"""
PLANT = """() => { const e = document.querySelector('.codex-card-signature-tl');
  if (e) e.style.width = (parseFloat(e.style.width) + 1) + 'px'; }"""


def rows_for(n, long_label):
    lab = 'Quarterly operations attainment for the northern region' if long_label else 'Q1'
    cats = ['North', 'South', 'East', 'West', 'Online', 'Retail', 'Wholesale', 'Export', 'Field', 'Depot', 'Air', 'Rail']
    return [{'category': (cats[i % 12] + (' distribution centre' if long_label else '')), 'current': (840, 410, 1320, 95, 2210, 455)[i % 6],
             'max': (1000, 500, 1200, 400, 2400, 500)[i % 6], 'label': lab} for i in range(n)]


def rail_rows(n):
    return [{'category': f'Rail {i}', 'current': (0, 121, -3, 1, 45)[i % 5], 'max': 87, **({'label': 'Off-peak'} if i % 4 == 3 else {})} for i in range(n)]


S = {
    'list8': dict(rows=rows_for(8, True), objects={}, width=480, height=300),
    'list3small': dict(rows=rows_for(3, False), objects={}, width=160, height=100),
    'grid': dict(rows=rows_for(9, False), objects={'barSettings': {'layout': 'grid'}}, width=520, height=320),
    'led': dict(rows=rail_rows(6), objects={'barSettings': {'quantisedMode': True}}, width=480, height=300),
    'title': dict(rows=rows_for(4, True), objects={'titleSettings': {'showTitle': True, 'titleText': 'Attainment'}, 'cardSignature': {'show': True}}, width=400, height=260),
    'nomax': dict(rows=[{'category': 'a', 'current': 4}], objects={}, width=300, height=200),
    'empty': dict(rows=[], objects={}, width=300, height=200),
    'nodv': dict(rows=[], objects={}, width=300, height=200, noDataView=True),
    'darkpage': dict(rows=rows_for(5, False), objects={'background': {'transparency': 0}}, width=480, height=300, pageBackground='#07071a'),
    'hc': dict(rows=rows_for(5, False), objects={}, width=480, height=300, pageBackground='#000000', highContrast=True),
    'neonfmt': dict(rows=rows_for(5, False), objects={'codexTheme': {'neon': True}, 'valueSettings': {'valuePrefix': '$', 'valueUnit': 'kg'}}, width=480, height=300,
                    formats={'current': '#,0.0,"K"', 'max': '#,0.0,"K"'}),
    'pad32tall': dict(rows=rows_for(40, True), objects={'contentPadding': {'top': 32, 'right': 32, 'bottom': 32, 'left': 32}}, width=360, height=520),
    'zonesfixed': dict(rows=rows_for(5, False), objects={'zoneSettings': {'colorMode': 'fixed', 'fixedColor': {'solid': {'color': '#336699'}}}}, width=480, height=300),
}
BASE = {'pageBackground': '#ffffff', 'highContrast': False, 'noDataView': False, 'formats': {}}
PROBES = [((160, 100), (480, 300)), ((480, 300), (160, 100)), ((120, 80), (1280, 720)), ((300, 200), (300, 200))]


def host_of(name):
    # the mock host's page colour and palette (high contrast) are fixed when it mounts; updateVisual cannot change
    # them, so a pair across pages or palettes is no in-place update of the same host and is not compared
    c = dict(BASE)
    c.update(S[name])
    return c['pageBackground'], c['highContrast']


def full(name, strings):
    c = dict(BASE)
    c.update(S[name])
    c['strings'] = strings
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default=str(render.OUT_ROOT / 'bundle' / 'visual.js'))
    args = ap.parse_args()
    bundle = Path(args.bundle)
    print(f'BUNDLE {bundle} sha256 {hashlib.sha256(bundle.read_bytes()).hexdigest()}')
    strings = render.strings()
    bad = 0
    errors = []
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for mode, html in (('quirks', scrollbars.QUIRKS), ('standards', scrollbars.STANDARDS)):
            page = browser.new_page(reduced_motion='reduce', viewport={'width': 1400, 'height': 900}, device_scale_factor=1)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(html)
            page.add_script_tag(path=str(bundle))
            page.add_script_tag(path=str(HERE / 'host.js'))
            page.add_script_tag(path=str(HERE / 'normalize.js'))
            render.implicit_unit(page, False)
            fresh = {}
            for n in S:
                page.evaluate(MOUNT, full(n, strings))
                fresh[n] = page.evaluate(ACCENT)
            pairs, diff = 0, []
            for a in S:
                for b in S:
                    if a == b or host_of(a) != host_of(b):
                        continue
                    page.evaluate(MOUNT, full(a, strings))
                    page.evaluate(UPD, full(b, strings))
                    pairs += 1
                    if page.evaluate(ACCENT) != fresh[b]:
                        diff.append(f'{a}->{b}')
            page.evaluate(MOUNT, full('list8', strings))
            page.evaluate(UPD, full('grid', strings))
            page.evaluate(PLANT)
            caught = page.evaluate(ACCENT) != fresh['grid']
            print(f'ACCENT RESIZE {mode}: {pairs - len(diff)}/{pairs} in-place updates draw the accent as a fresh mount '
                  f'(differing {len(diff)}); control caught {caught}')
            if diff:
                print('  differing: ' + ' '.join(diff))
            bad += len(diff) + (0 if caught else 1)
            for (w0, h0), (w1, h1) in PROBES:
                c0 = dict(BASE, rows=rows_for(3, False), objects={}, width=w0, height=h0, strings=strings)
                c1 = dict(c0, width=w1, height=h1)
                page.evaluate(MOUNT, c0)
                before = page.evaluate(ARM)
                page.evaluate(UPD, c1)
                after = page.evaluate(ARM)
                page.evaluate(MOUNT, c1)
                want = page.evaluate(ARM)
                ok = after == want
                bad += 0 if ok else 1
                print(f'  probe {mode} {w0}x{h0} -> {w1}x{h1}: arm before {before}, after update {after}, fresh mount {want} {"ok" if ok else "MISS"}')
            page.close()
        browser.close()
    print(f'ACCENT RESIZE: {"PASS" if not bad and not errors else "FAIL"} ({bad} misses, {len(errors)} page errors)')
    sys.exit(0 if not bad and not errors else 1)


if __name__ == '__main__':
    main()
