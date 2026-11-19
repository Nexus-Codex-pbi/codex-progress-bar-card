#!/usr/bin/env python3
"""Layout sanity at Content padding 0 / 8 / 32: for every legacy fixture plus layout extremes x
light/dark/hc x narrow/wide/240x520, no two text boxes overlap, no text leaves the padded box
horizontally, no text is cut without an ellipsis, no negative/NaN/Infinity geometry. Overlap is tested
per line fragment (getClientRects), so a wrapped inline is not read as covering its neighbours. Category names
that ellipsis by design are counted, not failed.

  python3 tests/overlap_check.py [OUT.json]   (needs node tests/build.cjs first)
OUT.json defaults to $PBC_OUT/overlap-check.json: a receipt is a run output and never goes in the repo.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

SIDES = ('top', 'right', 'bottom', 'left')

JS = """() => {
  const card = document.querySelector('.progress-bar-card-container');
  if (!card) return { problems: ['no .progress-bar-card-container rendered'], texts: 0, ellipsised: 0 };
  const cs = getComputedStyle(card), px = v => parseFloat(v);
  const cb = card.getBoundingClientRect();
  const k = card.offsetWidth ? cb.width / card.offsetWidth : 1;  // Desktop round 1: k < 1 when scaled to fit
  const left = cb.left + (card.clientLeft + px(cs.paddingLeft)) * k, right = cb.left + (card.clientLeft + card.clientWidth - px(cs.paddingRight)) * k;
  const problems = [];
  const leaves = Array.from(card.querySelectorAll('*')).filter(e => !e.closest('.codex-card-signature') &&
    Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim()));
  let ellipsised = 0;
  const boxes = [];
  for (const e of leaves) {
    const r = e.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    if (r.left < left - 0.5 || r.right > right + 0.5) problems.push('clipped-x "' + e.textContent.slice(0, 24) + '"');
    const st = getComputedStyle(e);
    const hidden = st.overflow === 'hidden' || st.overflowX === 'hidden';
    if (hidden && e.scrollWidth > e.clientWidth + 1) {
      if (st.textOverflow === 'ellipsis') ellipsised++;
      else problems.push('cut "' + e.textContent.slice(0, 24) + '"');
    }
    // per-line fragments: a wrapped inline (e.g. the empty state's <strong>Max Value</strong>) has a
    // bounding box spanning both lines that covers its neighbours without any glyph touching them
    // inside the registered list scroller (Desktop round 1) a row paints only within the scroller's box, at
    // every scroll position: clip to it, so a row scrolled out of view is not read as covering the axis below
    const sc = e.closest('[data-pbc-scroller]');
    const vb = sc ? sc.getBoundingClientRect() : null;
    const rects = Array.from(e.getClientRects()).map(q => vb ? { left: q.left, right: q.right,
      top: Math.max(q.top, vb.top), bottom: Math.min(q.bottom, vb.bottom) } : q).filter(q => q.bottom - q.top > 0);
    boxes.push([e, rects]);
  }
  for (let i = 0; i < boxes.length; i++) for (let j = i + 1; j < boxes.length; j++) {
    const [ea, ra] = boxes[i], [eb, rb] = boxes[j];
    if (ea.contains(eb) || eb.contains(ea)) continue;
    const hit = ra.some(a => rb.some(b => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1));
    if (hit) problems.push('overlap "' + ea.textContent.slice(0, 20) + '" x "' + eb.textContent.slice(0, 20) + '"');
  }
  for (const e of card.querySelectorAll('[style]')) {
    const s = e.getAttribute('style');
    if (/NaN|Infinity/.test(s)) problems.push('bad style ' + s.slice(0, 60));
    for (const m of s.matchAll(/(?:^|;)\\s*(width|left|flex-basis|padding):\\s*(-[\\d.]+)/g)) problems.push('negative ' + m[1] + ' ' + m[2]);
  }
  if (/NaN|Infinity/.test(card.textContent)) problems.push('NaN/Infinity in text');
  return { problems, texts: boxes.length, ellipsised };
}"""


def configs():
    fx = render.load_fixtures()
    out = {name: (fx[name], fx[name].get('objects', {})) for name in render.BASELINE_FIXTURES}
    long_rows = [{'category': f'Regional Distribution Partner Network {i + 1}', 'current': 1234567 * (i + 1), 'max': 9876543 * (i + 1)} for i in range(6)]
    out.update({
        'title': (fx['list'], {'titleSettings': {'showTitle': True, 'titleText': 'Utilisation by region this quarter'}}),
        'axis-titles': (fx['fixed-explicit'], {'axisSettings': {'showAxisTitles': True, 'xAxisTitle': 'Share of target', 'yAxisTitle': 'Region'}}),
        'long-names-font16': ({'rows': long_rows}, {'valueSettings': {'fontSize': 16}}),
        'long-names-grid': ({'rows': long_rows}, {'barSettings': {'layout': 'grid'}}),
    })
    return out


def main():
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js'
    sizes = {'narrow': render.VIEWPORTS['narrow'], 'wide': render.VIEWPORTS['wide'], '240x520': (240, 520)}
    results = []
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for value in (0, 8, 32):
            for cname, (fixture, objects) in configs().items():
                for theme in ('light', 'dark', 'hc'):
                    for sname, (width, height) in sizes.items():
                        merged = render.deep_merge(objects, {'contentPadding': {s: value for s in SIDES}})
                        config = render.deep_merge({'width': width, 'height': height, 'rows': fixture['rows'], 'objects': merged, 'strings': render.strings()}, render.THEMES[theme])
                        for key in ('segment', 'formats', 'noDataView'):
                            if key in fixture:
                                config[key] = fixture[key]
                        context, page, errors = render.make_page(browser, width, height, bundle)
                        try:
                            page.evaluate('c => PBC.mountVisual(c)', config)
                            page.evaluate('PBC.settle()')
                            r = page.evaluate(JS)
                            results.append({'case': f'pad{value}__{cname}__{theme}__{sname}', 'texts': r['texts'], 'ellipsised': r['ellipsised'], 'problems': r['problems'], 'pageErrors': errors})
                        finally:
                            context.close()
        browser.close()
    bad = [r for r in results if r['problems'] or r['pageErrors'] or r['texts'] == 0]
    print(f'OVERLAP: {len(results)} cases (padding 0/8/32), {len(bad)} with problems, ellipsised names (by design) in {sum(1 for r in results if r["ellipsised"])} cases')
    for r in bad[:25]:
        print('PROBLEM', r['case'], r['problems'][:4], r['pageErrors'])
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else render.OUT_ROOT / 'overlap-check.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({'cases': len(results), 'withProblems': len(bad), 'results': results}, indent=1) + '\n')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
