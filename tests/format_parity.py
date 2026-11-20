#!/usr/bin/env python3
"""Review 2 findings 1, 2 and 3 (Step 0 shared formatter + one unit-aware formatter): value text vs 97fe576.

  P  prediction: for model formats with no quoted or escaped text and values below 1e300, the row's value pair, its
     accessible name and its tooltip Current/Max items are identical to 97fe576 (the head before this round, built
     from git), with no unit saved and with Value Unit "kg" saved. Corpus: FORMATS x VALUES below, both page modes.
  E  the owner-approved output classes ("match what Power BI prints"), each an exact expected string on all three
     surfaces: a quoted percent sign is text with no x100; quoted text is printed; a huge finite percentage is printed
     in full, never as infinity; a text-only zero section is printed; a saved Value Unit the model already prints is
     printed once; an explicit unit on a unitless model still prints.

  M  review 2 finding 4: the setup message names only the missing field in its full (visible at 300x200), short
     (visible at 90x60, the full text as its tooltip) and accessible forms; with neither value field bound the
     message is today's.

  python3 tests/format_parity.py
Prints the bundle paths and sha256s, "FORMAT P: N/M identical to 97fe576" and "FORMAT E: N/M as expected"; exits 1 on
any miss.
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
PAGES = {'quirks': scrollbars.QUIRKS, 'standards': scrollbars.STANDARDS}
REF = 'ref:97fe576'
FORMATS = [None, '', 'General', '0', '0.0', '0.00', '#,0', '#,0.00', '#,0.###', '0%', '0.0%', '0.00%', '#,0.0%',
           '0.0E+00', '#,0,K', '#,0.0,,M', '0;-0', '0.0;(0.0)', '#,0;(#,0);-', '0.00;-0.00;0', '$#,0.00', '$#,0;($#,0)',
           '€#,0.0', '#,0 €', '0.0 kg', '#,0.0 %', '00000', '#,##0.00;[Red]-#,##0.00']
VALUES = [(12.25, 50), (0, 100), (-3, 87), (1234567.891, 2000000), (0.004, 0.5), (99.95, 100), (1e12, 2e12),
          (-0.5, 1), (45, 87), (1e299, 2e299)]
UNITS = (None, 'kg')
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.instances.host.receipts.licence; }"""
READ = """() => { const r = document.querySelector('.progress-row'); if (!r) return null;
  const divs = Array.from(r.querySelectorAll('div')).filter(e => !e.children.length && e.textContent.trim());
  const pair = divs.map(e => e.textContent).find(t => t.includes(' / ')) || null;
  r.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX: 5, clientY: 5 }));
  const tip = PBC.instances.host.receipts.tooltipShows.slice(-1)[0];
  return { pair, aria: r.getAttribute('aria-label'),
           tip: (tip && tip.items || []).filter(i => i[0] === 'Current' || i[0] === 'Max').map(i => i.join('=')).join(' ; ') }; }"""
# (name, current, max, model format, saved unit, expected pair, expected aria fragment, expected tooltip)
EXPECT = [
    ('quoted percent is text', 12.25, 50, '0.0"%"', None, '12.3% / 50.0%', 'A: 12.3% / 50.0%, ', 'Current=12.3% ; Max=50.0%'),
    ('quoted kg printed', 12.25, 50, '0.0" kg"', None, '12.3 kg / 50.0 kg', 'A: 12.3 kg / 50.0 kg, ', 'Current=12.3 kg ; Max=50.0 kg'),
    ('escaped percent is text', 12.25, 50, '0.0\\%', None, '12.3% / 50.0%', 'A: 12.3% / 50.0%, ', 'Current=12.3% ; Max=50.0%'),
    ('huge finite percent printed, not infinity', 1e308, 1e308, '0.0%', None, None, None, None),
    ('text-only zero section printed', 0, 50, '0;-0;"none"', None, 'none / 50', 'A: none / 50, ', 'Current=none ; Max=50'),
    ('saved unit already printed by the model: once', 12.25, 50, '0.0%', '%', '1225.0% / 5000.0%', 'A: 1225.0% / 5000.0%, ', 'Current=1225.0% ; Max=5000.0%'),
    ('saved kg already quoted by the model: once', 12.25, 50, '0.0" kg"', 'kg', '12.3 kg / 50.0 kg', 'A: 12.3 kg / 50.0 kg, ', 'Current=12.3 kg ; Max=50.0 kg'),
    ('explicit unit on a unitless model still prints', 12.25, 50, '#,0', 'kg', '12 / 50 kg', 'A: 12 / 50 kg, ', 'Current=12 kg ; Max=50 kg'),
]


EMPTY = """() => { const e = document.querySelector('.progress-empty'); if (!e) return null; const t = e.querySelector('.progress-empty-text');
  const vis = t && t.getClientRects().length && getComputedStyle(t).display !== 'none' ? t.textContent : '(hidden)';
  return { visible: vis, title: t ? t.title : '', aria: e.getAttribute('aria-label') || e.textContent }; }"""
BOTH = 'Add Current Value and Max Value fields to display progress bars.'
SETUP = [  # (name, rows, full message, short message)
    ('Current Value only bound', [{'category': 'A', 'current': 5}], 'Add Max Value field to display progress bars.', 'Add Max Value'),
    ('Max Value only bound', [{'category': 'A', 'max': 5}], 'Add Current Value field to display progress bars.', 'Add Current Value'),
    ('neither bound', [{'category': 'A'}], BOTH, None),
]


def setup_checks(page):
    """Finding 4: (ok, total, lines) for the setup message at 300x200 (full) and 90x60 (short)."""
    ok = total = 0
    lines = []
    for name, rows, full, short in SETUP:
        for w, h in ((300, 200), (90, 60)):
            page.set_viewport_size({'width': w, 'height': h})
            page.evaluate(MOUNT, dict(width=w, height=h, rows=rows, objects={}, strings=render.strings(), **render.THEMES['light']))
            r = page.evaluate(EMPTY)
            total += 1
            if w == 300:
                good = r and r['visible'] == full and full in (r['aria'] or '')
            elif short is None:  # neither bound: today's short prompt (never names a single field)
                good = r and 'Current Value' in (r['aria'] or '') and 'Max Value' in (r['aria'] or '')
            else:
                good = r and r['visible'] in (short, '(hidden)') and r['aria'] == full and (r['visible'] == '(hidden)' or r['title'] == full)
            if good:
                ok += 1
            else:
                lines.append(f'  MISS M {name} {w}x{h}: got {r}')
    page.set_viewport_size({'width': 600, 'height': 200})
    return ok, total, lines


def config(cur, mx, fmt, unit, w=600, h=200):
    c = dict(width=w, height=h, rows=[{'category': 'A', 'current': cur, 'max': mx}], strings=render.strings(),
             objects=({'valueSettings': {'valueUnit': unit}} if unit is not None else {}), **render.THEMES['light'])
    if fmt is not None:
        c['formats'] = {'current': fmt, 'max': fmt}
    return c


def open_page(browser, bundle, mode):
    page = browser.new_page(reduced_motion='reduce', viewport={'width': 600, 'height': 200}, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content(PAGES[mode])
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(HERE / 'host.js'))
    render.implicit_unit(page, False)
    return page, errors


def main():
    head = render.OUT_ROOT / 'bundle' / 'visual.js'
    ref = scrollbars.build_ref(REF)
    for which, b in (('head', head), (REF, ref)):
        print(f'BUNDLE {which} {b} sha256 {hashlib.sha256(Path(b).read_bytes()).hexdigest()}')
    p_ok = p_total = e_ok = e_total = m_ok = m_total = 0
    lines, errors = [], []
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for mode in PAGES:
            got = {}
            for which, b in (('head', head), ('ref', ref)):
                page, errs = open_page(browser, b, mode)
                for fmt, (cur, mx), unit in itertools.product(FORMATS, VALUES, UNITS):
                    page.evaluate(MOUNT, config(cur, mx, fmt, unit))
                    got[(which, fmt, cur, mx, unit)] = page.evaluate(READ)
                if which == 'head':
                    m = setup_checks(page)
                    m_ok += m[0]
                    m_total += m[1]
                    lines += [f'{line} [{mode}]' for line in m[2]]
                    for name, cur, mx, fmt, unit, pair, aria, tip in EXPECT:
                        page.evaluate(MOUNT, config(cur, mx, fmt, unit))
                        r = page.evaluate(READ)
                        e_total += 1
                        if pair is None:  # huge finite: digits, no infinity sign, on all three surfaces
                            ok = r['pair'] is not None and all('∞' not in (r[k] or '') and 'Infinity' not in (r[k] or '') for k in ('pair', 'aria', 'tip')) \
                                and r['pair'].split(' / ')[0].replace(',', '').rstrip('%').replace('.', '').isdigit()
                        else:
                            ok = r['pair'] == pair and aria in (r['aria'] or '') and r['tip'] == tip
                        if ok:
                            e_ok += 1
                        else:
                            lines.append(f'  MISS E {mode}/{name}: got {r}')
                errors += errs
                page.close()
            for fmt, (cur, mx), unit in itertools.product(FORMATS, VALUES, UNITS):
                p_total += 1
                a, b = got[('head', fmt, cur, mx, unit)], got[('ref', fmt, cur, mx, unit)]
                if a == b:
                    p_ok += 1
                else:
                    lines.append(f'  DIFFERS P {mode} fmt={fmt!r} {cur}/{mx} unit={unit}: head {a} ref {b}')
        browser.close()
    print(f'FORMAT P: {p_ok}/{p_total} identical to 97fe576 ({len(FORMATS)} formats x {len(VALUES)} value pairs x {len(UNITS)} unit states x 2 pages; '
          f'row pair, accessible name, tooltip)')
    print(f'FORMAT E: {e_ok}/{e_total} as expected; {len(errors)} page errors')
    print(f'FORMAT M: {m_ok}/{m_total} setup messages name only the missing field')
    for line in lines[:30]:
        print(line)
    sys.exit(0 if p_ok == p_total and e_ok == e_total and m_ok == m_total and not errors else 1)


if __name__ == '__main__':
    main()
