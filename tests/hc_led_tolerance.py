#!/usr/bin/env python3
"""S5: preserve the certified wide fixture within tolerance; repair real LED overflow."""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

import legacy_parity
import render
import scrollbars as sb

GEOMETRY = """() => Array.from(document.querySelectorAll('.progress-track')).map(track => {
  const tb = track.getBoundingClientRect(), cs = getComputedStyle(track);
  const scale = track.offsetWidth ? tb.width / track.offsetWidth : 1;
  const left = tb.left + parseFloat(cs.borderLeftWidth) * scale;
  const right = tb.right - parseFloat(cs.borderRightWidth) * scale;
  let spill = 0, borders = 0, insets = 0;
  for (const b of track.querySelectorAll(':scope > div > span')) {
    const bb = b.getBoundingClientRect();
    if (bb.width && scale > 0) spill = Math.max(spill, (left - bb.left) / scale, (bb.right - right) / scale);
    if (b.style.borderStyle === 'solid') borders++;
    if (b.style.boxShadow.includes('inset')) insets++;
  }
  return {spill, borders, insets};
})"""

def valid(r):
    return not any(r.get(k) for k in ('exception', 'pageErrors', 'renderingFailed')) and r.get('started', 0) > 0 and r.get('finished') == r.get('started')

def narrow(browser, bundle, mode, size, pad, disable_fit):
    context = browser.new_context(viewport={'width': max(size[0], 40), 'height': max(size[1], 40)},
                                  device_scale_factor=1, reduced_motion='reduce')
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content(sb.QUIRKS if mode == 'quirks' else sb.STANDARDS)
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(sb.HERE / 'host.js'))
    if disable_fit:
        page.evaluate('ReviewVisual.Visual.prototype.fitLedStrips = function () {}')
    rows, objects, _, _ = sb.objects_for('led-hc-list', pad, False)
    config = render.deep_merge({'width': size[0], 'height': size[1], 'rows': rows,
                                'objects': objects, 'strings': render.strings()}, render.THEMES['hc'])
    page.evaluate('c => PBC.mountVisual(c)', config)
    page.evaluate('PBC.settle()')
    checks = page.evaluate(sb.CHECK_JS, {'title': None, 'state': None, 'messages': sb.messages()})
    geometry = page.evaluate(GEOMETRY)
    context.close()
    return {'s5': [p for p in checks['problems'] if p.startswith('S5')],
            'spill': max((t['spill'] for t in geometry), default=0),
            'insets': sum(t['insets'] for t in geometry), 'pageErrors': errors}

def main():
    out = render.OUT_ROOT / 'led-tolerance'
    candidate = Path(sys.argv[1]) if len(sys.argv) > 1 else render.OUT_ROOT / 'bundle' / 'visual.js'
    ref = sb.build_ref('ref:685abea885996f3ae5dae4a3b042d6c6f1d111c4')
    fixture = render.load_fixtures()['quantised']
    result = {}
    with sync_playwright() as p:
        browser = sb.launch(p)
        for mode in ('standards', 'quirks'):
            render.make_page = legacy_parity.make_page_for(mode, True)
            a, b = [render.render_case(browser, bundle, 'quantised__hc__wide', fixture, 'hc', 'wide', {}, out / mode / lane)
                    for lane, bundle in [('candidate', candidate), ('certified', ref)]]
            wide_ok = valid(a) and valid(b) and all(a.get(k) == b.get(k) for k in ('domSha256', 'pngSha256'))
            narrow_result = []
            for size, pad in [((110, 420), 32), ((120, 80), 32), ((200, 150), 32), ((90, 60), 16), ((20, 20), 0)]:
                fixed = narrow(browser, candidate, mode, size, pad, False)
                unfitted = narrow(browser, candidate, mode, size, pad, True)
                narrow_result.append({'size': size, 'pad': pad, 'fixed': fixed, 'unfitted': unfitted})
            result[mode] = {'wideIdentical': wide_ok, 'wideCandidate': a, 'wideCertified': b, 'narrow': narrow_result}
        browser.close()
    (out / 'receipt.json').write_text(json.dumps(result, indent=2) + '\n')
    for mode, r in result.items():
        print(mode, 'wide identical', r['wideIdentical'], *[(t['size'], t['pad'], round(t['fixed']['spill'], 3), round(t['unfitted']['spill'], 3)) for t in r['narrow']], flush=True)
    return not all(r['wideIdentical'] and
                   all(not t['fixed']['s5'] and not t['fixed']['pageErrors'] and not t['unfitted']['pageErrors'] for t in r['narrow']) and
                   any(t['unfitted']['s5'] and t['unfitted']['spill'] > .5 and t['fixed']['insets'] for t in r['narrow'])
                   for r in result.values())

if __name__ == '__main__':
    sys.exit(main())
