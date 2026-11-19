#!/usr/bin/env python3
"""Percentage-label contrast (Desktop round 1, item 4).

Renders the Desktop sample (8 rows, every status band) as List, Grid and LED on a light and a dark report
theme, with Nexus Codex theme Automatic / Light / Dark and Show Background on / off, and measures every
percentage label's WCAG contrast against the colour actually behind it (each ancestor's background composited
over the page). Text must reach 4.5:1.

  python3 tests/pct_contrast.py [--bundle head|main|dist]
Prints "PCT CONTRAST (<bundle>): N labels in M renders, min R (case), K under 4.5:1" and exits 1 when K > 0.
"""
import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import scrollbars  # noqa: E402

JS = r"""() => {
  const parse = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).filter(Boolean).map(parseFloat); return [p[0], p[1], p[2], p.length > 3 ? p[3] : 1]; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }; return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const behind = e => { const layers = []; for (let a = e; a; a = a.parentElement) { const c = parse(getComputedStyle(a).backgroundColor); if (c && c[3] > 0) layers.push(c); }
    let base = [255, 255, 255]; for (const l of layers.reverse()) base = base.map((v, i) => v * (1 - l[3]) + l[i] * l[3]); return base; };
  const out = [];
  for (const row of document.querySelectorAll('.progress-row')) {
    for (const e of row.querySelectorAll('div, span')) {
      if (e.children.length || !/^\S*\s?\d+%$/.test(e.textContent.trim())) continue;
      const c = parse(getComputedStyle(e).color);
      let op = 1; for (let a = e; a; a = a.parentElement) op *= parseFloat(getComputedStyle(a).opacity);
      const bg = behind(e), ink = c.slice(0, 3).map((v, i) => v * c[3] * op + bg[i] * (1 - c[3] * op));
      out.push([e.textContent.trim(), +ratio(ink, bg).toFixed(2)]);
    }
  }
  return out;
}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default='head', choices=('head', 'main', 'dist'))
    args = ap.parse_args()
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js' if args.bundle == 'head' else scrollbars.build_ref(args.bundle)
    labels, renders, worst, under = 0, 0, (99, ''), []
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for page_theme in ('light', 'dark'):
            for mode in ('auto', 'light', 'dark'):
                for show in (True, False):
                    for layout, extra in (('list', {}), ('grid', {'barSettings': {'layout': 'grid'}}),
                                          ('led', {'barSettings': {'quantisedMode': True}})):
                        objects = render.deep_merge(extra, {'background': {'show': show}})
                        if mode != 'auto':
                            objects = render.deep_merge(objects, {'codexTheme': {'mode': mode}})
                        context = browser.new_context(viewport={'width': 588, 'height': 617}, device_scale_factor=1, reduced_motion='reduce')
                        page = context.new_page()
                        scrollbars.mount(page, bundle, 'standards', scrollbars.sample_rows(), objects, (588, 617), page_theme)
                        found = page.evaluate(JS)
                        context.close()
                        renders += 1
                        case = f'{page_theme}-report/codex-{mode}/background-{"on" if show else "off"}/{layout}'
                        if not found:
                            under.append((case, 'no percentage labels found', 0))
                        for text, r in found:
                            labels += 1
                            if r < worst[0]:
                                worst = (r, f'{case} {text}')
                            if r < 4.5:
                                under.append((case, text, r))
        browser.close()
    print(f'PCT CONTRAST ({args.bundle}): {labels} labels in {renders} renders, min {worst[0]} ({worst[1]}), {len(under)} under 4.5:1')
    for u in under[:20]:
        print('  UNDER', u)
    sys.exit(1 if under else 0)


if __name__ == '__main__':
    main()
