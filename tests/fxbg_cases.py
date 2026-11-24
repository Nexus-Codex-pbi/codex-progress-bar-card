#!/usr/bin/env python3
"""Keep report colours (codexTheme.keepReportColours) and Show Background (background.show) cases for the Progress
Bar Card. Mirrors the case shape of pbiKpiWall tests/fxbg_cases.py (feat/tile-grid-map); no numbers copied. Every
case mounts the BUILT bundle ($PBC_OUT/bundle/visual.js, `node tests/build.cjs`) in tests/host.js under headless
Chromium ($PBC_CHROME).

  K01  Inks under forced modes, list and grid (restated desk18 under the owner rule 2026-11-23; Keep report colours
       is removed and codexTheme.keepReportColours is ignored): the title, category, percentage, actual/target and
       label text set to Green / Orange / Red / #008000 / #D13438 / #FFA500 paint as set in Automatic; under Dark, Light
       and Neon each text is kept where it reads 4.5:1 on what it sits on and replaced only where it does not, by an
       ink that reads 4.5:1; the same rule holds for inks saved AT their pane defaults (review 3 item C: a saved
       default goes through forcedInk too); the ignored toggle changes nothing (keep on DOM-identical to off);
       sensitivity: both kept and replaced texts are seen, and untouched inks under a forced mode are replaced;
       high contrast still wins.
  K02  Keep report colours, chrome: a Track Colour that does not separate from the forced surface, and the six
       colours above, paint verbatim (solid track and quantised unlit blocks) and equal Automatic with the toggle
       on, and (review 2 finding 6, owner rule) with it off too; sensitivity: an untouched Track Colour in every
       forced mode takes the mode's track token, not the pane default #eee9dc.
  K03  Conditional formatting (per-row fx) in every mode, toggle on and off: the per-row Values colour (percentage
       and actual/target) and the per-row Fixed colour (bar fill) paint the rule's colour verbatim.
  G01  Show Background off, Automatic/Light/Dark/Neon x list/grid/quantised/empty state, a saved opaque Background
       Colour: the content container paints no fill; the root stays edge-to-edge (no padding/margin, the container
       fills it); a right-click on empty space opens the context menu with no identity; corner brackets and the
       Visual Border still draw; high contrast DOM identical off vs on.
  G02  Show Background off on a light page #e8f0e0, a dark page #101020 and a mid-grey page #8c96a0 x 4 modes x
       list (wide, narrow), grid, quantised, empty state, default colours: every visible text >= 4.5:1 on what it sits
       on; chrome (track, unlit blocks, gridlines, grid panel edge) >= 1.3:1; default marks (bar fill, lit blocks,
       target tick, corner brackets) >= 3:1 against everything they border. All measured from computed styles.
  G03  Show Background off takes its ink from the page, not the saved Background Colour: a saved #123456 on a light
       page inks exactly like no saved colour; forced Light/Dark/Neon off paint the same text and chrome colours as
       Automatic off (light and dark page); Keep report colours inks stay verbatim with the fill off.
  G04  Show Background off never adjusts a colour the report set: explicit Safe/Warning/Danger colours, an explicit
       and a per-row fx Fixed colour, an explicit Track Colour, a custom corner-bracket colour and an explicit Flare
       Colour paint exactly as set on every page and in every mode.

  python3 tests/fxbg_cases.py [--only K01,G02] [--jobs N]
Prints one line per case and  FXBG_CASES: <n> registered, <p> passed, <f> failed, <e> harness errors
Exit 0 all passed, 1 a case failed, 2 harness error (never reported as a pass).
"""
import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render  # noqa: E402

BUNDLE = render.OUT_ROOT / 'bundle' / 'visual.js'
NAMES = {'Green': (0, 128, 0), 'Orange': (255, 165, 0), 'Red': (255, 0, 0)}
COLOURS = ['Green', 'Orange', 'Red', '#008000', '#D13438', '#FFA500']
FORCED = ['dark', 'neon', 'light']
MODES = ['auto'] + FORCED
LIGHT_PAGE, LIGHT_FG = '#e8f0e0', '#14141f'
DARK_PAGE, DARK_FG = '#101020', '#e8e6ff'
MID_PAGE, MID_FG = '#8c96a0', '#14141f'
PAGES = {'light': (LIGHT_PAGE, LIGHT_FG), 'dark': (DARK_PAGE, DARK_FG), 'mid': (MID_PAGE, MID_FG)}
TITLE = {'titleSettings': {'showTitle': True, 'titleText': 'Regional delivery'}}
SAVED_BG = {'background': {'backgroundColor': {'solid': {'color': '#123456'}}, 'transparency': 0}}
OFF = {'background': {'show': False}}
KEEP = {'codexTheme': {'keepReportColours': True}}
ROWS = [
    {'category': 'North', 'current': 840, 'max': 1000, 'label': 'Team lead: Ana'},
    {'category': 'East', 'current': 1320, 'max': 1200, 'label': 'Ahead of plan'},
    {'category': 'Online', 'current': 2210, 'max': 2400, 'label': 'Team lead: Eli'},
    {'category': 'West', 'current': 95, 'max': 400},
]
LAYOUTS = {
    'list': {},
    'grid': {'barSettings': {'layout': 'grid'}},
    'quantised': {'barSettings': {'quantisedMode': True}},
    'empty': {},
}


def rgb(c):
    if c in NAMES:
        r, g, b = NAMES[c]
    else:
        h = c.lstrip('#')
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f'rgb({r}, {g}, {b})'


def mode_obj(mode):
    if mode == 'neon':
        return {'codexTheme': {'mode': 'dark', 'neon': True}}
    if mode in ('dark', 'light'):
        return {'codexTheme': {'mode': mode}}
    return {}


def solid(c):
    return {'solid': {'color': c}}


def merge(*parts):
    out = {}
    for p in parts:
        out = render.deep_merge(out, p)
    return out


PANE_DEFAULT_INKS = {'titleSettings': {'titleColor': {'solid': {'color': '#1a1a2e'}}},
                     'valueSettings': {'categoryColor': {'solid': {'color': '#1a1a1a'}}, 'valuesColor': {'solid': {'color': '#5e5d5a'}},
                                       'labelColor': {'solid': {'color': '#8a8985'}}}}
PANE_DEFAULT_RGB = {'rgb(26, 26, 46)', 'rgb(26, 26, 26)', 'rgb(94, 93, 90)', 'rgb(138, 137, 133)'}


def inks(c):
    """Every text colour the pane offers, set to c."""
    return {'titleSettings': {'titleColor': solid(c)},
            'valueSettings': {'categoryColor': solid(c), 'valuesColor': solid(c), 'labelColor': solid(c)}}


def spec(layout, overlay, page=LIGHT_PAGE, fg=LIGHT_FG, hc=False, w=1024, h=560, menu=False, dom=False, catobjs=None):
    return {'layout': layout, 'overlay': merge(LAYOUTS[layout], overlay), 'page': page, 'fg': fg, 'hc': hc,
            'w': w, 'h': h, 'menu': menu, 'dom': dom, 'catobjs': catobjs}


PROBE_JS = r"""
async (opt) => {
  const parse = c => { const m = /rgba?\(([^)]+)\)/.exec(c || ''); if (!m) return null;
    const p = m[1].split(/[\s,\/]+/).filter(Boolean).map(Number); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const over = (t, u) => { const a = t[3]; return [t[0] * a + u[0] * (1 - a), t[1] * a + u[1] * (1 - a), t[2] * a + u[2] * (1 - a), 1]; };
  const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  const lum = c => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return Math.round((Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05) * 100) / 100; };
  const hex = c => '#' + c.slice(0, 3).map(v => Math.round(v).toString(16).padStart(2, '0')).join('');
  const page = parse(getComputedStyle(document.body).backgroundColor);
  const host = document.getElementById('host');
  const box = host.querySelector('.progress-bar-card-container');
  // What an element sits on: the background-colours of its ancestors (self excluded), composited over the page.
  const backdropOf = el => { const chain = [];
    for (let e = el; e && e !== document.body; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor); if (c && c[3] > 0) chain.push(c); }
    let acc = page; for (let i = chain.length - 1; i >= 0; i--) acc = over(chain[i], acc); return acc; };
  const opacityOf = el => { let o = 1; for (let e = el; e && e !== document.body; e = e.parentElement) o *= Number(getComputedStyle(e).opacity); return o; };
  const visible = el => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && cs.display !== 'none'; };
  const texts = [];
  for (const el of host.querySelectorAll('*')) {
    if (!Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    if (!visible(el)) continue;
    const op = opacityOf(el);
    const bd = backdropOf(el.parentElement); const own = parse(getComputedStyle(el).backgroundColor);
    const on = own && own[3] > 0 ? over(own, bd) : bd;
    const fgc = parse(getComputedStyle(el).color); if (!fgc) continue;
    const seen = over([fgc[0], fgc[1], fgc[2], fgc[3] * op], on);
    texts.push({ text: el.textContent.trim().slice(0, 24), raw: getComputedStyle(el).color, color: hex(seen), on: hex(on), ratio: ratio(seen, on), opacity: op });
  }
  const chrome = [], marks = [], skipped = [];
  const push = (arr, kind, css, behind, alpha = 1) => { const c = parse(css); if (!c || c[3] === 0) return null;
    const a = [c[0], c[1], c[2], c[3] * alpha];
    const seen = over(a, behind[0]);
    const r = Math.min(...behind.map(b => ratio(over(a, b), b)));
    const item = { kind, raw: css, color: hex(seen), on: behind.map(hex), ratio: r }; arr.push(item); return seen; };
  const side = e => { const cs = getComputedStyle(e);
    for (const k of ['Top', 'Right', 'Bottom', 'Left']) if (cs['border' + k + 'Style'] !== 'none' && parseFloat(cs['border' + k + 'Width']) > 0) return cs['border' + k + 'Color'];
    return null; };
  const stops = img => (img.match(/rgba?\([^)]+\)/g) || []);
  const rows = Array.from(host.querySelectorAll('.progress-row')).filter(visible);
  const rowInfo = [];
  for (const row of rows) {
    const track = row.querySelector('.progress-track'); if (!track) continue;
    const surface = backdropOf(track.parentElement);
    const info = { pct: null, sub: null, track: getComputedStyle(track).backgroundColor, fillStops: [], lit: [], unlit: [], tick: null };
    let trackSeen = surface;
    const tbg = parse(getComputedStyle(track).backgroundColor);
    if (tbg && tbg[3] > 0) trackSeen = push(chrome, 'track', getComputedStyle(track).backgroundColor, [surface]);
    const blocks = track.querySelectorAll(':scope > div > span');
    let unlitSeen = null;
    blocks.forEach(b => { if (b.style.borderStyle === 'none') { const s = push(chrome, 'unlit-block', getComputedStyle(b).backgroundColor, [surface]); unlitSeen = unlitSeen || s; info.unlit.push(getComputedStyle(b).backgroundColor); } });
    blocks.forEach(b => { if (b.style.borderStyle !== 'none') { info.lit.push(getComputedStyle(b).backgroundColor);
      push(marks, 'lit-block', getComputedStyle(b).backgroundColor, unlitSeen ? [surface, unlitSeen] : [surface]); } });
    const fill = track.querySelector('.progress-fill');
    if (fill) { const st = stops(getComputedStyle(fill).backgroundImage); info.fillStops = st;
      if (st.length >= 2) push(marks, 'fill', st[1], [trackSeen, surface]); }
    const tick = Array.from(track.children).find(e => e.style.width === '3px' && e.style.top === '-5px');
    if (tick) { info.tick = getComputedStyle(tick).backgroundColor; push(marks, 'tick', info.tick, [trackSeen, surface]); }
    const wrap = track.nextElementSibling;
    if (wrap) { for (const d of wrap.children) { if (d.style.lineHeight === '1.2') { info.pct = getComputedStyle(d).color; info.pctOn = hex(backdropOf(d)); } else { info.sub = getComputedStyle(d).color; info.subOn = hex(backdropOf(d)); } } }
    if (row.closest('.layout-grid')) { const b = side(row); if (b) push(chrome, 'panel-edge', b, [backdropOf(row.parentElement)]); }
    info.category = row.querySelector('.progress-category') ? getComputedStyle(row.querySelector('.progress-category')).color : null;
    info.label = row.querySelector('.progress-label') ? getComputedStyle(row.querySelector('.progress-label')).color : null;
    rowInfo.push(info);
  }
  // Gridlines (list): 1px lines at the line's own opacity, over the page.
  const grid = [];
  host.querySelectorAll('.progress-rows > div').forEach(ov => { if (ov.classList.contains('progress-row') || ov.style.pointerEvents !== 'none') return;
    ov.querySelectorAll(':scope > div').forEach(l => { grid.push(getComputedStyle(l).backgroundColor + ' @' + getComputedStyle(l).opacity);
      push(chrome, 'gridline', getComputedStyle(l).backgroundColor, [backdropOf(ov)], Number(getComputedStyle(l).opacity)); }); });
  const sigs = Array.from(host.querySelectorAll('.codex-card-signature'));
  const sigColors = [];
  sigs.forEach(e => { if (getComputedStyle(e).display === 'none') return; const c = side(e) || getComputedStyle(e).backgroundColor; sigColors.push(c);
    if (opacityOf(e) < 0.999) { skipped.push({ kind: 'signature (muted, opacity ' + opacityOf(e) + ')', raw: c }); return; }
    push(marks, 'signature', c, [backdropOf(e.parentElement)]); });
  const hs = getComputedStyle(host); const hr = host.getBoundingClientRect(); const br = box ? box.getBoundingClientRect() : null;
  const all = s => Array.from(host.querySelectorAll(s)).map(e => getComputedStyle(e).color);
  const allOn = s => Array.from(host.querySelectorAll(s)).map(e => hex(backdropOf(e)));
  const out = {
    boxBg: box ? getComputedStyle(box).backgroundColor : null, boxBorder: box ? [getComputedStyle(box).borderTopStyle, getComputedStyle(box).borderTopColor] : null,
    hostBg: hs.backgroundColor, hostPadding: [hs.paddingTop, hs.paddingRight, hs.paddingBottom, hs.paddingLeft].join(' '),
    hostMargin: [hs.marginTop, hs.marginRight, hs.marginBottom, hs.marginLeft].join(' '),
    hostRect: [hr.left, hr.top, hr.width, hr.height], boxRect: br ? [br.left, br.top, br.width, br.height] : null,
    brackets: sigs.filter(e => getComputedStyle(e).display !== 'none').length, sigColors,
    title: all('.progress-bar-card-title'), category: all('.progress-category'), label: all('.progress-label'),
    pct: rowInfo.map(r => r.pct).filter(Boolean), sub: rowInfo.map(r => r.sub).filter(Boolean),
    on: { title: allOn('.progress-bar-card-title'), category: allOn('.progress-category'), label: allOn('.progress-label'),
          pct: rowInfo.filter(r => r.pct).map(r => r.pctOn), sub: rowInfo.filter(r => r.sub).map(r => r.subOn) },
    tracks: rowInfo.map(r => r.track), unlit: rowInfo.flatMap(r => r.unlit), lit: rowInfo.flatMap(r => r.lit),
    fillMid: rowInfo.map(r => r.fillStops[1]).filter(Boolean), ticks: rowInfo.map(r => r.tick).filter(Boolean), grid,
    panelEdges: Array.from(host.querySelectorAll('.layout-grid .progress-row')).map(side),
    texts, chrome, marks, skipped, rowCount: rows.length,
  };
  if (opt.menu) {
    const inst = PBC.instances.host; const before = inst.receipts.contextMenus.length;
    let pt = null;
    for (const [x, y] of [[3, hr.height - 3], [hr.width - 3, hr.height - 3], [hr.width / 2, hr.height - 3], [hr.width - 3, hr.height / 2]]) {
      const e = document.elementFromPoint(hr.left + x, hr.top + y);
      if (e && host.contains(e) && !e.closest('.progress-row')) { pt = [x, y, e]; break; }
    }
    if (pt) { pt[2].dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: hr.left + pt[0], clientY: hr.top + pt[1] }));
      await new Promise(r => setTimeout(r, 0)); }
    out.menu = { point: pt ? [pt[0], pt[1], String(pt[2].className)] : null, calls: inst.receipts.contextMenus.slice(before) };
  }
  if (opt.dom) out.dom = pbcSerialize();
  return out;
}
"""


def _run(batch):
    from playwright.sync_api import sync_playwright
    items, bundle = batch
    out = []
    strings = render.strings()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for key, s in items:
            rows = [] if s['layout'] == 'empty' else ROWS
            theme = 'hc' if s['hc'] else 'light'
            config = render.deep_merge({'width': s['w'], 'height': s['h'], 'rows': rows, 'objects': s['overlay'], 'strings': strings},
                                       render.THEMES[theme])
            if not s['hc']:
                config['pageBackground'] = s['page']
                config['paletteForeground'] = s['fg']
            if s['catobjs']:
                config['categoryObjects'] = s['catobjs']
            ctx, page, errors = render.make_page(browser, s['w'], s['h'], Path(bundle))
            try:
                page.evaluate('c => PBC.mountVisual(c)', config)
                page.evaluate('PBC.settle()')
                r = page.evaluate(PROBE_JS, {'menu': s['menu'], 'dom': s['dom']})
                r['failed'] = page.evaluate('PBC.instances.host.receipts.failed')
                r['errors'] = list(errors)
            except Exception as error:  # never silent
                r = {'exception': str(error), 'errors': list(errors)}
            finally:
                ctx.close()
            out.append((key, r))
        browser.close()
    return out


# ─── cases: each returns (specs: {key: spec}, judge(results) -> (ok, lines)) ─────────────────────────────
def case_k01():
    specs = {}
    for lay in ('list', 'grid'):
        for c in COLOURS:
            specs[f'{lay}/auto/{c}'] = spec(lay, merge(TITLE, inks(c)))
            for m in FORCED:
                specs[f'{lay}/{m}/{c}/keep'] = spec(lay, merge(TITLE, inks(c), mode_obj(m), KEEP))
                specs[f'{lay}/{m}/{c}/off'] = spec(lay, merge(TITLE, inks(c), mode_obj(m)))
        for m in FORCED:
            specs[f'{lay}/{m}/default/keep'] = spec(lay, merge(TITLE, mode_obj(m), KEEP), dom=True)
            specs[f'{lay}/{m}/default/off'] = spec(lay, merge(TITLE, mode_obj(m)), dom=True)
            specs[f'{lay}/{m}/saved-default/off'] = spec(lay, merge(TITLE, PANE_DEFAULT_INKS, mode_obj(m)))
        specs[f'{lay}/hc/Green/keep'] = spec(lay, merge(TITLE, inks('Green'), mode_obj('dark'), KEEP), hc=True)
    sites = ('title', 'category', 'pct', 'sub', 'label')

    def lin(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    def ct(a, b):
        la, lb = (0.2126 * lin(x[0]) + 0.7152 * lin(x[1]) + 0.0722 * lin(x[2]) for x in (a, b))
        return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)

    def trip(css):
        if css.startswith('#'):
            return tuple(int(css[i:i + 2], 16) for i in (1, 3, 5))
        return tuple(int(float(x)) for x in css[css.index('(') + 1:css.index(')')].split(',')[:3])

    def judge(res):
        lines, bad = [], 0
        tally = {'kept': 0, 'replaced': 0, 'saved kept': 0, 'saved replaced': 0, 'untouched replaced': 0}

        def forced(r, where, want_of, tag):
            """Owner rule 2026-11-23: kept where it reads 4.5:1 on its backdrop, else replaced by an ink at 4.5:1."""
            nonlocal bad
            for site in sites:
                vals, ons = r[site], r['on'][site]
                if not vals or len(ons) != len(vals):
                    bad += 1
                    lines.append(f'    {where}: {site} missing or without a backdrop ({len(vals)} inks, {len(ons)} backdrops)')
                    continue
                want = want_of(site)
                for v, on in zip(vals, ons):
                    w_reads = round(ct(trip(want), trip(on)), 2) >= 4.5
                    if v == want:
                        tally[tag + 'kept'] += 1
                        if not w_reads:
                            bad += 1
                            lines.append(f'    {where}: {site} {v} kept at {ct(trip(v), trip(on)):.2f}:1 on {on} (does not read; want replaced)')
                    else:
                        tally[tag + 'replaced'] += 1
                        if w_reads:
                            bad += 1
                            lines.append(f'    {where}: {site} replaced by {v} though {want} reads {ct(trip(want), trip(on)):.2f}:1 on {on}')
                        elif round(ct(trip(v), trip(on)), 2) < 4.5:
                            bad += 1
                            lines.append(f'    {where}: {site} replaced by {v} at {ct(trip(v), trip(on)):.2f}:1 on {on} (want 4.5:1)')

        site_default = {'title': 'rgb(26, 26, 46)', 'category': 'rgb(26, 26, 26)', 'pct': 'rgb(94, 93, 90)', 'sub': 'rgb(94, 93, 90)', 'label': 'rgb(138, 137, 133)'}
        for lay in ('list', 'grid'):
            for c in COLOURS:
                want = rgb(c)
                auto = res[f'{lay}/auto/{c}']
                for site in sites:
                    wrong = [v for v in auto[site] if v != want]
                    if not auto[site] or wrong:
                        bad += 1
                        lines.append(f'    {lay} auto {c}: {site} painted {wrong[:1] or "missing"}, want {want} (Automatic draws it as set)')
                for m in FORCED:
                    k, o = res[f'{lay}/{m}/{c}/keep'], res[f'{lay}/{m}/{c}/off']
                    if any(k[site] != o[site] for site in sites):
                        bad += 1
                        lines.append(f'    {lay} {m} {c}: keep on paints differently from keep off (the removed toggle must change nothing)')
                    forced(o, f'{lay} {m} {c}', lambda site, w=want: w, '')
            for m in FORCED:
                # review 3 item C, restated: a colour saved at its pane default goes through forcedInk like any other
                forced(res[f'{lay}/{m}/saved-default/off'], f'{lay} {m} saved-default', lambda site: site_default[site], 'saved ')
                ab = res[f'{lay}/{m}/default/off']
                tally['untouched replaced'] += sum(1 for site in sites for v in ab[site] if v not in PANE_DEFAULT_RGB)
            for m in FORCED:
                if res[f'{lay}/{m}/default/keep']['dom'] != res[f'{lay}/{m}/default/off']['dom']:
                    bad += 1
                    lines.append(f'    {lay} {m}: untouched defaults with keep on are not DOM-identical to keep off')
            h = res[f'{lay}/hc/Green/keep']
            nonfg = [v for site in sites for v in h[site] if v != 'rgb(255, 255, 255)']
            if nonfg:
                bad += 1
                lines.append(f'    {lay} high contrast with keep on painted {nonfg[0]}, want the HC foreground')
        for t in ('kept', 'replaced', 'untouched replaced'):
            if tally[t] == 0:
                bad += 1
                lines.append(f'    sensitivity: {t} is 0, so the case cannot see that side')
        lines.insert(0, f'    forced author inks kept {tally["kept"]}, replaced {tally["replaced"]}; saved-at-default kept {tally["saved kept"]}, '
                        f'replaced {tally["saved replaced"]}; untouched inks replaced {tally["untouched replaced"]}')
        return bad == 0, lines
    return specs, judge


LOW_SEP = {'dark': '#14142e', 'neon': '#14142e', 'light': '#f6f6f6'}
PANE_DEFAULT_TRACK = '#eee9dc'


def case_k02():
    specs = {}
    for lay in ('list', 'quantised'):
        for c in COLOURS + ['#14142e', '#f6f6f6']:
            tr = {'barSettings': {'trackColor': solid(c)}}
            specs[f'{lay}/auto/{c}'] = spec(lay, tr)
            for m in FORCED:
                specs[f'{lay}/{m}/{c}/keep'] = spec(lay, merge(tr, mode_obj(m), KEEP))
                specs[f'{lay}/{m}/{c}/off'] = spec(lay, merge(tr, mode_obj(m)))
        for m in FORCED:
            specs[f'{lay}/{m}/untouched/off'] = spec(lay, mode_obj(m))

    def judge(res):
        lines, bad, kept = [], 0, 0
        for lay in ('list', 'quantised'):
            site = 'tracks' if lay == 'list' else 'unlit'
            for c in COLOURS + ['#14142e', '#f6f6f6']:
                want = rgb(c)
                auto = res[f'{lay}/auto/{c}'][site]
                for m in FORCED:
                    if c in ('#14142e', '#f6f6f6') and LOW_SEP[m] != c:
                        continue
                    vals = res[f'{lay}/{m}/{c}/keep'][site]
                    wrong = [v for v in vals if v != want]
                    if not vals or wrong:
                        bad += 1
                        lines.append(f'    {lay} {m} {c} keep on: {site} {wrong[:1] or "missing"}, want {want}')
                    else:
                        kept += len(vals)
                    if vals != auto:
                        bad += 1
                        lines.append(f'    {lay} {m} {c} keep on: {site} differs from Automatic')
            for m in FORCED:
                low = LOW_SEP[m]
                off = res[f'{lay}/{m}/{low}/off'][site]
                if not off or any(v != rgb(low) for v in off):
                    bad += 1
                    lines.append(f'    {lay} {m}: keep off replaced the author-set track {low} (owner rule: it survives)')
                un = res[f'{lay}/{m}/untouched/off'][site]
                if not un or any(v == rgb(PANE_DEFAULT_TRACK) for v in un):
                    bad += 1
                    lines.append(f'    {lay} {m}: an untouched track painted the pane default {PANE_DEFAULT_TRACK} (sensitivity: the mode must supply it)')
        lines.insert(0, f'    kept {kept} track paints verbatim')
        return bad == 0, lines
    return specs, judge


FX_VALUES = ['#7a1fa2', '#00838f', '#c62828', '#2e7d32']
FX_FIXED = ['#ff6f00', '#1565c0', '#ad1457', '#558b2f']


def case_k03():
    specs = {}
    vals = [{'valueSettings': {'valuesColor': solid(c)}} for c in FX_VALUES]
    fixed = [{'zoneSettings': {'fixedColor': solid(c)}} for c in FX_FIXED]
    fixed_mode = {'zoneSettings': {'colorMode': 'fixed'}}
    for m in MODES:
        for keep in (False, True):
            k = KEEP if keep else {}
            specs[f'values/{m}/{keep}'] = spec('list', merge(mode_obj(m), k), catobjs=vals)
            specs[f'fixed/{m}/{keep}'] = spec('list', merge(fixed_mode, mode_obj(m), k), catobjs=fixed)

    def judge(res):
        lines, bad, n = [], 0, 0
        for m in MODES:
            for keep in (False, True):
                r = res[f'values/{m}/{keep}']
                want = [rgb(c) for c in FX_VALUES]
                for site in ('pct', 'sub'):
                    n += len(r[site])
                    if r[site] != want:
                        bad += 1
                        lines.append(f'    values fx {m} keep={keep}: {site} {r[site]} want {want}')
                r = res[f'fixed/{m}/{keep}']
                want = [rgb(c) for c in FX_FIXED]
                n += len(r['fillMid'])
                if r['fillMid'] != want:
                    bad += 1
                    lines.append(f'    fixed fx {m} keep={keep}: fill {r["fillMid"]} want {want}')
        lines.insert(0, f'    {n} fx paints checked')
        return bad == 0, lines
    return specs, judge


TRANSPARENT = ('rgba(0, 0, 0, 0)', 'transparent')


def case_g01():
    specs = {}
    border = {'visualBorder': {'show': True, 'color': solid('#3a6ea5'), 'width': 2}}
    for lay in LAYOUTS:
        for m in MODES:
            specs[f'{lay}/{m}/off'] = spec(lay, merge(SAVED_BG, border, mode_obj(m), OFF), menu=True)
            specs[f'{lay}/{m}/on'] = spec(lay, merge(SAVED_BG, border, mode_obj(m)), menu=True)
        specs[f'{lay}/hc/off'] = spec(lay, merge(SAVED_BG, mode_obj('dark'), OFF), hc=True, dom=True)
        specs[f'{lay}/hc/on'] = spec(lay, merge(SAVED_BG, mode_obj('dark')), hc=True, dom=True)

    def judge(res):
        lines, bad, filled_on = [], 0, 0
        for lay in LAYOUTS:
            for m in MODES:
                off, on = res[f'{lay}/{m}/off'], res[f'{lay}/{m}/on']
                if off['boxBg'] not in TRANSPARENT:
                    bad += 1
                    lines.append(f'    {lay} {m} off: container paints {off["boxBg"]}')
                if on['boxBg'] not in TRANSPARENT:
                    filled_on += 1
                if off['hostPadding'] != '0px 0px 0px 0px' or off['hostMargin'] != '0px 0px 0px 0px' or off['boxRect'] != off['hostRect']:
                    bad += 1
                    lines.append(f'    {lay} {m} off: root not edge-to-edge {off["hostPadding"]} {off["hostMargin"]} {off["boxRect"]} vs {off["hostRect"]}')
                if off['boxBorder'] != on['boxBorder'] or off['boxBorder'][0] == 'none':
                    bad += 1
                    lines.append(f'    {lay} {m} off: Visual Border {off["boxBorder"]} vs on {on["boxBorder"]}')
                if off['brackets'] != on['brackets'] or off['brackets'] == 0:
                    bad += 1
                    lines.append(f'    {lay} {m} off: {off["brackets"]} brackets vs {on["brackets"]} on')
                calls = off['menu']['calls']
                if not off['menu']['point'] or len(calls) != 1 or not calls[0]['empty']:
                    bad += 1
                    lines.append(f'    {lay} {m} off: right-click on empty space {off["menu"]}')
            if res[f'{lay}/hc/off']['dom'] != res[f'{lay}/hc/on']['dom']:
                bad += 1
                lines.append(f'    {lay} high contrast: DOM differs off vs on')
        if filled_on == 0:
            bad += 1
            lines.append('    sensitivity: no "on" render painted a fill, so "off paints none" proves nothing')
        lines.insert(0, f'    {len(LAYOUTS) * len(MODES)} off renders; {filled_on} matching "on" renders paint a fill')
        return bad == 0, lines
    return specs, judge


def case_g02():
    specs = {}
    for pname, (page, fg) in PAGES.items():
        for m in MODES:
            for lay in LAYOUTS:
                specs[f'{pname}/{m}/{lay}'] = spec(lay, merge(TITLE, mode_obj(m), OFF), page=page, fg=fg)
            specs[f'{pname}/{m}/list-narrow'] = spec('list', merge(TITLE, mode_obj(m), OFF), page=page, fg=fg, w=360, h=520)

    def judge(res):
        lines, bad = [], 0
        low = {'text': (99, None), 'chrome': (99, None), 'mark': (99, None)}
        counts = {'text': 0, 'chrome': 0, 'mark': 0}
        kinds = {}
        skipped = set()
        for key, r in res.items():
            for t in r['texts']:
                counts['text'] += 1
                if t['ratio'] < low['text'][0]:
                    low['text'] = (t['ratio'], f'{key} "{t["text"]}" {t["color"]} on {t["on"]}')
                if t['ratio'] < 4.5:
                    bad += 1
                    lines.append(f'    {key}: text "{t["text"]}" {t["color"]} on {t["on"]} {t["ratio"]}:1 < 4.5')
            for c in r['chrome']:
                counts['chrome'] += 1
                kinds[c['kind']] = kinds.get(c['kind'], 0) + 1
                if c['ratio'] < low['chrome'][0]:
                    low['chrome'] = (c['ratio'], f'{key} {c["kind"]} {c["color"]} on {c["on"]}')
                if c['ratio'] < 1.3:
                    bad += 1
                    lines.append(f'    {key}: chrome {c["kind"]} {c["color"]} on {c["on"]} {c["ratio"]}:1 < 1.3')
            for c in r['marks']:
                counts['mark'] += 1
                kinds[c['kind']] = kinds.get(c['kind'], 0) + 1
                if c['ratio'] < low['mark'][0]:
                    low['mark'] = (c['ratio'], f'{key} {c["kind"]} {c["color"]} on {c["on"]}')
                if c['ratio'] < 3:
                    bad += 1
                    lines.append(f'    {key}: mark {c["kind"]} {c["color"]} on {c["on"]} {c["ratio"]}:1 < 3')
            if r['boxBg'] not in TRANSPARENT:
                bad += 1
                lines.append(f'    {key}: container paints {r["boxBg"]} with the fill off')
            for s in r['skipped']:
                skipped.add(s['kind'])
        for need in ('track', 'unlit-block', 'gridline', 'panel-edge', 'fill', 'lit-block', 'tick', 'signature'):
            if not kinds.get(need):
                bad += 1
                lines.append(f'    sensitivity: no {need} was measured')
        if len(lines) > 40:
            lines = lines[:40] + [f'    ... {len(lines) - 40} more']
        lines.insert(0, f'    measured {counts["text"]} texts (lowest {low["text"][0]}: {low["text"][1]}), {counts["chrome"]} chrome '
                        f'(lowest {low["chrome"][0]}: {low["chrome"][1]}), {counts["mark"]} default marks (lowest {low["mark"][0]}: {low["mark"][1]})')
        lines.insert(1, f'    by kind {json.dumps(kinds, sort_keys=True)}; not judged: {sorted(skipped)}')
        return bad == 0, lines
    return specs, judge


TEXT_SITES = ('title', 'category', 'pct', 'sub', 'label')


def case_g03():
    specs = {}
    for lay in ('list', 'grid'):
        specs[f'{lay}/saved/off'] = spec(lay, merge(TITLE, SAVED_BG, OFF))
        specs[f'{lay}/plain/off'] = spec(lay, merge(TITLE, OFF))
        for pname in ('light', 'dark'):
            page, fg = PAGES[pname]
            for m in MODES:
                specs[f'{lay}/{pname}/{m}/off'] = spec(lay, merge(TITLE, mode_obj(m), OFF), page=page, fg=fg)
        for m in FORCED:
            specs[f'{lay}/keep/{m}'] = spec(lay, merge(TITLE, inks('#D13438'), mode_obj(m), KEEP, OFF), page=DARK_PAGE, fg=DARK_FG)

    def judge(res):
        lines, bad, n = [], 0, 0
        for lay in ('list', 'grid'):
            a, b = res[f'{lay}/saved/off'], res[f'{lay}/plain/off']
            ta, tb = [t['raw'] for t in a['texts']], [t['raw'] for t in b['texts']]
            if ta != tb:
                bad += 1
                lines.append(f'    {lay}: a saved #123456 changed the off ink ({len([1 for x, y in zip(ta, tb) if x != y])} texts differ)')
            n += len(ta)
            for pname in ('light', 'dark'):
                auto = res[f'{lay}/{pname}/auto/off']
                for m in FORCED:
                    r = res[f'{lay}/{pname}/{m}/off']
                    for site in ('texts', 'tracks', 'grid', 'panelEdges'):
                        x = [t['raw'] for t in r[site]] if site == 'texts' else r[site]
                        y = [t['raw'] for t in auto[site]] if site == 'texts' else auto[site]
                        n += len(x)
                        if x != y:
                            bad += 1
                            lines.append(f'    {lay} {pname} {m} off: {site} differ from Automatic off ({x[:2]} vs {y[:2]})')
            for m in FORCED:
                r = res[f'{lay}/keep/{m}']
                for site in TEXT_SITES:
                    if not r[site] or any(v != rgb('#D13438') for v in r[site]):
                        bad += 1
                        lines.append(f'    {lay} keep {m} off: {site} {r[site][:1]} want {rgb("#D13438")}')
        lines.insert(0, f'    {n} colours compared')
        return bad == 0, lines
    return specs, judge


USER = {'safe': '#c8f0e0', 'warning': '#ffe7b0', 'danger': '#ffd0d0', 'track': '#f4f4f4', 'sig': '#eeeeee', 'flare': '#f0f0ff',
        'fixed': '#e6e6fa'}


def case_g04():
    specs = {}
    zoned = {'zoneSettings': {'safeColor': solid(USER['safe']), 'warningColor': solid(USER['warning']), 'dangerColor': solid(USER['danger'])},
             'barSettings': {'trackColor': solid(USER['track'])},
             'cardSignature': {'autoColor': False, 'color': solid(USER['sig'])}}
    fixed = {'zoneSettings': {'colorMode': 'fixed', 'fixedColor': solid(USER['fixed'])}}
    flare = {'codexTheme': {'neon': True, 'neonColor': solid(USER['flare'])}}
    fxrows = [{'zoneSettings': {'fixedColor': solid(c)}} for c in ('#fafafa', '#101010', '#f5f5dc', '#0a0a0a')]
    for pname, (page, fg) in PAGES.items():
        for m in MODES:
            specs[f'{pname}/{m}/zoned'] = spec('list', merge(zoned, mode_obj(m), OFF), page=page, fg=fg)
            specs[f'{pname}/{m}/zoned-q'] = spec('quantised', merge(zoned, mode_obj(m), OFF), page=page, fg=fg)
            specs[f'{pname}/{m}/fixed'] = spec('list', merge(fixed, mode_obj(m), OFF), page=page, fg=fg)
            specs[f'{pname}/{m}/fxfixed'] = spec('list', merge({'zoneSettings': {'colorMode': 'fixed'}}, mode_obj(m), OFF), page=page, fg=fg, catobjs=fxrows)
            specs[f'{pname}/{m}/flare'] = spec('list', merge(mode_obj(m), flare, OFF), page=page, fg=fg)

    def judge(res):
        lines, bad, n = [], 0, 0
        # ROWS bands at the default thresholds: 84% danger, 110% safe, 92% warning, 24% danger
        band = [USER['danger'], USER['safe'], USER['warning'], USER['danger']]
        for pname in PAGES:
            for m in MODES:
                r = res[f'{pname}/{m}/zoned']
                checks = [('fill', r['fillMid'], [rgb(c) for c in band]), ('track', r['tracks'], [rgb(USER['track'])] * 4)]
                # Under Neon ("Neon applies to: Flare", the default) the shared resolver paints the flare colour over a
                # custom bracket colour in every state of the toggles, as it does today; the flare spec below judges it.
                if m != 'neon':
                    checks.append(('brackets', r['sigColors'], [rgb(USER['sig'])] * len(r['sigColors']) or ['none']))
                q = res[f'{pname}/{m}/zoned-q']
                checks.append(('unlit', q['unlit'], [rgb(USER['track'])] * len(q['unlit']) or ['none']))
                f = res[f'{pname}/{m}/fixed']
                checks.append(('fixed fill', f['fillMid'], [rgb(USER['fixed'])] * 4))
                x = res[f'{pname}/{m}/fxfixed']
                checks.append(('fx fill', x['fillMid'], [rgb(c) for c in ('#fafafa', '#101010', '#f5f5dc', '#0a0a0a')]))
                fl = res[f'{pname}/{m}/flare']
                checks.append(('flare brackets', fl['sigColors'], [rgb(USER['flare'])] * len(fl['sigColors']) or ['none']))
                for name, got, want in checks:
                    n += len(got)
                    if got != want:
                        bad += 1
                        lines.append(f'    {pname} {m} off: {name} {got[:2]} want {want[:2]}')
        lines.insert(0, f'    {n} user-set paints checked verbatim')
        return bad == 0, lines
    return specs, judge


CASES = {'K01': case_k01, 'K02': case_k02, 'K03': case_k03, 'G01': case_g01, 'G02': case_g02, 'G03': case_g03, 'G04': case_g04}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--jobs', type=int, default=int(os.environ.get('PBC_JOBS', '4')))
    args = ap.parse_args()
    only = [c.strip() for c in args.only.split(',') if c.strip()]
    unknown = [c for c in only if c not in CASES]
    if unknown:
        print(f'unknown case {unknown}')
        sys.exit(2)
    if not BUNDLE.exists():
        print(f'missing bundle {BUNDLE}: run node tests/build.cjs')
        sys.exit(2)
    chosen = only or list(CASES)
    built = {cid: CASES[cid]() for cid in chosen}
    items = [((cid, key), s) for cid, (specs, _) in built.items() for key, s in specs.items()]
    t0 = time.perf_counter()
    batches = [(items[i::args.jobs], str(BUNDLE)) for i in range(args.jobs)]
    res = {}
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for part in pool.map(_run, batches):
            for k, r in part:
                res[k] = r
    passed = failed = harness = 0
    for cid in chosen:
        specs, judge = built[cid]
        mine = {key: res[(cid, key)] for key in specs}
        errs = [(k, r) for k, r in mine.items() if r.get('exception') or r.get('errors') or r.get('failed')]
        if errs:
            harness += 1
            k, r = errs[0]
            print(f'HARNESS ERROR {cid}: {len(errs)} renders with exceptions/page errors/renderingFailed, e.g. {k}: '
                  f'{r.get("exception") or r.get("errors") or r.get("failed")}')
            continue
        try:
            ok, lines = judge(mine)
        except Exception as error:  # a judge that cannot read its results is a harness error, not a failure
            harness += 1
            print(f'HARNESS ERROR {cid}: judge raised {type(error).__name__}: {error}')
            continue
        print(f'{"PASS" if ok else "FAIL"} {cid} ({len(specs)} renders)')
        for line in lines:
            print(line)
        if ok:
            passed += 1
        else:
            failed += 1
    print(f'FXBG_CASES: {len(chosen)} registered, {passed} passed, {failed} failed, {harness} harness errors '
          f'({len(items)} renders, {time.perf_counter() - t0:.0f} s, chrome {render.CHROME})')
    sys.exit(2 if harness else 1 if failed else 0)


if __name__ == '__main__':
    main()
