#!/usr/bin/env python3
"""Fix round 5 P6: selection behaves as Power BI's own visuals (owner, 2026-11-21: "follow same actions as power bi
visuals do"). The reference is Microsoft's sample bar chart (github.com/microsoft/PowerBI-visuals-sampleBarChart,
src/barChart.ts): a click on a bar selects it, Ctrl keeps the others; a click on the background clears; while a
selection exists the selected bars are drawn at opacity 1 (solidOpacity) and the others at 0.4 (transparentOpacity);
the state is re-read from the selection manager (getSelectionIds, registerOnSelectCallback).

Checks (list, grid, LED list x Light, Dark, high contrast where it applies x both pages):
  S1  a left click on empty space and on each padding strip calls selectionManager.clear() and removes the dimming;
      a right click there still opens the context menu (showContextMenu with no identity)
  S2  with a row selected, that row is at full strength and every other row is dimmed by opacity; with no selection no
      row carries an opacity (the DOM equals the card that was never clicked)
  S3  the dimming follows the selection manager: an update with a selection equals a fresh mount that restores the
      same selection (getSelectionIds), and a host-side selection (registerOnSelectCallback) dims the same way
  S4  Ctrl click and Shift click add a row; a plain click on the only selected row clears the selection
  S5  dimming never changes a colour value (every element's computed colours equal the unselected card's) and every
      dimmed row's text reads at 3:1 or more against what it sits on, in Light and Dark; high contrast uses no opacity
      and marks the selected rows with an inset bar in the system foreground colour instead

  python3 tests/selection_cases.py [--bundle PATH]
Prints the bundle path and sha256 and a "SELECTION" line per check; exits 1 on any miss.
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
ROWS = [{'category': 'North', 'current': 50, 'max': 100}, {'category': 'East', 'current': 120, 'max': 100},
        {'category': 'South', 'current': 20, 'max': 100, 'label': 'behind'}, {'category': 'West', 'current': 80, 'max': 100}]
LAYOUTS = {'list': {'layout': 'list', 'quantisedMode': False}, 'grid': {'layout': 'grid', 'quantisedMode': False},
           'led-list': {'layout': 'list', 'quantisedMode': True}}
THEMES = ('light', 'dark', 'hc')

STATE = """() => Array.from(document.querySelectorAll('.progress-row')).map(r => ({
  opacity: r.style.opacity, shadow: r.style.boxShadow }))"""
CLICK_ROW = """([i, mods]) => { const r = document.querySelectorAll('.progress-row')[i];
  r.dispatchEvent(new MouseEvent('click', Object.assign({ bubbles: true, cancelable: true, button: 0 }, mods))); }"""
EMPTY_POINTS = """() => {
  const c = document.querySelector('.progress-bar-card-container');
  const r = c.getBoundingClientRect(), cs = getComputedStyle(c), px = v => parseFloat(v) || 0;
  const k = c.offsetWidth ? r.width / c.offsetWidth : 1;
  const L = r.left + c.clientLeft * k, T = r.top + c.clientTop * k, R = L + c.clientWidth * k, B = T + c.clientHeight * k;
  const pts = { empty: [(L + R) / 2, B - 3] };
  if (px(cs.paddingTop) >= 8) Object.assign(pts, {
    top: [(L + R) / 2, T + px(cs.paddingTop) * k / 2], left: [L + px(cs.paddingLeft) * k / 2, (T + B) / 2],
    right: [R - px(cs.paddingRight) * k / 2, (T + B) / 2] });
  return pts; }"""
CLICK_AT = """([x, y, type]) => { const hit = document.elementFromPoint(x, y);
  const rec = PBC.instances.host.receipts, c0 = rec.clearCalls, m0 = rec.contextMenus.length, s0 = rec.selectCalls.length;
  hit.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: y, button: type === 'click' ? 0 : 2 }));
  return { hit: hit.className || hit.tagName, inRow: !!hit.closest('.progress-row'), clear: rec.clearCalls - c0,
           select: rec.selectCalls.length - s0, menus: rec.contextMenus.slice(m0) }; }"""
SETTLE = """async () => { await new Promise(r => setTimeout(r, 30)); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }"""
# every element's computed colours and the row opacities (S5: dimming is opacity only)
COLOURS = """() => Array.from(document.querySelectorAll('#host *')).map(e => { const s = getComputedStyle(e);
  return [s.color, s.backgroundColor, s.borderTopColor, s.fill].join('|'); })"""
# S5 contrast: each dimmed row's text leaves, the ink and what it sits on composited at the row's opacity over the
# surface the card shows (container background over the page)
CONTRAST = """() => {
  const parse = v => { const m = /rgba?\\(([^)]+)\\)/.exec(v || ''); if (!m) return null;
    const p = m[1].split(',').map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const over = (top, under) => [0, 1, 2].map(i => top[i] * top[3] + under[i] * (1 - top[3])).concat([1]);
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const page = parse(getComputedStyle(document.body).backgroundColor) || [255, 255, 255, 1];
  const card = over(parse(getComputedStyle(document.querySelector('.progress-bar-card-container')).backgroundColor) || [0, 0, 0, 0], page);
  const out = [];
  for (const row of document.querySelectorAll('.progress-row')) {
    const a = parseFloat(row.style.opacity || '1');
    if (a >= 1) continue;
    for (const e of row.querySelectorAll('*')) {
      if (e.children.length || !e.textContent.trim()) continue;
      let back = [0, 0, 0, 0];
      for (let p = e; p && p !== row.parentElement; p = p.parentElement) { const b = parse(getComputedStyle(p).backgroundColor);
        if (b && b[3] > 0) { back = b; break; } }
      const ink = parse(getComputedStyle(e).color);
      const flatBack = over(back, card), flatInk = over(ink, flatBack);
      const seenInk = over(flatInk.slice(0, 3).concat([a]), card), seenBack = over(flatBack.slice(0, 3).concat([a]), card);
      out.push({ text: e.textContent.trim().slice(0, 24), full: ratio(flatInk, flatBack), dimmed: ratio(seenInk, seenBack), opacity: a });
    }
  }
  return out; }"""


def cfg(theme, lay, extra=None, selected=None, padding=False):
    objects = {'barSettings': LAYOUTS[lay]}
    if padding:
        objects['contentPadding'] = {'top': 16, 'right': 16, 'bottom': 16, 'left': 16}
    c = dict(width=760 if lay == 'grid' else 600, height=420, rows=ROWS, objects=objects, strings=render.strings(), **render.THEMES[theme])
    if selected is not None:
        c['selected'] = selected
    if extra:
        c.update(extra)
    return c


def dimmed(state, keep):
    """True when exactly the rows in `keep` are at full strength and every other row is dimmed below 1."""
    for i, s in enumerate(state):
        full = s['opacity'] in ('', '1')
        if (i in keep) != full:
            return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default=str(render.OUT_ROOT / 'bundle' / 'visual.js'))
    args = ap.parse_args()
    bundle = Path(args.bundle)
    print(f'BUNDLE {bundle} sha256 {hashlib.sha256(bundle.read_bytes()).hexdigest()}')
    res = {k: [0, 0] for k in ('S1', 'S2', 'S3', 'S4', 'S5')}
    lines, errors, low = [], [], []

    def score(key, good, where, why):
        res[key][1] += 1
        if good:
            res[key][0] += 1
        else:
            lines.append(f'  MISS {key} {where}: {why}')

    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for mode, html in (('quirks', scrollbars.QUIRKS), ('standards', scrollbars.STANDARDS)):
            page = browser.new_page(reduced_motion='reduce', viewport={'width': 800, 'height': 460}, device_scale_factor=1)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(html)
            page.add_script_tag(path=str(bundle))
            page.add_script_tag(path=str(HERE / 'host.js'))
            page.add_script_tag(path=str(HERE / 'normalize.js'))
            render.implicit_unit(page, False)
            for lay in LAYOUTS:
                for theme in THEMES:
                    where = f'{mode} {lay} {theme}'
                    hc = theme == 'hc'
                    # the card nobody clicked: reference DOM and colours
                    page.evaluate(MOUNT, cfg(theme, lay))
                    plain_dom = page.evaluate('pbcSerialize()')
                    plain_colours = page.evaluate(COLOURS)
                    # S2: one row selected
                    page.evaluate(CLICK_ROW, [1, {}])
                    page.evaluate(SETTLE)
                    st = page.evaluate(STATE)
                    if hc:
                        good = all(s['opacity'] == '' for s in st) and bool(st[1]['shadow']) and not any(s['shadow'] for i, s in enumerate(st) if i != 1)
                        score('S5', good, where, f'high contrast cue: {st}')
                    else:
                        score('S2', dimmed(st, {1}), where, f'one row selected: {st}')
                        # S5: colours unchanged, text >= 3:1 (or its own contrast where that is under 3:1)
                        col = page.evaluate(COLOURS)
                        score('S5', col == plain_colours, where, 'a computed colour changed under selection')
                        for c in page.evaluate(CONTRAST):
                            need = min(3.0, c['full']) - 1e-6
                            score('S5', c['dimmed'] >= need, where, f'dimmed text {c}')
                            low.append(c['dimmed'])
                    selected_dom = page.evaluate('pbcSerialize()')
                    # S3a: an update keeps the selection; a fresh mount restoring it draws the same DOM
                    page.evaluate("() => PBC.updateVisual('host', {})")
                    page.evaluate(SETTLE)
                    upd = page.evaluate('pbcSerialize()')
                    page.evaluate(MOUNT, cfg(theme, lay, selected=[1]))
                    fresh = page.evaluate('pbcSerialize()')
                    # (each S3 check also needs the selection to show at all, so a card that never dims cannot pass it)
                    shows = selected_dom != plain_dom
                    score('S3', shows and upd == selected_dom == fresh, where,
                          f'update / fresh mount with the selection restored differ (selection shown {shows})')
                    # S3b: a host-side selection (bookmark) through registerOnSelectCallback
                    page.evaluate(MOUNT, cfg(theme, lay))
                    page.evaluate("() => PBC.hostSelect('host', [1])")
                    page.evaluate(SETTLE)
                    score('S3', shows and page.evaluate('pbcSerialize()') == selected_dom, where,
                          f'host-side selection draws differently (selection shown {shows})')
                    # S1: empty space clears; context menu there still opens
                    page.evaluate(MOUNT, cfg(theme, lay, padding=True))
                    plain_padded = page.evaluate('pbcSerialize()')
                    for name, (x, y) in page.evaluate(EMPTY_POINTS).items():
                        page.evaluate(CLICK_ROW, [1, {}])
                        page.evaluate(SETTLE)
                        r = page.evaluate(CLICK_AT, [x, y, 'click'])
                        page.evaluate(SETTLE)
                        cleared = page.evaluate('pbcSerialize()') == plain_padded
                        score('S1', not r['inRow'] and r['clear'] == 1 and r['select'] == 0 and cleared, f'{where} {name}',
                              f'click on {r["hit"]}: clear {r["clear"]}, select {r["select"]}, dimming removed {cleared}')
                        m = page.evaluate(CLICK_AT, [x, y, 'contextmenu'])
                        score('S1', len(m['menus']) == 1 and m['menus'][0]['empty'], f'{where} {name} menu', f'context menu {m["menus"]}')
                    if hc:
                        continue
                    # S4: Ctrl and Shift add; clicking the only selected row clears
                    page.evaluate(MOUNT, cfg(theme, lay))
                    page.evaluate(CLICK_ROW, [0, {}])
                    page.evaluate(CLICK_ROW, [2, {'ctrlKey': True}])
                    page.evaluate(CLICK_ROW, [3, {'shiftKey': True}])
                    page.evaluate(SETTLE)
                    st = page.evaluate(STATE)
                    score('S4', dimmed(st, {0, 2, 3}), where, f'Ctrl + Shift multi-select: {st}')
                    page.evaluate(CLICK_ROW, [1, {}])
                    page.evaluate(SETTLE)
                    rec0 = page.evaluate('PBC.instances.host.receipts.clearCalls')
                    page.evaluate(CLICK_ROW, [1, {}])
                    page.evaluate(SETTLE)
                    rec1 = page.evaluate('PBC.instances.host.receipts.clearCalls')
                    score('S4', rec1 == rec0 + 1 and page.evaluate('pbcSerialize()') == plain_dom, where,
                          f'second click on the only selected row: clear calls {rec1 - rec0}, dimming removed {page.evaluate("pbcSerialize()") == plain_dom}')
                    # S2: no selection, no dimming: the cleared card equals the card nobody clicked
                    score('S2', page.evaluate('pbcSerialize()') == plain_dom, where, 'cleared card differs from the unclicked card')
            page.close()
        browser.close()
    for k, (a, b) in res.items():
        print(f'SELECTION {k}: {a}/{b}')
    if low:
        print(f'SELECTION S5 lowest dimmed text contrast {min(low):.2f}:1 over {len(low)} text leaves (Light and Dark)')
    print(f'SELECTION: {sum(a for a, _ in res.values())}/{sum(b for _, b in res.values())} checks (3 layouts x 3 themes x 2 pages); {len(errors)} page errors')
    for line in lines[:40]:
        print(line)
    sys.exit(0 if all(a == b for a, b in res.values()) and not errors else 1)


if __name__ == '__main__':
    main()
