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
  return JSON.stringify({ model: m, all, removed, fx, unit });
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
    fixtures = render.load_fixtures()
    a = models(browser, mb, fixtures)
    b = models(browser, render.OUT_ROOT / 'bundle' / 'visual.js', fixtures, head=True)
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
    return len(a) - len(diffs), len(a), diffs + [f'{k} (main holds an added property)' for k in leaked], sha, delta, fxdelta, unitdelta


def main():
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        same, total, diffs, sha, delta, fxdelta, unitdelta = compare(browser)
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
    sys.exit(0 if not diffs else 1)


if __name__ == '__main__':
    main()
