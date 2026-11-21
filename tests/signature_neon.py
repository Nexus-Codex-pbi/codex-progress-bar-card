#!/usr/bin/env python3
"""Round 4 follow-up F3 colour audit: a corner-accent Custom Color the author set survives Neon.

The audit found one cell breaking the owner rule (a set colour survives verbatim outside high contrast): under Neon
the corner accents took the flare colour over a Custom Color set with Auto Color off, Keep report colours on or off.
Cases (both pages): Neon x Keep off / on x Custom Color #ff6f00 / saved equal to its default #8f8ab8 / a Flare Colour
also set / the Background off (fix round 5): painted as set. Controls: Auto Color on under Neon takes the flare (default #ac74da, or a set #00c853), as
before; high contrast paints the system colour; Dark with a Custom Color paints it (unchanged).

  python3 tests/signature_neon.py [--bundle PATH]
Prints the bundle path and sha256 and a "SIGNATURE NEON" line; exits 1 on any miss.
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
READ = r"""() => { const sig = document.querySelector('.codex-card-signature'); if (!sig) return null;
  for (const e of [sig, ...sig.querySelectorAll('*')]) { const s = getComputedStyle(e);
    for (const v of [s.borderTopColor, s.borderLeftColor, s.backgroundColor])
      if (v && v !== 'rgba(0, 0, 0, 0)' && v !== 'rgb(0, 0, 0)') return v; }
  return null; }"""
ROWS = [{'category': 'North', 'current': 50, 'max': 100}, {'category': 'East', 'current': 120, 'max': 100}]


def solid(c):
    return {'solid': {'color': c}}


def rgb(h):
    h = h.lstrip('#')
    return 'rgb(%d, %d, %d)' % tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def cases():
    for keep in (False, True):
        theme = {'mode': 'neon', **({'keepReportColours': True} if keep else {})}
        k = f'keep {"on" if keep else "off"}'
        yield f'neon/{k}/custom set', {'codexTheme': theme, 'cardSignature': {'autoColor': False, 'color': solid('#ff6f00')}}, False, rgb('#ff6f00')
        yield f'neon/{k}/custom saved at default', {'codexTheme': theme, 'cardSignature': {'autoColor': False, 'color': solid('#8f8ab8')}}, False, rgb('#8f8ab8')
        yield f'neon/{k}/custom and flare set', {'codexTheme': {**theme, 'neonColor': solid('#00c853')}, 'cardSignature': {'autoColor': False, 'color': solid('#ff6f00')}}, False, rgb('#ff6f00')
        yield f'control neon/{k}/auto colour takes the set flare', {'codexTheme': {**theme, 'neonColor': solid('#00c853')}}, False, rgb('#00c853')
    # fix round 5 P8 (review 4 mutant m4): with the Background off the corner accent still paints the Custom Color
    yield 'neon/fill off/custom set', {'codexTheme': {'mode': 'neon'}, 'background': {'show': False}, 'cardSignature': {'autoColor': False, 'color': solid('#ff6f00')}}, False, rgb('#ff6f00')
    yield 'control dark/custom set', {'codexTheme': {'mode': 'dark'}, 'cardSignature': {'autoColor': False, 'color': solid('#ff6f00')}}, False, rgb('#ff6f00')
    yield 'control high contrast/custom set', {'cardSignature': {'autoColor': False, 'color': solid('#ff6f00')}}, True, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default=str(render.OUT_ROOT / 'bundle' / 'visual.js'))
    args = ap.parse_args()
    bundle = Path(args.bundle)
    print(f'BUNDLE {bundle} sha256 {hashlib.sha256(bundle.read_bytes()).hexdigest()}')
    ok = total = 0
    lines, errors = [], []
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        for mode, html in (('quirks', scrollbars.QUIRKS), ('standards', scrollbars.STANDARDS)):
            page = browser.new_page(reduced_motion='reduce', viewport={'width': 640, 'height': 360}, device_scale_factor=1)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content(html)
            page.add_script_tag(path=str(bundle))
            page.add_script_tag(path=str(HERE / 'host.js'))
            page.add_script_tag(path=str(HERE / 'normalize.js'))
            render.implicit_unit(page, False)
            for name, objects, hc, want in cases():
                theme = render.THEMES['hc' if hc else 'dark']
                page.evaluate(MOUNT, dict(width=640, height=360, rows=ROWS, objects=objects, strings=render.strings(), **theme))
                got = page.evaluate(READ)
                if want is None:  # high contrast: the host's foreground, never the custom colour
                    want = 'not ' + rgb('#ff6f00')
                    good = got is not None and got != rgb('#ff6f00')
                else:
                    good = got == want
                total += 1
                if good:
                    ok += 1
                else:
                    lines.append(f'  MISS {mode} {name}: painted {got}, want {want}')
            page.close()
        browser.close()
    print(f'SIGNATURE NEON: {ok}/{total} corner-accent colours as expected (7 Neon cases, 2 Neon controls, 2 other controls x 2 pages); {len(errors)} page errors')
    for line in lines:
        print(line)
    sys.exit(0 if ok == total and not errors else 1)


if __name__ == '__main__':
    main()
