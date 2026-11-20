#!/usr/bin/env python3
"""Identity control for the Keep report colours / Show Background round: with both properties ABSENT, or written
explicitly at their defaults (codexTheme.keepReportColours false, background.show true), the built bundle draws
raw-DOM-, normalised-DOM-, PNG- and host-call-identical to the pre-roll head REF (e74a81b, built once from
`git archive` into $PBC_OUT/ref-<sha> with this harness's build.cjs), on:
  * the padding matrix: list (40 rows), grid (40 rows) and the empty state x 360x520, 1024x560, 240x520 x
    light and dark pages under Automatic, Dark, Light and Neon, plus high contrast x Content padding absent, 0
    and 32;
  * every legacy fixture (tests/fixtures.json) under forced Dark, Light and Neon at 360x520 on a light page.
Host calls: after the screenshot, hover, click, Enter and right-click the first row, then right-click empty space;
every receipt (rendering events, select / context-menu / tooltip calls, persist and licence calls) must match.
The 70-case legacy control against main's baselines is tests/control.sh.
Review 3 item D: a forced mode paints the card, so a legacy fixture whose DEFAULT bar / LED colour reads under 3:1
against the painted track has that colour raised to 3:1; such a case passes only if only colour values differ, the
card outside its rows is identical, and every row whose colours changed had its own band mark raised from under 3:1
to >= 3:1 (theme_cases.d_only, from the screenshot's track pixel), with identical host calls; the explicit variant
must equal this branch absent.

  python3 tests/fxbg_identity.py [--jobs N]     needs node tests/build.cjs first
  python3 tests/fxbg_identity.py --positive    POSITIVE CONTROL: the explicit variant also carries barHeight 13 and
                                               a Neon Glow Strength of 80, so it MUST differ (exit 1 expected)
Prints one line per variant and  FXBG_IDENTITY: <i>/<n> identical (raw dom + dom + png + calls) across <v> variants
Exit 0 all identical, 1 a difference, 2 harness error (never "identical").
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# Desktop round 2 item 6: the references (685abea / e74a81b) drew "kg" when no unit was saved; save it explicitly
# for every fixture that saved none, so the comparison stays DOM + PNG control (render.IMPLICIT_KG, tests/host.js)
os.environ.setdefault('PBC_IMPLICIT_KG', '1')
import render  # noqa: E402
import theme_cases  # noqa: E402

REPO = HERE.parent
REF = 'e74a81b'
VARIANTS = {'absent': {}, 'explicit': {'codexTheme': {'keepReportColours': False}, 'background': {'show': True}}}
MODES = {'auto': {}, 'dark': {'codexTheme': {'mode': 'dark'}}, 'light': {'codexTheme': {'mode': 'light'}},
         'neon': {'codexTheme': {'mode': 'dark', 'neon': True}}}
PADS = {'pad-absent': {}, 'pad0': {'contentPadding': {'top': 0, 'right': 0, 'bottom': 0, 'left': 0}},
        'pad32': {'contentPadding': {'top': 32, 'right': 32, 'bottom': 32, 'left': 32}}}
SIZES = {'narrow': (360, 520), 'wide': (1024, 560), '240': (240, 520)}


def tall_rows(n=40):
    return [{'category': f'Region {i + 1}', 'current': 100 + 37 * i, 'max': 1000 + 11 * i} for i in range(n)]


def ref_bundle():
    sha = subprocess.run(['git', '-C', str(REPO), 'rev-parse', REF], capture_output=True, text=True, check=True).stdout.strip()
    out = render.OUT_ROOT / f'ref-{sha[:7]}'
    src = render.OUT_ROOT / f'ref-{sha[:7]}-src'
    bundle, stamp = out / 'bundle' / 'visual.js', out / 'source-sha.txt'
    if bundle.exists() and stamp.exists() and stamp.read_text().strip() == sha:
        return bundle, sha
    shutil.rmtree(src, ignore_errors=True)
    src.mkdir(parents=True)
    archive = subprocess.run(['git', '-C', str(REPO), 'archive', sha], capture_output=True, check=True).stdout
    subprocess.run(['tar', '-x', '-C', str(src)], input=archive, check=True)
    for name in ('build.cjs', 'source-loader.cjs', 'style-loader.cjs'):
        shutil.copy(HERE / name, src / 'tests' / name)
    os.symlink(REPO / 'node_modules', src / 'node_modules')
    subprocess.run(['node', str(src / 'tests' / 'build.cjs')], env=dict(os.environ, PBC_OUT=str(out)), check=True, capture_output=True)
    stamp.write_text(sha + '\n')
    return bundle, sha


def jobs():
    fx = render.load_fixtures()
    layouts = {'list': ({'rows': tall_rows()}, {}), 'grid': ({'rows': tall_rows()}, {'barSettings': {'layout': 'grid'}}),
               'empty': (fx['nodata'], {})}
    out = []
    for lname, (fixture, objs) in layouts.items():
        for sname, size in SIZES.items():
            for pname, pad in PADS.items():
                for theme in ('light', 'dark'):
                    for mname, mode in MODES.items():
                        out.append((f'{lname}__{sname}__{pname}__{theme}__{mname}', fixture, theme, size, render.deep_merge(render.deep_merge(objs, pad), mode)))
                out.append((f'{lname}__{sname}__{pname}__hc__auto', fixture, 'hc', size, render.deep_merge(objs, pad)))
    for name in render.BASELINE_FIXTURES:
        for mname in ('dark', 'light', 'neon'):
            f = fx[name]
            out.append((f'legacy-{name}__{mname}', f, 'light', SIZES['narrow'], render.deep_merge(f.get('objects', {}), MODES[mname])))
    return out


INTERACT = r"""
async () => {
  const inst = PBC.instances.host; const host = document.getElementById('host'); const r = host.getBoundingClientRect();
  const row = host.querySelector('.progress-row');
  const fire = (el, type, x, y, extra = {}) => el.dispatchEvent(new MouseEvent(type, Object.assign({ bubbles: true, cancelable: true, clientX: x, clientY: y }, extra)));
  if (row) { const b = row.getBoundingClientRect(); const x = b.left + 5, y = b.top + 5;
    fire(row, 'mousemove', x, y); fire(row, 'mouseleave', x, y); fire(row, 'click', x, y); fire(row, 'click', x, y, { ctrlKey: true });
    row.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })); fire(row, 'contextmenu', x, y); }
  const e = document.elementFromPoint(r.left + r.width - 2, r.top + r.height - 2);
  if (e && host.contains(e)) fire(e, 'contextmenu', r.left + r.width - 2, r.top + r.height - 2);
  await new Promise(res => setTimeout(res, 0));
  const k = inst.receipts;
  return JSON.stringify({ failed: k.failed, started: k.started, finished: k.finished, select: k.selectCalls, clear: k.clearCalls,
    tips: k.tooltipShows, hides: k.tooltipHides, menus: k.contextMenus, persist: k.persistCalls, licence: k.licenceCalls, notices: k.licenceNotices,
    target: e ? String(e.className) : null });
}
"""


def _run(batch):
    from playwright.sync_api import sync_playwright
    items, bundles = batch
    out = []
    strings = render.strings()
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for (name, label), fixture, theme, size, objects in items:
            w, h = size
            config = render.deep_merge({'width': w, 'height': h, 'rows': fixture['rows'], 'objects': objects, 'strings': strings}, render.THEMES[theme])
            for key in ('segment', 'formats', 'noDataView'):
                if key in fixture:
                    config[key] = fixture[key]
            ctx, page, errors = render.make_page(browser, w, h, Path(bundles[label]))
            r = {}
            try:
                page.evaluate('c => PBC.mountVisual(c)', config)
                page.evaluate('PBC.settle()')
                raw = page.evaluate("document.getElementById('host').outerHTML")
                dom = page.evaluate('pbcSerialize()')
                png = page.screenshot()
                needs_fit = page.evaluate(render.NEEDS_FIT_JS)
                calls = page.evaluate(INTERACT)
                r = {'needsFit': needs_fit, 'raw': hashlib.sha256(raw.encode()).hexdigest(), 'dom': hashlib.sha256(dom.encode()).hexdigest(),
                     'png': hashlib.sha256(png).hexdigest(), 'calls': calls, 'errors': list(errors)}
                if name.startswith('legacy-'):
                    r['domText'] = dom  # review 2: a classed registration is judged by its class test
                    r['marks'] = theme_cases.read_marks(page, png)  # review 3 item D: default marks vs the painted track
            except Exception as error:  # never silent
                r = {'exception': str(error), 'errors': list(errors)}
            finally:
                ctx.close()
            out.append(((name, label), r))
        browser.close()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jobs', type=int, default=int(os.environ.get('PBC_JOBS', '4')))
    ap.add_argument('--positive', action='store_true')
    args = ap.parse_args()
    if args.positive:
        VARIANTS['explicit'] = render.deep_merge(VARIANTS['explicit'], {'barSettings': {'barHeight': 13}, 'codexTheme': {'glowStrength': 80}})
    head = render.OUT_ROOT / 'bundle' / 'visual.js'
    if not head.exists():
        print(f'missing bundle {head}: run node tests/build.cjs')
        sys.exit(2)
    try:
        ref, sha = ref_bundle()
    except subprocess.CalledProcessError as error:
        print(f'HARNESS ERROR: reference build failed: {error}')
        sys.exit(2)
    t0 = time.perf_counter()
    base = jobs()
    bundles = {'ref': str(ref), 'absent': str(head), 'explicit': str(head)}
    items = [((name, 'ref'), f, t, s, o) for name, f, t, s, o in base]
    for v, overlay in VARIANTS.items():
        items += [((name, v), f, t, s, render.deep_merge(o, overlay)) for name, f, t, s, o in base]
    batches = [(items[i::args.jobs], bundles) for i in range(args.jobs)]
    res = {}
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for part in pool.map(_run, batches):
            res.update(dict(part))
    harness = [k for k, r in res.items() if r.get('exception') or r.get('errors') or json.loads(r.get('calls', '{"failed": []}'))['failed']]
    if harness:
        k = harness[0]
        print(f'HARNESS ERROR: {len(harness)} renders with exceptions/page errors/renderingFailed, e.g. {k}: {res[k].get("exception") or res[k].get("errors") or res[k].get("calls")}')
        sys.exit(2)
    total_same, total = 0, 0
    fit = [name for name, *_ in base if res[(name, 'ref')]['needsFit']]
    # review 2: a legacy fixture whose light/narrow case is registered with a class (tests/registered_deltas.json)
    # differs from the reference by that class in the forced modes too; absent must pass the class test
    # (legacy_parity.class_holds), explicit must equal absent
    from legacy_parity import class_holds
    reg = json.loads((Path(__file__).resolve().parent / 'registered_deltas.json').read_text())['cases']
    def classed(name):
        if not name.startswith('legacy-'):
            return None
        return (reg.get(name[len('legacy-'):].rsplit('__', 1)[0] + '__light__narrow') or {}).get('class')
    for v in VARIANTS:
        same, diffs, by_class, by_d, raised = 0, [], 0, 0, 0
        for name, *_ in base:
            cls = classed(name)
            if cls and not res[(name, 'ref')]['needsFit']:
                a, b = res[(name, 'ref')], res[(name, v)]
                if v == 'absent':
                    ok = a['dom'] == b['dom'] and a['png'] == b['png'] or class_holds(cls, b['domText'], a['domText'])
                    bad = [] if ok else [f'class {cls} test fails']
                else:
                    bad = [f for f in ('raw', 'dom', 'png', 'calls') if res[(name, 'absent')][f] != b[f]]
                if bad:
                    diffs.append(f'{name} [{",".join(bad)}]')
                else:
                    same += 1
                    by_class += 1
                continue
            # Desktop round 1: where the reference's content did not fit, this branch draws the fit (registered
            # scroller / scale / title); there the explicit variant must equal this branch's absent render instead
            a, b = res[(name, 'ref')], res[(name, v)]
            if a['needsFit']:
                if v == 'absent':
                    same += 1
                    continue
                a = res[(name, 'absent')]
            bad = [f for f in ('raw', 'dom', 'png', 'calls') if a[f] != b[f]]
            if bad and name.startswith('legacy-') and not res[(name, 'ref')]['needsFit']:
                # review 3 item D: in a forced mode the card is painted, so a DEFAULT bar / LED colour under 3:1 against
                # the painted track is raised to 3:1 and nothing else changes (theme_cases.d_only); explicit = absent
                if v == 'absent':
                    ok, why = theme_cases.d_only(b['domText'], b['marks'], a['domText'], a['marks'])
                    if ok and a['calls'] == b['calls']:
                        same += 1
                        by_d += 1
                        raised += why
                        continue
                    bad.append(f'not item D only: {why if not ok else "host calls differ"}')
                else:
                    bad = [f for f in ('raw', 'dom', 'png', 'calls') if res[(name, 'absent')][f] != b[f]]
                    if not bad:
                        same += 1
                        by_d += 1
                        continue
            if bad:
                diffs.append(f'{name} [{",".join(bad)}]')
            else:
                same += 1
        total_same += same
        total += len(base)
        print(f'FXBG_IDENTITY {v}: {same}/{len(base)} identical to {sha[:7]} (raw dom + dom + png + calls; '
              f'{len(fit)} cases whose reference overflowed compared {"as the fit" if v == "absent" else "with this branch absent"}; '
              f'{by_class} registered with a review 2 class {"passing its class test" if v == "absent" else "equal to this branch absent"}; ' +
              (f'{by_d} legacy cases differing by item D only ({raised} rows whose default band mark was raised to 3:1 on the painted track, theme_cases.d_only))' if v == 'absent'
               else f'{by_d} legacy cases differing from the reference compared with this branch absent instead (item D))'))
        for d in diffs[:12]:
            print('  DIFFERS', d)
    moved = sum(1 for name, *_ in base if json.loads(res[(name, 'ref')]['calls'])['select'])
    print(f'FXBG_IDENTITY: {total_same}/{total} identical across {len(VARIANTS)} variants '
          f'({len(items)} renders, {moved} with select calls recorded, {time.perf_counter() - t0:.0f} s, chrome {render.CHROME})')
    sys.exit(0 if total_same == total else 1)


if __name__ == '__main__':
    main()
