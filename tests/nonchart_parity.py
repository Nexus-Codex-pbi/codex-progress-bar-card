#!/usr/bin/env python3
"""Non-chart states vs main and vs 0a12eb6 (Desktop round 2, item 2): where the reference's state already fitted,
the render is the reference's.

States (as in tests/scrollbars.py themed_configs): no data view, no rows, Max Value not bound, Current Value not bound
(review 3 finding 5), both bound with no valid row. Each x quirks/standards page x light/dark/high contrast x title on/off x 90x60, 20x20, 110x420, 120x80,
200x150, 300x200, 400x300, 588x617, 1280x400, 1280x720, Chromium with real scrollbars, with Content padding absent
(vs main, which has no such setting) and absent/0/8/32 (vs 0a12eb6, the round-1 head, which has it; built from git into
$PBC_OUT/sb-ref-0a12eb6). "Fitted" = the reference's card scrolls in neither direction. For those cases:
  missing-field states   DOM + PNG identical to main
  no valid values        DOM identical to main once each .progress-empty-text is emptied (registered class
                         item2-no-valid-values-text: only the message wording changed)
  Max / Current Value not bound   the same text-emptied DOM comparison (registered class review2-missing-role-text: the message
                         names only the missing field; nothing bound keeps today's prompt, so no data view and no rows
                         stay DOM + PNG identical)
Review 2 finding 7: a case the reference did NOT fit (its card scrolls) must render exactly as the reference, unless it
is listed in the registered class missing-field-panel-fit, whose test is: the reference card scrolls, the head card
scrolls in neither direction, and the DOM with the message text emptied and the panel's own attributes (style, role,
aria-label, title, aria-hidden on .progress-empty and its descendants), the card's width/height/transform/transform-origin (scaled below its
minimum size), and the title's display, wrapping and ellipsis properties and tooltip (the title shed or
shortened with its tooltip; its text is still compared) and a card aria-label equal to the title text set aside, equals the reference's; and (review 3) the panel's accessible name is exactly the state's full explanation, its
visible children are hidden from assistive technology, and it shows the full message, the short form or nothing. A listed
case the reference already fitted fails, and so does a listed case that no longer passes (stale).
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
STATES = ('state-nodataview', 'state-norows', 'state-nomax', 'state-nocurrent', 'state-invalid')
PAGES = {'quirks': scrollbars.QUIRKS, 'standards': scrollbars.STANDARDS}
REF = 'ref:0a12eb6'
PADS = (None, 0, 8, 32)
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.settle(); }"""
READ = """() => { const c = document.querySelector('.progress-bar-card-container');
  const scrolls = c.scrollHeight > c.clientHeight || c.scrollWidth > c.clientWidth;
  const e = c.querySelector('.progress-empty'), tx = c.querySelector('.progress-empty-text');
  const named = e ? e.getAttribute('aria-label') : null;
  const shown = tx && tx.getClientRects().length && getComputedStyle(tx).display !== 'none' ? tx.textContent : '';
  const hidden = e ? Array.from(e.children).every(k => k.getAttribute('aria-hidden') === 'true') : false;
  const dom = pbcSerialize();
  document.querySelectorAll('.progress-empty-text').forEach(t => t.replaceChildren());
  const domNoText = pbcSerialize();
  document.querySelectorAll('.progress-empty, .progress-empty *').forEach(e => ['style', 'role', 'aria-label', 'title', 'aria-hidden'].forEach(k => e.removeAttribute(k)));
  // the fit's card-level steps: the title shed into the card's aria-label (only when it names the title) and the card
  // scaled below its minimum size (the container's and title's own styles)
  const t = c.querySelector('.progress-bar-card-title');
  if (c.getAttribute('aria-label') && t && c.getAttribute('aria-label') === t.textContent) c.removeAttribute('aria-label');
  ['width', 'height', 'transform', 'transform-origin'].forEach(k => c.style.removeProperty(k));
  if (t) { ['display', 'overflow-wrap', 'white-space', 'overflow', 'text-overflow'].forEach(k => t.style.removeProperty(k)); t.removeAttribute('title'); }
  return { scrolls, dom, domNoText, domPanelless: pbcSerialize(), named, shown, hidden }; }"""


def expected_text(key):
    """Review 3: the exact explanation (the note's accessible name) and the visible forms allowed for a fitted state."""
    t, m = render.strings(), scrollbars.messages()
    if '/state-invalid/' in key:
        return f"{m['invalid']} {t['Visual_NoValid_Detail']}", (m['invalid'], t['Visual_NoValid_Short'], '')
    for state, msg in (('state-nomax', 'missing-max'), ('state-nocurrent', 'missing-current')):
        if f'/{state}/' in key:
            short = t['Visual_EmptyState_Prefix'] + t['Visual_Field_MaxValue' if state == 'state-nomax' else 'Visual_Field_CurrentValue']
            return m[msg], (m[msg], short, '')
    return m['missing'], (m['missing'], t['Visual_EmptyState_Short'], '')


def text_ok(r, key):
    """The fitted panel names the whole explanation once (its visible children hidden from assistive technology) and
    shows the full message, its short form or nothing."""
    name, shown = expected_text(key)
    return r['named'] == name and r['shown'] in shown and r['hidden']


def run(browser, bundle, mode):
    page = browser.new_page(reduced_motion='reduce', viewport={'width': 1280, 'height': 720}, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content(PAGES[mode])
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(HERE / 'host.js'))
    page.add_script_tag(path=str(HERE / 'normalize.js'))
    out = {}
    for cname, size, theme, padv, title in itertools.product(STATES, SIZES, render.THEMES, PADS, (True, False)):
        rows, objects, extra, _ = scrollbars.objects_for(cname, 0 if padv is None else padv, title)
        if padv is None:
            objects.pop('contentPadding')
        config = render.deep_merge({'width': size[0], 'height': size[1], 'rows': rows, 'objects': objects, 'strings': render.strings()},
                                   render.THEMES[theme])
        config.update(extra)
        page.set_viewport_size({'width': max(size[0], 40), 'height': max(size[1], 40)})
        page.evaluate(MOUNT, config)
        png = hashlib.sha256(page.screenshot()).hexdigest()
        r = page.evaluate(READ)
        out[scrollbars.case_name((mode, cname, size, 'absent' if padv is None else padv, title, theme))] = dict(r, png=png)
    page.close()
    return out, errors


def main():
    head, mainb, refb = render.OUT_ROOT / 'bundle' / 'visual.js', scrollbars.build_ref('main'), scrollbars.build_ref(REF)
    for which, b in (('head', head), ('main', mainb), ('ref', refb)):
        print(f'BUNDLE {which} {b} sha256 {hashlib.sha256(Path(b).read_bytes()).hexdigest()}')
    res, errors = {}, []
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for mode in PAGES:
            for which, b in (('head', head), ('main', mainb), ('ref', refb)):
                o, e = run(browser, b, mode)
                res.setdefault(which, {}).update(o)
                errors += e
        browser.close()
    status = 1 if errors else 0
    import json
    reg = json.loads((HERE / 'registered_deltas.json').read_text())['classes']
    fit_cases = set(reg.get('missing-field-panel-fit', {}).get('cases', []))
    for ref, label, keep in (('main', 'main 685abea', lambda k: '/padabsent/' in k), ('ref', '0a12eb6', lambda k: True)):
        fitted_total = same_total = 0
        for state in STATES:
            keys = [k for k in res[ref] if f'/{state}/' in k and keep(k)]
            fitted = [k for k in keys if not res[ref][k]['scrolls']]
            if state in ('state-invalid', 'state-nomax', 'state-nocurrent'):
                same = [k for k in fitted if res['head'][k]['domNoText'] == res[ref][k]['domNoText']]
                textdiff = sum(1 for k in fitted if res['head'][k]['dom'] != res[ref][k]['dom'])
                cls = 'item2-no-valid-values-text' if state == 'state-invalid' else 'review2-missing-role-text'
                how = f'DOM identical outside the message text (class {cls}; text differs in {textdiff}/{len(fitted)})'
            else:
                same = [k for k in fitted if res['head'][k]['dom'] == res[ref][k]['dom'] and res['head'][k]['png'] == res[ref][k]['png']]
                how = 'DOM + PNG identical'
            print(f'NONCHART vs {label} {state}: fitted on {label} {len(fitted)}/{len(keys)}; {how} {len(same)}/{len(fitted)}; '
                  f'head scrolls in {sum(1 for k in keys if res["head"][k]["scrolls"])}/{len(keys)}')
            for k in [k for k in fitted if k not in same][:8]:
                print('   DIFFERS', k)
            fitted_total += len(fitted)
            same_total += len(same)
            if len(same) != len(fitted):
                status = 1
        print(f'NONCHART vs {label}: {same_total}/{fitted_total} fitted state renders match; {len(errors)} page errors')
        if ref != 'main':
            continue
        # finding 7: cases main did not fit
        textless = lambda k: '/state-invalid/' in k or '/state-nomax/' in k or '/state-nocurrent/' in k  # noqa: E731
        unfit = [k for k in res['main'] if keep(k) and res['main'][k]['scrolls']]
        same_u, fixed, bad = [], [], []
        for k in unfit:
            h, m = res['head'][k], res['main'][k]
            if (h['domNoText'] == m['domNoText'] if textless(k) else (h['dom'] == m['dom'] and h['png'] == m['png'])):
                same_u.append(k)
            elif k in fit_cases and not h['scrolls'] and h['domPanelless'] == m['domPanelless'] and text_ok(h, k):
                fixed.append(k)
            else:
                bad.append(k)
        wrongly = sorted(k for k in fit_cases if k in res['main'] and not res['main'][k]['scrolls'])
        stale = sorted(k for k in fit_cases if k in res['main'] and k not in fixed and k not in wrongly)
        print(f'NONCHART vs main, not fitted on main: {len(unfit)}; identical {len(same_u)}; registered missing-field-panel-fit {len(fixed)}; '
              f'unregistered {len(bad)}; listed but fitted on main {len(wrongly)}; stale {len(stale)}')
        for k in bad[:12]:
            print('   UNREGISTERED', k, 'head scrolls' if res['head'][k]['scrolls'] else 'head fits',
                  'text ok' if text_ok(res['head'][k], k) else f"text wrong (named {res['head'][k]['named']!r}, shown {res['head'][k]['shown']!r}, children hidden {res['head'][k]['hidden']})",
                  'panel-less DOM equal' if res['head'][k]['domPanelless'] == res['main'][k]['domPanelless'] else 'panel-less DOM differs')
        for k in wrongly[:8]:
            print('   LISTED BUT FITTED ON MAIN', k)
        for k in stale[:8]:
            print('   STALE', k)
        if bad or wrongly or stale:
            status = 1
        if '--write-registration' in sys.argv:
            print('CANDIDATES ' + json.dumps(sorted(k for k in bad if not res['head'][k]['scrolls'] and text_ok(res['head'][k], k)
                                                    and res['head'][k]['domPanelless'] == res['main'][k]['domPanelless'])))
    sys.exit(status)


if __name__ == '__main__':
    main()
