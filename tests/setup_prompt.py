#!/usr/bin/env python3
"""Review 3 findings 6 and 7: the setup prompt grows with the card and is read once.

  G  growth (finding 6): along 1 px width ladders (w 20..400 at h 60/80/120/300) and height ladders (h 20..300 at
     w 90/120/200/400), for every non-chart state (no data view, no rows, Current only, Max only, no valid values)
     x title on/off x quirks/standards page, the prompt's VISIBLE text (the message drawn, cut to what its ellipsis
     shows) never gets shorter as the card grows, and no line of it is ever part drawn (its text rects cut by any
     clipping box: the message, the panel, the card, the host). Sizes are stepped with update() on one mounted
     visual (the fit is synchronous).
  A  accessibility (finding 7): Chromium's accessibility tree for every state at every non-chart size (20x20 ..
     1280x720) x title on/off x both pages: each sentence of the state's full explanation occurs exactly once, and no short form of
     it ("Add Current Value and Max Value", "No valid values", "Add Max Value") is read beside it.

  python3 tests/setup_prompt.py [--only G|A] [--bundle PATH]
Prints the bundle path and sha256, "SETUP G: ..." / "SETUP A: ..." lines; exits 1 on any failure.
"""
import argparse
import hashlib
import itertools
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
import scrollbars  # noqa: E402

HERE = Path(__file__).resolve().parent
PAGES = {'quirks': scrollbars.QUIRKS, 'standards': scrollbars.STANDARDS}
STATES = {
    'nodataview': ([], {'noDataView': True}),
    'norows': ([], {}),
    'current-only': ([{'category': 'r0', 'current': 80}, {'category': 'r1', 'current': 15}], {}),
    'max-only': ([{'category': 'r0', 'max': 80}, {'category': 'r1', 'max': 15}], {}),
    'invalid': ([{'category': 'Depot 01', 'current': 'n/a', 'max': 0}, {'category': 'Depot 02', 'current': 40, 'max': -5}], {}),
}
WIDTH_LADDERS = [(60, range(20, 401)), (80, range(20, 401)), (120, range(20, 401)), (300, range(20, 401))]
HEIGHT_LADDERS = [(90, range(20, 301)), (120, range(20, 301)), (200, range(20, 301)), (400, range(20, 301))]
A11Y_SIZES = [(20, 20), (90, 60), (110, 420), (120, 80), (200, 150), (300, 200), (400, 300), (588, 617), (1280, 400), (1280, 720)]
MOUNT = """async c => { PBC.instances.host?.visual.destroy?.(); document.body.replaceChildren(); PBC.mountVisual(c); await PBC.instances.host.receipts.licence; }"""
READ = r"""([w, h]) => {
  PBC.updateVisual('host', { width: w, height: h });
  const root = document.getElementById('host');
  const t = root.querySelector('.progress-empty-text');
  if (!t || !t.getClientRects().length || getComputedStyle(t).display === 'none') return { text: '', partial: false };
  const clips = [];
  for (let a = t; a; a = a.parentElement) { const cs = getComputedStyle(a); if (cs.overflowY !== 'visible' || cs.overflowX !== 'visible') clips.push(a); if (a === root) break; }
  const range = document.createRange(); range.selectNodeContents(t);
  let partial = false, seenAny = false;
  for (const r of range.getClientRects()) {
    if (r.height < 0.5 || r.width < 0.5) continue;
    let top = r.top, bottom = r.bottom;
    for (const a of clips) { const b = a.getBoundingClientRect(); const k = a.offsetHeight ? b.height / a.offsetHeight : 1;
      const at = b.top + a.clientTop * k; top = Math.max(top, at); bottom = Math.min(bottom, at + a.clientHeight * k); }
    const seen = bottom - top;
    if (seen > 0.5) seenAny = true;
    if (seen > 0.5 && seen < r.height - 0.5) partial = true;
  }
  const s = t.textContent || '';
  const cut = t.scrollWidth > t.clientWidth + 0.5 ? Math.floor(s.length * t.clientWidth / t.scrollWidth) : s.length;
  return { text: seenAny ? s.slice(0, cut) : '', partial };
}"""


def explanation_sentences(state, shed=True):
    """The sentences the state says. The no-valid-values detail sentence belongs to the shed state's accessible name
    (and tooltip) only; a panel drawn in full shows, and is read as, its message."""
    t = render.strings()
    pair = f"{t['Visual_Field_CurrentValue']} {t['Visual_EmptyState_And']} {t['Visual_Field_MaxValue']}"
    if state in ('nodataview', 'norows'):
        full = f"{t['Visual_EmptyState_Prefix']}{pair} {t['Visual_EmptyState_Suffix']}"
    elif state == 'current-only':
        full = f"{t['Visual_EmptyState_Prefix']}{t['Visual_Field_MaxValue']} {t['Visual_EmptyState_SuffixOne']}"
    elif state == 'max-only':
        full = f"{t['Visual_EmptyState_Prefix']}{t['Visual_Field_CurrentValue']} {t['Visual_EmptyState_SuffixOne']}"
    else:
        full = f"{pair} {t['Visual_NoValid_Suffix']}" + (f" {t['Visual_NoValid_Detail']}" if shed else '')
    return [x.strip() for x in re.split(r'(?<=\.)\s+', full) if x.strip()]


def short_forms():
    t = render.strings()
    return [t['Visual_EmptyState_Short'], t['Visual_NoValid_Short'], t['Visual_EmptyState_Prefix'] + t['Visual_Field_MaxValue'],
            t['Visual_EmptyState_Prefix'] + t['Visual_Field_CurrentValue']]


def config(state, w, h, title, theme='light'):
    rows, extra = STATES[state]
    objects = {'titleSettings': {'showTitle': True, 'titleText': scrollbars.TITLE}} if title else {}
    c = render.deep_merge({'width': w, 'height': h, 'rows': rows, 'objects': objects, 'strings': render.strings()}, render.THEMES[theme])
    c.update(extra)
    return c


def open_page(browser, bundle, mode):
    page = browser.new_page(reduced_motion='reduce', viewport={'width': 1300, 'height': 740}, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_content(PAGES[mode])
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(HERE / 'host.js'))
    return page, errors


def part_g(browser, bundle):
    fails, ladders, steps = [], 0, 0
    for mode in PAGES:
        page, errors = open_page(browser, bundle, mode)
        for state, title in itertools.product(STATES, (True, False)):
            page.evaluate(MOUNT, config(state, 20, 20, title))
            for axis, ladder in (('w', WIDTH_LADDERS), ('h', HEIGHT_LADDERS)):
                for fixed, span in ladder:
                    ladders += 1
                    prev = None
                    for v in span:
                        w, h = (v, fixed) if axis == 'w' else (fixed, v)
                        r = page.evaluate(READ, [w, h])
                        steps += 1
                        where = f'{mode}/{state}/title-{"on" if title else "off"} {w}x{h}'
                        if r['partial']:
                            fails.append(f'  PART-DRAWN {where}: "{r["text"][:40]}"')
                        if prev is not None and len(r['text']) < len(prev[1]):
                            fails.append(f'  SHORTER {where} (from {prev[0]}): "{prev[1][:40]}" -> "{r["text"][:40]}"')
                        prev = (f'{w}x{h}', r['text'])
        fails += [f'  PAGE ERROR {mode}: {e}' for e in errors[:3]]
        page.close()
    shorter = sum(1 for f in fails if 'SHORTER' in f)
    partial = sum(1 for f in fails if 'PART-DRAWN' in f)
    print(f'SETUP G: {ladders} ladders, {steps} sizes; visible prompt got shorter at {shorter}; part drawn at {partial}')
    return fails


def spoken(cdp):
    """What a screen reader reads, from Chromium's full accessibility tree (CDP; Playwright dropped page.accessibility):
    the text of every unignored static text node run together, and each name set by aria-label on its own line."""
    text, labels = [], []
    nodes = cdp.send('Accessibility.getFullAXTree')['nodes']
    by_id = {n['nodeId']: n for n in nodes}

    def walk(n):  # document order: the flat list is not
        if not n.get('ignored'):
            name = n.get('name') or {}
            value = name.get('value') or ''
            role = (n.get('role') or {}).get('value')
            if role in ('StaticText', 'text'):
                text.append(value)
            elif value and any(s.get('attribute') == 'aria-label' and s.get('value') for s in name.get('sources', [])):
                labels.append(value)
        for cid in n.get('childIds', []):
            if cid in by_id:
                walk(by_id[cid])
    walk(nodes[0])
    return re.sub(r'[ \t]+', ' ', ''.join(text)) + '\n' + '\n'.join(labels)


def part_a(browser, bundle):
    fails, total, ok = [], 0, 0
    for mode in PAGES:
        page, errors = open_page(browser, bundle, mode)
        cdp = page.context.new_cdp_session(page)
        for state, (w, h), title in itertools.product(STATES, A11Y_SIZES, (True, False)):
            page.set_viewport_size({'width': max(w, 40), 'height': max(h, 40)})
            page.evaluate(MOUNT, config(state, w, h, title))
            blob = spoken(cdp)
            shed = page.evaluate("() => !!document.querySelector('#host [role=note][aria-label]')")
            total += 1
            sentences = explanation_sentences(state, shed)
            counts = {s: blob.count(s) for s in sentences}
            rest = blob
            for s in sentences:
                rest = rest.replace(s, '')
            # the short visible form read beside the full name is the same prompt twice (review 3 finding 7)
            again = [x for x in short_forms() if x in rest]
            if all(c == 1 for c in counts.values()) and not again:
                ok += 1
            else:
                fails.append(f'  READ {mode}/{state}/{w}x{h}/title-{"on" if title else "off"}: {counts} again {again} | {blob[:160]!r}')
        fails += [f'  PAGE ERROR {mode}: {e}' for e in errors[:3]]
        page.close()
    print(f'SETUP A: {ok}/{total} states read each sentence of their explanation exactly once')
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='GA')
    ap.add_argument('--bundle', default=str(render.OUT_ROOT / 'bundle' / 'visual.js'))
    args = ap.parse_args()
    bundle = Path(args.bundle)
    print(f'BUNDLE {bundle} sha256 {hashlib.sha256(bundle.read_bytes()).hexdigest()}')
    fails = []
    with sync_playwright() as runner:
        browser = scrollbars.launch(runner)
        if 'G' in args.only:
            fails += part_g(browser, bundle)
        if 'A' in args.only:
            fails += part_a(browser, bundle)
        browser.close()
    for f in fails[:40]:
        print(f)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
