#!/usr/bin/env python3
"""Review 3 finding 4: a colour given as a CSS name, rgb(), hsl() or 3/4/8-digit hex draws exactly what its #rrggbb does.

Power BI can hand a visual an author colour in any CSS form. The visual resolves each one to #rrggbb once, at the entry
point of update() (src/colourInput.ts), so the gradient stops, LED over-target tint, contrast guards and "is default"
tests all see the same value. For every colour form below, the card's serialised DOM (tests/normalize.js) must equal
the card drawn with the colour's lowercase #rrggbb:
  repeating colours (the 9 per-row pickers: track, row background, category, values, label, fixed, safe, warning,
    danger) x continuous / LED x light / dark page x static (card-level) / fx (a per-row rule on 4 of 5 rows)
  single colours (title, background at 0% transparency, Neon flare, corner signature, border) x continuous / LED x
    light / dark page
on both page modes. Forms: the CSS name, rgb(), hsl() where it is exact, 3-, 4- and 8-digit hex where they exist, and
upper-case hex.

  python3 tests/colour_forms.py [--bundle PATH]
Prints the bundle path and sha256 and "COLOUR FORMS: N/M identical to #rrggbb"; exits 1 on any difference.
"""
import argparse
import hashlib
import itertools
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import scrollbars  # noqa: E402

HERE = Path(__file__).resolve().parent
PAGES = {'quirks': scrollbars.QUIRKS, 'standards': scrollbars.STANDARDS}
# hex -> other forms of the same colour
COLOURS = {
    '#ff0000': ['Red', 'red', 'rgb(255, 0, 0)', 'hsl(0, 100%, 50%)', '#f00', '#f00f', '#ff0000ff', '#FF0000'],
    '#0000ff': ['Blue', 'rgb(0,0,255)', 'hsl(240, 100%, 50%)', '#00f'],
    '#ffff00': ['Yellow', 'rgb(255, 255, 0)', 'hsl(60, 100%, 50%)', '#ff0'],
    '#008000': ['Green', 'rgb(0, 128, 0)'],
    '#ff6347': ['Tomato', 'rgb(255, 99, 71)', '#FF6347'],
    '#ff8c00': ['DarkOrange', 'rgb(255, 140, 0)'],
    '#4682b4': ['SteelBlue', 'rgb(70, 130, 180)'],
}
LEGACY_ROWS = [40, 60, 45, 55, 50]
ZONE_ROWS = [20, 50, 80, 95, 30]
REPEATING = {  # property -> (object, extra card objects)
    'trackColor': ('barSettings', {}),
    'rowBackground': ('barSettings', {}),
    'categoryColor': ('valueSettings', {}),
    'valuesColor': ('valueSettings', {}),
    'labelColor': ('valueSettings', {}),
    'fixedColor': ('zoneSettings', {'zoneSettings': {'colorMode': 'fixed'}}),
    'safeColor': ('zoneSettings', {'zoneSettings': {'safeMax': 75, 'warningMax': 40}}),
    'warningColor': ('zoneSettings', {'zoneSettings': {'safeMax': 75, 'warningMax': 40}}),
    'dangerColor': ('zoneSettings', {'zoneSettings': {'safeMax': 75, 'warningMax': 40}}),
}
SINGLE = {  # name -> objects builder
    'titleColor': lambda c: {'titleSettings': {'showTitle': True, 'titleText': 'Depots', 'titleColor': solid(c)}},
    'backgroundColor': lambda c: {'background': {'backgroundColor': solid(c), 'transparency': 0}},
    'neonColor': lambda c: {'codexTheme': {'mode': 'neon', 'neonColor': solid(c)}},
    'cardSignature': lambda c: {'cardSignature': {'show': True, 'autoColor': False, 'color': solid(c)}},
    'visualBorder': lambda c: {'visualBorder': {'show': True, 'color': solid(c), 'width': 2}},
}
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.settle(); }"""


def solid(c):
    return {'solid': {'color': c}}


def cases():
    """(case name, builder(colour) -> mount config)."""
    for (prop, (obj, extra)), led, theme, fx in itertools.product(REPEATING.items(), (False, True), ('light', 'dark'), (False, True)):
        vals = ZONE_ROWS if obj == 'zoneSettings' else LEGACY_ROWS
        rows = [{'category': f'Row {i}', 'current': v, 'max': 100, 'label': 'Off-peak'} for i, v in enumerate(vals)]

        def build(c, prop=prop, obj=obj, extra=extra, led=led, theme=theme, fx=fx, rows=rows):
            objects = render.deep_merge(extra, {'barSettings': {'quantisedMode': led}})
            cfg = {'width': 640, 'height': 360, 'rows': rows, 'strings': render.strings()}
            if fx:
                cfg['categoryObjects'] = [{obj: {prop: solid(c)}} if i % 5 != 4 else None for i in range(len(rows))]
            else:
                objects = render.deep_merge(objects, {obj: {prop: solid(c)}})
            cfg['objects'] = objects
            return render.deep_merge(cfg, render.THEMES[theme])
        yield f'{prop}/{"led" if led else "continuous"}/{theme}/{"fx" if fx else "static"}', build
    for (name, objs), led, theme in itertools.product(SINGLE.items(), (False, True), ('light', 'dark')):
        rows = [{'category': f'Row {i}', 'current': v, 'max': 100} for i, v in enumerate(LEGACY_ROWS)]

        def build(c, objs=objs, led=led, theme=theme, rows=rows):
            objects = render.deep_merge(objs(c), {'barSettings': {'quantisedMode': led}})
            return render.deep_merge({'width': 640, 'height': 360, 'rows': rows, 'objects': objects, 'strings': render.strings()},
                                     render.THEMES[theme])
        yield f'{name}/{"led" if led else "continuous"}/{theme}/static', build


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default=str(render.OUT_ROOT / 'bundle' / 'visual.js'))
    args = ap.parse_args()
    bundle = Path(args.bundle)
    print(f'BUNDLE {bundle} sha256 {hashlib.sha256(bundle.read_bytes()).hexdigest()}', flush=True)
    ok = total = 0
    t0 = time.time()
    lines, errors, failed_cases = [], [], set()
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for mode in PAGES:
            page = browser.new_page(reduced_motion='reduce', viewport={'width': 640, 'height': 360}, device_scale_factor=1)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(PAGES[mode])
            page.add_script_tag(path=str(bundle))
            page.add_script_tag(path=str(HERE / 'host.js'))
            page.add_script_tag(path=str(HERE / 'normalize.js'))
            for i, (name, build) in enumerate(cases()):
                # desk18: the run used to print nothing until its last render (about 5,900 renders on two pages), so a
                # run stopped by its caller left an empty log; a progress line every 10 cases says how far it got.
                if i % 10 == 0:
                    print(f'  progress {mode} case {i} ({name}) {ok}/{total} identical so far, {time.time() - t0:.0f} s', flush=True)
                for hexc, forms in COLOURS.items():
                    page.evaluate(MOUNT, build(hexc))
                    want = page.evaluate('pbcSerialize()')
                    for form in forms:
                        page.evaluate(MOUNT, build(form))
                        got = page.evaluate('pbcSerialize()')
                        total += 1
                        if got == want:
                            ok += 1
                        else:
                            failed_cases.add(name)
                            if len(lines) < 25:
                                lines.append(f'  DIFFERS {mode}/{name}: {form!r} vs {hexc}')
            page.close()
        browser.close()
    n_cases = sum(1 for _ in cases())
    print(f'COLOUR FORMS: {ok}/{total} identical to #rrggbb ({n_cases} cases x {sum(len(v) for v in COLOURS.values())} forms '
          f'of {len(COLOURS)} colours x 2 pages); cases with a difference: {len(failed_cases)}; {len(errors)} page errors')
    for line in lines:
        print(line)
    sys.exit(0 if ok == total and not errors else 1)


if __name__ == '__main__':
    main()
