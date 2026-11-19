#!/usr/bin/env python3
"""Render the Progress Bar Card bundle in headless Chrome and save normalised DOM + PNG per case.

  python3 tests/render.py --out DIR [--overlay JSON] [--extra JSON] [--cases SUBSTR,...] [--fixtures a,b] [--no-png]

Needs the bundle from `node tests/build.cjs` ($PBC_OUT/bundle/visual.js).
Each fixture in tests/fixtures.json is {rows, objects}; --overlay is deep-merged OVER the fixture's
objects (so a variant such as a contentPadding object reaches every case); --extra is merged into the host config
of every case (e.g. {"segment": true} makes the host send dataView.metadata.segment). reduced_motion is emulated so
the shared settle() motion helper is a no-op. Adapted from the pbiNowVsThen harness.
"""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT_ROOT = Path(os.environ.get('PBC_OUT', '/tmp/pbc-padding-harness'))
CHROME = os.environ.get('PBC_CHROME', '/usr/bin/google-chrome')

BASELINE_FIXTURES = ['list', 'grid', 'quantised', 'fixed-explicit', 'nocat', 'label-sort', 'limit-thresholds',
                     'goal-thresholds', 'battery-current', 'battery-max', 'extreme', 'nomax', 'nodata', 'dup-current']
VIEWPORTS = {'narrow': (360, 520), 'wide': (1024, 560)}
THEMES = {
    'light': {'pageBackground': '#ffffff'},
    'dark': {'pageBackground': '#07071a'},
    'hc': {'pageBackground': '#000000', 'highContrast': True},
}


def strings():
    return json.loads((HERE.parent / 'stringResources' / 'en-US' / 'resources.resjson').read_text())


def deep_merge(a, b):
    out = dict(a or {})
    for key, value in (b or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def case_matrix(fixtures, hc_narrow=False):
    cases = []
    for fx in fixtures:
        for theme in ('light', 'dark'):
            for vp in ('narrow', 'wide'):
                cases.append((f'{fx}__{theme}__{vp}', fx, theme, vp))
        cases.append((f'{fx}__hc__wide', fx, 'hc', 'wide'))
        if hc_narrow:
            cases.append((f'{fx}__hc__narrow', fx, 'hc', 'narrow'))
    return cases


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_fixtures():
    return json.loads((HERE / 'fixtures.json').read_text())


def make_page(browser, width, height, bundle):
    context = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=1, reduced_motion='reduce')
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content('<html><head></head><body style="margin:0"></body></html>')
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(HERE / 'host.js'))
    page.add_script_tag(path=str(HERE / 'normalize.js'))
    implicit_unit(page)
    return context, page, errors


# Desktop round 2 item 6: the Value Unit default is now no unit. Suites that compare with a reference built before
# that (main, the shipped package, e74a81b, 0a12eb6) run with PBC_IMPLICIT_KG=1: every report that saved no unit
# saves "kg" explicitly (tests/host.js), which is what the reference drew by default; a saved unit is untouched.
IMPLICIT_KG = os.environ.get('PBC_IMPLICIT_KG') == '1'


def implicit_unit(page, on=None):
    if IMPLICIT_KG if on is None else on:
        page.evaluate("window.PBC_IMPLICIT_UNIT = 'kg'")


def strip_kg(dom):
    """The one text difference item 6 makes: main/0a12eb6 append ' kg' when no unit is saved."""
    return dom.replace(' kg', '')


# Desktop round 1: a card whose content does not fit (scroll overflow on the card, or a title word wider than the
# title) is the one place this branch may draw differently from an older reference. Read on the REFERENCE render,
# after its DOM and PNG are taken (the title probe restores the style it touches).
NEEDS_FIT_JS = """() => {
  const c = document.querySelector('.progress-bar-card-container');
  if (!c) return false;
  if (c.scrollHeight > c.clientHeight + 0.5 || c.scrollWidth > c.clientWidth + 0.5) return true;
  const t = c.querySelector(':scope > .progress-bar-card-title');
  if (!t) return false;
  const o = t.style.overflowWrap; t.style.overflowWrap = 'normal';
  const range = document.createRange(); range.selectNodeContents(t);
  const edge = t.getBoundingClientRect().left + t.clientLeft + t.clientWidth - parseFloat(getComputedStyle(t).paddingRight);
  const wide = Array.from(range.getClientRects()).some(r => r.right > edge + 0.01); t.style.overflowWrap = o;
  return wide;
}"""


def render_case(browser, bundle, name, fixture, theme, vp, overlay, out_dir, png=True, dom_out=True, extra=None):
    width, height = VIEWPORTS[vp] if isinstance(vp, str) else vp
    config = deep_merge({'width': width, 'height': height, 'rows': fixture['rows'],
                         'objects': deep_merge(fixture.get('objects', {}), overlay), 'strings': strings()}, THEMES[theme])
    for key in ('segment', 'formats', 'noDataView'):
        if key in fixture:
            config[key] = fixture[key]
    config.update(extra or {})
    context, page, errors = make_page(browser, width, height, bundle)
    result = {'case': name, 'pageErrors': errors}
    try:
        page.evaluate('c => PBC.mountVisual(c)', config)
        page.evaluate('PBC.settle()')
        dom = page.evaluate('pbcSerialize()')
        receipts = page.evaluate('({failed: PBC.instances.host.receipts.failed, started: PBC.instances.host.receipts.started, finished: PBC.instances.host.receipts.finished})')
        result.update({'renderingFailed': len(receipts['failed']), 'failedDetail': receipts['failed'], 'started': receipts['started'], 'finished': receipts['finished']})
        if dom_out:
            (out_dir / 'dom').mkdir(parents=True, exist_ok=True)
            (out_dir / 'dom' / f'{name}.txt').write_text(dom)
        result['domSha256'] = sha(dom.encode())
        if png:
            (out_dir / 'png').mkdir(parents=True, exist_ok=True)
            shot = page.screenshot(path=str(out_dir / 'png' / f'{name}.png'))
            result['pngSha256'] = sha(shot)
        result['needsFit'] = page.evaluate(NEEDS_FIT_JS)
    except Exception as error:  # a render exception is a finding, never swallowed silently
        result['exception'] = str(error)
    finally:
        result['pageErrors'] = errors
        context.close()
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--overlay', default='{}')
    ap.add_argument('--extra', default='{}')
    ap.add_argument('--cases', default='')
    ap.add_argument('--fixtures', default='')
    ap.add_argument('--no-png', action='store_true')
    ap.add_argument('--no-dom', action='store_true')
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    overlay = json.loads(args.overlay)
    extra = json.loads(args.extra)
    fixtures = load_fixtures()
    names = args.fixtures.split(',') if args.fixtures else BASELINE_FIXTURES
    filters = [c for c in args.cases.split(',') if c]
    cases = [c for c in case_matrix(names) if not filters or any(f in c[0] for f in filters)]
    bundle = OUT_ROOT / 'bundle' / 'visual.js'
    if not bundle.exists():
        sys.exit(f'missing bundle {bundle}: run node tests/build.cjs first')
    results = []
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=CHROME, headless=True, args=['--no-sandbox'])
        for name, fx, theme, vp in cases:
            results.append(render_case(browser, bundle, name, fixtures[fx], theme, vp, overlay, out_dir, not args.no_png, not args.no_dom, extra))
        browser.close()
    (out_dir / 'results.json').write_text(json.dumps(results, indent=1))
    bad = [r for r in results if r.get('exception') or r.get('pageErrors') or r.get('renderingFailed')]
    print(json.dumps({'cases': len(results), 'withFindings': len(bad), 'out': str(out_dir)}))
    for r in bad:
        print('FINDING', json.dumps({k: r.get(k) for k in ('case', 'exception', 'pageErrors', 'renderingFailed', 'failedDetail')}))


if __name__ == '__main__':
    main()
