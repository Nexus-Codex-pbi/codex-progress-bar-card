#!/usr/bin/env python3
"""Format pane vs main. Builds main's source (git archive main) into $PBC_OUT/main-out with this
harness's build.cjs, mounts every legacy fixture in both bundles with the contentPadding object absent,
written explicitly at the defaults, and (fxbg round) with Codex Theme forced to Dark, and compares the full
getFormattingModel() JSON. The intended differences are removed before comparing; nothing else may differ:
  * the new Content padding card (contentPadding-card);
  * Background > Show Background (background.show, the Background card's top-level toggle);
  * Codex Theme > Keep report colours (codexTheme.keepReportColours, a slice shown only when a mode is forced).
Each removal is reported ("PANE delta", "PANE fxbg") so the exclusions are shown to take away exactly those
and no other.
  * Desktop round 2 item 6: Value Unit's default value and placeholder ("kg"/"kg" on main, ""/"No unit" here), set
    back to main's on this branch's bundle only and reported per model ("PANE unit"). Run without PBC_IMPLICIT_KG.

  python3 tests/pane_check.py        (needs node tests/build.cjs first; builds main on first run)
Prints "PANE: N/M formatting models identical to main (Content padding card excluded)"
and "PANE delta: ..." (cards present here and absent on main, per model).
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
MODEL_JS = """() => {
  const m = PBC.instances.host.visual.getFormattingModel();
  const all = (m.cards || []).map(c => c.uid);
  const removed = (m.cards || []).filter(c => ['contentPadding-card'].includes(c.uid))
    .map(c => ({ uid: c.uid, slices: c.groups.flatMap(g => g.slices.map(s => s.control.properties.descriptor.objectName + '.' + s.control.properties.descriptor.propertyName)) }));
  if (!window.PANE_KEEP_DISPLAY) m.cards = (m.cards || []).filter(c => !['contentPadding-card'].includes(c.uid));
  // fxbg round: the two added properties, wherever they appear (top-level toggle, slice, revert-to-default list).
  const added = [['background', 'show'], ['codexTheme', 'keepReportColours']];
  const isAdded = d => !!d && added.some(([o, p]) => d.objectName === o && d.propertyName === p);
  const fx = [];
  for (const c of (m.cards || [])) {
    if (c.topLevelToggle && isAdded(c.topLevelToggle.control.properties.descriptor)) {
      const t = c.topLevelToggle; fx.push(`${c.uid}:topLevelToggle(${t.displayName}|${t.description || ''}|${t.control.type}|${t.control.properties.value})`);
      if (!window.PANE_KEEP_DISPLAY) delete c.topLevelToggle;
    }
    for (const g of (c.groups || [])) {
      for (const s of g.slices.filter(s => isAdded(s.control && s.control.properties && s.control.properties.descriptor))) {
        fx.push(`${c.uid}:slice(${s.displayName}|${s.description || ''}|${s.control.type}|${s.control.properties.value}|after ${g.slices[g.slices.indexOf(s) - 1].uid})`);
      }
      if (!window.PANE_KEEP_DISPLAY) g.slices = g.slices.filter(s => !isAdded(s.control && s.control.properties && s.control.properties.descriptor));
    }
    if (c.revertToDefaultDescriptors) {
      for (const d of c.revertToDefaultDescriptors.filter(isAdded)) fx.push(`${c.uid}:revert(${d.objectName}.${d.propertyName})`);
      if (!window.PANE_KEEP_DISPLAY) c.revertToDefaultDescriptors = c.revertToDefaultDescriptors.filter(d => !isAdded(d));
    }
  }
  // Desktop round 2 item 6 (owner decision 2026-11-19): Value Unit defaults to no unit, placeholder "No unit" (main: "kg", "kg").
  // On this branch's bundle only, exactly that pair is set back to main's so the rest of the model is compared; each one is reported.
  const unit = [];
  for (const c of (m.cards || [])) for (const g of (c.groups || [])) for (const s of g.slices) {
    const p = s.control && s.control.properties, d = p && p.descriptor;
    if (!d || d.objectName !== 'valueSettings' || d.propertyName !== 'valueUnit') continue;
    unit.push(`value ${JSON.stringify(p.value)} placeholder ${JSON.stringify(p.placeholder)}`);
    if (window.PANE_UNIT_HEAD && !window.PANE_KEEP_DISPLAY) {
      if (p.value === '' && !window.PANE_UNIT_SAVED) p.value = 'kg';  // a saved unit (even "") is the report's, not the default
      if (p.placeholder === 'No unit') p.placeholder = 'kg';
    }
  }
  // Review 2 finding 5: the seven repeating colours carry the wildcard selector Fixed Colour and Values Colour already
  // carry (fx resolved per row). On this branch's bundle only, exactly that selector is taken off those seven so
  // the rest of the model is compared; each removal is reported ("PANE fx-rows") and the count is checked.
  const rowfx = [], rowshown = [], anchorfx = [];
  const SEVEN = ['barSettings.trackColor', 'barSettings.rowBackground', 'valueSettings.categoryColor', 'valueSettings.labelColor',
                 'zoneSettings.safeColor', 'zoneSettings.warningColor', 'zoneSettings.dangerColor'];
  for (const c of (m.cards || [])) for (const g of (c.groups || [])) for (const s of g.slices) {
    const d = s.control && s.control.properties && s.control.properties.descriptor;
    if (d && ['zoneSettings.fixedColor', 'valueSettings.valuesColor'].includes(d.objectName + '.' + d.propertyName) && d.selector) anchorfx.push(d.propertyName);
    if (!d || !SEVEN.includes(d.objectName + '.' + d.propertyName)) continue;
    rowshown.push(d.objectName + '.' + d.propertyName);
    if (d.selector) rowfx.push(`${d.objectName}.${d.propertyName}:${JSON.stringify(d.selector)}|alt ${JSON.stringify(d.altConstantValueSelector)}|${d.instanceKind}`);
    if (window.PANE_UNIT_HEAD && !window.PANE_KEEP_DISPLAY && d.selector && d.selector.data && d.selector.data[0] && d.selector.data[0].dataViewWildcard) {
      delete d.selector;
      if (d.altConstantValueSelector === undefined) delete d.altConstantValueSelector;
    }
  }
  return JSON.stringify({ model: m, all, removed, fx, unit, rowfx, rowshown, anchorfx });
}"""


def main_bundle():
    src = render.OUT_ROOT / 'main-src'
    out = render.OUT_ROOT / 'main-out'
    sha = subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'main'], capture_output=True, text=True, check=True).stdout.strip()
    stamp = out / 'source-sha.txt'
    bundle = out / 'bundle' / 'visual.js'
    if bundle.exists() and stamp.exists() and stamp.read_text().strip() == sha:
        return bundle, sha
    shutil.rmtree(src, ignore_errors=True)
    src.mkdir(parents=True)
    archive = subprocess.run(['git', '-C', str(REPO), 'archive', 'main'], capture_output=True, check=True).stdout
    subprocess.run(['tar', '-x', '-C', str(src)], input=archive, check=True)
    (src / 'tests').mkdir(exist_ok=True)
    for name in ('build.cjs', 'source-loader.cjs', 'style-loader.cjs'):
        shutil.copy(HERE / name, src / 'tests' / name)
    os.symlink(REPO / 'node_modules', src / 'node_modules')
    env = dict(os.environ, PBC_OUT=str(out))
    subprocess.run(['node', str(src / 'tests' / 'build.cjs')], env=env, check=True, capture_output=True)
    stamp.write_text(sha + '\n')
    return bundle, sha


def models(browser, bundle, fixtures, head=False):
    out = {}
    for name, fx in fixtures.items():
        for variant, overlay in (('absent', {}), ('default', {'contentPadding': {'top': 8, 'right': 12, 'bottom': 8, 'left': 12}}),
                                 ('forced-dark', {'codexTheme': {'mode': 'dark'}})):
            config = render.deep_merge({'width': 360, 'height': 520, 'rows': fx['rows'], 'objects': render.deep_merge(fx.get('objects', {}), overlay), 'strings': render.strings()}, render.THEMES['light'])
            for key in ('segment', 'formats', 'noDataView'):
                if key in fx:
                    config[key] = fx[key]
            ctx, page, errors = render.make_page(browser, 360, 520, bundle)
            try:
                if os.environ.get('PANE_KEEP_DISPLAY'):  # sensitivity proof: keep the one intended difference
                    page.evaluate('window.PANE_KEEP_DISPLAY = true')
                if head:
                    page.evaluate('window.PANE_UNIT_HEAD = true')
                    if 'valueUnit' in config['objects'].get('valueSettings', {}):
                        page.evaluate('window.PANE_UNIT_SAVED = true')
                page.evaluate('c => PBC.mountVisual(c)', config)
                page.evaluate('PBC.settle()')
                out[f'{name}/{variant}'] = json.loads(page.evaluate(MODEL_JS))
            finally:
                ctx.close()
    return out


def compare(browser):
    mb, sha = main_bundle()
    import hashlib
    for which, path in (('main', mb), ('head', render.OUT_ROOT / 'bundle' / 'visual.js')):
        print(f'BUNDLE {which} {path} sha256 {hashlib.sha256(Path(path).read_bytes()).hexdigest()}')
    fixtures = render.load_fixtures()
    a = models(browser, mb, fixtures)
    b = models(browser, render.OUT_ROOT / 'bundle' / 'visual.js', fixtures, head=True)
    # review 3 item A (shared Step 0 copy of codexThemeSettings.ts): the Codex Theme mode description gains ", or the
    # report theme when none is set" (text only, the one allowed description edit); normalised here and counted
    new_desc, old_desc = ('Automatic follows your Background colour, or the report theme when none is set; Dark and Light force the Codex look',
                          'Automatic follows your Background colour; Dark and Light force the Codex look')
    desc_models = 0
    for k in b:
        text = json.dumps(b[k]['model'])
        if new_desc in text:
            desc_models += 1
            b[k]['model'] = json.loads(text.replace(new_desc, old_desc))
    print(f'PANE codexTheme description: {desc_models}/{len(b)} models carry the review 3 item A text (normalised to main\'s); '
          f'main carries it in {sum(1 for k in a if new_desc in json.dumps(a[k]["model"]))}')
    diffs = [k for k in a if a[k]['model'] != b[k]['model']]
    # the delta: card uids present here and not on main, with what each removed card carries
    delta = {}
    for k in a:
        extra = tuple(u for u in b[k]['all'] if u not in a[k]['all'])
        missing = tuple(u for u in a[k]['all'] if u not in b[k]['all'])
        removed = tuple((r['uid'], tuple(r['slices'])) for r in b[k]['removed'])
        delta.setdefault((extra, missing, removed), []).append(k)
    fxdelta = {}
    for k in b:
        fxdelta.setdefault(tuple(b[k].get('fx', [])), []).append(k)
    leaked = [k for k in a if a[k].get('fx')]  # main must hold neither property
    unitdelta = {}
    for k in b:
        unitdelta.setdefault((tuple(a[k]['unit']), tuple(b[k]['unit'])), []).append(k)
    # a model may hide some of the seven (e.g. zone colours with zones off): every slice SHOWN must carry the selector,
    # and across the models all seven must be shown somewhere
    # where no row renders (setup message) Fixed Colour and Values Colour carry no selector either (there is no row to
    # carry a rule): there the seven must carry none, like those two; everywhere else every shown one must carry it
    def wired(k):
        return len(b[k].get('anchorfx', [])) > 0
    full = sum(1 for k in b if ((len(b[k].get('rowfx', [])) == len(b[k].get('rowshown', [])) > 0) if wired(k)
                                else not b[k].get('rowfx')))
    unwired = sorted(k for k in b if not wired(k))
    print(f'   PANE fx-rows: models with no row (Fixed/Values Colour unwired too, the seven must be too): {unwired}')
    b = {k: v for k, v in b.items() if wired(k)}
    shown = sum(len(b[k].get('rowshown', [])) for k in b)
    carried = sum(len(b[k].get('rowfx', [])) for k in b)
    seen = len({x for k in b for x in b[k].get('rowshown', [])})
    rowfx = ((full, shown, carried, seen), sum(len(a[k].get('rowfx', [])) for k in a),
             __import__('collections').Counter(x.split(':', 1)[1] for k in b for x in b[k].get('rowfx', [])))
    return len(a) - len(diffs), len(a), diffs + [f'{k} (main holds an added property)' for k in leaked], sha, delta, fxdelta, unitdelta, rowfx


def main():
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        same, total, diffs, sha, delta, fxdelta, unitdelta, (rowfx_full, rowfx_main, rowfx_kinds) = compare(browser)
        browser.close()
    print(f'PANE: {same}/{total} formatting models identical to main {sha[:7]} (Content padding card, background.show, codexTheme.keepReportColours excluded; Value Unit default normalised)')
    for (extra, missing, removed), keys in sorted(delta.items(), key=lambda kv: -len(kv[1])):
        excluded = ['%s(%d: %s)' % (u, len(s), ','.join(x.split('.')[1] for x in s)) for u, s in removed]
        print(f'PANE delta: {len(keys)}/{total} models: cards only here {list(extra)}, only on main {list(missing)}; excluded {excluded}')
    for fx, keys in sorted(fxdelta.items(), key=lambda kv: -len(kv[1])):
        forced = sum(1 for k in keys if k.endswith('/forced-dark'))
        print(f'PANE fxbg: {len(keys)}/{total} models ({forced} of them forced Dark) held {list(fx)}')
    for (ma, he), keys in sorted(unitdelta.items(), key=lambda kv: -len(kv[1])):
        print(f'PANE unit: {len(keys)}/{total} models: Value Unit on main {list(ma)}, here {list(he)} (item 6, normalised to main)')
    for d in diffs[:10]:
        print('PANE DIFF', d)
    full, shown, carried, seen = rowfx_full
    print(f'PANE fx-rows: {full}/{total} models pass (a model with rows carries the wildcard selector on every repeating-colour slice it shows; '
          f'one with no row carries none, like Fixed Colour and Values Colour) '
          f'({carried}/{shown} slices; {seen}/7 of the repeating colours shown across the models) (review 2 finding 5); '
          f'main carries it on {rowfx_main} of those slices')
    for k, v in sorted(rowfx_kinds.items(), key=lambda kv: -kv[1])[:3]:
        print(f'   PANE fx-rows {v} slices: {k}')
    sys.exit(0 if not diffs and full == total and carried == shown and seen == 7 and rowfx_main == 0 else 1)


if __name__ == '__main__':
    main()
