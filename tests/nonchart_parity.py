#!/usr/bin/env python3
"""Non-chart states vs main (Desktop round 2, item 2): where main's state already fitted, the render is main's.

States (as in tests/scrollbars.py themed_configs): no data view, no rows, Max Value not bound, both bound with no
valid row. Each x quirks/standards page x light/dark/high contrast x padding 0/8/32 x title on/off x 90x60, 20x20,
110x420, 120x80, 200x150, 300x200, 400x300, 588x617, 1280x400, 1280x720, Chromium with real scrollbars.
"Main fitted" = main's card scrolls in neither direction. For those cases:
  missing-field states   DOM + PNG identical to main
  no valid values        DOM identical to main once each .progress-empty-text is emptied (registered class
                         item2-no-valid-values-text: only the message wording changed)
Prints "NONCHART <state>: main fitted N/M; identical K/N" and exits 1 when any fitted case differs.
  python3 tests/nonchart_parity.py
"""
import hashlib
import itertools
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import scrollbars  # noqa: E402

HERE = Path(__file__).resolve().parent
SIZES = [(90, 60), (20, 20), (110, 420), (120, 80), (200, 150), (300, 200), (400, 300), (588, 617), (1280, 400), (1280, 720)]
STATES = ('state-nodataview', 'state-norows', 'state-nomax', 'state-invalid')
PAGES = {'quirks': scrollbars.QUIRKS, 'standards': scrollbars.STANDARDS}
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.settle(); }"""
READ = """() => { const c = document.querySelector('.progress-bar-card-container');
  const scrolls = c.scrollHeight > c.clientHeight || c.scrollWidth > c.clientWidth;
  const dom = pbcSerialize();
  document.querySelectorAll('.progress-empty-text').forEach(t => t.replaceChildren());
  return { scrolls, dom, domNoText: pbcSerialize() }; }"""


def run(browser, bundle, mode):
    page = browser.new_page(reduced_motion='reduce', viewport={'width': 1280, 'height': 720}, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content(PAGES[mode])
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(HERE / 'host.js'))
    page.add_script_tag(path=str(HERE / 'normalize.js'))
    out = {}
    for cname, size, theme, padv, title in itertools.product(STATES, SIZES, render.THEMES, scrollbars.STATE_PADDINGS, (True, False)):
        rows, objects, extra, _ = scrollbars.objects_for(cname, padv, title)
        config = render.deep_merge({'width': size[0], 'height': size[1], 'rows': rows, 'objects': objects, 'strings': render.strings()},
                                   render.THEMES[theme])
        config.update(extra)
        page.set_viewport_size({'width': max(size[0], 40), 'height': max(size[1], 40)})
        page.evaluate(MOUNT, config)
        png = hashlib.sha256(page.screenshot()).hexdigest()
        r = page.evaluate(READ)
        out[scrollbars.case_name((mode, cname, size, padv, title, theme))] = dict(r, png=png)
    page.close()
    return out, errors


def main():
    head, mainb = render.OUT_ROOT / 'bundle' / 'visual.js', scrollbars.build_ref('main')
    res, errors = {}, []
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for mode in PAGES:
            for which, b in (('head', head), ('main', mainb)):
                o, e = run(browser, b, mode)
                res.setdefault(which, {}).update(o)
                errors += e
        browser.close()
    status = 1 if errors else 0
    fitted_total = same_total = 0
    for state in STATES:
        keys = [k for k in res['main'] if f'/{state}/' in k]
        fitted = [k for k in keys if not res['main'][k]['scrolls']]
        if state == 'state-invalid':
            same = [k for k in fitted if res['head'][k]['domNoText'] == res['main'][k]['domNoText']]
            how = 'DOM identical outside the message text (class item2-no-valid-values-text)'
            textdiff = sum(1 for k in fitted if res['head'][k]['dom'] != res['main'][k]['dom'])
            how += f'; message text differs in {textdiff}/{len(fitted)}'
        else:
            same = [k for k in fitted if res['head'][k]['dom'] == res['main'][k]['dom'] and res['head'][k]['png'] == res['main'][k]['png']]
            how = 'DOM + PNG identical'
        print(f'NONCHART {state}: main fitted {len(fitted)}/{len(keys)}; {how} {len(same)}/{len(fitted)}; '
              f'head scrolls in {sum(1 for k in keys if res["head"][k]["scrolls"])}/{len(keys)}')
        for k in [k for k in fitted if k not in same][:8]:
            print('   DIFFERS', k)
        fitted_total += len(fitted)
        same_total += len(same)
        if len(same) != len(fitted):
            status = 1
    print(f'NONCHART: {same_total}/{fitted_total} main-fitted state renders match main; {len(errors)} page errors')
    sys.exit(status)


if __name__ == '__main__':
    main()
