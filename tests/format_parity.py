#!/usr/bin/env python3
"""Value text against the RECORDED reference (review 3 finding 2; owner decision 2026-11-20 "no comma by default").

  O  oracle: rows sampled from _shared/tests/numberFormat.placement.oracle.json and numberFormat.sweep.extra.json
     (what Microsoft's formattingutils 6.1.2 printed, en-US), every group (exponent, padded, interior, rawText,
     negative, untouched, extra), one row on Current Value and a positive row of the same format on Max Value per
     card, and (fix round 5) every 8th card again with a row of a different format on Max Value. The row's value pair, its accessible name and its tooltip Current/Max items must print the reference, or,
     where the shared formatter differs from it, the text of a NAMED class from _shared/tests/numberFormat.sweep.cjs
     expect() (tests/format_oracle.cjs). No expectation comes from a previous head.
  U  review 3 finding 3: a saved Value Unit is dropped only when the model text already prints it as a whole token
     (at either end, bounded by a space, a digit or the end, same case): g with kg, m with km, t with kt, h with hrs
     still print; kg with kg, % with %, hrs with hrs print once; no unit saved prints none.
  E  owner-approved classes, each an exact string on all three surfaces (review 2), plus the grouping rule: a format
     without a grouping comma prints no thousands separator (0.0 prints 2000 as 2000.0), #,0 groups.
  M  review 2 finding 4: the setup message names only the missing field.

  python3 tests/format_parity.py [--bundle PATH]
Prints the bundle path and sha256 and "FORMAT O/U/E/M" lines; exits 1 on any miss.
"""
import argparse
import collections
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import scrollbars  # noqa: E402

HERE = Path(__file__).resolve().parent
PAGES = {'quirks': scrollbars.QUIRKS, 'standards': scrollbars.STANDARDS}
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
    # owner decision 2026-11-20 ("no comma by default"); the round 3 pin "0.0 prints 2000 as 2,000.0" is withdrawn
    ('0.0 prints no thousands separator', 2000, 4000, '0.0', None, '2000.0 / 4000.0', 'A: 2000.0 / 4000.0, ', 'Current=2000.0 ; Max=4000.0'),
    ('0 prints no thousands separator', 2024, 5000, '0', None, '2024 / 5000', 'A: 2024 / 5000, ', 'Current=2024 ; Max=5000'),
    ('#,0 groups', 2024, 5000, '#,0', None, '2,024 / 5,000', 'A: 2,024 / 5,000, ', 'Current=2,024 ; Max=5,000'),
    ('#,0.0% groups', 20.24, 50, '#,0.0%', None, '2,024.0% / 5,000.0%', 'A: 2,024.0% / 5,000.0%, ', 'Current=2,024.0% ; Max=5,000.0%'),
]
# finding 3: (saved unit, model format, unit printed after the model text?)
UNIT_GRID = [
    ('g', '0.0" kg"', True), ('kg', '0.0" kg"', False), ('KG', '0.0" kg"', True),
    ('m', '0" km"', True), ('km', '0" km"', False),
    ('t', '0" kt"', True), ('kt', '0" kt"', False),
    ('%', '0.0%', False), ('%', '0.0 %', False), (' %', '0.0%', False),
    ('h', '0" hrs"', True), ('hrs', '0" h"', True), ('hrs', '0" hrs"', False),
    ('kg', '"kg "0.0', False), ('g', '"kg "0.0', True), ('kg', '#,0', True), (None, '0.0" kg"', False),
]
ORACLE_PER_GROUP = 32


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


def config(cur, mx, fmt, unit, w=600, h=200, fmt_max=...):
    c = dict(width=w, height=h, rows=[{'category': 'A', 'current': cur, 'max': mx}], strings=render.strings(),
             objects=({'valueSettings': {'valueUnit': unit}} if unit is not None else {}), **render.THEMES['light'])
    fmt_max = fmt if fmt_max is ... else fmt_max
    formats = {k: v for k, v in (('current', fmt), ('max', fmt_max)) if v is not None}
    if formats:
        c['formats'] = formats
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


def node(*args, stdin=None):
    out = subprocess.run(['node', str(HERE / 'format_oracle.cjs'), *args], input=stdin, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def oracle_cards():
    """Per group: the rows the shared formatter prints differently (each in a named class) first, then evenly spaced
    rows, up to ORACLE_PER_GROUP cards; each card pairs a row on Current Value with a positive row of the same format
    on Max Value (the visual draws only rows whose Max is above 0)."""
    rows = node('sample')['rows']
    unnamed = [r for r in rows if r[3] != r[4] and not r[5]]
    cards = []
    for group in dict.fromkeys(r[0] for r in rows):
        mine = [r for r in rows if r[0] == group]
        positive = collections.defaultdict(list)
        for r in rows:
            if isinstance(r[1], (int, float)) and 0 < r[1] < 1e300:
                positive[r[2]].append(r)
        named = [r for r in mine if r[5]]
        step = max(1, len(mine) // ORACLE_PER_GROUP)
        picked, seen = [], set()
        for r in named[:ORACLE_PER_GROUP // 3] + mine[::step]:
            if len(picked) >= ORACLE_PER_GROUP or id(r) in seen:
                continue
            partners = sorted((p for p in positive[r[2]] if p is not r), key=lambda p: (p[0] != group, rows.index(p) % 7))
            if not partners:
                continue
            seen.add(id(r))
            picked.append((r, partners[len(picked) % len(partners)]))
        cards += picked
    # fix round 5 P8 (review 4 mutant m5): cards whose Max Value carries a DIFFERENT format from Current Value, so a
    # max printed through the current format is caught; every 8th card's Current row with a positive row of another
    # format on Max (deterministic)
    others = [r for r in rows if isinstance(r[1], (int, float)) and 0 < r[1] < 1e300]
    cross = []
    for i, (c, _) in enumerate(cards[::8]):
        pool = [p for p in others if p[2] != c[2] and p[4].strip() and p[4] != c[4]]
        if pool:
            cross.append((c, pool[(7 * i) % len(pool)]))
    return cards + cross, unnamed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default=str(render.OUT_ROOT / 'bundle' / 'visual.js'))
    args = ap.parse_args()
    bundle = Path(args.bundle)
    print(f'BUNDLE {bundle} sha256 {hashlib.sha256(bundle.read_bytes()).hexdigest()}')
    cards, unnamed = oracle_cards()
    unit_fmt = node('eval', stdin=json.dumps([[v, f] for _, f, _ in UNIT_GRID for v in (12.25, 50)]))
    o_ok = o_total = u_ok = u_total = e_ok = e_total = m_ok = m_total = 0
    covered = collections.defaultdict(set)
    classes = collections.Counter()
    lines, errors = [], []
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for mode in PAGES:
            page, errs = open_page(browser, bundle, mode)
            for c, m in cards:
                page.evaluate(MOUNT, config(c[1], m[1], c[2], None, fmt_max=m[2]))
                r = page.evaluate(READ)
                ec, em = c[4], m[4]  # the formatter's own text: equal to the reference, or a named class (checked above)
                pair = f'{ec} / {em}'
                o_total += 1
                if not ec.strip() or not em.strip():
                    # round 4 follow-up F1: a reading that prints nothing is absent (tests/reading_cases.py): no pair;
                    # the value alone when only the target is absent; the tooltip leaves the absent item out
                    shown = ec if ec.strip() else ''
                    tip = ' ; '.join(x for x, keep in ((f'Current={ec}', ec.strip()), (f'Max={em}', em.strip())) if keep)
                    aria = r and (r['aria'] or '')
                    good = r and r['pair'] is None and r['tip'] == tip and ' / ' not in aria and (
                        aria.startswith(f'A: {shown}, ') if shown else not aria.startswith('A: ,'))
                    pair = f'(absent: {shown!r})'
                else:
                    good = r and r['pair'] == pair and f'A: {pair}, ' in (r['aria'] or '') and r['tip'] == f'Current={ec} ; Max={em}'
                if good:
                    o_ok += 1
                    if mode == 'standards':
                        for row, measure in ((c, 'current'), (m, 'max')):
                            covered[(row[0], measure)].add((row[1], row[2]))
                            classes[row[5] or 'equal to reference'] += 1
                else:
                    lines.append(f'  MISS O {mode} {c[0]} fmt={c[2]!r} {c[1]}/{m[1]}: want pair {pair!r} (ref {c[3]!r} / {m[3]!r}); got {r}')
            for i, (unit, fmt, printed) in enumerate(UNIT_GRID):
                page.evaluate(MOUNT, config(12.25, 50, fmt, unit))
                r = page.evaluate(READ)
                fc, fm = unit_fmt[2 * i], unit_fmt[2 * i + 1]
                tail = f' {unit}' if printed else ''
                pair = f'{fc} / {fm}{tail}'
                u_total += 1
                if r and r['pair'] == pair and f'A: {pair}, ' in (r['aria'] or '') and r['tip'] == f'Current={fc}{tail} ; Max={fm}{tail}':
                    u_ok += 1
                else:
                    lines.append(f'  MISS U {mode} unit={unit!r} fmt={fmt!r}: want {pair!r}; got {r}')
            m_res = setup_checks(page)
            m_ok += m_res[0]
            m_total += m_res[1]
            lines += [f'{line} [{mode}]' for line in m_res[2]]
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
        browser.close()
    groups = sorted({g for g, _ in covered})
    print(f'FORMAT O: {o_ok}/{o_total} cards print the recorded reference or a named class on the row pair, accessible name '
          f'and tooltip ({len(cards)} cards x 2 pages); oracle rows the formatter prints in no named class: {len(unnamed)}')
    print('FORMAT O rows covered (standards page): ' + ', '.join(
        f'{g} current {len(covered[(g, "current")])} max {len(covered[(g, "max")])}' for g in groups)
        + f'; distinct {len({k for v in covered.values() for k in v})}')
    print('FORMAT O classes: ' + json.dumps(dict(sorted(classes.items()))))
    print(f'FORMAT U: {u_ok}/{u_total} unit cases as expected ({len(UNIT_GRID)} x 2 pages)')
    print(f'FORMAT E: {e_ok}/{e_total} as expected; {len(errors)} page errors')
    print(f'FORMAT M: {m_ok}/{m_total} setup messages name only the missing field')
    for line in lines[:30]:
        print(line)
    sys.exit(0 if o_ok == o_total and not unnamed and u_ok == u_total and e_ok == e_total and m_ok == m_total and not errors else 1)


if __name__ == '__main__':
    main()
