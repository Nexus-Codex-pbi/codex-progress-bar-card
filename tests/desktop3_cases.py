"""Desktop round 3 (owner report e920983, Power BI Desktop 2.159): the owner's sample List at short heights.

Desktop draws in Segoe UI; this machine has none, so the harness fell back to an Arial-metric face whose "normal"
line is 1.15 em where Segoe UI's is 1.33 em (hhea ascent 2210 + descent 514 per 2048 em). That was the condition
the harness lacked: with it, the owner's 320x200 List shows 3 rows here as in Desktop (pitch 49 px; Desktop's
screenshot ~48.6 px). SEGOE stands in for Segoe UI with Liberation Sans scaled to Segoe UI's digit width
(1158 / 2048 em) at Segoe UI's vertical metrics; the case checks it loaded (its planted control).

  L1  320x200 List, the owner's sample objects (title on, centred; visual border; axis titles off): at least 4 of 8
      whole rows, quirks and standards mode.
  L2  320 wide, heights 200..400 in 10 px steps, the heights that draw the short (dense) list: the whole-row count
      never falls, the pitch is one value and no row is stretched past its own content height; the height left over
      shows the next row, cut by the window's edge (the scroll cue).
  L3  the same sweep across the height where the headers come back with the natural rows (320 high here): whole
      rows 7 -> 4 and pitch 35 -> 56 at 310 -> 320. Needs a ruling (the short form is entered only below 4 natural
      rows, which keeps 760x400 as certified); run with --only L3, not in the default run.

  L5  Desktop round 8 (owner 2026-11-24, "keep 760x400 and move the switch point up"): 320 wide, the compact list
      stays through 360 high and the full list (headers, natural rows) returns at 380 (it returned at 320); 760x400
      keeps a certified-style viewport: more natural rows are initially visible with the axis below the fold.
  I1  Desktop round 8 (owner rule 2026-11-23): under forced Dark / Light every card-level TEXT colour the author set
      (title, category, values, label) goes through forcedInk at 4.5:1 on the surface it sits on: #101018 on Dark and
      #f5f5f5 on Light are replaced, #e8a33d on Dark is kept; a status (zone) colour #2e7d32 / #c62828 keeps its hue on
      the percentage text (within 3 deg, >= 4.5:1) while the bar (a mark) is drawn in it; Automatic draws #101018 as set.

Usage: PBC_OUT=<dir with bundle/visual.js> python3 tests/desktop3_cases.py [--only L1,L2]
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import render  # noqa: E402
import scrollbars  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

SEGOE = """
@font-face { font-family: "Segoe UI"; font-weight: 100 500; src: local("Liberation Sans"), local("LiberationSans");
  size-adjust: 101.67%; ascent-override: 106.14%; descent-override: 24.69%; line-gap-override: 0%; }
@font-face { font-family: "Segoe UI"; font-weight: 501 900; src: local("Liberation Sans Bold"), local("LiberationSans-Bold");
  size-adjust: 101.67%; ascent-override: 106.14%; descent-override: 24.69%; line-gap-override: 0%; }
"""
# the owner's sample visual (CodexProgressBarCard_Sample.pbix, Report/definition visual.json objects)
OWNER = {'titleSettings': {'showTitle': True, 'titleText': 'CODEX PROGRESS BAR CARD', 'titleAlign': 'center'},
         'barSettings': {'quantisedMode': False}, 'visualBorder': {'show': True}, 'cardSignature': {'autoColor': False},
         'axisSettings': {'showAxisTitles': False}}
SCAN = """() => {
  const c = document.querySelector('.progress-bar-card-container');
  const rows = Array.from(c.querySelectorAll('.progress-row')).filter(r => r.style.display !== 'none');
  const wrap = rows.length ? rows[0].parentElement : null;
  const clip = c.querySelector('.pbc-wide-list') || (wrap.matches('[data-pbc-scroller]') ? wrap : c);
  const wb = clip.getBoundingClientRect();
  const vpTop = wb.top + clip.clientTop, vpBottom = vpTop + clip.clientHeight;
  const caption = Array.from(c.querySelectorAll('div')).find(e => e.childElementCount === 0 && e.textContent === '% OF TARGET');
  const axis = caption?.previousElementSibling;
  const axisBox = axis?.getBoundingClientRect();
  const wide = clip.classList.contains('pbc-wide-list');
  const af = axis?.closest('[data-pbc-scroller]') || c;
  const afTop = af.getBoundingClientRect().top + af.clientTop, afBottom = afTop + af.clientHeight;
  const axisInitiallyVisible = !!axisBox?.height && axisBox.top < afBottom - 0.5 && axisBox.bottom > afTop + 0.5;
  const rb = rows.map(r => r.getBoundingClientRect());
  const whole = rb.filter(b => b.top >= vpTop - 0.5 && b.bottom <= vpBottom + 0.5).length;
  const cut = rb.filter(b => b.top < vpBottom - 0.5 && b.bottom > vpBottom + 0.5).length;
  // each row's own content height: the row with no min-height and no fixed height (restored at once)
  const own = rows.slice(0, 2).map(r => { const st = r.getAttribute('style'); r.style.minHeight = '0px'; r.style.removeProperty('height');
    const h = r.getBoundingClientRect().height; r.setAttribute('style', st); return h; });
  const values = rows.map(r => Array.from(r.querySelectorAll('div')).find(e => e.childElementCount === 0 && e.textContent.includes(' / '))?.textContent || '');
  const nested = c.querySelectorAll('[data-pbc-scroller]').length;
  const outerOverflow = c.scrollHeight - c.clientHeight;
  clip.scrollTop = clip.scrollHeight;
  const axisAtEnd = axis?.getBoundingClientRect();
  const axisReachable = !!axisAtEnd?.height && axisAtEnd.top >= afTop - 0.5 && axisAtEnd.bottom <= afBottom + 0.5;
  return {whole, cut, wide, nested, outerOverflow, axisInitiallyVisible, axisReachable, values, pitch: rb.length > 1 ? +(rb[1].top - rb[0].top).toFixed(2) : null, rowH: +rb[0].height.toFixed(2),
          own: +Math.max(...own).toFixed(2), heads: Array.from(c.querySelectorAll('.pbc-phead')).filter(e => e.getClientRects().length).length,
          // the natural row carries the Row height floor (48 px by default); the dense row does not
          dense: rows[0].style.minHeight !== '48px', window: +wb.height.toFixed(2)};
}"""
PROBE = """() => { const s = document.createElement('span'); s.style.cssText = 'font: 400 100px "Segoe UI", sans-serif; display: inline-block';
  s.textContent = '0'; document.body.appendChild(s); const box = Math.round(s.getBoundingClientRect().height); s.remove();
  const g = document.createElement('canvas').getContext('2d'); g.font = '400 100px "Segoe UI", sans-serif';
  return {digit: +g.measureText('0123456789').width.toFixed(1) / 10, box}; }"""


def view(browser, w, h, mode='standards', segoe=True, objects=None, page_js=None, bundle=None):
    ctx = browser.new_context(viewport={'width': w, 'height': h}, device_scale_factor=1, reduced_motion='reduce')
    page = ctx.new_page()
    page.set_content(scrollbars.QUIRKS if mode == 'quirks' else scrollbars.STANDARDS)
    probe = None
    if segoe:
        page.add_style_tag(content=SEGOE)
        page.evaluate("""async () => { await document.fonts.load('400 16px "Segoe UI"'); await document.fonts.load('700 16px "Segoe UI"'); }""")
        probe = page.evaluate(PROBE)
    page.add_script_tag(path=str(bundle or render.OUT_ROOT / 'bundle' / 'visual.js'))
    page.add_script_tag(path=str(HERE / 'host.js'))
    page.add_script_tag(path=str(HERE / 'normalize.js'))
    cfg = render.deep_merge({'width': w, 'height': h, 'rows': scrollbars.sample_rows(), 'objects': render.deep_merge(OWNER, objects or {}),
                             'strings': render.strings()}, render.THEMES['light'])
    page.evaluate('c => PBC.mountVisual(c)', cfg)
    page.evaluate('PBC.settle()')
    out = page.evaluate(SCAN)
    out['probe'] = probe
    if page_js:
        out['js'] = page.evaluate(page_js)
    ctx.close()
    return out


def stand_in_ok(p):
    # Segoe UI at 100 px: digits 56.54 px (1158 / 2048 em), normal line box 133 px; the fallback face gave 55.6 / 115.
    # This launch's canvas rounds advances to whole px (measured: 570 for ten digits), so the digit is read to 0.5 px.
    return p is not None and abs(p['digit'] - 56.54) <= 0.5 and p['box'] == 133


def l1(browser):
    bad = []
    for mode in ('quirks', 'standards'):
        r = view(browser, 320, 200, mode)
        print(f'  L1 {mode}: {json.dumps(r)}')
        if not stand_in_ok(r['probe']):
            bad.append(f'{mode}: the Segoe UI stand-in did not load ({r["probe"]})')
        if r['whole'] < 4:
            bad.append(f'{mode}: {r["whole"]} whole rows at 320x200 (want at least 4 of 8)')
    return bad


def sweep(browser):
    seen = []
    for h in range(200, 401, 10):
        r = view(browser, 320, h)
        seen.append((h, r))
        print(f'  320x{h}: whole {r["whole"]} cut {r["cut"]} pitch {r["pitch"]} row {r["rowH"]} own {r["own"]} heads {r["heads"]} dense {r["dense"]}')
    return seen


def stand_ins(seen):
    return [f'{h}: the Segoe UI stand-in did not load' for h, r in seen if not stand_in_ok(r['probe'])]


def l2(browser):
    seen = sweep(browser)
    bad = stand_ins(seen)
    dense = [(h, r) for h, r in seen if r['dense']]
    if len(dense) < 2:
        bad.append(f'only {len(dense)} heights draw the short (dense) list; nothing to compare')
    for (h0, a), (h1, b) in zip(dense, dense[1:]):
        if b['whole'] < a['whole']:
            bad.append(f'{h0} -> {h1}: whole rows fell {a["whole"]} -> {b["whole"]}')
    pitches = sorted({r['pitch'] for _, r in dense})
    if len(pitches) > 1:
        bad.append(f'dense rows change pitch with the height: {pitches}')
    for h, r in dense:
        if r['rowH'] > r['own'] + 1:
            bad.append(f'{h}: rows stretched to {r["rowH"]} px (own content {r["own"]} px)')
        if r['whole'] < 8 and r['window'] - r['whole'] * r['pitch'] > 1 and not r['cut']:
            bad.append(f'{h}: {r["window"] - r["whole"] * r["pitch"]:.1f} px under the last whole row and no next row shown')
    if dense:
        print(f'  L2 short form at {dense[0][0]}..{dense[-1][0]}: pitch {pitches}, whole {[r["whole"] for _, r in dense]}')
    return bad


def l3(browser):
    """The brief's whole range, across the return of the headers (NEEDS A RULING: fails at head, see README)."""
    seen = sweep(browser)
    bad = stand_ins(seen)
    for (h0, a), (h1, b) in zip(seen, seen[1:]):
        if b['whole'] < a['whole']:
            bad.append(f'{h0} -> {h1}: whole rows fell {a["whole"]} -> {b["whole"]}')
        if b['pitch'] != a['pitch']:
            bad.append(f'{h0} -> {h1}: pitch {a["pitch"]} -> {b["pitch"]}')
    return bad


def l4(browser):
    """Desktop round 4 item 1 (desk6): a wider card never shows fewer whole rows. Widths 280..800 in 10 px steps at
    heights 200, 240 and 260 (the brief's) and 340 and 400 (where the head falls). NEEDS A RULING: at 340 and 400 the
    narrow (stacked, compactRows) list goes short and shows 5 / 6 dense rows while every card from 320 wide keeps its
    4 natural rows (760x400 as certified); no rule keeps 760x400 and holds both this sweep and L3 (see README)."""
    bad = []
    for h in (200, 240, 260, 340, 400):
        prev = None
        for w in range(280, 801, 10):
            r = view(browser, w, h)
            if not stand_in_ok(r['probe']):
                bad.append(f'{w}x{h}: the Segoe UI stand-in did not load')
            if prev and r['whole'] < prev[1]:
                bad.append(f'{h} high, {prev[0]} -> {w} wide: whole rows fell {prev[1]} -> {r["whole"]}')
            prev = (w, r['whole'])
        print(f'  L4 {h} high: last {prev}')
    return bad


def l5(browser):
    """Desktop round 8: the switch point moved up at 320 wide (compact through 360, full from 380); 760x400 as certified."""
    bad, seen = [], []
    for h in range(300, 421, 20):
        r = view(browser, 320, h)
        seen.append(f"{h}:{r['whole']}{'d' if r['dense'] else 'n'}{r['heads']}")
        if h <= 360 and not r['dense']:
            bad.append(f'320x{h}: full rows ({r["whole"]} whole, headers {r["heads"]}); want the compact list below 370')
        if h >= 380 and (r['dense'] or not r['heads']):
            bad.append(f'320x{h}: compact list (dense {r["dense"]}, headers {r["heads"]}); want the full list from 370')
    r = view(browser, 760, 400)
    if r['whole'] < 5 or r['dense'] or not r['heads']:
        bad.append(f'760x400 must show at least five natural whole rows, with headers: {r}')
    if not r['wide'] or r['nested'] != 1 or r['outerOverflow'] != 0 or r['axisInitiallyVisible'] or not r['axisReachable']:
        bad.append(f'760x400 must use a single inner viewport, axis below the fold and reachable: {r}')
    explicit = {'valueSettings': {'valueUnit': 'kg'}}
    for w, h in ((760, 400), (320, 360), (320, 380)):
        saved = view(browser, w, h, objects=explicit)
        if len(saved['values']) != 8 or not all(v.endswith(' kg') and v.count('kg') == 1 for v in saved['values']):
            bad.append(f'{w}x{h} explicit kg not exactly once per reading: {saved["values"]}')
        unset = view(browser, w, h)
        if len(unset['values']) != 8 or not all(v and 'kg' not in v for v in unset['values']):
            bad.append(f'{w}x{h} absent unit must not fabricate kg: {unset["values"]}')
    cert = render.OUT_ROOT / 'cert' / 'bundle' / 'visual.js'
    if cert.is_file():
        t = view(browser, 760, 400, bundle=cert)
        if (r['whole'], r['cut'], r['pitch']) != (t['whole'], t['cut'], t['pitch']):
            bad.append(f'wide geometry differs from certified: current {r["whole"],r["cut"],r["pitch"]}, certified {t["whole"],t["cut"],t["pitch"]}')
        if t['axisInitiallyVisible'] or not t['axisReachable']:
            bad.append(f'certified fixture did not isolate the required scrolling axis: {t}')
    print('  L5 320 wide ' + ' '.join(seen) + f"; 760x400 {r['whole']} whole + {r['cut']} cue, axis {r['axisInitiallyVisible']}→{r['axisReachable']}")
    return bad


INK_JS = """() => { const P = x => { const m = x && x.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const v = m[1].split(',').map(Number); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; };
  const lum = c => { const t = c.slice(0, 3).map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * t[0] + 0.7152 * t[1] + 0.0722 * t[2]; };
  const cr = (a, b) => { const x = lum(a), y = lum(b); return Math.round((Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05) * 100) / 100; };
  const under = el => { const chain = []; for (let e = el; e; e = e.parentElement) chain.unshift(e); let bg = [255, 255, 255];
    for (const e of chain) { const c = P(getComputedStyle(e).backgroundColor); if (c && c[3] > 0) bg = [0, 1, 2].map(i => c[i] * c[3] + bg[i] * (1 - c[3])); } return bg; };
  const c = document.querySelector('.progress-bar-card-container'); const out = [];
  for (const e of c.querySelectorAll('*')) { if (!e.getClientRects().length) continue;
    if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const ink = getComputedStyle(e).color; out.push({cls: e.className || e.parentElement.className, text: e.textContent.trim().slice(0, 16), ink, r: cr(P(ink), under(e))}); }
  const fills = [...c.querySelectorAll('.progress-fill')].map(f => getComputedStyle(f).backgroundImage + ' ' + getComputedStyle(f).backgroundColor);
  return {texts: out, fills}; }"""


def i1(browser):
    """Desktop round 8 (owner rule 2026-11-23): forced-mode text inks on the owner's sample at 400x250 and 760x400."""
    import colorsys
    bad, seen = [], []

    def rgb(h):
        return 'rgb(%d, %d, %d)' % tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))

    def hue(s):
        v = [int(x) / 255 for x in s[s.index('(') + 1:s.index(')')].split(',')[:3]]
        return colorsys.rgb_to_hls(*v)[0] * 360

    def inks(c):
        return {'titleSettings': {'titleColor': {'solid': {'color': c}}},
                'valueSettings': {'categoryColor': {'solid': {'color': c}}, 'valuesColor': {'solid': {'color': c}}, 'labelColor': {'solid': {'color': c}}}}
    for w, h in ((400, 250), (760, 400)):
        for mode, c, kept in (('dark', '#101018', False), ('light', '#f5f5f5', False), ('dark', '#e8a33d', True)):
            r = view(browser, w, h, objects=render.deep_merge(inks(c), {'codexTheme': {'mode': mode}}), page_js=INK_JS)['js']
            n_set = sum(1 for t in r['texts'] if t['ink'] == rgb(c))
            low = [f"{t['cls']} '{t['text']}' {t['ink']} {t['r']}" for t in r['texts'] if t['r'] < 4.5]
            if kept and n_set == 0:
                bad.append(f'{w}x{h} {mode} {c}: no text kept as set (it reads)')
            if not kept and n_set:
                bad.append(f'{w}x{h} {mode} {c}: {n_set}/{len(r["texts"])} texts still painted as set')
            if low:
                bad.append(f'{w}x{h} {mode} {c}: below 4.5:1 {low[:4]}')
            seen.append(f'{w}x{h} {mode} {c}: {n_set}/{len(r["texts"])} as set, inks {sorted({t["ink"] for t in r["texts"]})[:3]}')
        r = view(browser, w, h, objects=inks('#101018'), page_js=INK_JS)['js']
        if not sum(1 for t in r['texts'] if t['ink'] == rgb('#101018')):
            bad.append(f'{w}x{h} Automatic: #101018 not drawn as set')
        zones = {'zoneSettings': {'safeColor': {'solid': {'color': '#2e7d32'}}, 'warningColor': {'solid': {'color': '#8a5a00'}}, 'dangerColor': {'solid': {'color': '#c62828'}}}, 'codexTheme': {'mode': 'dark'}}
        zc = ('#2e7d32', '#8a5a00', '#c62828')
        r = view(browser, w, h, objects=zones, page_js=INK_JS)['js']
        pct = [t for t in r['texts'] if t['text'].endswith('%') and t['ink'] not in [rgb(z) for z in zc]]
        hued = [t for t in r['texts'] if t['text'].endswith('%')]
        for t in hued:
            dh = min(min(abs(hue(t['ink']) - hue(rgb(z))), 360 - abs(hue(t['ink']) - hue(rgb(z)))) for z in zc)
            if dh > 3 or t['r'] < 4.5:
                bad.append(f"{w}x{h} dark zones: percentage {t['text']} {t['ink']} (hue off {dh:.1f}, {t['r']}:1)")
        if not hued or not pct:
            bad.append(f'{w}x{h} dark zones: {len(hued)} percentage texts, {len(pct)} moved off the zone colour')
        if not any(rgb(z) in f for z in zc for f in r['fills']):
            bad.append(f"{w}x{h} dark zones: no bar drawn in a zone colour {sorted(set(r['fills']))[:3]}")
        seen.append(f"{w}x{h} dark zones: pct inks {sorted({t['ink'] for t in hued})} fills {sorted(set(r['fills']))[:3]}")
    print('  I1 ' + '; '.join(seen))
    return bad


CASES = {'L1': ('320x200 List in Desktop\'s fonts shows at least 4 of 8 whole rows', l1),
         'L2': ('320 wide, 200..400, the short (dense) list: whole rows never fall, one pitch, never stretched; the next row shows cut', l2),
         'L3': ('320 wide, 200..400 across the headers\' return: whole rows never fall and one pitch (needs a ruling; not in the default run)', l3),
         'L4': ('280..800 wide at 200/240/260/340/400 high: a wider card never shows fewer whole rows (needs a ruling; not in the default run)', l4),
         'L5': ('320 wide: the compact list through 360 high, the full list from 380 (switch moved up); 760x400 as certified', l5),
         'I1': ('forced Dark / Light: author text colours through forcedInk at 4.5:1 on their surface; zone colours keep their hue on the percentage', i1)}
DEFAULT = ['L1', 'L2', 'L5', 'I1']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    only = [x for x in a.only.split(',') if x] or DEFAULT
    failed = 0
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for k in only:
            title, fn = CASES[k]
            bad = fn(b)
            print(f'{k} {"PASS" if not bad else "FAIL"} {title}' + ('' if not bad else ': ' + '; '.join(bad)))
            failed += bool(bad)
        b.close()
    print(f'DESKTOP3 {len(only) - failed}/{len(only)} pass')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
