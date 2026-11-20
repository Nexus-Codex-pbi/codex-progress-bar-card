#!/usr/bin/env python3
"""Review 2 findings 5 and 6: repeating colours honour a rule per row; forced themes keep the author's colours.

  R  every colour picker drawn once per row (track, row background, category text, subtitle text, the three zoned
     fills, Fixed Colour, Values Colour): four rows carry alternating rule colours on their own category identity
     (#1746df / #eaa917, so neighbouring rows differ) and a fifth carries none, with the card-level colour set to
     #2e8b57. Each row's mark must paint its own rule colour, the fifth the card-level colour. Automatic, Dark and
     Light x Keep report colours off/on x quirks/standards page.
  A  every card-level colour the author can set (title, track, category, values pair, percentage, subtitle,
     background) at a saturated blue #1746df and a pale #efeeee: painted exactly as set in Dark and Light, Keep off
     and on, both pages (the owner's rule: an author-set colour survives a forced theme).
  D  the control: with every colour at default, Automatic/Dark/Light x Keep off/on x list/grid/LED x light/dark page
     x quirks/standards render DOM + PNG identical to 97fe576 (the head before this round), built from git, or (review 3
     item D: a forced mode paints the card) differ only in rows whose DEFAULT band mark was raised from under 3:1 to
     >= 3:1 against the painted track, the card outside the rows identical (theme_cases.d_only, track pixel from the
     screenshot).

  python3 tests/fx_rows.py [--only R|A|D]
Prints the bundle path and sha256 it loads, "FXROWS <part>: P/N pass" and exits 1 on any failure.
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
import theme_cases  # noqa: E402

HERE = Path(__file__).resolve().parent
PAGES = {'quirks': '<html><head></head><body style="margin:0"></body></html>',
         'standards': '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0"></body></html>'}
A, B, C = '#1746df', '#eaa917', '#2e8b57'
BLUE, PALE = '#1746df', '#efeeee'
MODES = ('auto', 'dark', 'light')
REF = 'ref:97fe576'
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.settle(); }"""

# mark readers: (css selector inside each .progress-row, or 'row' for the row itself, computed property)
READ_ROWS = """(spec) => Array.from(document.querySelectorAll('.progress-row')).map(r => {
  let el = spec.sel === 'row' ? r : r.querySelector(spec.sel);
  if (spec.sel === 'pct') { const w = r.querySelector(':scope > div').lastElementChild; el = w.children[0]; }
  if (spec.sel === 'sub') { const w = r.querySelector(':scope > div').lastElementChild; el = w.children[w.children.length - 1]; }
  if (spec.sel === 'lit') el = r.querySelector('.progress-track span');  // block 0 sits at 2.5% of the scale: lit for every row here
  return el ? getComputedStyle(el)[spec.prop] : null; })"""
READ_CARD = """(spec) => { const c = document.querySelector('.progress-bar-card-container'); const r = c.querySelector('.progress-row');
  let el = null;
  if (spec.sel === 'card') el = c; else if (spec.sel === 'title') el = c.querySelector('.progress-bar-card-title');
  else if (spec.sel === 'pct' || spec.sel === 'sub') { const w = r.querySelector(':scope > div').lastElementChild; el = spec.sel === 'pct' ? w.children[0] : w.children[w.children.length - 1]; }
  else el = r.querySelector(spec.sel);
  return el ? getComputedStyle(el)[spec.prop] : null; }"""


def rgb(h):
    h = h.lstrip('#')
    return f'rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})'


def solid(c):
    return {'solid': {'color': c}}


# property -> (object, values for the 5 rows, extra card objects, reader spec)
ROW_PROPS = {
    'trackColor': ('barSettings', [40, 60, 45, 55, 50], {}, {'sel': '.progress-track', 'prop': 'backgroundColor'}),
    'rowBackground': ('barSettings', [40, 60, 45, 55, 50], {}, {'sel': 'row', 'prop': 'backgroundColor'}),
    'categoryColor': ('valueSettings', [40, 60, 45, 55, 50], {}, {'sel': '.progress-category', 'prop': 'color'}),
    'labelColor': ('valueSettings', [40, 60, 45, 55, 50], {}, {'sel': '.progress-label', 'prop': 'color'}),
    'safeColor': ('zoneSettings', [80, 85, 90, 95, 99], {'barSettings': {'quantisedMode': True}, 'zoneSettings': {'safeMax': 75, 'warningMax': 40}}, {'sel': 'lit', 'prop': 'backgroundColor'}),
    'warningColor': ('zoneSettings', [50, 55, 60, 65, 70], {'barSettings': {'quantisedMode': True}, 'zoneSettings': {'safeMax': 75, 'warningMax': 40}}, {'sel': 'lit', 'prop': 'backgroundColor'}),
    'dangerColor': ('zoneSettings', [20, 25, 30, 35, 38], {'barSettings': {'quantisedMode': True}, 'zoneSettings': {'safeMax': 75, 'warningMax': 40}}, {'sel': 'lit', 'prop': 'backgroundColor'}),
    'fixedColor': ('zoneSettings', [40, 60, 45, 55, 50], {'barSettings': {'quantisedMode': True}, 'zoneSettings': {'colorMode': 'fixed'}}, {'sel': 'lit', 'prop': 'backgroundColor'}),
    'valuesColor': ('valueSettings', [40, 60, 45, 55, 50], {}, {'sel': 'sub', 'prop': 'color'}),
}
CARD_PROPS = {
    'title': ('titleSettings', 'titleColor', {'sel': 'title', 'prop': 'color'}),
    'track': ('barSettings', 'trackColor', {'sel': '.progress-track', 'prop': 'backgroundColor'}),
    'category': ('valueSettings', 'categoryColor', {'sel': '.progress-category', 'prop': 'color'}),
    'values-pair': ('valueSettings', 'valuesColor', {'sel': 'sub', 'prop': 'color'}),
    'values-percent': ('valueSettings', 'valuesColor', {'sel': 'pct', 'prop': 'color'}),
    'label': ('valueSettings', 'labelColor', {'sel': '.progress-label', 'prop': 'color'}),
    'background': ('background', 'backgroundColor', {'sel': 'card', 'prop': 'backgroundColor'}),
    # transparency never saved: the forced mode's Surface Transparency (0) applies, so the chosen colour shows
    'background-unsaved-transparency': ('background', 'backgroundColor', {'sel': 'card', 'prop': 'backgroundColor'}),
}


def theme_obj(mode, keep):
    o = {}
    if mode != 'auto':
        o['codexTheme'] = {'mode': mode}
        if keep:
            o['codexTheme']['keepReportColours'] = True
    return o


def new_page(browser, bundle, mode, w=1024, h=560):
    page = browser.new_page(reduced_motion='reduce', viewport={'width': w, 'height': h}, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content(PAGES[mode])
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(HERE / 'host.js'))
    page.add_script_tag(path=str(HERE / 'normalize.js'))
    return page, errors


def part_r(browser, bundle):
    ok = total = 0
    lines = []
    for pmode in PAGES:
        page, errors = new_page(browser, bundle, pmode)
        for (prop, (obj, vals, extra, reader)), mode, keep in itertools.product(ROW_PROPS.items(), MODES, (False, True)):
            rows = [{'category': f'Row {i}', 'current': v, 'max': 100, 'label': 'Off-peak'} for i, v in enumerate(vals)]
            catobjs = [{obj: {prop: solid(A if i % 2 == 0 else B)}} for i in range(4)] + [None]
            objects = render.deep_merge(render.deep_merge(extra, {obj: {prop: solid(C)}}), theme_obj(mode, keep))
            page.evaluate(MOUNT, dict(width=1024, height=560, rows=rows, objects=objects, categoryObjects=catobjs,
                                      strings=render.strings(), **render.THEMES['light']))
            got = page.evaluate(READ_ROWS, reader)
            want = [rgb(A), rgb(B), rgb(A), rgb(B), rgb(C)]
            total += 1
            if got == want:
                ok += 1
            else:
                lines.append(f'  FAIL R {pmode}/{prop}/{mode}/keep-{"on" if keep else "off"}: got {got} want {want}')
        if errors:
            lines.append(f'  PAGE ERRORS {pmode}: {errors[:3]}')
            total += 1
        page.close()
    return ok, total, lines


def part_a(browser, bundle):
    ok = total = 0
    lines = []
    for pmode in PAGES:
        page, errors = new_page(browser, bundle, pmode)
        for (name, (obj, prop, reader)), colour, mode, keep in itertools.product(CARD_PROPS.items(), (BLUE, PALE), ('dark', 'light'), (False, True)):
            rows = [{'category': 'North', 'current': 64, 'max': 100, 'label': 'Off-peak'}]
            # the background is probed opaque (transparency 0): this visual's own default is 100 (src/settings.ts)
            objects = render.deep_merge(render.deep_merge({'titleSettings': {'showTitle': True, 'titleText': 'Depot load'},
                                                           'background': {'transparency': 0}}, {obj: {prop: solid(colour)}}),
                                        theme_obj(mode, keep))
            if name == 'background-unsaved-transparency':
                objects['background'].pop('transparency')
            page.evaluate(MOUNT, dict(width=600, height=300, rows=rows, objects=objects, strings=render.strings(), **render.THEMES['light']))
            got = page.evaluate(READ_CARD, reader)
            total += 1
            if got == rgb(colour):
                ok += 1
            else:
                lines.append(f'  FAIL A {pmode}/{name}/{colour}/{mode}/keep-{"on" if keep else "off"}: got {got} want {rgb(colour)}')
        if errors:
            lines.append(f'  PAGE ERRORS {pmode}: {errors[:3]}')
            total += 1
        page.close()
    return ok, total, lines


def part_d(browser, bundle):
    ref = scrollbars.build_ref(REF)
    print(f'REFERENCE {ref} sha256 {hashlib.sha256(ref.read_bytes()).hexdigest()}')
    rows = [{'category': f'Depot {i + 1:02}', 'current': (i * 23 + 47) % 141, 'max': 100,
             'label': ('Evening service' if i % 3 == 1 else '')} for i in range(6)]
    layouts = {'list': {}, 'grid': {'barSettings': {'layout': 'grid'}}, 'LED': {'barSettings': {'quantisedMode': True}}}
    ok = total = by_d = raised = 0
    lines = []
    for pmode in PAGES:
        shots = {}
        for which, b in (('head', bundle), ('ref', ref)):
            page, errors = new_page(browser, b, pmode, 600, 400)
            for mode, keep, (lay, lobj), theme in itertools.product(MODES, (False, True), layouts.items(), ('light', 'dark')):
                objects = render.deep_merge(lobj, theme_obj(mode, keep))
                objects['titleSettings'] = {'showTitle': True, 'titleText': 'Depot load'}
                page.evaluate(MOUNT, dict(width=600, height=400, rows=rows, objects=objects, strings=render.strings(), **render.THEMES[theme]))
                dom, png = page.evaluate('pbcSerialize()'), page.screenshot()
                shots[(which, mode, keep, lay, theme)] = (hashlib.sha256(dom.encode()).hexdigest(), hashlib.sha256(png).hexdigest(),
                                                          dom, theme_cases.read_marks(page, png))
            if errors:
                lines.append(f'  PAGE ERRORS {which} {pmode}: {errors[:3]}')
                total += 1
            page.close()
        for key in [k for k in shots if k[0] == 'head']:
            total += 1
            h, r = shots[key], shots[('ref',) + key[1:]]
            if h[:2] == r[:2]:
                ok += 1
                continue
            # review 3 item D: a forced mode paints the card; a DEFAULT mark under 3:1 on the painted track is raised
            good, why = theme_cases.d_only(h[2], h[3], r[2], r[3])
            if good:
                ok += 1
                by_d += 1
                raised += why
            else:
                lines.append(f'  DIFFERS D {pmode}/{key[1:]}: {why}')
    lines.insert(0, f'  {by_d} renders differ from {REF} by item D only ({raised} rows whose default band mark was raised to 3:1 on the painted track, theme_cases.d_only)')
    return ok, total, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='RAD')
    args = ap.parse_args()
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js'
    print(f'BUNDLE {bundle} sha256 {hashlib.sha256(bundle.read_bytes()).hexdigest()}')
    status = 0
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for part, fn in (('R', part_r), ('A', part_a), ('D', part_d)):
            if part not in args.only:
                continue
            ok, total, lines = fn(browser, bundle)
            print(f'FXROWS {part}: {ok}/{total} pass')
            for line in lines[:40]:
                print(line)
            if ok != total or not total:
                status = 1
        browser.close()
    sys.exit(status)


if __name__ == '__main__':
    main()
