#!/usr/bin/env python3
"""Content padding (format pane card "Content padding", object `contentPadding`) named cases.

  P01  T1  object absent (and explicitly at the defaults) == main 685abea (shipped 1.0.0.16), DOM and
           PNG, on every legacy fixture x theme x size (70) plus title / axis-title / long-name cases
  P02  T2  each side x each mode x N in {0, 8, 32}: that content edge moves by exactly N from N=0,
           the other three do not move (narrow and wide)
  P03  T3  no content box crosses the padded box, no text clipped mid-glyph, padding 0/8/32, narrow,
           wide and 240x520
  P04  T4  contextmenu inside each of the four padding strips (padding 32) and at the root reaches
           selectionManager.showContextMenu; a click there does what a click on empty space does
           today; the root stays edge-to-edge (no padding/margin, container fills it)
  P05  T5  starvation rule: padding above today's total yields (one factor per axis, whole px, never
           below today's total) so the content box keeps min(120x60, today's content box); on a card
           too small for that the content DOM is identical to the default render
  P06  T6  clamping: negative -> 0, > 64 / +Infinity -> 64, fractions round, NaN / text / null -> default
  P07  T7  composition: no pre-existing padding property on this visual (capabilities on main and here);
           element-level padding (title 8px 10px 0, grid-row 8px 10px) is
           unchanged and sits inside the content padding (added, never replaced)
  P08      pane: the card shows in list, grid and empty state with four 0..64 NumUpDowns named from the resource
           strings, and capabilities mirror it with displayName on every property
  P09  T3  layout reads the content box, not the card: a padded render at W x H lays its content out exactly
           as a default render whose content box is the same size (W - left - right + 24, H - top - bottom
           + 16), at widths either side of the list compact-row and grid auto-column thresholds

Rendered cases mount the real bundle (node tests/build.cjs) in tests/host.js. P01 builds main
(git archive PAD_BASE) once into $PBC_OUT/pad-base-out with this harness's build.cjs.
  python3 tests/padding_tests.py [--only P02,P05] [--json OUT]
Exit 0 only when every selected case passes.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Desktop round 2 item 6: the references (685abea / e74a81b) drew "kg" when no unit was saved; save it explicitly
# for every fixture that saved none, so the comparison stays DOM + PNG control (render.IMPLICIT_KG, tests/host.js)
os.environ.setdefault('PBC_IMPLICIT_KG', '1')
import render  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
STR = render.strings()
PAD_BASE = '685abea'  # main, shipped 1.0.0.16, before Content padding
DEFAULTS = {'top': 8, 'right': 12, 'bottom': 8, 'left': 12}
SIDES = ('top', 'right', 'bottom', 'left')
MIN_W, MIN_H = 120, 60
CASES = []


def case(cid, title):
    def wrap(fn):
        CASES.append((cid, title, fn))
        return fn
    return wrap


class Fail(Exception):
    pass


def check(cond, msg):
    if not cond:
        raise Fail(msg)


def tall_rows(n=40):
    return [{'category': f'Region {i + 1}', 'current': 100 + 37 * i, 'max': 1000 + 11 * i} for i in range(n)]


def pad(**sides):
    return {'contentPadding': dict(sides)}


def long_rows():
    return [{'category': f'Regional Distribution Partner Network {i + 1}', 'current': 1234567 * (i + 1), 'max': 9876543 * (i + 1)} for i in range(6)]


# Every mode of the visual: list, grid and the empty state.
# Each config makes all four content edges measurable: the content either fills the card
# (empty/state panels are flex: 1) or overflows it (scroll to the end exposes the bottom inset).
def modes():
    fx = render.load_fixtures()
    return {
        'progress-list': ({'rows': tall_rows()}, {}, None),
        'progress-grid': ({'rows': tall_rows()}, {'barSettings': {'layout': 'grid'}}, None),
        'progress-empty': (fx['nodata'], {}, None),
    }


GEOM = """() => {
  const root = document.getElementById('host');
  const c = document.querySelector('.progress-bar-card-container');
  const cs = getComputedStyle(c);
  const px = v => parseFloat(v);
  const measure = () => {
    const r = c.getBoundingClientRect(), q = c.offsetWidth ? r.width / c.offsetWidth : 1;  // q < 1: scaled to fit
    const inner = { left: r.left + c.clientLeft * q, top: r.top + c.clientTop * q, right: r.left + (c.clientLeft + c.clientWidth) * q, bottom: r.top + (c.clientTop + c.clientHeight) * q };
    let u = null;
    for (const k of c.children) {
      if (getComputedStyle(k).position === 'absolute') continue;
      const b = k.getBoundingClientRect();
      if (b.width === 0 && b.height === 0) continue;
      u = u ? { left: Math.min(u.left, b.left), top: Math.min(u.top, b.top), right: Math.max(u.right, b.right), bottom: Math.max(u.bottom, b.bottom) }
            : { left: b.left, top: b.top, right: b.right, bottom: b.bottom };
    }
    return { inner, u };
  };
  // Desktop round 1: rows taller than the card scroll inside the registered list scroller, whose height is a
  // whole number of rows; a card that cannot hold one row is drawn larger and scaled down (k < 1)
  const sc = c.querySelector('[data-pbc-scroller]');
  c.scrollTop = 0; if (sc) sc.scrollTop = 0; const a = measure();
  c.scrollTop = c.scrollHeight; if (sc) sc.scrollTop = sc.scrollHeight; const b = measure();
  c.scrollTop = 0; if (sc) sc.scrollTop = 0;
  const rs = getComputedStyle(root), rr = root.getBoundingClientRect(), cr = c.getBoundingClientRect();
  const k = c.offsetWidth ? cr.width / c.offsetWidth : 1;
  const rows = sc ? Array.from(sc.querySelectorAll(':scope > .progress-row')) : [];
  const tops = [...new Set(rows.map(r => r.offsetTop))].sort((x, y) => x - y);
  const pitch = tops.length > 1 ? Math.min(...tops.slice(1).map((t, i) => t - tops[i])) : rows.length ? rows[0].offsetHeight : 0;
  return {
    scroller: !!sc, pitch, scale: k,
    // scaled: the rule ran on the visual's box, which the emptied card never measures under its padding total
    border: k < 1 ? { x: c.clientLeft, y: c.clientTop, w: Math.max(rr.width - c.clientLeft * 2, px(cs.paddingLeft) + px(cs.paddingRight)),
                      h: Math.max(rr.height - c.clientTop * 2, px(cs.paddingTop) + px(cs.paddingBottom)) }
                  : { x: c.clientLeft, y: c.clientTop, w: c.offsetWidth - c.clientLeft * 2, h: c.offsetHeight - c.clientTop * 2 },
    pad: { top: px(cs.paddingTop), right: px(cs.paddingRight), bottom: px(cs.paddingBottom), left: px(cs.paddingLeft) },
    inline: c.style.padding,
    overflow: c.scrollHeight > c.clientHeight || (!!sc && sc.scrollHeight > sc.clientHeight),
    // a card scaled to fit fills its box by construction (drawn at the height its content needs); gaps in layout px
    fill: !!c.querySelector(':scope > .progress-empty') || k < 1,
    gap: a.u && b.u ? { top: (a.u.top - a.inner.top) / k, left: (a.u.left - a.inner.left) / k, right: (a.inner.right - a.u.right) / k, bottom: (b.inner.bottom - b.u.bottom) / k } : null,
    content: a.u ? { width: a.inner.right - a.inner.left - px(cs.paddingLeft) - px(cs.paddingRight), height: a.inner.bottom - a.inner.top - px(cs.paddingTop) - px(cs.paddingBottom) } : null,
    root: { padding: [rs.paddingTop, rs.paddingRight, rs.paddingBottom, rs.paddingLeft].join(' '), margin: [rs.marginTop, rs.marginRight, rs.marginBottom, rs.marginLeft].join(' '),
            rect: [rr.left, rr.top, rr.width, rr.height], containerRect: [cr.left, cr.top, cr.width, cr.height] },
  };
}"""

# T3: every rendered box inside the card must sit inside the padded box (horizontally always;
# vertically inside the padded box or, when the card scrolls, inside the padded scroll extent),
# and no text may be cut mid-glyph (overflowing a hidden box without an ellipsis).
CONTAIN = """() => {
  const c = document.querySelector('.progress-bar-card-container');
  const cs = getComputedStyle(c);
  const px = v => parseFloat(v);
  c.scrollTop = 0;
  const r = c.getBoundingClientRect(), k = c.offsetWidth ? r.width / c.offsetWidth : 1;  // k < 1: scaled to fit
  const box = { left: r.left + (c.clientLeft + px(cs.paddingLeft)) * k, right: r.left + (c.clientLeft + c.clientWidth - px(cs.paddingRight)) * k,
                top: r.top + (c.clientTop + px(cs.paddingTop)) * k, bottom: r.top + (c.clientTop + Math.max(c.clientHeight, c.scrollHeight) - px(cs.paddingBottom)) * k };
  const problems = [];
  let boxes = 0, texts = 0;
  const skip = e => e.closest('.codex-card-signature');
  for (const e of c.querySelectorAll('*')) {
    if (skip(e)) continue;
    let b = e.getBoundingClientRect();
    if (b.width === 0 && b.height === 0) continue;
    // Desktop round 1: inside the registered list scroller a box paints only within the scroller's box
    const sc = e.closest('[data-pbc-scroller]');
    if (sc && sc !== e) {
      const v = sc.getBoundingClientRect();
      const top = Math.max(b.top, v.top), bottom = Math.min(b.bottom, v.bottom);
      if (bottom <= top) continue;
      b = { left: b.left, right: b.right, top, bottom };
    }
    boxes++;
    const label = (e.className && typeof e.className === 'string' ? e.className : e.tagName) + ' "' + (e.textContent || '').slice(0, 20) + '"';
    if (b.left < box.left - 0.5 || b.right > box.right + 0.5) problems.push('x ' + label + ' [' + b.left.toFixed(1) + ',' + b.right.toFixed(1) + '] vs [' + box.left.toFixed(1) + ',' + box.right.toFixed(1) + ']');
    if (b.top < box.top - 0.5 || b.bottom > box.bottom + 0.5) problems.push('y ' + label + ' [' + b.top.toFixed(1) + ',' + b.bottom.toFixed(1) + '] vs [' + box.top.toFixed(1) + ',' + box.bottom.toFixed(1) + ']');
    const hasText = Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim());
    if (!hasText) continue;
    texts++;
    const st = getComputedStyle(e);
    const hidden = st.overflow === 'hidden' || st.overflowX === 'hidden';
    if (hidden && e.scrollWidth > e.clientWidth + 1 && st.textOverflow !== 'ellipsis') problems.push('cut ' + label);
  }
  const sc = c.querySelector('[data-pbc-scroller]');
  return { problems, boxes, texts, overflow: c.scrollHeight > c.clientHeight || (!!sc && sc.scrollHeight > sc.clientHeight) };
}"""


class Rig:
    def __init__(self, browser, bundle):
        self.browser, self.bundle = browser, bundle
        self.ctx = None

    def mount(self, rows, objects, theme='light', vp='narrow', before=None, bundle=None, **extra):
        self.close()
        width, height = render.VIEWPORTS[vp] if isinstance(vp, str) else vp
        config = render.deep_merge({'width': width, 'height': height, 'rows': rows, 'objects': objects, 'strings': STR}, render.THEMES[theme])
        config.update(extra)
        self.ctx, self.page, self.errors = render.make_page(self.browser, width, height, bundle or self.bundle)
        if before:  # JS run on the config before mounting (values JSON cannot carry: NaN, Infinity)
            self.page.evaluate(f'c => {{ {before}; window.__cfg = c; }}', config)
            self.page.evaluate('PBC.mountVisual(window.__cfg)')
        else:
            self.page.evaluate('c => PBC.mountVisual(c)', config)
        self.page.evaluate('PBC.settle()')
        failed = self.page.evaluate('PBC.instances.host.receipts.failed')
        check(not self.errors and not failed, f'render errors {self.errors} failed {failed}')

    def geom(self):
        return self.page.evaluate(GEOM)

    def close(self):
        if self.ctx:
            self.ctx.close()
            self.ctx = None


def mode_mount(rig, name, objects_extra, vp, theme='light'):
    fixture, objects, height = modes()[name]
    if height and isinstance(vp, str):
        vp = (render.VIEWPORTS[vp][0], height)
    extra = {k: fixture[k] for k in ('segment', 'formats', 'noDataView') if k in fixture}
    rig.mount(fixture['rows'], render.deep_merge(objects, objects_extra), theme, vp, **extra)


# ─── P01 (T1) ───────────────────────────────────────────────────────

def base_bundle():
    """main (before Content padding) built with this harness (cached by sha)."""
    out = render.OUT_ROOT / 'pad-base-out'
    src = render.OUT_ROOT / 'pad-base-src'
    sha = subprocess.run(['git', '-C', str(REPO), 'rev-parse', PAD_BASE], capture_output=True, text=True, check=True).stdout.strip()
    bundle, stamp = out / 'bundle' / 'visual.js', out / 'source-sha.txt'
    if bundle.exists() and stamp.exists() and stamp.read_text().strip() == sha:
        return bundle
    shutil.rmtree(src, ignore_errors=True)
    src.mkdir(parents=True)
    archive = subprocess.run(['git', '-C', str(REPO), 'archive', sha], capture_output=True, check=True).stdout
    subprocess.run(['tar', '-x', '-C', str(src)], input=archive, check=True)
    (src / 'tests').mkdir(exist_ok=True)
    for name in ('build.cjs', 'source-loader.cjs', 'style-loader.cjs'):
        shutil.copy(HERE / name, src / 'tests' / name)
    os.symlink(REPO / 'node_modules', src / 'node_modules')
    subprocess.run(['node', str(src / 'tests' / 'build.cjs')], env=dict(os.environ, PBC_OUT=str(out)), check=True, capture_output=True)
    stamp.write_text(sha + '\n')
    return bundle


def t1_jobs():
    fx = render.load_fixtures()
    jobs = [(name, fx[f], theme, vp, fx[f].get('objects', {})) for name, f, theme, vp in render.case_matrix(render.BASELINE_FIXTURES)]
    extras = {
        'title': (fx['list'], {'titleSettings': {'showTitle': True, 'titleText': 'Utilisation by region this quarter'}}),
        'axis-titles': (fx['fixed-explicit'], {'axisSettings': {'showAxisTitles': True, 'xAxisTitle': 'Share of target', 'yAxisTitle': 'Region'}}),
        'long-names': ({'rows': long_rows()}, {}),
        'long-names-grid': ({'rows': long_rows()}, {'barSettings': {'layout': 'grid'}}),
        'tall-list': ({'rows': tall_rows()}, {}),
        'font36': (fx['list'], {'valueSettings': {'fontSize': 36}}),
    }
    for name, (fixture, objects) in extras.items():
        for theme, vp in (('light', 'narrow'), ('dark', 'wide'), ('light', (240, 520))):
            label = vp if isinstance(vp, str) else f'{vp[0]}x{vp[1]}'
            jobs.append((f'{name}__{theme}__{label}', fixture, theme, vp, render.deep_merge(fixture.get('objects', {}), objects)))
    return jobs


def render_set(rig, bundle, jobs, overlay, out):
    res = {}
    for name, fixture, theme, vp, objects in jobs:
        fx = dict(fixture, objects={})
        r = render.render_case(rig.browser, bundle, name, fx, theme, vp, render.deep_merge(objects, overlay), out, png=True, dom_out=True, extra=fixture.get('extra'))
        res[name] = r
    return res


@case('P01', 'T1: absent and explicit-default == main, DOM + PNG, legacy matrix plus layout extremes')
def p01(rig):
    base = base_bundle()
    jobs = t1_jobs()
    root = render.OUT_ROOT / 'pad-t1'
    shutil.rmtree(root, ignore_errors=True)
    a = render_set(rig, base, jobs, {}, root / 'base')
    b = render_set(rig, rig.bundle, jobs, {}, root / 'absent')
    c = render_set(rig, rig.bundle, jobs, pad(**DEFAULTS), root / 'explicit-default')
    bad = []
    fit = [name for name in a if a[name].get('needsFit')]
    # review 2: a case registered with a class (tests/registered_deltas.json; its class test is run by legacy_parity.py
    # and control.sh) differs from main by that class; as with the fit, explicit-default must equal absent
    import json
    reg = json.loads((HERE / 'registered_deltas.json').read_text())['cases']
    classed = [name for name in a if (reg.get(name) or {}).get('class') and not a[name].get('needsFit')]
    for name in a:
        for label, other in (('absent', b), ('explicit', c)):
            ra, rb = a[name], other[name]
            if ra.get('needsFit') or name in classed:
                # Desktop round 1: the reference overflowed, this branch draws the fit (registered scroller, scale,
                # title); absent is the fit itself, explicit-default must equal it
                if label == 'absent':
                    continue
                ra = b[name]
            for r in (ra, rb):
                if r.get('exception') or r.get('pageErrors') or r.get('renderingFailed'):
                    bad.append(f'{label} {name} finding')
            if ra.get('domSha256') != rb.get('domSha256'):
                bad.append(f'{label} {name} DOM')
            if ra.get('pngSha256') != rb.get('pngSha256'):
                bad.append(f'{label} {name} PNG')
    check(not bad, f'{len(bad)} differences vs {PAD_BASE}: {bad[:6]}')
    return (f'{len(jobs) - len(fit) - len(classed)} cases x (absent, explicit default) identical to {PAD_BASE} in DOM and PNG bytes; '
            f'{len(fit)} whose {PAD_BASE} render overflowed: explicit default identical to absent (the fit); '
            f'{len(classed)} registered with a review 2 class: explicit default identical to absent')


# ─── P02 (T2) ───────────────────────────────────────────────────────

@case('P02', 'T2: each side x mode x N in {0,8,32} moves that content edge by exactly N, others still')
def p02(rig):
    bad, checks = [], 0
    for name in modes():
        for vp in ('narrow', 'wide'):
            zero = {s: 0 for s in SIDES}
            mode_mount(rig, name, pad(**zero), vp)
            g0 = rig.geom()
            check(g0['gap'] is not None, f'{name} {vp}: no content rendered')
            if not (g0['overflow'] or g0['fill']):
                bad.append(f'{name} {vp}: bottom edge not measurable (neither overflowing nor filling)')
                continue
            for side in SIDES:
                for n in (0, 8, 32):
                    mode_mount(rig, name, pad(**dict(zero, **{side: n})), vp)
                    g = rig.geom()
                    if not (g['overflow'] or g['fill']):
                        bad.append(f'{name} {vp} {side}={n}: bottom not measurable')
                        continue
                    for s in SIDES:
                        want = g0['gap'][s] + (n if s == side else 0)
                        if s == 'bottom' and g['scroller']:
                            # Desktop round 1: the list ends on a whole row, so the bottom content edge sits
                            # at the padding plus less than one row pitch (never inside the padding)
                            checks += 1
                            slack = g['gap'][s] - g['pad']['bottom']
                            if not (-0.01 <= slack < g['pitch']):
                                bad.append(f'{name} {vp} {side}={n}: bottom gap {g["gap"][s]:.2f} not within one row pitch '
                                           f'{g["pitch"]} of padding {g["pad"]["bottom"]}')
                            continue
                        # the scrolled bottom edge sits on scrollHeight, a whole-pixel value
                        tol = 1.0 if (s == 'bottom' and g['overflow'] and not g['fill']) else 0.01
                        if g['scale'] < 1:
                            tol = 0.05  # layout px read back through the scale
                            if s == 'bottom':
                                # Desktop round 1: a card scaled to fit reflows at the larger layout and may end
                                # short of its box; its bottom edge never crosses the padding (P03 holds the box)
                                checks += 1
                                if g['gap'][s] < g['pad']['bottom'] - 0.05:
                                    bad.append(f'{name} {vp} {side}={n}: scaled bottom gap {g["gap"][s]:.2f} inside padding {g["pad"]["bottom"]}')
                                continue
                        checks += 1
                        if abs(g['gap'][s] - want) > tol:
                            bad.append(f'{name} {vp} {side}={n}: {s} gap {g["gap"][s]:.2f}, want {want:.2f}')
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return f'{checks} edge checks (3 modes x 2 sizes x 4 sides x 3 values x 4 edges) exact'


# ─── P03 (T3) ───────────────────────────────────────────────────────

@case('P03', 'T3: no content box crosses the padded box, no text cut, padding 0/8/32 at every suite size')
def p03(rig):
    fx = render.load_fixtures()
    configs = {
        'list': (fx['list'], {}),
        'grid': (fx['grid'], {}),
        'label-sort': (fx['label-sort'], {}),
        'axis-titles': (fx['fixed-explicit'], {'axisSettings': {'showAxisTitles': True, 'xAxisTitle': 'Share of target', 'yAxisTitle': 'Region'}}),
        'title': (fx['list'], {'titleSettings': {'showTitle': True, 'titleText': 'Utilisation by region this quarter'}}),
        'nodata': (fx['nodata'], {}),
        'long-names': ({'rows': long_rows()}, {}),
        'long-names-grid': ({'rows': long_rows()}, {'barSettings': {'layout': 'grid'}}),
        'long-names-font16': ({'rows': long_rows()}, {'valueSettings': {'fontSize': 16}}),
        'grid-3-cols': ({'rows': tall_rows(9)}, {'barSettings': {'layout': 'grid', 'gridColumns': 3}}),
    }
    sizes = {'narrow': 'narrow', 'wide': 'wide', '240x520': (240, 520)}
    bad, n, boxes = [], 0, 0
    for cname, (fixture, objects) in configs.items():
        for sname, vp in sizes.items():
            extra = {k: fixture[k] for k in ('segment', 'formats', 'noDataView') if k in fixture}
            base_objects = render.deep_merge(fixture.get('objects', {}), objects)
            for value in (0, 8, 32):
                rig.mount(fixture['rows'], render.deep_merge(base_objects, pad(**{s: value for s in SIDES})), 'light', vp, **extra)
                r = rig.page.evaluate(CONTAIN)
                n += 1
                boxes += r['boxes']
                if r['boxes'] == 0:
                    bad.append(f'{cname} {sname} {value}: nothing rendered')
                for p in r['problems'][:2]:
                    bad.append(f'{cname} {sname} pad {value}: {p}')
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return f'{n} renders ({len(configs)} configs x 3 sizes x 3 paddings), {boxes} boxes inside the padded box, no text cut'


# ─── P04 (T4) ───────────────────────────────────────────────────────

STRIPS = """() => {
  const root = document.getElementById('host');
  const c = document.querySelector('.progress-bar-card-container');
  const cs = getComputedStyle(c), px = v => parseFloat(v);
  const r = c.getBoundingClientRect(), k = c.offsetWidth ? r.width / c.offsetWidth : 1;  // k < 1: scaled to fit
  const L = r.left + c.clientLeft * k, T = r.top + c.clientTop * k, R = L + c.clientWidth * k, B = T + c.clientHeight * k;
  const midX = (L + R) / 2, midY = (T + B) / 2;
  const pts = {
    top: [midX, T + px(cs.paddingTop) * k / 2], bottom: [midX, B - px(cs.paddingBottom) * k / 2],
    left: [L + px(cs.paddingLeft) * k / 2, midY], right: [R - px(cs.paddingRight) * k / 2, midY],
  };
  const rec = PBC.instances.host.receipts;
  const out = {};
  for (const [side, [x, y]] of Object.entries(pts)) {
    // a scrolling card shows its bottom padding at the end of the scroll range
    c.scrollTop = side === 'bottom' ? c.scrollHeight : 0;
    const hit = document.elementFromPoint(x, y);
    const m0 = rec.contextMenus.length, s0 = rec.selectCalls.length, c0 = rec.clearCalls, t0 = rec.tooltipShows.length;
    const ev = new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: x, clientY: y });
    hit.dispatchEvent(ev);
    const menu = rec.contextMenus.slice(m0);
    hit.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, clientX: x, clientY: y }));
    out[side] = { hitInVisual: root.contains(hit), hitIsContainer: hit === c, hitClass: hit.className || hit.tagName, menu, prevented: ev.defaultPrevented,
                  clickEffects: { select: rec.selectCalls.length - s0, clear: rec.clearCalls - c0, tooltip: rec.tooltipShows.length - t0, menus: rec.contextMenus.length - m0 - menu.length } };
  }
  const m0 = rec.contextMenus.length;
  root.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 1, clientY: 1 }));
  out.root = { menu: rec.contextMenus.slice(m0) };
  return out;
}"""

EMPTY_CLICK = """() => {
  // today's empty-space click: the empty area under the last child of a default render
  const c = document.querySelector('.progress-bar-card-container');
  const rec = PBC.instances.host.receipts;
  const r = c.getBoundingClientRect();
  const x = r.left + r.width / 2, y = r.bottom - 3;
  const hit = document.elementFromPoint(x, y);
  const s0 = rec.selectCalls.length, c0 = rec.clearCalls, t0 = rec.tooltipShows.length, m0 = rec.contextMenus.length;
  hit.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, clientX: x, clientY: y }));
  return { hit: hit.className || hit.tagName, effects: { select: rec.selectCalls.length - s0, clear: rec.clearCalls - c0, tooltip: rec.tooltipShows.length - t0, menus: rec.contextMenus.length - m0 } };
}"""


@case('P04', 'T4: contextmenu in each padding strip (32) and at the root reaches showContextMenu; root edge-to-edge')
def p04(rig):
    fx = render.load_fixtures()
    rig.mount(fx['list']['rows'], {}, 'light', 'wide')
    today = rig.page.evaluate(EMPTY_CLICK)
    bad, n = [], 0
    for name in modes():
        for vp in ('narrow', 'wide'):
            mode_mount(rig, name, pad(**{s: 32 for s in SIDES}), render.VIEWPORTS[vp])  # suite sizes, no yield
            g = rig.geom()
            if g['root']['padding'] != '0px 0px 0px 0px' or g['root']['margin'] != '0px 0px 0px 0px':
                bad.append(f'{name} {vp}: root padding {g["root"]["padding"]} margin {g["root"]["margin"]}')
            if [round(v, 2) for v in g['root']['rect']] != [round(v, 2) for v in g['root']['containerRect']]:
                bad.append(f'{name} {vp}: container {g["root"]["containerRect"]} does not fill the root {g["root"]["rect"]}')
            if g['pad'] != {s: 32 for s in SIDES}:
                bad.append(f'{name} {vp}: padding applied {g["pad"]}, want 32 each side')
            r = rig.page.evaluate(STRIPS)
            for side in SIDES + ('root',):
                n += 1
                s = r[side]
                if len(s['menu']) != 1 or not s['menu'][0]['empty']:
                    bad.append(f'{name} {vp} {side}: showContextMenu calls {s["menu"]}')
                if side == 'root':
                    continue
                if not s['hitInVisual'] or not s['hitIsContainer']:
                    bad.append(f'{name} {vp} {side}: hit-test lands on {s["hitClass"]}, not the content container')
                if not s['prevented']:
                    bad.append(f'{name} {vp} {side}: browser menu not suppressed')
                if s['clickEffects'] != today['effects']:
                    bad.append(f'{name} {vp} {side}: click effects {s["clickEffects"]} != empty-space click today {today["effects"]}')
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return f'{n} contextmenu dispatches (3 modes x 2 sizes x 4 strips + root) reached showContextMenu once each; strip clicks == empty-space click today {today["effects"]}'


# ─── P05 (T5) ───────────────────────────────────────────────────────

def pure(calls):
    """Call src/padding.ts directly (tests/padding_pure.cjs)."""
    out = subprocess.run(['node', str(HERE / 'padding_pure.cjs')], input=json.dumps(calls), capture_output=True, text=True, check=True)
    results = json.loads(out.stdout)
    for c, r in zip(calls, results):
        if not r['ok']:
            raise Fail(f"{c['fn']} threw {r['error']}")
    return [r['value'] for r in results]


def yield_axis(a, b, room, today, minimum):
    """Reference for the rule (written from the rule statement, not from src/padding.ts)."""
    if a + b <= today:
        return a, b
    floor = min(minimum, max(0, room - today))
    allowed = max(today, room - floor)
    if a + b <= allowed:
        return a, b
    # whole px: the first side (left/top) rounds down, the second takes the rest of the allowed total
    first = (a * allowed) // (a + b)
    return first, min(b, allowed - first)


@case('P05', 'T5: starvation rule: padding yields before the content box drops under min(120x60, today)')
def p05(rig):
    bad, n = [], 0
    sizes = [(1024, 560), (360, 520), (240, 200), (200, 120), (160, 90), (140, 70), (100, 60), (20, 12)]
    requests = [{s: 64 for s in SIDES}, {'top': 0, 'right': 64, 'bottom': 40, 'left': 10}, {'top': 30, 'right': 0, 'bottom': 0, 'left': 30}]
    for name in ('progress-list', 'progress-grid', 'progress-empty'):
        fixture, objects, _ = modes()[name]
        for (w, h) in sizes:
            for req in requests:
                rig.mount(fixture['rows'], render.deep_merge(objects, pad(**req)), 'light', (w, h))
                g = rig.geom()
                # the container's inner size without a scrollbar (the rule runs on the emptied card)
                room_w, room_h = g['border']['w'], g['border']['h']
                content_w = room_w - g['pad']['left'] - g['pad']['right']
                content_h = room_h - g['pad']['top'] - g['pad']['bottom']
                left, right = yield_axis(req['left'], req['right'], room_w, 24, MIN_W)
                top, bottom = yield_axis(req['top'], req['bottom'], room_h, 16, MIN_H)
                want = {'top': top, 'right': right, 'bottom': bottom, 'left': left}
                n += 1
                if g['pad'] != want:
                    bad.append(f'{name} {w}x{h} {req}: applied {g["pad"]}, rule says {want}')
                # the rule's promise, checked on the measured box rather than on the arithmetic
                floor_w = min(MIN_W, max(0, room_w - 24)) if req['left'] + req['right'] > 24 else 0
                floor_h = min(MIN_H, max(0, room_h - 16)) if req['top'] + req['bottom'] > 16 else 0
                if content_w < floor_w - 1 or content_h < floor_h - 1:
                    bad.append(f'{name} {w}x{h} {req}: content {content_w}x{content_h} under floor {floor_w}x{floor_h}')
                if req['left'] + req['right'] > 24 and g['pad']['left'] + g['pad']['right'] < 24:
                    bad.append(f'{name} {w}x{h} {req}: horizontal padding yielded below today\'s 24')
    # No content state change where the rule yields all the way back: at 140x70 today's content box
    # (116x54) is under 120x60, so 64 px each side yields to today's totals and the content DOM must be
    # the default render's, child for child.
    same = 0
    for name in modes():
        fixture, objects, _ = modes()[name]
        doms = []
        for objs in (objects, render.deep_merge(objects, pad(**{s: 64 for s in SIDES}))):
            rig.mount(fixture['rows'], objs, 'light', (140, 70))
            doms.append(rig.page.evaluate("""() => Array.from(document.querySelector('.progress-bar-card-container').children).map(e => e.outerHTML).join('\\n')"""))
        n += 1
        if doms[0] != doms[1]:
            bad.append(f'{name} 140x70: content DOM changed when padding 64 yielded')
        else:
            same += 1
    # The pure rule over a grid that includes rooms under today's total. The rendered card never
    # measures one (the stylesheet padding holds the emptied container at >= 24 x 16 px), so the
    # "never below today's total" guard is reachable only here.
    grid = [(a, b, room, today, minimum) for today, minimum in ((24, MIN_W), (16, MIN_H))
            for a, b in ((64, 64), (10, 64), (64, 0), (0, 25), (13, 12), (12, 12), (1, 63))
            for room in (0, 5, 16, 20, 23, 24, 25, 40, 100, 143, 144, 145, 151, 152, 300, 1024)]
    got = pure([{'fn': 'yieldAxis', 'args': list(g)} for g in grid])
    pure_bad = [f'yieldAxis{g} = {v}, rule says {list(yield_axis(*g))}' for g, v in zip(grid, got) if v != list(yield_axis(*g))]
    pure_bad += [f'yieldAxis{g} = {v} yields below today' for g, v in zip(grid, got) if g[0] + g[1] > g[3] and sum(v) < g[3]]
    bad += pure_bad
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return (f'{n - len(modes())} applied-padding checks match the rule; {same}/{len(modes())} modes keep the default content DOM at 140x70 with 64 px asked; '
            f'pure yieldAxis matches the rule on {len(grid)} (sides, room) points incl. rooms under today\'s total')


# ─── P06 (T6) ───────────────────────────────────────────────────────

@case('P06', 'T6: odd persisted values clamp safely (negative, > 64, fraction, NaN, Infinity, text, null)')
def p06(rig):
    fx = render.load_fixtures()
    cases = [
        ('negative', 'c.objects.contentPadding = {top: -5, right: -0.4, bottom: -1e9, left: -64}', {'top': 0, 'right': 0, 'bottom': 0, 'left': 0}),
        ('over', 'c.objects.contentPadding = {top: 65, right: 1e9, bottom: 64.4, left: 100}', {'top': 64, 'right': 64, 'bottom': 64, 'left': 64}),
        ('fraction', 'c.objects.contentPadding = {top: 7.6, right: 12.5, bottom: 0.49, left: 31.5}', {'top': 8, 'right': 13, 'bottom': 0, 'left': 32}),
        ('nan', 'c.objects.contentPadding = {top: NaN, right: NaN, bottom: NaN, left: NaN}', DEFAULTS),
        ('infinity', 'c.objects.contentPadding = {top: Infinity, right: -Infinity, bottom: 3, left: 3}', {'top': 64, 'right': 0, 'bottom': 3, 'left': 3}),
        ('text', 'c.objects.contentPadding = {top: "20", right: "xyz", bottom: "", left: true}', DEFAULTS),
        ('null', 'c.objects.contentPadding = {top: null, right: null, bottom: null, left: null}', DEFAULTS),
        ('partial', 'c.objects.contentPadding = {left: 0}', {'top': 8, 'right': 12, 'bottom': 8, 'left': 0}),
    ]
    bad, renders = [], 0
    # Every odd set must render byte-identical (normalised DOM) to its clamped values written as clean
    # integers, in every mode whose layout reads the padding.
    for mode in ('progress-list', 'progress-grid'):
        fixture, objects, _ = modes()[mode]
        for label, js, want in cases:
            rig.mount(fixture['rows'], objects, 'light', 'wide', before=js)
            odd = rig.page.evaluate('pbcSerialize()')
            rig.mount(fixture['rows'], render.deep_merge(objects, pad(**want)), 'light', 'wide')
            clean = rig.page.evaluate('pbcSerialize()')
            renders += 2
            if odd != clean:
                bad.append(f'{mode} {label}: DOM differs from the clean {want} render')
    # pure clampPadding: (value, fallback) -> expected
    pv = [(-1, 8, 0), (0, 8, 0), (0.5, 8, 1), (1.49, 8, 1), (63.5, 8, 64), (64.4, 8, 64), (65, 8, 64), ('@@NaN', 8, 8),
          ('@@Inf', 8, 64), ('@@-Inf', 8, 0), ('5', 12, 12), (None, 12, 12), ('@@undef', 12, 12), ('@@true', 12, 12), (-0.4, 8, 0)]
    got = pure([{'fn': 'clampPadding', 'args': [v, f]} for v, f, _ in pv])
    bad += [f'clampPadding({v}, {f}) = {g}, want {w}' for (v, f, w), g in zip(pv, got) if g != w]
    for label, js, want in cases:
        rig.mount(fx['list']['rows'], {}, 'light', 'wide', before=js)
        g = rig.geom()
        style = rig.page.evaluate("document.querySelector('.progress-bar-card-container').getAttribute('style')")
        card_html = rig.page.evaluate("document.querySelector('.progress-bar-card-container').outerHTML")
        if 'NaN' in card_html or 'Infinity' in card_html:
            bad.append(f'{label}: NaN/Infinity reached the rendered card')
        if g['pad'] != want:
            bad.append(f'{label}: applied {g["pad"]}, want {want}')
        if want == DEFAULTS and 'padding' in (style or ''):
            bad.append(f'{label}: default result wrote an inline padding ({style})')
        if any(t in (style or '') for t in ('NaN', 'Infinity')):
            bad.append(f'{label}: bad inline style {style}')
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return (f'{len(cases)} odd-value sets clamp as stated; {renders} renders: each odd set == its clean integers in 2 modes (DOM); '
            f'{len(pv)} pure clampPadding points')


# ─── P07 (T7) ───────────────────────────────────────────────────────

COMPOSE = """() => {
  const c = document.querySelector('.progress-bar-card-container');
  const cs = getComputedStyle(c), px = v => parseFloat(v);
  const r = c.getBoundingClientRect();
  const L = r.left + c.clientLeft + px(cs.paddingLeft), T = r.top + c.clientTop + px(cs.paddingTop);
  const pick = sel => { const e = c.querySelector(sel); if (!e) return null; const s = getComputedStyle(e), b = e.getBoundingClientRect();
    return { padding: [s.paddingTop, s.paddingRight, s.paddingBottom, s.paddingLeft].join(' '), dx: +(b.left - L).toFixed(2), dy: +(b.top - T).toFixed(2) }; };
  return { title: pick('.progress-bar-card-title'), row: pick('.progress-row') };
}"""


@case('P07', 'T7: no pre-existing padding property; element padding unchanged and inside the content padding')
def p07(rig):
    main_caps = json.loads(subprocess.run(['git', '-C', str(REPO), 'show', 'main:capabilities.json'], capture_output=True, text=True, check=True).stdout)
    here_caps = json.loads((REPO / 'capabilities.json').read_text())
    pre = [f'{o}.{p}' for o, obj in main_caps['objects'].items() for p in obj.get('properties', {}) if 'padding' in (o + p).lower() or 'inset' in (o + p).lower()]
    here = [f'{o}.{p}' for o, obj in here_caps['objects'].items() for p in obj.get('properties', {}) if ('padding' in (o + p).lower() or 'inset' in (o + p).lower()) and o != 'contentPadding']
    check(not pre and not here, f'pre-existing padding-like properties: main {pre}, here {here}')
    fx = render.load_fixtures()
    title = {'titleSettings': {'showTitle': True, 'titleText': 'Utilisation'}}
    configs = [('title+list', fx['list']['rows'], title, 'title'), ('list row', fx['list']['rows'], {}, 'row'),
               ('grid row', fx['grid']['rows'], {'barSettings': {'layout': 'grid'}}, 'row')]
    bad = []
    for label, rows, objects, key in configs:
        rig.mount(rows, objects, 'light', 'wide')
        d = rig.page.evaluate(COMPOSE)[key]
        for value in (0, 32):
            rig.mount(rows, render.deep_merge(objects, pad(**{s: value for s in SIDES})), 'light', 'wide')
            v = rig.page.evaluate(COMPOSE)[key]
            if v['padding'] != d['padding']:
                bad.append(f'{label} pad {value}: element padding {v["padding"]} != default {d["padding"]}')
            if (v['dx'], v['dy']) != (d['dx'], d['dy']):
                bad.append(f'{label} pad {value}: element offset from the padded box {v["dx"]},{v["dy"]} != default {d["dx"]},{d["dy"]}')
    check(not bad, f'{len(bad)} problems: {bad[:6]}')
    return 'no padding/inset property on main or here besides contentPadding; title/list-row/grid-row padding unchanged and offset from the padded box unchanged at 0 and 32'


# ─── P08 pane ───────────────────────────────────────────────────────

@case('P08', 'pane: Content padding card in list, grid and empty state, four 0..64 NumUpDowns named from resource strings')
def p08(rig):
    fx = render.load_fixtures()
    caps = json.loads((REPO / 'capabilities.json').read_text())['objects'].get('contentPadding')
    check(caps and caps.get('displayName') == 'Content padding', f'capabilities contentPadding: {caps}')
    for s in SIDES:
        prop = caps['properties'].get(s, {})
        check(prop.get('displayName') and prop.get('type') == {'numeric': True}, f'capabilities contentPadding.{s}: {prop}')
        check(prop.get('displayNameKey') in STR, f'{s} displayNameKey {prop.get("displayNameKey")} missing from resources')
    bad = []
    for label, rows, objects in (('list', fx['list']['rows'], {}), ('grid', fx['grid']['rows'], {'barSettings': {'layout': 'grid'}}), ('empty', fx['nodata']['rows'], {})):
        # resource strings swapped for markers, so a name read from the literal fallback shows up
        markers = dict(STR, **{k: f'<{k}>' for k in STR if k.startswith('ContentPadding_')})
        rig.mount(rows, objects, 'light', 'narrow', strings=markers)
        model = json.loads(rig.page.evaluate('JSON.stringify(PBC.instances.host.visual.getFormattingModel())'))
        cards = [c for c in model['cards'] if c['uid'] == 'contentPadding-card']
        if len(cards) != 1:
            bad.append(f'{label}: {len(cards)} contentPadding cards')
            continue
        card = cards[0]
        if card['displayName'] != '<ContentPadding_Card>':
            bad.append(f'{label}: card name {card["displayName"]}')
        slices = [s for g in card['groups'] for s in g['slices']]
        got = [(s['displayName'], s['control']['properties']['descriptor']['objectName'], s['control']['properties']['descriptor']['propertyName'], s['control']['properties']['value'],
                s['control']['properties'].get('options', {}).get('minValue', {}).get('value'), s['control']['properties'].get('options', {}).get('maxValue', {}).get('value')) for s in slices]
        want = [(f'<ContentPadding_{s.capitalize()}>', 'contentPadding', s, DEFAULTS[s], 0, 64) for s in SIDES]
        if got != want:
            bad.append(f'{label}: slices {got}')
    check(not bad, f'{len(bad)} problems: {bad[:4]}')
    return 'card present in list, grid and empty state, names resolved from resource keys, values 8/12/8/12, validators 0..64'


# ─── P09 (T3, layout arithmetic) ────────────────────────────────────

# Desktop round 1: the list scroller's margin-right keeps its scrollbar off the corner signature, which is drawn at
# the CARD corner (not the content box), so it is the one inline value allowed to differ here
CONTENT_DOM = """() => Array.from(document.querySelector('.progress-bar-card-container').children)
  .filter(e => !e.classList.contains('codex-card-signature')).map(e => e.outerHTML).join('\\n')
  .replace(/(data-pbc-scroller="" style="[^"]*?) margin-right: [0-9.]+px;/g, '$1')"""


@case('P09', 'T3: a padded card lays out exactly like a default card with the same content box (list/grid thresholds)')
def p09(rig):
    fx = render.load_fixtures()
    configs = {
        'list': (fx['list'], {}),
        'list-axis-titles': (fx['fixed-explicit'], {'axisSettings': {'showAxisTitles': True, 'xAxisTitle': 'Share of target', 'yAxisTitle': 'Region'}}),
        'grid-auto': ({'rows': tall_rows(9)}, {'barSettings': {'layout': 'grid'}}),
        'quantised': (fx['quantised'], {}),
    }
    # list compact rows flip near a 300 px card and grid auto columns at multiples of 350 px of
    # content; each padded width sits on both sides of those within the 40 px a constant would miss
    widths = (320, 340, 360, 380, 700, 720, 740, 760, 1060, 1090)
    paddings = ({s: 32 for s in SIDES}, {s: 0 for s in SIDES}, {'top': 4, 'right': 40, 'bottom': 20, 'left': 6})
    bad, n = [], 0
    for cname, (fixture, objects) in configs.items():
        extra = {k: fixture[k] for k in ('segment', 'formats', 'noDataView') if k in fixture}
        base_objects = render.deep_merge(fixture.get('objects', {}), objects)
        for w in widths:
            for p in paddings:
                h = 520
                rig.mount(fixture['rows'], render.deep_merge(base_objects, pad(**p)), 'light', (w, h), **extra)
                check(rig.geom()['pad'] == p, f'{cname} {w}: padding {p} not applied as asked (yielded?)')
                padded = rig.page.evaluate(CONTENT_DOM)
                w2, h2 = w - p['left'] - p['right'] + 24, h - p['top'] - p['bottom'] + 16
                rig.mount(fixture['rows'], base_objects, 'light', (w2, h2), **extra)
                same_box = rig.page.evaluate(CONTENT_DOM)
                n += 1
                if padded != same_box:
                    bad.append(f'{cname} {w}x{h} pad {p}: content DOM differs from the default render at {w2}x{h2}')
    check(not bad, f'{len(bad)} problems: {bad[:4]}')
    return f'{n} padded renders == the default render with the same content box ({len(configs)} configs x {len(widths)} widths x {len(paddings)} paddings)'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--json', default='')
    args = ap.parse_args()
    only = {x.strip() for x in args.only.split(',') if x.strip()}
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js'
    results = []
    with sync_playwright() as runner:
        browser = runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'])
        rig = Rig(browser, bundle)
        for cid, title, fn in CASES:
            if only and cid not in only:
                continue
            t0 = time.perf_counter()
            try:
                detail = fn(rig)
                ok = True
            except Fail as e:
                ok, detail = False, f'FAIL: {e}'
            except Exception as e:  # an exception is a failure, never a skip
                ok, detail = False, f'ERROR: {type(e).__name__}: {e}'
            finally:
                rig.close()
            ms = (time.perf_counter() - t0) * 1000
            results.append({'id': cid, 'title': title, 'passed': ok, 'detail': detail, 'ms': round(ms)})
            print(f"{'PASS' if ok else 'FAIL'} {cid} {title} :: {detail} ({ms:.0f} ms)", flush=True)
        browser.close()
    passed = sum(1 for r in results if r['passed'])
    print(f"PADDING CASES: {passed}/{len(results)} passed")
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=1) + '\n')
    sys.exit(0 if passed == len(results) and results else 1)


if __name__ == '__main__':
    main()
