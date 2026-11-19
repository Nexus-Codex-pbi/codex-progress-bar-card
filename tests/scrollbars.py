#!/usr/bin/env python3
"""Real-scrollbar gate (Desktop round 1, permanent).

Headless Chromium normally runs with --hide-scrollbars, so an overflowing element passes every other check
here; this gate launches WITHOUT it (classic 15 px scrollbars, measured below) and asserts, after every render:

  S1  root (options.element) and every ancestor up to <html>, plus every descendant scroll container
      (overflow auto/scroll), has scrollWidth <= clientWidth and scrollHeight <= clientHeight, and no element
      uses overflow:scroll, EXCEPT the one registered intentional list scroller ([data-pbc-scroller]).
  S2  the registered scroller never scrolls sideways; it scrolls only when its rows exceed it; at scrollTop 0,
      at every row snap and at the end, every row is either wholly visible or wholly hidden (a whole number of
      rows); it and its scrollbar paint inside the card's padding box and clear the corner signature.
  S3  nothing is half drawn: every row (.progress-row) and every text leaf inside the card is wholly inside or
      wholly outside each clipping ancestor vertically (an ellipsis cuts text horizontally on purpose).
  S4  the title never breaks mid-word (whole-word wrapping is fine); a word too wide is shortened with an ellipsis that keeps the full text as its
      tooltip, or shed while the card keeps it as its aria-label.

Matrix: quirks and standards page x 24 sizes (120x80 .. 1280x720, plus the Desktop sizes 588x617, 400x300,
300x200, 200x150) x padding 0/16/32 x title on/off x {sample list (8 rows, Desktop sample), tall list (40),
grid, LED (quantised), a 22 px title}. Below 120x80 (90x60, 20x20) S1-S4 run too.

  python3 tests/scrollbars.py                       the gate on $PBC_OUT/bundle/visual.js (node tests/build.cjs)
  python3 tests/scrollbars.py --bundle main|dist    the same matrix on main (git archive) / the shipped dist package
  python3 tests/scrollbars.py --plant               planted overflows; every plant must be caught (exit 0 when all are)
  python3 tests/scrollbars.py --probe CONFIG        print measurements for the Desktop sizes (no assertions)
  options: --jobs N (<= 2 browsers), --quick (a 6-size subset), --out FILE (JSON receipt, default $PBC_OUT)
Prints "SCROLLBARS: N renders, F failing (...)" and exits 1 on any failure.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DIST = REPO / 'dist' / 'codexProgressBarCardB1C2D3E4F5A6B7C8D9E0F1A2B3C4D5E6.1.0.0.16.pbiviz'

SIZES = [(110, 420), (120, 80), (160, 100), (200, 150), (240, 160), (260, 520), (300, 200), (320, 240), (360, 520), (400, 300),
         (480, 270), (500, 400), (588, 617), (600, 340), (640, 480), (700, 200), (720, 560), (800, 450), (900, 300),
         (960, 540), (1024, 560), (1100, 640), (1180, 700), (1280, 400), (1280, 720)]
BELOW_MIN = [(90, 60), (20, 20)]
QUICK = [(120, 80), (200, 150), (300, 200), (400, 300), (588, 617), (1280, 720)]
DESKTOP = [(588, 617), (400, 300), (300, 200), (200, 150), (90, 60), (20, 20)]
PADDINGS = (0, 16, 32)
TITLE = 'Codex Progress Bar Card'
QUIRKS = '<html><head></head><body style="margin:0"></body></html>'
STANDARDS = '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0"></body></html>'


def sample_rows():
    """The Desktop sample report's eight rows (Resource / Current Usage / Max Capacity, kg)."""
    data = [('Cache Pool', 224), ('Load Balancer', 200), ('Server A', 193.5), ('Server B', 189.2), ('Server C', 159.3),
            ('Server D', 142.8), ('Server E', 98.6), ('Standby Node', 0)]
    return [{'category': c, 'current': v, 'max': 200} for c, v in data]


def tall_rows(n=40):
    return [{'category': f'Region {i + 1:02d}', 'current': 30 + (i * 37) % 70, 'max': 100} for i in range(n)]


def configs():
    return {
        'sample-list': (sample_rows(), {}),
        'tall-list': (tall_rows(), {}),
        'grid': (sample_rows(), {'barSettings': {'layout': 'grid'}}),
        'led': (sample_rows(), {'barSettings': {'quantisedMode': True}}),
        # a title whose longest word is wider than a small card: ellipsis + tooltip, never a mid-word break
        'title-long': (sample_rows(), {'titleSettings': {'titleFontSize': 22}}),
    }


CHECK_JS = r"""(args) => {
  const problems = [];
  const root = document.getElementById('host');
  const card = root.querySelector('.progress-bar-card-container');
  const reg = root.querySelector('[data-pbc-scroller]');
  const label = e => e === document.documentElement ? 'html' : e === document.body ? 'body' : e === root ? 'root'
      : (e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : ''));
  const scrollbarW = (() => { const p = document.createElement('div'); p.style.cssText = 'position:absolute;top:-999px;width:50px;height:50px;overflow:scroll'; document.body.appendChild(p); const w = p.offsetWidth - p.clientWidth; p.remove(); return w; })();
  // S1: root and ancestors, plus every descendant scroll container
  const chain = [];
  for (let e = root; e; e = e.parentElement) chain.push(e);
  for (const e of root.querySelectorAll('*')) {
    const cs = getComputedStyle(e);
    if (/auto|scroll/.test(cs.overflowX) || /auto|scroll/.test(cs.overflowY)) chain.push(e);
  }
  for (const e of chain) {
    const cs = getComputedStyle(e);
    if (e === reg) continue;
    if (cs.overflowX === 'scroll' || cs.overflowY === 'scroll') problems.push(`S1 ${label(e)}: overflow:scroll paints a scrollbar`);
    const ancestor = !root.contains(e) || e === root;
    const ox = e.scrollWidth - e.clientWidth, oy = e.scrollHeight - e.clientHeight;
    const scrollsX = ancestor ? ox > 0 : (/auto|scroll/.test(cs.overflowX) && ox > 0);
    const scrollsY = ancestor ? oy > 0 : (/auto|scroll/.test(cs.overflowY) && oy > 0);
    if (scrollsX) problems.push(`S1 ${label(e)}: scrollWidth ${e.scrollWidth} > clientWidth ${e.clientWidth}`);
    if (scrollsY) problems.push(`S1 ${label(e)}: scrollHeight ${e.scrollHeight} > clientHeight ${e.clientHeight}`);
  }
  const info = { scrollbarW, scroller: null };
  // S2: the registered scroller
  if (reg) {
    const rows = Array.from(reg.querySelectorAll(':scope > .progress-row, :scope > [data-pbc-row]'));
    const ox = reg.scrollWidth - reg.clientWidth, oy = reg.scrollHeight - reg.clientHeight;
    if (ox > 0) problems.push(`S2 scroller scrolls sideways (${reg.scrollWidth} > ${reg.clientWidth})`);
    if (getComputedStyle(reg).overflowY === 'scroll' || getComputedStyle(reg).overflowX === 'scroll') problems.push('S2 scroller uses overflow:scroll (a track painted whether or not rows overflow)');
    const rr = reg.getBoundingClientRect();
    const top0 = reg.scrollTop;
    const ratio = reg.offsetHeight ? rr.height / reg.offsetHeight : 1;  // a scaled-down card draws page px < layout px
    const extent = rows.length ? (rows[rows.length - 1].getBoundingClientRect().bottom - rows[0].getBoundingClientRect().top) / ratio : 0;
    if (oy > 0 && extent <= reg.clientHeight) problems.push(`S2 scroller scrolls ${oy}px but its rows (${extent.toFixed(1)}px) fit its ${reg.clientHeight}px`);
    const positions = new Set([0, reg.scrollHeight - reg.clientHeight]);
    for (const r of rows) positions.add(r.offsetTop - reg.firstElementChild.offsetTop);
    const visTop = rr.top + reg.clientTop * ratio, visBottom = visTop + reg.clientHeight * ratio, tol = 0.5 * ratio;
    let cuts = 0;
    for (const p of positions) {
      reg.scrollTop = p;
      for (const r of rows) {
        const b = r.getBoundingClientRect();
        const seen = Math.min(b.bottom, visBottom) - Math.max(b.top, visTop);
        if (seen > tol && seen < b.height - tol) { cuts++; if (cuts <= 3) problems.push(`S2 at scrollTop ${reg.scrollTop}: row "${r.textContent.slice(0, 18)}" ${seen.toFixed(1)}/${b.height.toFixed(1)}px visible`); }
      }
    }
    reg.scrollTop = top0;
    if (card) {
      const cb = card.getBoundingClientRect(), cs = getComputedStyle(card);
      const inner = { left: cb.left + parseFloat(cs.borderLeftWidth), right: cb.right - parseFloat(cs.borderRightWidth),
                      top: cb.top + parseFloat(cs.borderTopWidth), bottom: cb.bottom - parseFloat(cs.borderBottomWidth) };
      if (rr.left < inner.left - 0.5 || rr.right > inner.right + 0.5 || rr.top < inner.top - 0.5 || rr.bottom > inner.bottom + 0.5)
        problems.push(`S2 scroller box ${[rr.left, rr.top, rr.right, rr.bottom].map(Math.round)} leaves the card ${[inner.left, inner.top, inner.right, inner.bottom].map(Math.round)}`);
      const bar = (reg.offsetWidth - reg.clientWidth - parseFloat(getComputedStyle(reg).borderLeftWidth) - parseFloat(getComputedStyle(reg).borderRightWidth)) * ratio;
      if (bar > 0) {
        const strip = { left: rr.right - bar, right: rr.right, top: rr.top, bottom: rr.bottom };
        // the signature's PAINTED strokes: child arms/bars, a filled box, or the border strips of the L
        const strokes = [];
        for (const s of card.querySelectorAll(':scope > .codex-card-signature')) {
          const b = s.getBoundingClientRect(), cs = getComputedStyle(s);
          if (!b.width || !b.height || cs.display === 'none') continue;
          if (s.children.length) { for (const ch of s.children) strokes.push(ch.getBoundingClientRect()); continue; }
          const filled = cs.backgroundImage !== 'none' || !(cs.backgroundColor === 'transparent' || /,\s*0\)$/.test(cs.backgroundColor));
          if (filled) { strokes.push(b); continue; }
          const k = s.offsetWidth ? b.width / s.offsetWidth : 1;
          const t = parseFloat(cs.borderTopWidth) * k, r = parseFloat(cs.borderRightWidth) * k, bo = parseFloat(cs.borderBottomWidth) * k, l = parseFloat(cs.borderLeftWidth) * k;
          if (t) strokes.push({ left: b.left, right: b.right, top: b.top, bottom: b.top + t });
          if (bo) strokes.push({ left: b.left, right: b.right, top: b.bottom - bo, bottom: b.bottom });
          if (l) strokes.push({ left: b.left, right: b.left + l, top: b.top, bottom: b.bottom });
          if (r) strokes.push({ left: b.right - r, right: b.right, top: b.top, bottom: b.bottom });
        }
        for (const b of strokes) {
          if (Math.min(b.right, strip.right) - Math.max(b.left, strip.left) > 0.5 && Math.min(b.bottom, strip.bottom) - Math.max(b.top, strip.top) > 0.5) {
            problems.push('S2 scrollbar overlaps the corner signature'); break;
          }
        }
      }
    }
    // an overlay laid over the rows (the list's gridlines) spans every row, not just the first screen
    for (const ch of reg.children) {
      if (getComputedStyle(ch).position === 'absolute' && ch.offsetHeight < reg.scrollHeight - 1)
        problems.push(`S2 overlay ${label(ch)} spans ${ch.offsetHeight}px of the ${reg.scrollHeight}px list`);
    }
    info.scroller = { client: reg.clientHeight, scroll: reg.scrollHeight, rows: rows.length };
  }
  // S3: half drawn
  if (card) {
    const clipsOf = e => { const out = []; for (let a = e.parentElement; a && a !== root.parentElement; a = a.parentElement) {
      const cs = getComputedStyle(a); if (cs.overflowY !== 'visible' || cs.overflowX !== 'visible') out.push(a); } return out; };
    const units = Array.from(card.querySelectorAll('.progress-row')).concat(Array.from(card.querySelectorAll('*')).filter(e =>
      !e.closest('.codex-card-signature') && Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim())));
    let half = 0;
    for (const e of units) {
      const b = e.getBoundingClientRect();
      if (b.height < 1 || getComputedStyle(e).visibility === 'hidden') continue;
      // the drawn part is the box intersected with EVERY clipping ancestor's visible area (in page px)
      let top = b.top, bottom = b.bottom, cutBy = null;
      for (const a of clipsOf(e)) {
        const ab = a.getBoundingClientRect(), k = a.offsetHeight ? ab.height / a.offsetHeight : 1;
        const at = ab.top + a.clientTop * k, abot = at + a.clientHeight * k;
        if (at > top || abot < bottom) cutBy = cutBy || a;
        top = Math.max(top, at); bottom = Math.min(bottom, abot);
      }
      const seen = Math.max(0, bottom - top), tol = 0.5 * (b.height / Math.max(1, e.offsetHeight || b.height));
      if (seen > tol && seen < b.height - tol) {
        half++;
        if (half <= 3) problems.push(`S3 "${e.textContent.trim().slice(0, 18)}" ${seen.toFixed(1)}/${b.height.toFixed(1)}px drawn, cut by ${label(cutBy)}`);
      }
    }
    if (half > 3) problems.push(`S3 ... ${half} half-drawn in all`);
  }
  // S4: the title
  if (args.title) {
    const found = root.querySelector('.progress-bar-card-title');
    const t = found && found.getClientRects().length ? found : null;
    if (t) {
      // whole-word wrapping is fine; a word split across two lines is not
      const node = Array.from(t.childNodes).find(n => n.nodeType === 3);
      if (node) {
        const re = /\S+/g; let m;
        while ((m = re.exec(node.textContent))) {
          const range = document.createRange(); range.setStart(node, m.index); range.setEnd(node, m.index + m[0].length);
          const tops = new Set(Array.from(range.getClientRects()).filter(r => r.width > 0).map(r => Math.round(r.top)));
          if (tops.size > 1) { problems.push(`S4 title word "${m[0]}" broken across ${tops.size} lines`); break; }
        }
      }
      if (t.scrollWidth > t.clientWidth + 1) {
        if (getComputedStyle(t).textOverflow !== 'ellipsis') problems.push('S4 title cut without an ellipsis');
        if (t.getAttribute('title') !== args.title) problems.push('S4 shortened title lost its tooltip');
      }
    } else if (card && (card.getAttribute('aria-label') || '').indexOf(args.title) < 0 && (root.getAttribute('aria-label') || '').indexOf(args.title) < 0) {
      problems.push('S4 title shed without an aria-label');
    }
  }
  return { problems, info };
}"""

PLANTS = {
    # name: (config, size, page mode, JS run after render, the S-code that must catch it)
    'strut-inline-svg': ('sample-list', (588, 617), 'standards',
                         "() => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('width', '10');"
                         " s.setAttribute('height', String(document.getElementById('host').clientHeight)); const r = document.getElementById('host');"
                         " r.style.overflow = 'auto'; r.insertBefore(s, r.firstChild); }", 'S1 root'),
    'body-overflow': ('sample-list', (400, 300), 'standards',
                      "() => { const d = document.createElement('div'); d.style.height = '700px'; document.body.appendChild(d); }", 'S1 body'),
    'stray-overflow-scroll': ('tall-list', (400, 300), 'quirks',
                              "() => { document.querySelector('.progress-row').style.overflow = 'scroll'; }", 'S1 div.progress-row: overflow:scroll'),
    'half-row-scroller': ('tall-list', (400, 300), 'standards',
                          "() => { const s = document.querySelector('[data-pbc-scroller]') || document.querySelector('.progress-bar-card-container');"
                          " const r = s.querySelector('.progress-row').getBoundingClientRect().height; s.style.flex = 'none';"
                          " s.style.height = (s.clientHeight - r / 2) + 'px'; }", 'S2 at scrollTop'),
    'scroller-outside-card': ('tall-list', (400, 300), 'standards',
                              "() => { const s = document.querySelector('[data-pbc-scroller]'); if (s) s.style.marginRight = '-40px'; }", 'S2 scroller box'),
    'unneeded-scroller': ('sample-list', (1280, 720), 'quirks',
                          "() => { const s = document.querySelector('[data-pbc-scroller]') || document.querySelector('.progress-bar-card-container');"
                          " s.setAttribute('data-pbc-scroller', ''); const d = document.createElement('div'); d.style.height = '9000px'; d.style.flexShrink = '0'; s.appendChild(d); }", 'S2 scroller scrolls'),
    'half-drawn-text': ('sample-list', (588, 617), 'quirks',
                        "() => { const c = document.querySelector('.progress-bar-card-container'); c.style.overflow = 'hidden';"
                        " const v = c.querySelector('.progress-row');"
                        " v.style.marginTop = (c.getBoundingClientRect().bottom - 10 - v.getBoundingClientRect().top) + 'px'; }", 'S3 '),
    'strip-over-bracket': ('tall-list', (300, 200), 'standards',
                           "() => { const c = document.querySelector('.progress-bar-card-container');"
                           " const s = document.querySelector('[data-pbc-scroller]');"
                           " s.style.marginRight = '-' + getComputedStyle(c).paddingRight; s.style.flexShrink = '0';"
                           " s.style.height = (c.clientHeight - s.offsetTop) + 'px'; }", 'S2 scrollbar overlaps'),
    'short-gridlines': ('tall-list', (588, 617), 'standards',
                        "() => { const g = document.querySelector('[data-pbc-scroller] > div:not(.progress-row)'); g.style.height = ''; g.style.bottom = '0'; }", 'S2 overlay div spans'),
    'title-two-lines': ('sample-list', (200, 150), 'standards',
                        "() => { const t = document.querySelector('.progress-bar-card-title'); if (t) { t.style.whiteSpace = 'normal'; t.style.width = '40px'; t.style.overflowWrap = 'anywhere'; } }", 'S4 title word'),
}


def build_ref(kind):
    """Bundle for --bundle main|dist, built once into $PBC_OUT."""
    out = render.OUT_ROOT / f'sb-{kind}'
    if kind == 'main':
        sha = subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'main'], capture_output=True, text=True, check=True).stdout.strip()
        bundle, stamp = out / 'out' / 'bundle' / 'visual.js', out / 'sha.txt'
        if bundle.exists() and stamp.exists() and stamp.read_text().strip() == sha:
            return bundle
        shutil.rmtree(out, ignore_errors=True)
        src = out / 'src'
        src.mkdir(parents=True)
        archive = subprocess.run(['git', '-C', str(REPO), 'archive', sha], capture_output=True, check=True).stdout
        subprocess.run(['tar', '-x', '-C', str(src)], input=archive, check=True)
        (src / 'tests').mkdir(exist_ok=True)
        for name in ('build.cjs', 'source-loader.cjs', 'style-loader.cjs'):
            shutil.copy(HERE / name, src / 'tests' / name)
        os.symlink(REPO / 'node_modules', src / 'node_modules')
        subprocess.run(['node', str(src / 'tests' / 'build.cjs')], env=dict(os.environ, PBC_OUT=str(out / 'out')), check=True, capture_output=True)
        stamp.write_text(sha + '\n')
        return bundle
    # the shipped package: its own content.js and content.css, registered the way Power BI loads it
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(DIST) as z:
        name = next(n for n in z.namelist() if n.endswith('.pbiviz.json'))
        doc = json.loads(z.read(name))
    guid = doc['visual']['guid']
    js = ('window.powerbi = window.powerbi || {visuals: {plugins: {}}};\n' + doc['content']['js'] +
          f'\n;(function(){{ const p = window.powerbi.visuals.plugins[{json.dumps(guid)}];'
          ' window.ReviewVisual = { Visual: function (o) { return p.create(o); } };'
          f' const st = document.createElement("style"); st.textContent = {json.dumps(doc["content"]["css"])}; document.head.appendChild(st); }})();\n')
    bundle = out / 'visual.js'
    bundle.write_text(js)
    return bundle


def matrix(sizes, title_modes=(True, False)):
    items = []
    for mode in ('quirks', 'standards'):
        for cname in configs():
            for size in sizes:
                for padv in PADDINGS:
                    for title in title_modes:
                        items.append((mode, cname, size, padv, title))
    return items


def mount(page, bundle, mode, rows, objects, size, theme='light'):
    page.set_content(QUIRKS if mode == 'quirks' else STANDARDS)
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(HERE / 'host.js'))
    w, h = size
    config = render.deep_merge({'width': w, 'height': h, 'rows': rows, 'objects': objects, 'strings': render.strings()},
                               render.THEMES[theme])
    page.evaluate('c => PBC.mountVisual(c)', config)
    page.evaluate('PBC.settle()')


def objects_for(cname, padv, title):
    rows, objects = configs()[cname]
    o = render.deep_merge(objects, {'contentPadding': {s: padv for s in ('top', 'right', 'bottom', 'left')}})
    if title:
        o = render.deep_merge(o, {'titleSettings': {'showTitle': True, 'titleText': TITLE}})
    return rows, o


def launch(runner):
    # ignore_default_args drops Playwright's --hide-scrollbars: classic scrollbars, as Desktop paints them
    return runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                  ignore_default_args=['--hide-scrollbars'])


def run_batch(batch):
    items, bundle = batch
    results = []
    with sync_playwright() as runner:
        browser = launch(runner)
        for (mode, cname, size, padv, title) in items:
            context = browser.new_context(viewport={'width': max(size[0], 40), 'height': max(size[1], 40)}, device_scale_factor=1, reduced_motion='reduce')
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            rows, objects = objects_for(cname, padv, title)
            try:
                mount(page, bundle, mode, rows, objects, size)
                r = page.evaluate(CHECK_JS, {'title': TITLE if title else None})
            except Exception as error:  # a crash is a failure, never a pass
                r = {'problems': [f'HARNESS {error}'.splitlines()[0][:200]], 'info': {}}
            if errors:
                r['problems'].append(f'page errors {errors[:2]}')
            results.append({'case': f'{mode}/{cname}/{size[0]}x{size[1]}/pad{padv}/title-{"on" if title else "off"}', **r})
            context.close()
        browser.close()
    return results


def run_plants(bundle):
    caught, total, lines = 0, 0, []
    with sync_playwright() as runner:
        browser = launch(runner)
        for name, (cname, size, mode, js, code) in PLANTS.items():
            total += 1
            context = browser.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, reduced_motion='reduce')
            page = context.new_page()
            rows, objects = objects_for(cname, 8, True)
            mount(page, bundle, mode, rows, objects, size)
            before = page.evaluate(CHECK_JS, {'title': TITLE})['problems']
            page.evaluate(js)
            after = page.evaluate(CHECK_JS, {'title': TITLE})['problems']
            new = [p for p in after if p not in before]
            hit = any(p.startswith(code) for p in new)
            caught += hit
            named = [p for p in new if p.startswith(code)][:1]
            lines.append(f'PLANT {name}: {"CAUGHT" if hit else "MISSED"} by "{code}" ({len(before)} problems before, {len(new)} new; {named or new[:1]})')
            context.close()
        browser.close()
    return caught, total, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default='head', choices=('head', 'main', 'dist'))
    ap.add_argument('--plant', action='store_true')
    ap.add_argument('--probe', default='')
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--jobs', type=int, default=min(2, int(os.environ.get('PBC_JOBS', '2'))))
    ap.add_argument('--out', default='')
    ap.add_argument('--cases', default='', help='comma-separated substrings; keep only matching case names')
    args = ap.parse_args()
    args.jobs = max(1, min(2, args.jobs))  # at most 2 headless Chromium at a time
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js' if args.bundle == 'head' else build_ref(args.bundle)
    if not bundle.exists():
        sys.exit(f'missing bundle {bundle}: run node tests/build.cjs first')
    t0 = time.perf_counter()
    if args.plant:
        caught, total, lines = run_plants(bundle)
        print('\n'.join(lines))
        print(f'SCROLLBAR PLANTS: {caught}/{total} caught ({args.bundle})')
        sys.exit(0 if caught == total else 1)
    if args.probe:
        items = [(mode, args.probe, size, 8, True) for mode in ('quirks', 'standards') for size in DESKTOP]
    else:
        items = matrix(QUICK if args.quick else SIZES) + matrix(BELOW_MIN)
        if args.cases:
            keys = [k for k in args.cases.split(',') if k]
            items = [i for i in items if any(k in f'{i[0]}/{i[1]}/{i[2][0]}x{i[2][1]}/pad{i[3]}/title-{"on" if i[4] else "off"}' for k in keys)]
            if not items:
                sys.exit(f'--cases {args.cases!r} matched no case (a dead filter is a harness error)')
    batches = [(items[i::args.jobs], bundle) for i in range(args.jobs)]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results = [r for part in pool.map(run_batch, batches) for r in part]
    results.sort(key=lambda r: r['case'])
    bad = [r for r in results if r['problems']]
    if args.probe:
        for r in results:
            print(r['case'], json.dumps(r['info']), r['problems'][:4])
        return
    out = Path(args.out) if args.out else render.OUT_ROOT / f'scrollbars-{args.bundle}.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=1))
    kinds = {}
    for r in bad:
        for p in r['problems']:
            kinds[p[:2]] = kinds.get(p[:2], 0) + 1
    by_config = {}
    for r in bad:
        k = r['case'].split('/')[0] + '/' + r['case'].split('/')[1]
        by_config[k] = by_config.get(k, 0) + 1
    bar = results[0]['info'].get('scrollbarW') if results and results[0].get('info') else None
    print(f'SCROLLBARS ({args.bundle}): {len(results)} renders, {len(bad)} failing; problems by rule {kinds}; '
          f'failing by page/config {by_config}; classic scrollbar {bar}px; {time.perf_counter() - t0:.0f} s')
    for r in bad[:30]:
        print('FAIL', r['case'], r['problems'][:3])
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
