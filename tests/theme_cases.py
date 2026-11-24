#!/usr/bin/env python3
"""Review 3 carried items A, B, C, D against e9c9023 (the head before this round), standards page, real scrollbars.

  A  Automatic follows a dark report page where the Background is painted (transparency < 100) and no Background
     colour was saved or rule-resolved: the card paints #0d0d24 at the saved transparency, the category and values
     text reads >= 4.5:1 on the painted surface, and the default bar / LED marks >= 3:1 against the painted track
     (from pixels). Every other arm is DOM-identical to e9c9023: dark page with #ffffff saved, a saved non-default
     colour (how Power BI hands a card-level fx rule result: resolved into the card objects), light page, forced
     Dark/Light/Neon, Show Background off, transparency 100, high contrast. Rows avoid the warning band so item D does
     not enter these arms.
  B  corner accent arm = min(set size, max(12, floor(shorter inner side / 3))): 300x200 brackets identical to e9c9023; at
     three sizes under 156 px on the shorter side every bracket lies inside the card and the card has no scrollbar.
  C  a colour saved equal to its default counts as set: for each colour, saved-at-default vs absent, under Automatic
     (light and dark page) and forced Dark/Light/Neon, Keep report colours off and on. Absent arms are DOM-identical
     to e9c9023. Saved arms keep the colour, except that a forced mode with Keep OFF may replace a colour that is
     under the contrast floor on its surface (marks 3:1, track and background 1.3:1). Restated desk18 (owner rule
     2026-11-23; Keep report colours removed, its `keep on` arm sets an ignored property): under a forced mode a TEXT
     colour saved at its default goes through forcedInk, keep on or off: kept where it reads 4.5:1, else replaced by
     an ink that reads 4.5:1 (a text kept below 4.5:1 fails).
  D  a DEFAULT bar or LED colour reads >= 3:1 against the track painted, from pixels, wherever the Background is
     painted (transparency 0/30/70) on page greys 0..255 (#ffffff saved, so A stays out); at transparency 100 (no
     Background painted: every legacy report) the render is DOM-identical to e9c9023 and marks under 3:1 are counted
     as OPEN; a painted render whose marks e9c9023 already drew at >= 3:1 is DOM-identical to e9c9023.

  python3 tests/theme_cases.py [--only ABCD] [--bundle PATH]
Prints both bundle paths and sha256s and "THEME A/B/C/D" lines; exits 1 on any failure.
"""
import argparse
import hashlib
import io
import itertools
import math
import re
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import scrollbars  # noqa: E402

HERE = Path(__file__).resolve().parent
REF = 'ref:e9c9023'
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.settle(); }"""
READ = r"""() => { const c = document.querySelector('.progress-bar-card-container'); if (!c) return null;
  const cs = e => e ? getComputedStyle(e) : null;
  const r0 = c.querySelector('.progress-row');
  const w = r0 ? r0.querySelector(':scope > div').lastElementChild : null;
  const rows = Array.from(c.querySelectorAll('.progress-row'));
  const pt = (x, y) => ({ x: Math.round(x), y: Math.round(y) });
  const marks = rows.map(r => { const t = r.querySelector('.progress-track'); if (!t) return null; const b = t.getBoundingClientRect();
    const lit = t.querySelector('span');
    if (lit) { const l = lit.getBoundingClientRect(); return pt(l.left + l.width / 2, l.top + l.height / 2); }
    return pt(b.left + Math.min(b.width * 0.2, 40), b.top + b.height * 0.45); });
  const t0 = r0 && r0.querySelector('.progress-track'); const tb = t0 && t0.getBoundingClientRect();
  const sig = Array.from(c.querySelectorAll('.codex-card-signature')).map(e => { const b = e.getBoundingClientRect(); return [b.left, b.top, b.right, b.bottom, b.width, b.height]; });
  const markCols = rows.map(r => { const f = r.querySelector('.progress-fill');
    if (f) { const m = getComputedStyle(f).backgroundImage.match(/rgba?\([^)]*\)/g); return m && m.length > 1 ? [m[1]] : []; }
    return [...new Set(Array.from(r.querySelectorAll('.progress-track span')).map(s => getComputedStyle(s).backgroundColor))]; }).flat();
  const cb = c.getBoundingClientRect();
  return { dom: pbcSerialize(), bg: cs(c).backgroundColor, cat: r0 ? cs(r0.querySelector('.progress-category'))?.color : null,
           sub: w ? cs(w.children[w.children.length - 1]).color : null, title: cs(c.querySelector('.progress-bar-card-title'))?.color || null,
           track: t0 ? cs(t0).backgroundColor : null, label: r0 ? cs(r0.querySelector('.progress-label'))?.color || null : null,
           lit: r0 ? cs(r0.querySelector('.progress-track span'))?.backgroundColor || null : null,
           litLast: rows.length ? cs(rows[rows.length - 1].querySelector('.progress-track span'))?.backgroundColor || null : null,
           marks, trackPt: tb ? pt(tb.right - Math.max(3, tb.width * 0.03), tb.top + tb.height / 2) : null,
           markCols, sig, card: [cb.left, cb.top, cb.right, cb.bottom], scrolls: c.scrollHeight > c.clientHeight || c.scrollWidth > c.clientWidth }; }"""
ROWS_NO_WARNING = [{'category': 'North', 'current': 50, 'max': 100, 'label': 'Peak'}, {'category': 'South', 'current': 120, 'max': 100},
                   {'category': 'East', 'current': 30, 'max': 100}]
ROWS_ALL_BANDS = [{'category': 'North', 'current': 50, 'max': 100, 'label': 'Peak'}, {'category': 'South', 'current': 95, 'max': 100},
                  {'category': 'East', 'current': 120, 'max': 100}, {'category': 'West', 'current': 30, 'max': 100}]


def solid(c):
    return {'solid': {'color': c}}


def parse_rgb(s):
    """'rgb(a, b, c)' / 'rgba(a, b, c, x)' -> ((r, g, b), alpha)."""
    if not s or not s.startswith('rgb'):
        return None, 0.0
    parts = [p.strip() for p in s[s.index('(') + 1:-1].split(',')]
    return tuple(int(float(p)) for p in parts[:3]), (float(parts[3]) if len(parts) > 3 else 1.0)


def hexrgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def over(fg, alpha, bg):
    return tuple(round(f * alpha + b * (1 - alpha)) for f, b in zip(fg, bg))


COLOUR = re.compile(r'rgba?\([^)]*\)')


def colours_masked(dom):
    """The DOM with every rgb()/rgba() value set aside: what is left differs only if something other than a colour
    changed. Item D raises a default mark colour and what is derived from it (its gradient stops, glow, the percentage
    drawn in the band colour)."""
    return COLOUR.sub('#', dom)


def same_or_d(h, r):
    """'same' (DOM-identical), 'd' (item D only: only colour values differ, e9c9023 drew a default mark under 3:1
    against its painted track and head draws every one at >= 3:1, from pixels), or None."""
    if h['dom'] == r['dom']:
        return 'same'

    def marks(x):  # every drawn default mark colour (fill at its band stop, each lit LED colour) vs the painted track
        cols = [parse_rgb(m)[0] for m in x['markCols'] if parse_rgb(m)[0]]
        lit = [c for c in cols if max(abs(a - b) for a, b in zip(c, x['trackPx'])) > 3]  # an unlit LED block is the track
        return [ratio(c, x['trackPx']) for c in lit] or [99.0]
    mh, mr = marks(h), marks(r)
    if colours_masked(h['dom']) == colours_masked(r['dom']) and min(mr) < 3.0 and min(mh) >= 3.0:
        return 'd'
    return None


MARKS_JS = r"""() => { const c = document.querySelector('.progress-bar-card-container'); if (!c) return null;
  const rows = Array.from(c.querySelectorAll('.progress-row'));
  const COL = /rgba?\([^)]*\)/g;
  const primary = r => { const f = r.querySelector('.progress-fill');
    if (f) { const m = getComputedStyle(f).backgroundImage.match(COL); return m && m.length > 1 ? m[1] : null; }
    const s = r.querySelector('.progress-track span'); return s ? getComputedStyle(s).backgroundColor : null; };
  const outside = c.cloneNode(true); outside.querySelectorAll('.progress-row').forEach(r => r.replaceWith(document.createComment('row')));
  const t0 = rows.length && rows[0].querySelector('.progress-track'); let tb = t0 && t0.getBoundingClientRect();
  // LED: the track paints nothing between blocks, so the painted track is an unlit block (the last block of a row
  // whose last block differs from its first), sampled at its centre
  for (const r of rows) { const sp = Array.from(r.querySelectorAll('.progress-track span'));
    if (sp.length > 1 && getComputedStyle(sp[sp.length - 1]).backgroundColor !== getComputedStyle(sp[0]).backgroundColor) {
      const b = sp[sp.length - 1].getBoundingClientRect(); tb = { right: b.left + b.width / 2 + 3, width: 0, top: b.top, height: b.height }; break; } }
  // the band mark, then each further distinct LED block colour in order (the over-target block; an unlit block is the
  // track colour and never changes)
  const marks = r => { const blocks = Array.from(r.querySelectorAll('.progress-track span')).map(s => getComputedStyle(s).backgroundColor);
    return [primary(r), ...new Set(blocks.slice(1))].filter(Boolean); };
  const texts = r => Array.from(r.querySelectorAll('*')).filter(e => Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim()))
    .map(e => getComputedStyle(e).color);
  return { rows: rows.map(r => ({ primary: primary(r), marks: marks(r), texts: texts(r), tokens: r.outerHTML.match(COL) || [] })), outside: outside.outerHTML,
           trackPt: tb ? { x: Math.round(tb.right - Math.max(3, tb.width * 0.03)), y: Math.round(tb.top + tb.height / 2) } : null }; }"""


def read_marks(page, png):
    """Per row: its band mark (the fill's band stop, or the first LED block) and every colour in its subtree; the card
    outside the rows; and the painted track pixel (row 0's track end, from the screenshot)."""
    m = page.evaluate(MARKS_JS)
    if not m or not m['trackPt']:
        return {'rows': None, 'outside': None, 'trackPx': None}
    img = Image.open(io.BytesIO(png)).convert('RGB')
    p = m['trackPt']
    return {'rows': m['rows'], 'outside': m['outside'],
            'trackPx': img.getpixel((min(max(p['x'], 0), img.width - 1), min(max(p['y'], 0), img.height - 1)))}


def _mix(a, b, t):
    """src/shared/designTokens.ts mix(): channel-linear, Math.round (half up)."""
    return tuple(max(0, min(255, math.floor(x + (y - x) * t + 0.5))) for x, y in zip(a, b))


def band_ink(ref_text, head_text, mark_pairs):
    """A band-coloured text (visual.ts inkOn: the band mark mixed toward black or white in tenths until it reads
    4.5:1) moved with its mark: for some moved mark (ref -> head) the reference text is mix(ref mark, ink, k/10) and
    the head text is mix(head mark, ink, k'/10) for the same ink."""
    for rm, hm in mark_pairs:
        for ink in ((0, 0, 0), (255, 255, 255)):
            if any(_mix(rm, ink, k / 10) == ref_text for k in range(11)) and \
               any(_mix(hm, ink, k / 10) == head_text for k in range(11)):
                return True
    return False


def d_only(h_dom, h_marks, r_dom, r_marks):
    """Item D and nothing else: the DOMs differ only in colour values; the card outside its rows is identical; and in
    every row whose colours changed, at least one of the row's DEFAULT marks (the fill's band stop, or each lit LED
    block colour, the over-target block included) went from under 3:1 to >= 3:1 against the painted track (track pixel
    from the screenshot, the same in both), no changed mark ends under 3:1, and a text colour changes only where it is
    band-coloured. Colours derived from a mark in the same row (gradient stops, glow) move with it. Returns
    (True, rows raised) or (False, reason)."""
    if colours_masked(h_dom) != colours_masked(r_dom):
        return False, 'something other than a colour differs'
    hr, rr = h_marks.get('rows'), r_marks.get('rows')
    if not hr or not rr or len(hr) != len(rr):
        return False, 'rows differ or unreadable'
    if h_marks['outside'] != r_marks['outside']:
        return False, 'the card outside its rows differs'
    if h_marks['trackPx'] != r_marks['trackPx']:
        return False, f"track pixel differs {r_marks['trackPx']} -> {h_marks['trackPx']}"
    raised = 0
    for i, (h, r) in enumerate(zip(hr, rr)):
        if h['tokens'] == r['tokens']:
            continue
        if len(h['marks']) != len(r['marks']) or not r['marks']:
            return False, f'row {i}: colours changed and its marks differ in number'
        moved, up = set(), False
        for a, b in zip(r['marks'], h['marks']):
            if a == b:
                continue
            ra, rb = ratio(parse_rgb(a)[0], r_marks['trackPx']), ratio(parse_rgb(b)[0], h_marks['trackPx'])
            if rb < 3.0:
                return False, f'row {i}: mark {a} ({ra:.2f}:1) -> {b} ({rb:.2f}:1) ends under 3:1'
            up = up or ra < 3.0
            moved.add(parse_rgb(a)[0])
        if not up:
            return False, f"row {i}: colours changed but none of its default marks {r['marks']} went from under 3:1 to >= 3:1"
        pairs = [(parse_rgb(a)[0], parse_rgb(b)[0]) for a, b in zip(r['marks'], h['marks']) if a != b]
        for a, b in zip(r['texts'], h['texts']):
            if a != b and not band_ink(parse_rgb(a)[0], parse_rgb(b)[0], pairs):
                return False, f'row {i}: text colour {a} -> {b} changed and is not band-coloured'
        raised += 1
    if not raised:
        return False, 'colours differ but no row changed'
    return True, raised


def config(rows, objects, page_hex='#ffffff', hc=False, w=640, h=360):
    c = {'width': w, 'height': h, 'rows': rows, 'objects': objects, 'strings': render.strings(), 'pageBackground': page_hex}
    if hc:
        c['highContrast'] = True
    return c


class Renderer:
    def __init__(self, browser, bundle):
        self.page = browser.new_page(reduced_motion='reduce', viewport={'width': 400, 'height': 240}, device_scale_factor=1)
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.set_content(scrollbars.STANDARDS)
        self.page.add_script_tag(path=str(bundle))
        self.page.add_script_tag(path=str(HERE / 'host.js'))
        self.page.add_script_tag(path=str(HERE / 'normalize.js'))
        render.implicit_unit(self.page, False)

    def __call__(self, cfg, pixels=False):
        self.page.set_viewport_size({'width': cfg['width'], 'height': cfg['height']})
        self.page.evaluate(MOUNT, cfg)
        r = self.page.evaluate(READ)
        if pixels and r:
            img = Image.open(io.BytesIO(self.page.screenshot())).convert('RGB')
            px = lambda p: img.getpixel((min(max(p['x'], 0), img.width - 1), min(max(p['y'], 0), img.height - 1)))  # noqa: E731
            r['markPx'] = [px(p) for p in r['marks'] if p]
            r['trackPx'] = px(r['trackPt']) if r['trackPt'] else None
        return r


def part_a(head, ref):
    fails, ok, total = [], 0, 0
    bg = lambda color=None, t=30, show=True: {k: v for k, v in (('transparency', t), ('backgroundColor', solid(color) if color else None), ('show', None if show else False)) if v is not None}  # noqa: E731
    arms = {
        'dark page, unset (changes)': ('#07071a', {'background': bg()}, False),
        'dark page, #ffffff saved': ('#07071a', {'background': bg('#ffffff')}, False),
        'dark page, resolved colour #336699 (fx rule result)': ('#07071a', {'background': bg('#336699')}, False),
        'light page, unset': ('#ffffff', {'background': bg()}, False),
        'dark page, forced Dark': ('#07071a', {'background': bg(), 'codexTheme': {'mode': 'dark'}}, False),
        'dark page, forced Light': ('#07071a', {'background': bg(), 'codexTheme': {'mode': 'light'}}, False),
        'dark page, forced Neon': ('#07071a', {'background': bg(), 'codexTheme': {'mode': 'neon'}}, False),
        'dark page, Show Background off': ('#07071a', {'background': bg(show=False)}, False),
        'dark page, transparency 100': ('#07071a', {}, False),
        'high contrast': ('#000000', {'background': bg()}, True),
    }
    d_moved = []
    for (name, (page_hex, objs, hc)), led in itertools.product(arms.items(), (False, True)):
        objects = render.deep_merge(objs, {'barSettings': {'quantisedMode': led}})
        cfg = config(ROWS_NO_WARNING, objects, page_hex, hc)
        h, r = head(cfg, pixels=True), ref(cfg, pixels=True)
        where = f'{name} / {"LED" if led else "continuous"}'
        total += 1
        if name.endswith('(changes)'):
            col, alpha = parse_rgb(h['bg'])
            surface = over(col, alpha, hexrgb(page_hex)) if col else None
            text = [ratio(parse_rgb(h[k])[0], surface) for k in ('cat', 'sub')] if surface else [0]
            marks = [ratio(m, h['trackPx']) for m in h['markPx']]
            good = col == (13, 13, 36) and abs(alpha - 0.7) < 0.01 and min(text) >= 4.5 and min(marks) >= 3.0
            print(f'THEME A {where}: card {h["bg"]} (e9c9023 {r["bg"]}); text {min(text):.2f}:1 min; default marks vs painted track '
                  f'{min(marks):.2f}:1 min -> {"ok" if good else "FAIL"}')
        else:
            v = same_or_d(h, r)
            good = v is not None
            if v == 'd':
                d_moved.append(where)
        if good:
            ok += 1
        else:
            fails.append(f'  FAIL A {where}')
    print(f'THEME A: {ok}/{total} as expected (1 arm x 2 layouts changes; every other arm DOM-identical to e9c9023, or differing '
          f'only by item D marks raised to 3:1: {len(d_moved)})')
    for w in d_moved:
        print(f'  THEME A item D only: {w}')
    return fails


def part_b(head, ref):
    fails, ok, total = [], 0, 0
    for w, h in ((300, 200), (150, 120), (120, 90), (90, 60)):
        cfg = config(ROWS_NO_WARNING, {}, '#ffffff', w=w, h=h)
        a, b = head(cfg), ref(cfg)
        total += 1
        if (w, h) == (300, 200):
            # The rows below the brackets were re-laid out on purpose by 32bea52 (Fix 2: a short List densifies rows
            # before rows drop), so whole-DOM identity no longer holds at this size; the brackets themselves must not move.
            arm = max((max(e[4], e[5]) for e in a['sig']), default=0)
            good = bool(a['sig']) and a['sig'] == b['sig'] and a['card'] == b['card']
            detail = (f'{len(a["sig"])} bracket parts, longest {arm:.0f}px, '
                      + ('identical to e9c9023' if good else f'DIFFER from e9c9023 {b["sig"]} vs head {a["sig"]}'))
        else:
            L, T, R, B = a['card']
            inside = all(x0 >= L - 0.5 and y0 >= T - 0.5 and x1 <= R + 0.5 and y1 <= B + 0.5 for x0, y0, x1, y1, *_ in a['sig'])
            arm = max((max(e[4], e[5]) for e in a['sig']), default=0)
            arm_ref = max((max(e[4], e[5]) for e in b['sig']), default=0)
            good = inside and not a['scrolls'] and bool(a['sig'])
            detail = f'longest bracket part {arm:.0f}px (e9c9023 {arm_ref:.0f}px), inside the card {inside}, scrollbar {a["scrolls"]}'
        print(f'THEME B {w}x{h}: {detail}')
        if good:
            ok += 1
        else:
            fails.append(f'  FAIL B {w}x{h}: {detail}')
    print(f'THEME B: {ok}/{total} as expected')
    return fails


C_COLOURS = {  # name -> (objects path, default, reader key, floor kind, extra objects)
    'trackColor': ('barSettings', '#eee9dc', 'track', 'chrome', {}),
    'categoryColor': ('valueSettings', '#1a1a1a', 'cat', 'text', {}),
    'valuesColor': ('valueSettings', '#5e5d5a', 'sub', 'text', {}),
    'labelColor': ('valueSettings', '#8a8985', 'label', 'text', {}),
    'titleColor': ('titleSettings', '#1a1a2e', 'title', 'text', {'titleSettings': {'showTitle': True, 'titleText': 'Depots'}}),
    'safeColor': ('zoneSettings', '#007064', 'litLast', 'mark', {'barSettings': {'quantisedMode': True}}),
    'fixedColor': ('zoneSettings', '#130064', 'lit', 'mark', {'barSettings': {'quantisedMode': True}, 'zoneSettings': {'colorMode': 'fixed'}}),
    'backgroundColor': ('background', '#ffffff', 'bg', 'chrome', {'background': {'transparency': 0}}),
    'neonColor': ('codexTheme', '#ac74da', None, 'mark', {}),
}
C_MODES = [('auto', '#ffffff'), ('auto', '#07071a'), ('dark', '#ffffff'), ('light', '#07071a'), ('neon', '#07071a')]
FLOOR = {'text': 4.5, 'mark': 3.0, 'chrome': 1.3}


def part_c(head, ref):
    fails, ok, total = [], 0, 0
    kept = replaced = differs_from_absent = d_only = a_change = 0
    # the first row stays under target: its track's right end is where the painted track is read
    rows = [{'category': 'North', 'current': 50, 'max': 100, 'label': 'Peak'}, {'category': 'South', 'current': 120, 'max': 100}]
    for (name, (obj, default, key, kind, extra)), (mode, page_hex), keep in itertools.product(C_COLOURS.items(), C_MODES, (False, True)):
        theme = {} if mode == 'auto' else {'codexTheme': {'mode': mode, **({'keepReportColours': True} if keep else {})}}
        absent = render.deep_merge(extra, theme)
        saved = render.deep_merge(absent, {obj: {name: solid(default)}})
        where = f'{name} / {mode} on {page_hex} / keep {"on" if keep else "off"}'
        a_head, a_ref = head(config(rows, absent, page_hex), pixels=True), ref(config(rows, absent, page_hex), pixels=True)
        total += 1
        v = same_or_d(a_head, a_ref)
        d_only += v == 'd'
        if v is None and name == 'backgroundColor' and mode == 'auto' and page_hex == '#07071a' and parse_rgb(a_head['bg'])[0] == (13, 13, 36):
            v = 'a'  # painted at 0% with no colour saved on a dark page: item A's one intended change
            a_change += 1
        if v is not None:
            ok += 1
        else:
            fails.append(f'  FAIL C absent arm differs from e9c9023: {where}')
        s = head(config(rows, saved, page_hex))
        differs_from_absent += s['dom'] != a_head['dom']
        if key is None:
            continue
        total += 1
        got, _ = parse_rgb(s[key])
        col, alpha = parse_rgb(s['bg'])
        surface = over(col, alpha, hexrgb(page_hex)) if col else hexrgb(page_hex)
        low = ratio(hexrgb(default), surface) < FLOOR[kind]
        # desk18 restatement (owner rule 2026-11-23; Keep report colours is removed, so `keep on` sets a property the
        # visual ignores): under a forced mode a TEXT colour saved at its default goes through forcedInk: kept where it
        # reads 4.5:1 on its surface, replaced by an ink at 4.5:1 where it does not. Marks and chrome keep the old rule.
        if kind == 'text' and mode != 'auto':
            if got == hexrgb(default) and not low:
                kept += 1
                ok += 1
            elif got != hexrgb(default) and low and round(ratio(got, surface), 2) >= 4.5:
                replaced += 1
                ok += 1
            else:
                fails.append(f'  FAIL C saved-at-default text under {mode}: {where}: painted {s[key]} at {ratio(got, surface):.2f}:1, saved {default} at '
                             f'{ratio(hexrgb(default), surface):.2f}:1 on {surface} (want kept where it reads 4.5:1, else replaced at 4.5:1)')
            continue
        if got == hexrgb(default):
            kept += 1
            ok += 1
            continue
        if mode != 'auto' and not keep and low:
            replaced += 1
            ok += 1
        else:
            fails.append(f'  FAIL C saved-at-default not kept: {where}: painted {s[key]}, saved {default} at '
                         f'{ratio(hexrgb(default), surface):.2f}:1 on {surface}')
    print(f'THEME C: {ok}/{total} as expected; absent arms differing from e9c9023 only by item D marks {d_only}, by item A (dark page, painted, unset) {a_change}; saved-at-default kept {kept}, replaced under a forced mode for low contrast (text through forcedInk, keep on or off; marks and chrome with Keep off) '
          f'{replaced}; saved-at-default arms whose DOM differs from the absent arm {differs_from_absent} '
          f'(the harness tells "saved equal to default" from "absent")')
    return fails


def part_d(head, ref):
    fails, ok, total, open_under = [], 0, 0, 0
    worst = 99.0
    for grey, t, led in itertools.product((0, 32, 64, 96, 128, 160, 192, 224, 255), (0, 30, 70, 100), (False, True)):
        page_hex = '#%02x%02x%02x' % (grey, grey, grey)
        objects = {'barSettings': {'quantisedMode': led}, 'background': {'backgroundColor': solid('#ffffff'), 'transparency': t}}
        cfg = config(ROWS_ALL_BANDS, objects, page_hex)
        h, r = head(cfg, pixels=True), ref(cfg, pixels=True)
        mh = [ratio(m, h['trackPx']) for m in h['markPx']]
        mr = [ratio(m, r['trackPx']) for m in r['markPx']]
        where = f'page {page_hex} / transparency {t} / {"LED" if led else "continuous"}'
        total += 1
        if t == 100:
            good = h['dom'] == r['dom']
            open_under += sum(1 for x in mh if x < 3.0)
        elif min(mr) >= 3.0:
            good = h['dom'] == r['dom'] and min(mh) >= 3.0
        else:
            good = min(mh) >= 3.0
            worst = min(worst, min(mh))
        if good:
            ok += 1
        else:
            fails.append(f'  FAIL D {where}: marks head {[round(x, 2) for x in mh]} e9c9023 {[round(x, 2) for x in mr]} DOM same {h["dom"] == r["dom"]}')
    print(f'THEME D: {ok}/{total} as expected (painted Background: every default mark >= 3:1 against the painted track from pixels, '
          f'lowest corrected {worst:.2f}:1; transparency 100: DOM-identical to e9c9023); OPEN at transparency 100: {open_under} default marks under 3:1')
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='ABCD')
    ap.add_argument('--bundle', default=str(render.OUT_ROOT / 'bundle' / 'visual.js'))
    args = ap.parse_args()
    bundle, refb = Path(args.bundle), scrollbars.build_ref(REF)
    for k, b in (('head', bundle), (REF, refb)):
        print(f'BUNDLE {k} {b} sha256 {hashlib.sha256(Path(b).read_bytes()).hexdigest()}')
    fails = []
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        head, ref = Renderer(browser, bundle), Renderer(browser, refb)
        for part, fn in (('A', part_a), ('B', part_b), ('C', part_c), ('D', part_d)):
            if part in args.only:
                fails += fn(head, ref)
        errors = head.errors + ref.errors
        browser.close()
    print(f'THEME page errors: {len(errors)}')
    for f in fails[:200]:
        print(f)
    sys.exit(1 if fails or errors else 0)


if __name__ == '__main__':
    main()
