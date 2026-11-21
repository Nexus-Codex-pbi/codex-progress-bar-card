#!/usr/bin/env python3
"""Legacy parity in BOTH page modes (Desktop round 1).

control.sh diffs this branch against tests/baselines (rendered from main) in the harness's quirks page only.
This renders the 70 legacy cases (render.BASELINE_FIXTURES x light/dark narrow/wide + HC wide) with three
bundles -- this branch ($PBC_OUT/bundle), main (git archive, tests/scrollbars.build_ref) and the SHIPPED
package dist/...1.0.0.16.pbiviz (its own content.js/css) -- in a quirks page AND a standards (<!DOCTYPE html>)
page, and compares normalised DOM + PNG:

  main vs dist   must be identical (proves the reference renders are the certified build)
  head vs main   must be identical, except the cases tests/registered_deltas.json names (each with its reason)

Desktop round 2 item 6 (owner decision 2026-11-19: the Value Unit default is no unit). The three pairs above run with
the unit saved explicitly as "kg" wherever the fixture saved none (render.IMPLICIT_KG, tests/host.js): main drew "kg"
by default, so they stay DOM + PNG control. Two more pairs hold the new default:
  head-nounit vs main-nounit   main with ONLY its default changed (scrollbars.UNIT_PATCH): must give exactly the
                               head vs main verdict (same registered cases), so the default is the only other change
  head-nounit vs main          the registered item 6 class: every case that shows a value differs (the " kg" text,
                               and the value column, which is sized to that text); printed with the DOM count left
                               after removing " kg" (render.strip_kg)

  python3 tests/legacy_parity.py [--out DIR]
Prints "PARITY <mode> <pair>: N/70 identical ..." and exits 1 on any unregistered difference, or when a
registered delta no longer differs (a stale registration hides nothing, so it fails too).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402
from scrollbars import build_ref  # noqa: E402
import grouping  # noqa: E402

GROUP_OLD = 'ref:HEAD+nf:f6f61d4'

HERE = Path(__file__).resolve().parent
TICK = re.compile(r'^\s*"(0|20|40|60|80|100|120)"$')


def empty_text_removed(dom):
    """The serialised DOM with every .progress-empty-text subtree's contents set aside (indentation-delimited)."""
    out, skip = [], None
    for line in dom.splitlines():
        indent = len(line) - len(line.lstrip())
        if skip is not None:
            if indent > skip:
                continue
            skip = None
        out.append(line)
        if 'class="progress-empty-text"' in line:
            skip = indent
    return '\n'.join(out)


def empty_text(dom):
    """Review 3: the exact text of the .progress-empty-text subtree (its text nodes joined by a space)."""
    out, inside = [], None
    for line in dom.splitlines():
        indent = len(line) - len(line.lstrip())
        if inside is not None:
            if indent <= inside:
                break
            if line.strip().startswith('"'):
                out.append(line.strip()[1:-1])
        elif 'class="progress-empty-text"' in line:
            inside = indent
    return ' '.join(out)


def class_holds(cls, head_dom, main_dom):
    """Review 2: the mechanical test behind a registered case's class (a case whose class fails is unregistered)."""
    if cls == 'review2-missing-role-text':  # only the setup message text differs, and it names exactly one field
        return (head_dom != main_dom and empty_text_removed(head_dom) == empty_text_removed(main_dom)
                and empty_text(head_dom) in ('Add Max Value field to display progress bars.', 'Add Current Value field to display progress bars.',
                                             'Add Max Value', 'Add Current Value'))
    return False


# fix round 5 P2: class certified-format-parity-with-power-bi. Every format text that changed from main is attributed
# to one class by its mechanical test, over review 4's format x value table (registered with the class) and over the
# text of the 70 legacy renders; anything left over is unexplained and fails.
FORMAT_CLASS = 'certified-format-parity-with-power-bi'
MAIN_REF = '685abea'
LONG_DIGITS = re.compile(r'\d{17,}')


def format_subclass(f):
    """The part of the format-parity class a format string belongs to, by its shape (None: not a format change)."""
    if f is None or f == '':
        return 'no-format-general'
    if re.fullmatch(r'[GgFfNnCcPpDdXxEe]\d*', f):
        return 'standard-format-strings'
    if re.search(r'[Ee][+-]', f):
        return 'exponents'
    first = f.split(';')[0]
    if re.search(r'0,+("|$)', first):
        return 'scaling-with-a-literal' if '"' in first else 'scaling'
    if ';' in f:
        return 'sections'
    if '"' in f or '\\' in f:
        return 'quoted-literals'
    if re.search(r'0-0', f):
        return 'interior-literals'
    if re.fullmatch(r'0{2,}(\.0+)?', f):
        return 'zero-padding'
    if re.fullmatch(r'[#.,]+', f):
        return 'optional-digits'
    return None


def digits_only(now, before):
    """Class s-largest-number-reads-as-power-bi: the two differ only inside digit runs past 16 significant digits."""
    a, b = grouping.strip_sep(now), grouping.strip_sep(before)
    mask = lambda s: LONG_DIGITS.sub(lambda m: f'<{len(m.group(0))} digits>', s)  # noqa: E731
    return a != b and mask(a) == mask(b) and bool(LONG_DIGITS.search(a))


def attribute_text(now, before, f=None):
    """The class a changed format text belongs to, or None."""
    if grouping.strip_sep(now) == grouping.strip_sep(before):
        return 'grouping-follows-pattern'
    if digits_only(now, before):
        return 's-largest-number-reads-as-power-bi'
    sub = format_subclass(f)
    return f'{FORMAT_CLASS}/{sub}' if sub else None


def run_formatter(pairs, src=None):
    env = dict(os.environ)
    if src:
        env['PBC_NF_SRC'] = str(src)
    out = subprocess.run(['node', str(HERE / 'format_oracle.cjs'), 'eval'], input=json.dumps(pairs), capture_output=True,
                         text=True, env=env, check=True)
    return json.loads(out.stdout)


def format_table_attribution(cls):
    """Main's formatter vs head's over the class table: every changed text attributed; the class examples re-derived."""
    table = cls['table']
    pairs = [[v, f] for f in table['formats'] for v in table['values']]
    with tempfile.TemporaryDirectory() as tmp:
        main_src = Path(tmp) / 'numberFormat.ts'
        main_src.write_bytes(subprocess.run(['git', '-C', str(HERE.parent), 'show', f'{MAIN_REF}:src/shared/numberFormat.ts'],
                                            capture_output=True, check=True).stdout)
        before = run_formatter(pairs, main_src)
        examples = [(sub, ex) for sub, xs in cls['examples'].items() for ex in xs]
        ex_pairs = [[ex['value'], ex['format']] for _, ex in examples]
        ex_before = run_formatter(ex_pairs, main_src)
    now = run_formatter(pairs)
    ex_now = run_formatter(ex_pairs)
    by, unexplained = {}, []
    for (v, f), a, b in zip(pairs, now, before):
        if a == b:
            continue
        c = attribute_text(a, b, f)
        if c and c.startswith(FORMAT_CLASS) and c.split('/')[1] not in cls['examples']:
            c = None
        by[c or 'unexplained'] = by.get(c or 'unexplained', 0) + 1
        if not c:
            unexplained.append((f, v, b, a))
    exceptions = {(e['format'], json.dumps(e['value'])): e for e in cls['named_exceptions']}
    bad = []
    for (sub, ex), a, b in zip(examples, ex_now, ex_before):
        exc = exceptions.get((ex['format'], json.dumps(ex['value'])))
        want_bi = exc['now'] if exc else ex['powerBi']
        if a != ex['now'] or b != ex['before'] or a != want_bi or attribute_text(a, b, ex['format']) != f'{FORMAT_CLASS}/{sub}':
            bad.append((sub, ex, {'now': a, 'before': b}))
    changed = sum(by.values())
    print(f'PARITY format texts (class table {len(table["formats"])} formats x {len(table["values"])} values, main {MAIN_REF} vs head '
          f'formatter): {changed} of {len(pairs)} texts changed; by class {json.dumps(dict(sorted(by.items())))}; '
          f'unexplained {len(unexplained)}; class examples {len(examples) - len(bad)}/{len(examples)} re-derived '
          f'({len(exceptions)} named exceptions)')
    for u in unexplained[:10]:
        print('  UNEXPLAINED FORMAT TEXT', u)
    for b in bad[:10]:
        print('  EXAMPLE NOT RE-DERIVED', b)
    return bool(unexplained or bad)


def text_items(dom):
    """Every text node and aria-label / title value of a serialised DOM, in document order."""
    items = []
    for line in dom.splitlines():
        s = line.strip()
        if s.startswith('"') and s.endswith('"'):
            items.append(s[1:-1])
        else:
            items += [v for _, v in grouping.TEXT_ATTR.findall(s)]
    return items


def legacy_text_attribution(mode, out, diff_names, registered, classes):
    """Head vs main over the legacy renders that differ: every changed text item attributed to a class."""
    by, unexplained = {}, []
    for name in diff_names:
        a = text_items((out / mode / 'head' / 'dom' / f'{name}.txt').read_text())
        b = text_items((out / mode / 'main' / 'dom' / f'{name}.txt').read_text())
        reg_cls = registered.get(name, {}).get('class')
        if reg_cls == 'review2-missing-role-text':
            # the setup message is registered text; its class test (class_holds) ran above
            by[reg_cls] = by.get(reg_cls, 0) + sum(1 for x, y in zip(a, b) if x != y) + abs(len(a) - len(b))
            continue
        if len(a) != len(b):
            unexplained.append((name, f'{len(a)} text items vs {len(b)}'))
            continue
        for x, y in zip(a, b):
            if x == y:
                continue
            c = attribute_text(x, y)
            if c == 's-largest-number-reads-as-power-bi' and name not in classes[c].get('cases', []):
                c = None
            by[c or 'unexplained'] = by.get(c or 'unexplained', 0) + 1
            if not c:
                unexplained.append((name, y[:80], x[:80]))
    print(f'PARITY {mode} legacy texts: {sum(by.values())} text items differ head vs main in {len(diff_names)} differing renders; '
          f'by class {json.dumps(dict(sorted(by.items())))}; unexplained {len(unexplained)}')
    for u in unexplained[:10]:
        print('  UNEXPLAINED TEXT', u)
    return bool(unexplained)


PAGES = {'quirks': '<html><head></head><body style="margin:0"></body></html>',
         'standards': '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0"></body></html>'}


def make_page_for(mode, implicit=True):
    def make_page(browser, width, height, bundle):
        context = browser.new_context(viewport={'width': width, 'height': height}, device_scale_factor=1, reduced_motion='reduce')
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.set_content(PAGES[mode])
        page.add_script_tag(path=str(bundle))
        page.add_script_tag(path=str(HERE / 'host.js'))
        page.add_script_tag(path=str(HERE / 'normalize.js'))
        render.implicit_unit(page, implicit)
        return context, page, errors
    return make_page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(render.OUT_ROOT / 'legacy-parity'))
    args = ap.parse_args()
    out = Path(args.out)
    head = render.OUT_ROOT / 'bundle' / 'visual.js'
    bundles = {'head': (head, True), 'main': (build_ref('main'), True), 'dist': (build_ref('dist'), True),
               'head-nounit': (head, False), 'main-nounit': (build_ref('main-nounit'), False),
               # review 3 grouping-follows-pattern: the head with the formatter before the owner's decision
               'head-groupold': (build_ref(GROUP_OLD), True)}
    reg_doc = json.loads((HERE / 'registered_deltas.json').read_text())
    registered, registered_classes = reg_doc['cases'], reg_doc['classes']
    fixtures = render.load_fixtures()
    cases = render.case_matrix(render.BASELINE_FIXTURES)
    status = 0
    if format_table_attribution(registered_classes[FORMAT_CLASS]):
        status = 1
    results = {}
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        for mode in PAGES:
            for which, (bundle, implicit) in bundles.items():
                render.make_page = make_page_for(mode, implicit)
                d = out / mode / which
                results[(mode, which)] = {name: render.render_case(browser, bundle, name, fixtures[fx], theme, vp, {}, d)
                                          for name, fx, theme, vp in cases}
        browser.close()
    for mode in PAGES:
        verdicts = {}
        # the registry is checked on the counter-reference (head minus the separator change); head and head-nounit
        # are compared raw for the item 6 verdict, and head vs the counter-reference is the grouping class below
        for a, b in (('dist', 'main'), ('head-groupold', 'main'), ('head-nounit', 'main-nounit'), ('head', 'main')):
            same, diff, findings = 0, [], []
            for name, *_ in cases:
                ra, rb = results[(mode, a)][name], results[(mode, b)][name]
                for r in (ra, rb):
                    if r.get('exception') or r.get('pageErrors') or r.get('renderingFailed'):
                        findings.append(f"{r['case']}: {r.get('exception') or r.get('pageErrors') or r.get('failedDetail')}")
                if ra.get('domSha256') == rb.get('domSha256') and ra.get('pngSha256') == rb.get('pngSha256'):
                    same += 1
                else:
                    what = '+'.join(k for k, key in (('dom', 'domSha256'), ('png', 'pngSha256')) if ra.get(key) != rb.get(key))
                    diff.append((name, what))
            if a in ('head-nounit', 'head'):
                verdicts[a] = (same, sorted(diff))
                for f in findings[:5]:
                    print('  FINDING', f)
                if findings:
                    status = 1
                continue
            allowed = {} if a == 'dist' else registered
            # a case registered under a review 2 class must also pass that class's test, read from the saved DOMs
            failed_class = [n for n, w in diff if n in allowed and allowed[n].get('class')
                            and not class_holds(allowed[n]['class'], (out / mode / a / 'dom' / f'{n}.txt').read_text(),
                                                (out / mode / b / 'dom' / f'{n}.txt').read_text())]
            unregistered = [(n, w) for n, w in diff if n not in allowed or n in failed_class]
            stale = [] if a == 'dist' else [n for n in allowed if n not in dict(diff)
                                             and any(n == c[0] for c in cases) and mode in allowed[n].get('modes', list(PAGES))]
            print(f'PARITY {mode} {a} vs {b}: {same}/{len(cases)} identical; {len(diff) - len(unregistered)} registered deltas; '
                  f'{len(unregistered)} unregistered; {len(stale)} stale registrations; {len(findings)} render findings')
            for n, w in unregistered:
                print(f'  DIFFERS {n} ({w})' + (f' (listed under {allowed[n]["class"]} but fails its test)' if n in failed_class else ''))
            for n, w in diff:
                if n in allowed:
                    print(f'  REGISTERED {n} ({w}): {allowed[n]["reason"]}')
            for n in stale:
                print(f'  STALE {n}')
            for f in findings[:5]:
                print('  FINDING', f)
            if unregistered or stale or findings:
                status = 1
            verdicts[a] = (same, sorted(diff))
        if verdicts['head-nounit'] != verdicts['head']:
            print(f'PARITY {mode} item6: head-nounit vs main-nounit verdict DIFFERS from head vs main')
            status = 1
        else:
            print(f'PARITY {mode} item6: head-nounit vs main-nounit verdict == head vs main ({verdicts["head"][0]} identical, same {len(verdicts["head"][1])} differing cases)')
        # class grouping-follows-pattern: head vs main differs only where head-groupold vs main was registered above,
        # or where the separator change alone (head vs head-groupold) explains it
        groupold_diff = dict(verdicts['head-groupold'][1])
        kinds, fit_cases = {}, []
        unexplained = []
        for name, what in verdicts['head'][1]:
            ra, rg = results[(mode, 'head')][name], results[(mode, 'head-groupold')][name]
            moved = ra.get('domSha256') != rg.get('domSha256') or ra.get('pngSha256') != rg.get('pngSha256')
            v = None
            if moved:
                hd = (out / mode / 'head' / 'dom' / f'{name}.txt').read_text()
                gd = (out / mode / 'head-groupold' / 'dom' / f'{name}.txt').read_text()
                v = grouping.verdict(hd, gd) if hd != gd else 'png-only'
                # fix round 5 P9: where the only other change is inside a run of 17 or more digits (the extreme
                # fixtures' huge values), the verdict is 'digits', not 'fit': nothing else about the render moved
                if v == 'fit' and LONG_DIGITS.sub('#', grouping.mask_styles(grouping.strip_sep(hd))) == \
                        LONG_DIGITS.sub('#', grouping.mask_styles(grouping.strip_sep(gd))):
                    v = 'digits'
                kinds[v] = kinds.get(v, 0) + 1
                if v == 'fit':
                    fit_cases.append(f'{name}: {grouping.first_difference(hd, gd)}')
            by_group = (not moved) or v in ('text', 'layout', 'fit', 'digits')
            by_registry = name not in groupold_diff or name in registered  # registered cases passed their class above
            if not (by_group and by_registry):
                unexplained.append((name, what, v))
        nodes = sum(1 for name, _ in verdicts['head'][1] for x, y in zip(
            (out / mode / 'head' / 'dom' / f'{name}.txt').read_text().splitlines(),
            (out / mode / 'head-groupold' / 'dom' / f'{name}.txt').read_text().splitlines()) if x != y and grouping.strip_sep(x) == grouping.strip_sep(y))
        print(f'PARITY {mode} grouping-follows-pattern: head vs head-groupold differs in {sum(kinds.values())} renders '
              f'{json.dumps(kinds)}; {nodes} serialised lines differ only by separators; renders where the narrower text changed what is drawn: {len(fit_cases)}; '
              f'head vs main unexplained {len(unexplained)}')
        for f in fit_cases[:10]:
            print('  FIT', f)
        for u in unexplained:
            print('  UNEXPLAINED', u)
        if unexplained:
            status = 1
        if legacy_text_attribution(mode, out, [n for n, _ in verdicts['head'][1]], registered, registered_classes):
            status = 1
        # the registered item 6 class: head with no unit saved vs main (which appended " kg")
        item6 = [name for name, *_ in cases if results[(mode, 'head-nounit')][name].get('domSha256') != results[(mode, 'main')][name].get('domSha256')
                 or results[(mode, 'head-nounit')][name].get('pngSha256') != results[(mode, 'main')][name].get('pngSha256')]
        strip_same = sum(1 for name, *_ in cases if render.strip_kg((out / mode / 'main' / 'dom' / f'{name}.txt').read_text())
                         == (out / mode / 'head-nounit' / 'dom' / f'{name}.txt').read_text())
        print(f'PARITY {mode} head-nounit vs main: {len(cases) - len(item6)}/{len(cases)} identical; {len(item6)} differ '
              f'(registered class item6-no-default-unit: {registered_classes["item6-no-default-unit"]["reason"][:60]}...); '
              f'DOM identical after removing " kg": {strip_same}/{len(cases)}')
    sys.exit(status)


if __name__ == '__main__':
    main()
