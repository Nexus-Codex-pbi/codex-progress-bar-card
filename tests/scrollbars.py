#!/usr/bin/env python3
"""Real-scrollbar gate (Desktop round 1, permanent).

Headless Chromium normally runs with --hide-scrollbars, so an overflowing element passes every other check
here; this gate launches WITHOUT it (classic 15 px scrollbars, measured below) and asserts, after every render:

  S1  root (options.element) and every ancestor up to <html>, plus every descendant scroll container
      (overflow auto/scroll), has scrollWidth <= clientWidth and scrollHeight <= clientHeight, and no element
      uses overflow:scroll, EXCEPT the one registered intentional list scroller ([data-pbc-scroller]).
  S2  the registered scroller never scrolls sideways; it scrolls only when its rows exceed it; at scrollTop 0,
      at every row snap and at the end, every row is either wholly visible or wholly hidden (a whole number of
      rows); it and its scrollbar paint inside the card's padding box and clear the corner signature. (Fix round 5)
      the end of the scroll lands within 1 px of a row's top.
  S3  nothing is half drawn: every row (.progress-row) and every text leaf inside the card is wholly inside or
      wholly outside each clipping ancestor vertically (an ellipsis cuts text horizontally on purpose).
  S4  the title never breaks mid-word (whole-word wrapping is fine); a word too wide is shortened with an ellipsis that keeps the full text as its
      tooltip, or shed while the card keeps it as its aria-label.
Desktop round 2:
  S2  (added) a registered scroller always has something to scroll (a window holding every row is not registered).
  S5  every LED block lies inside its track (high contrast 0, 1 and all blocks lit; the strip budgets borders and gaps).
  S6  a non-chart state (fields not bound, no data view, or bound with no valid row): the message names the right
      state (bound fields never read "Add ..."), a shortened message keeps an ellipsis and the full message as its
      tooltip, a shortened or shed state keeps the full explanation in its accessible name, and a state is scaled
      down only once its message is shed (below the corner signature's size). S1 and S3 hold the
      no-scroll and whole-or-absent text rules for these states too.
  S7  when the fit sheds the list's axis, every row's accessible name and tooltip carry its scale.

Matrix: quirks and standards page x 24 sizes (120x80 .. 1280x720, plus the Desktop sizes 588x617, 400x300,
300x200, 200x150) x padding 0/16/32 x title on/off x {sample list (8 rows, Desktop sample), tall list (40),
grid, LED (quantised), a 22 px title, one row}. Below 120x80 (90x60, 20x20) S1-S7 run too. Round 2 adds, at the same
sizes: high-contrast LED list and grid (60 rows lit 0 / 1 / all) x padding 0/8/16/32, and the four non-chart states
x padding 0/8/32 x light/dark/high contrast.

  python3 tests/scrollbars.py                       the gate on $PBC_OUT/bundle/visual.js (node tests/build.cjs)
  python3 tests/scrollbars.py --bundle main|dist    the same matrix on main (git archive) / the shipped dist package
  python3 tests/scrollbars.py --plant               planted overflows; every plant must be caught (exit 0 when all are)
  python3 tests/scrollbars.py --probe CONFIG        print measurements for the Desktop sizes (no assertions)
  options: --jobs N (<= 2 browsers), --quick (a 6-size subset), --out FILE (JSON receipt, default $PBC_OUT)
Prints "SCROLLBARS: N renders, F failing (...)" and exits 1 on any failure.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DIST = REPO / 'dist' / 'codexProgressBarCardB1C2D3E4F5A6B7C8D9E0F1A2B3C4D5E6.1.0.0.16.pbiviz'

SIZES = [(110, 420), (120, 80), (160, 100), (200, 150), (240, 160), (260, 520), (300, 200), (320, 240), (360, 520), (400, 300),
         (480, 270), (500, 400), (588, 617), (600, 340), (640, 480), (700, 200), (720, 560), (800, 450), (900, 300),
         (960, 540), (1024, 560), (1100, 640), (1180, 700), (1280, 400), (1280, 720)]
BELOW_MIN = [(90, 60), (20, 20)]
QUICK = [(120, 80), (200, 150), (300, 200), (400, 300), (588, 617), (1280, 720)]
DESKTOP = [(588, 617), (400, 300), (300, 200), (200, 150), (90, 60), (20, 20)]
PADDINGS = (0, 16, 32)
TITLE = 'Codex Progress Bar Card'
QUIRKS = '<html><head></head><body style="margin:0"></body></html>'
STANDARDS = '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0"></body></html>'


def sample_rows():
    """The Desktop sample report's eight rows (Resource / Current Usage / Max Capacity, kg)."""
    data = [('Cache Pool', 224), ('Load Balancer', 200), ('Server A', 193.5), ('Server B', 189.2), ('Server C', 159.3),
            ('Server D', 142.8), ('Server E', 98.6), ('Standby Node', 0)]
    return [{'category': c, 'current': v, 'max': 200} for c, v in data]


def tall_rows(n=40):
    return [{'category': f'Region {i + 1:02d}', 'current': 30 + (i * 37) % 70, 'max': 100} for i in range(n)]


def configs():
    return {
        'sample-list': (sample_rows(), {}),
        'tall-list': (tall_rows(), {}),
        'grid': (sample_rows(), {'barSettings': {'layout': 'grid'}}),
        'led': (sample_rows(), {'barSettings': {'quantisedMode': True}}),
        # a title whose longest word is wider than a small card: ellipsis + tooltip, never a mid-word break
        'title-long': (sample_rows(), {'titleSettings': {'titleFontSize': 22}}),
        # round 2 item 5: one row (a window that holds it must not stay registered)
        'one-row': (sample_rows()[:1], {}),
    }


def hc_led_rows(n=60):
    """Round 2 item 1: high-contrast LED rows with 0, 1 and all 24 blocks lit (block i lights at (i + 0.5) * 5%)."""
    return [{'category': f'Bay {i + 1:02d}', 'current': (0, 3, 120)[i % 3], 'max': 100} for i in range(n)]


# Round 2: configs drawn in their own themes / paddings. name: (rows, objects, host extra, themes, paddings, state)
STATE_PADDINGS = (0, 8, 32)


def themed_configs():
    led = {'barSettings': {'quantisedMode': True}}
    return {
        'led-hc-list': (hc_led_rows(), led, {}, ('hc',), (0, 8, 16, 32), None),
        'led-hc-grid': (hc_led_rows(), render.deep_merge(led, {'barSettings': {'layout': 'grid'}}), {}, ('hc',), (0, 8, 16, 32), None),
        'state-nodataview': ([], {}, {'noDataView': True}, tuple(render.THEMES), STATE_PADDINGS, 'missing'),
        'state-norows': ([], {}, {}, tuple(render.THEMES), STATE_PADDINGS, 'missing'),
        'state-nomax': ([{'category': 'r0', 'current': 80}, {'category': 'r1', 'current': 15}], {}, {}, tuple(render.THEMES), STATE_PADDINGS, 'missing-max'),
        # review 3 finding 5: the mirror state, Max Value bound and Current Value not
        'state-nocurrent': ([{'category': 'r0', 'max': 80}, {'category': 'r1', 'max': 15}], {}, {}, tuple(render.THEMES), STATE_PADDINGS, 'missing-current'),
        'state-invalid': ([{'category': 'Depot 01', 'current': 'n/a', 'max': 0}, {'category': 'Depot 02', 'current': 40, 'max': -5}], {}, {},
                          tuple(render.THEMES), STATE_PADDINGS, 'invalid'),
    }


def messages():
    t = render.strings()
    pair = f"{t['Visual_Field_CurrentValue']} {t['Visual_EmptyState_And']} {t['Visual_Field_MaxValue']}"
    return {'missing': f"{t['Visual_EmptyState_Prefix']}{pair} {t['Visual_EmptyState_Suffix']}",
            'invalid': f"{pair} {t.get('Visual_NoValid_Suffix', '')}",
            # review 2 finding 4: Current Value bound, Max Value not: the message names only the missing field
            'missing-max': f"{t['Visual_EmptyState_Prefix']}{t['Visual_Field_MaxValue']} {t['Visual_EmptyState_SuffixOne']}",
            'missing-current': f"{t['Visual_EmptyState_Prefix']}{t['Visual_Field_CurrentValue']} {t['Visual_EmptyState_SuffixOne']}"}


CHECK_JS = r"""(args) => {
  const problems = [];
  const root = document.getElementById('host');
  const card = root.querySelector('.progress-bar-card-container');
  const reg = root.querySelector('[data-pbc-scroller]');
  const label = e => e === document.documentElement ? 'html' : e === document.body ? 'body' : e === root ? 'root'
      : (e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : ''));
  const scrollbarW = (() => { const p = document.createElement('div'); p.style.cssText = 'position:absolute;top:-999px;width:50px;height:50px;overflow:scroll'; document.body.appendChild(p); const w = p.offsetWidth - p.clientWidth; p.remove(); return w; })();
  // S1: root and ancestors, plus every descendant scroll container
  const chain = [];
  for (let e = root; e; e = e.parentElement) chain.push(e);
  for (const e of root.querySelectorAll('*')) {
    const cs = getComputedStyle(e);
    if (/auto|scroll/.test(cs.overflowX) || /auto|scroll/.test(cs.overflowY)) chain.push(e);
  }
  for (const e of chain) {
    const cs = getComputedStyle(e);
    if (e === reg) continue;
    if (cs.overflowX === 'scroll' || cs.overflowY === 'scroll') problems.push(`S1 ${label(e)}: overflow:scroll paints a scrollbar`);
    const ancestor = !root.contains(e) || e === root;
    const ox = e.scrollWidth - e.clientWidth, oy = e.scrollHeight - e.clientHeight;
    const scrollsX = ancestor ? ox > 0 : (/auto|scroll/.test(cs.overflowX) && ox > 0);
    const scrollsY = ancestor ? oy > 0 : (/auto|scroll/.test(cs.overflowY) && oy > 0);
    if (scrollsX) problems.push(`S1 ${label(e)}: scrollWidth ${e.scrollWidth} > clientWidth ${e.clientWidth}`);
    if (scrollsY) problems.push(`S1 ${label(e)}: scrollHeight ${e.scrollHeight} > clientHeight ${e.clientHeight}`);
  }
  const info = { scrollbarW, scroller: null };
  let cueRow = null;  // the one cut last row allowed as the scroll cue (S2), exempted by S3
  // S2: the registered scroller
  if (reg) {
    const wide = reg.getAttribute('data-pbc-scroller') === 'wide-list';
    const rows = Array.from(reg.querySelectorAll(wide ? '.progress-rows > .progress-row' : ':scope > .progress-row, :scope > [data-pbc-row]'));
    const ox = reg.scrollWidth - reg.clientWidth, oy = reg.scrollHeight - reg.clientHeight;
    if (ox > 0) problems.push(`S2 scroller scrolls sideways (${reg.scrollWidth} > ${reg.clientWidth})`);
    if (getComputedStyle(reg).overflowY === 'scroll' || getComputedStyle(reg).overflowX === 'scroll') problems.push('S2 scroller uses overflow:scroll (a track painted whether or not rows overflow)');
    const rr = reg.getBoundingClientRect();
    const top0 = reg.scrollTop;
    const ratio = reg.offsetHeight ? rr.height / reg.offsetHeight : 1;  // a scaled-down card draws page px < layout px
    const extent = rows.length ? (rows[rows.length - 1].getBoundingClientRect().bottom - rows[0].getBoundingClientRect().top) / ratio : 0;
    if (!wide && oy > 0 && extent <= reg.clientHeight) problems.push(`S2 scroller scrolls ${oy}px but its rows (${extent.toFixed(1)}px) fit its ${reg.clientHeight}px`);
    if (oy <= 0) problems.push(`S2 registered scroller has nothing to scroll (${reg.scrollHeight}/${reg.clientHeight}px)`);
    const positions = new Set([0]);
    if (!wide) {
      positions.add(reg.scrollHeight - reg.clientHeight);
      for (const r of rows) positions.add(r.offsetTop - reg.firstElementChild.offsetTop);
    }
    const visTop = rr.top + reg.clientTop * ratio, visBottom = visTop + reg.clientHeight * ratio, tol = 0.5 * ratio;
    // Desktop round 4 (coordinator ruling desk6, the owner's rule, as Power BI's table): ONE partly cut last row is the
    // scroll cue: the row just below the last whole row, cut by the window's BOTTOM edge only (its top inside the
    // window). Any other cut (a second cut row, a row cut at the top edge) stays a failure.
    let cuts = 0;
    for (const p of positions) {
      reg.scrollTop = p;
      const cut = [];
      for (const r of rows) {
        const b = r.getBoundingClientRect();
        const seen = Math.min(b.bottom, visBottom) - Math.max(b.top, visTop);
        if (seen > tol && seen < b.height - tol) cut.push([r, b, seen]);
      }
      const cue = cut.length === 1 && cut[0][1].top >= visTop - tol && cut[0][1].bottom > visBottom + tol ? cut[0][0] : null;
      for (const [r, b, seen] of cut) {
        if (r === cue) continue;
        cuts++; if (cuts <= 3) problems.push(`S2 at scrollTop ${reg.scrollTop}: row "${r.textContent.slice(0, 18)}" ${seen.toFixed(1)}/${b.height.toFixed(1)}px visible`);
      }
    }
    // fix round 5 P8b: the end of the scroll lands on a row boundary (the fit picks the whole-line height for this;
    // a height that keeps the gap after the last whole line leaves the window ending a gap short of a row top, which
    // the cut check above cannot see because no row is cut)
    if (wide) {
      const heading = reg.querySelector('.pbc-phead'), last = rows.at(-1);
      const caption = Array.from(reg.querySelectorAll('div')).find(e => !e.childElementCount && e.textContent === '% OF TARGET');
      const hp = heading?.getBoundingClientRect(), first = rows[0]?.getBoundingClientRect();
      if (!first || !hp || hp.bottom > first.top + tol || getComputedStyle(reg).scrollSnapType !== 'none')
        problems.push('S2 wide List lacks in-flow heading/rows or unexpectedly snaps');
      reg.scrollTop = reg.scrollHeight;
      const ca = caption?.getBoundingClientRect(), la = last?.getBoundingClientRect();
      if (!ca || !la || ca.top < la.bottom - tol || ca.bottom > visBottom + tol || la.bottom > visBottom + tol)
        problems.push('S2 wide List final row and in-flow axis are not reachable at scroll end');
    } else if (oy > 0 && rows.length) {
      reg.scrollTop = reg.scrollHeight;
      const end = reg.scrollTop, base = rows[0].offsetTop;
      let near = Infinity;
      for (const r of rows) { const d = Math.abs(r.offsetTop - base - end); if (d < Math.abs(near)) near = r.offsetTop - base - end; }
      if (Math.abs(near) > 1) problems.push(`S2 scroll end ${end}px is ${near.toFixed(1)}px from the nearest row top (not on a row boundary)`);
    }
    reg.scrollTop = top0;
    // the scroll cue at the drawn position (S3 below exempts it, and only it, from the half-drawn rule where the
    // window's bottom edge is the one clip that cuts it)
    {
      const cut = rows.filter(r => { const b = r.getBoundingClientRect(); const seen = Math.min(b.bottom, visBottom) - Math.max(b.top, visTop);
        return seen > tol && seen < b.height - tol; });
      const b = cut.length === 1 ? cut[0].getBoundingClientRect() : null;
      cueRow = b && b.top >= visTop - tol && b.bottom > visBottom + tol ? cut[0] : null;
      info.cue = !!cueRow;
    }
    if (card) {
      const cb = card.getBoundingClientRect(), cs = getComputedStyle(card);
      const inner = { left: cb.left + parseFloat(cs.borderLeftWidth), right: cb.right - parseFloat(cs.borderRightWidth),
                      top: cb.top + parseFloat(cs.borderTopWidth), bottom: cb.bottom - parseFloat(cs.borderBottomWidth) };
      if (rr.left < inner.left - 0.5 || rr.right > inner.right + 0.5 || rr.top < inner.top - 0.5 || rr.bottom > inner.bottom + 0.5)
        problems.push(`S2 scroller box ${[rr.left, rr.top, rr.right, rr.bottom].map(Math.round)} leaves the card ${[inner.left, inner.top, inner.right, inner.bottom].map(Math.round)}`);
      const bar = (reg.offsetWidth - reg.clientWidth - parseFloat(getComputedStyle(reg).borderLeftWidth) - parseFloat(getComputedStyle(reg).borderRightWidth)) * ratio;
      if (bar > 0) {
        const strip = { left: rr.right - bar, right: rr.right, top: rr.top, bottom: rr.bottom };
        // the signature's PAINTED strokes: child arms/bars, a filled box, or the border strips of the L
        const strokes = [];
        for (const s of card.querySelectorAll(':scope > .codex-card-signature')) {
          const b = s.getBoundingClientRect(), cs = getComputedStyle(s);
          if (!b.width || !b.height || cs.display === 'none') continue;
          if (s.children.length) { for (const ch of s.children) strokes.push(ch.getBoundingClientRect()); continue; }
          const filled = cs.backgroundImage !== 'none' || !(cs.backgroundColor === 'transparent' || /,\s*0\)$/.test(cs.backgroundColor));
          if (filled) { strokes.push(b); continue; }
          const k = s.offsetWidth ? b.width / s.offsetWidth : 1;
          const t = parseFloat(cs.borderTopWidth) * k, r = parseFloat(cs.borderRightWidth) * k, bo = parseFloat(cs.borderBottomWidth) * k, l = parseFloat(cs.borderLeftWidth) * k;
          if (t) strokes.push({ left: b.left, right: b.right, top: b.top, bottom: b.top + t });
          if (bo) strokes.push({ left: b.left, right: b.right, top: b.bottom - bo, bottom: b.bottom });
          if (l) strokes.push({ left: b.left, right: b.left + l, top: b.top, bottom: b.bottom });
          if (r) strokes.push({ left: b.right - r, right: b.right, top: b.top, bottom: b.bottom });
        }
        for (const b of strokes) {
          if (Math.min(b.right, strip.right) - Math.max(b.left, strip.left) > 0.5 && Math.min(b.bottom, strip.bottom) - Math.max(b.top, strip.top) > 0.5) {
            problems.push('S2 scrollbar overlaps the corner signature'); break;
          }
        }
      }
    }
    // an overlay laid over the rows (the list's gridlines) spans every row, not just the first screen
    for (const ch of reg.children) {
      if (getComputedStyle(ch).position === 'absolute' && ch.offsetHeight < reg.scrollHeight - 1)
        problems.push(`S2 overlay ${label(ch)} spans ${ch.offsetHeight}px of the ${reg.scrollHeight}px list`);
    }
    info.scroller = { client: reg.clientHeight, scroll: reg.scrollHeight, rows: rows.length };
  }
  // S3: half drawn
  if (card) {
    const clipsOf = e => { const out = []; for (let a = e.parentElement; a && a !== root.parentElement; a = a.parentElement) {
      const cs = getComputedStyle(a); if (cs.overflowY !== 'visible' || cs.overflowX !== 'visible') out.push(a); } return out; };
    const units = Array.from(card.querySelectorAll('.progress-row')).concat(Array.from(card.querySelectorAll('*')).filter(e =>
      !e.closest('.codex-card-signature') && Array.from(e.childNodes).some(n => n.nodeType === 3 && n.textContent.trim())));
    let half = 0;
    for (const e of units) {
      const b = e.getBoundingClientRect();
      if (b.height < 1 || getComputedStyle(e).visibility === 'hidden') continue;
      // the drawn part is the box intersected with EVERY clipping ancestor's visible area (in page px)
      let top = b.top, bottom = b.bottom, cutBy = null, otherCut = false;
      for (const a of clipsOf(e)) {
        const ab = a.getBoundingClientRect(), k = a.offsetHeight ? ab.height / a.offsetHeight : 1;
        const at = ab.top + a.clientTop * k, abot = at + a.clientHeight * k;
        if (at > top || abot < bottom) { cutBy = cutBy || a; if (a !== reg || at > top) otherCut = true; }
        top = Math.max(top, at); bottom = Math.min(bottom, abot);
      }
      const seen = Math.max(0, bottom - top), tol = 0.5 * (b.height / Math.max(1, e.offsetHeight || b.height));
      // the scroll cue (S2 above): the cut last row and its text, cut only by the window's bottom edge
      const isCue = !!cueRow && !otherCut && (e === cueRow || cueRow.contains(e));
      if (seen > tol && seen < b.height - tol && !isCue) {
        half++;
        if (half <= 3) problems.push(`S3 "${e.textContent.trim().slice(0, 18)}" ${seen.toFixed(1)}/${b.height.toFixed(1)}px drawn, cut by ${label(cutBy)}`);
      }
    }
    if (half > 3) problems.push(`S3 ... ${half} half-drawn in all`);
  }
  // S4: the title
  if (args.title) {
    const found = root.querySelector('.progress-bar-card-title');
    const t = found && found.getClientRects().length ? found : null;
    if (t) {
      // whole-word wrapping is fine; a word split across two lines is not
      const node = Array.from(t.childNodes).find(n => n.nodeType === 3);
      if (node) {
        const re = /\S+/g; let m;
        while ((m = re.exec(node.textContent))) {
          const range = document.createRange(); range.setStart(node, m.index); range.setEnd(node, m.index + m[0].length);
          const tops = new Set(Array.from(range.getClientRects()).filter(r => r.width > 0).map(r => Math.round(r.top)));
          if (tops.size > 1) { problems.push(`S4 title word "${m[0]}" broken across ${tops.size} lines`); break; }
        }
      }
      if (t.scrollWidth > t.clientWidth + 1) {
        if (getComputedStyle(t).textOverflow !== 'ellipsis') problems.push('S4 title cut without an ellipsis');
        if (t.getAttribute('title') !== args.title) problems.push('S4 shortened title lost its tooltip');
      }
    } else if (card && (card.getAttribute('aria-label') || '').indexOf(args.title) < 0 && (root.getAttribute('aria-label') || '').indexOf(args.title) < 0) {
      problems.push('S4 title shed without an aria-label');
    }
  }
  // S5: every LED block inside its track (layout px tolerance 0.5, scale-aware)
  let led = 0;
  for (const t of root.querySelectorAll('.progress-track')) {
    if (!t.getClientRects().length) continue;
    const tb = t.getBoundingClientRect(), cs = getComputedStyle(t), k = t.offsetWidth ? tb.width / t.offsetWidth : 1;
    const l = tb.left + parseFloat(cs.borderLeftWidth) * k, r = tb.right - parseFloat(cs.borderRightWidth) * k;
    let out = 0;
    for (const b of t.querySelectorAll(':scope > div > span')) { const bb = b.getBoundingClientRect(); if (bb.width && (bb.left < l - 0.5 * k || bb.right > r + 0.5 * k)) out++; }
    if (out) { led++; if (led <= 2) problems.push(`S5 LED: ${out} blocks of row "${(t.closest('.progress-row') || t).textContent.slice(0, 18)}" outside the track`); }
  }
  if (led > 2) problems.push(`S5 ... ${led} LED strips outside their tracks in all`);
  // S6: a non-chart state
  const empty = root.querySelector('.progress-empty');
  if (empty && args.state) {
    const text = empty.querySelector('.progress-empty-text'), icon = empty.querySelector('.progress-empty-icon');
    const full = args.messages[args.state];
    const visible = !!text && text.getClientRects().length > 0;
    const shown = visible ? text.textContent : '';
    const name = empty.getAttribute('aria-label') || '';
    if (args.state === 'invalid' && /\bAdd\b/.test([shown, text && text.title, name].join(' '))) problems.push('S6 bound fields with no valid row still read "Add ..."');
    if (args.state.startsWith('missing') && shown === args.messages.invalid) problems.push('S6 unbound fields read as "no valid values"');
    if (shown && shown !== full && text.title !== full) problems.push(`S6 shortened message "${shown.slice(0, 24)}" lost its tooltip`);
    if (visible && text.scrollWidth > text.clientWidth + 0.5 && (getComputedStyle(text).textOverflow !== 'ellipsis' || text.title !== full))
      problems.push('S6 message cut without an ellipsis and tooltip');
    // the ladder sheds before it scales: a state drawn scaled down must have shed its message first
    const cardBox = root.querySelector('.progress-bar-card-container');
    if (visible && cardBox && /scale/.test(cardBox.style.transform || '')) problems.push('S6 state scaled with its message still shown (shed first)');
    const reduced = !visible || shown !== full || !(icon && icon.getClientRects().length);
    if (reduced && name.indexOf(full) < 0) problems.push('S6 shortened state lost its full explanation from the accessible name');
  }
  // S7: the fit shed the list's axis: its scale rides on every row's accessible name and tooltip
  if (card && card.classList.contains('layout-list')) {
    const cap = Array.from(card.querySelectorAll('div')).find(e => !e.children.length && e.textContent === '% OF TARGET');
    const rows = Array.from(card.querySelectorAll('.progress-row'));
    if (cap && !cap.getClientRects().length && rows.length) {
      const miss = rows.filter(r => (r.getAttribute('aria-label') || '').indexOf('scale 0 to 120% of target') < 0).length;
      if (miss) problems.push(`S7 axis shed but ${miss} rows lack the scale in their accessible name`);
      const tips = PBC.instances.host.receipts.tooltipShows, before = tips.length;
      rows[0].dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX: 1, clientY: 1 }));
      rows[0].dispatchEvent(new MouseEvent('mouseleave', { bubbles: true, clientX: 1, clientY: 1 }));
      const tip = tips.length > before ? tips[tips.length - 1] : null;
      if (!tip || !JSON.stringify(tip).includes('120% of target')) problems.push('S7 axis shed but the row tooltip lacks the scale');
    }
  }
  return { problems, info };
}"""

PLANTS = {
    # name: (config, size, page mode, JS run after render, the S-code that must catch it)
    'strut-inline-svg': ('sample-list', (588, 617), 'standards',
                         "() => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('width', '10');"
                         " s.setAttribute('height', String(document.getElementById('host').clientHeight)); const r = document.getElementById('host');"
                         " r.style.overflow = 'auto'; r.insertBefore(s, r.firstChild); }", 'S1 root'),
    'body-overflow': ('sample-list', (400, 300), 'standards',
                      "() => { const d = document.createElement('div'); d.style.height = '700px'; document.body.appendChild(d); }", 'S1 body'),
    'stray-overflow-scroll': ('tall-list', (400, 300), 'quirks',
                              "() => { document.querySelector('.progress-row').style.overflow = 'scroll'; }", 'S1 div.progress-row: overflow:scroll'),
    # Desktop round 4 (desk6 ruling): one row cut by the window's bottom edge is the scroll cue, so this plant cuts the
    # TOP row instead (half a row scrolled out above the window), which the rule still forbids.
    'half-row-scroller': ('tall-list', (400, 300), 'standards',
                          "() => { const s = document.querySelector('[data-pbc-scroller]') || document.querySelector('.progress-bar-card-container');"
                          " const f = s.querySelector('.progress-row'); const r = f.getBoundingClientRect().height;"
                          " f.style.marginTop = (-r / 2) + 'px'; }", 'S2 at scrollTop'),
    'scroller-outside-card': ('tall-list', (400, 300), 'standards',
                              "() => { const s = document.querySelector('[data-pbc-scroller]'); if (s) s.style.marginRight = '-40px'; }", 'S2 scroller box'),
    'unneeded-scroller': ('sample-list', (1280, 720), 'quirks',
                          "() => { const s = document.querySelector('[data-pbc-scroller]') || document.querySelector('.progress-bar-card-container');"
                          " s.setAttribute('data-pbc-scroller', ''); const d = document.createElement('div'); d.style.height = '9000px'; d.style.flexShrink = '0'; s.appendChild(d); }", 'S2 scroller scrolls'),
    'half-drawn-text': ('sample-list', (588, 617), 'quirks',
                        "() => { const c = document.querySelector('.progress-bar-card-container'); c.style.overflow = 'hidden';"
                        " const v = c.querySelector('.progress-row');"
                        " v.style.marginTop = (c.getBoundingClientRect().bottom - 10 - v.getBoundingClientRect().top) + 'px'; }", 'S3 '),
    'strip-over-bracket': ('tall-list', (300, 200), 'standards',
                           "() => { const c = document.querySelector('.progress-bar-card-container');"
                           " const s = document.querySelector('[data-pbc-scroller]');"
                           " s.style.marginRight = '-' + getComputedStyle(c).paddingRight; s.style.flexShrink = '0';"
                           " s.style.height = (c.clientHeight - s.offsetTop) + 'px'; }", 'S2 scrollbar overlaps'),
    'short-gridlines': ('tall-list', (588, 617), 'standards',
                        "() => { const g = document.querySelector('[data-pbc-scroller] > div:not(.progress-row)'); g.style.height = ''; g.style.bottom = '0'; }", 'S2 overlay div spans'),
    # round 2: a non-chart message forced taller than the card; an LED strip forced 4 px wider than its track
    'empty-message-taller': ('state-norows', (300, 200), 'standards',
                             "() => { const c = document.querySelector('.progress-bar-card-container'); const t = document.querySelector('.progress-empty-text');"
                             " t.style.flexShrink = '0'; t.style.height = (c.clientHeight + 20) + 'px'; }", 'S1 div.progress-bar-card-container'),
    'led-strip-wider': ('led-hc-list', (588, 617), 'standards',
                        "() => { document.querySelector('.progress-track > div').style.right = '-4px'; }", 'S5 LED'),
    'title-two-lines': ('sample-list', (200, 150), 'standards',
                        "() => { const t = document.querySelector('.progress-bar-card-title'); if (t) { t.style.whiteSpace = 'normal'; t.style.width = '40px'; t.style.overflowWrap = 'anywhere'; } }", 'S4 title word'),
}


# Desktop round 2 item 6: main with ONLY its Value Unit default changed from "kg" to none (the owner decision), so a
# comparison with this branch's no-unit default isolates every other change. The patch must match exactly once.
UNIT_PATCH = ('value: "kg",\n        placeholder: "kg"', 'value: "",\n        placeholder: "kg"')


def build_ref(kind):
    """Bundle for --bundle main|dist, 'main-nounit' (main + the item 6 default), 'ref:<commit>', or
    'ref:<commit>+nf:<commit2>' (the first commit with src/shared/numberFormat.ts as at the second: the counter-reference
    that isolates a formatter change, review 3 grouping-follows-pattern), built once into $PBC_OUT."""
    out = render.OUT_ROOT / f'sb-{kind.replace(":", "-").replace("+", "_")}'
    if kind in ('main', 'main-nounit') or kind.startswith('ref:'):
        ref = kind[4:] if kind.startswith('ref:') else 'main'
        nf = None
        if '+nf:' in ref:
            ref, nf = ref.split('+nf:')
        sha = subprocess.run(['git', '-C', str(REPO), 'rev-parse', ref], capture_output=True, text=True, check=True).stdout.strip()
        if nf:
            sha += '+nf:' + subprocess.run(['git', '-C', str(REPO), 'rev-parse', nf], capture_output=True, text=True, check=True).stdout.strip()
        bundle, stamp = out / 'out' / 'bundle' / 'visual.js', out / 'sha.txt'
        if bundle.exists() and stamp.exists() and stamp.read_text().strip() == sha:
            return bundle
        shutil.rmtree(out, ignore_errors=True)
        src = out / 'src'
        src.mkdir(parents=True)
        archive = subprocess.run(['git', '-C', str(REPO), 'archive', sha.split('+')[0]], capture_output=True, check=True).stdout
        subprocess.run(['tar', '-x', '-C', str(src)], input=archive, check=True)
        if nf:
            (src / 'src' / 'shared' / 'numberFormat.ts').write_bytes(subprocess.run(
                ['git', '-C', str(REPO), 'show', f'{nf}:src/shared/numberFormat.ts'], capture_output=True, check=True).stdout)
        if kind == 'main-nounit':
            settings = src / 'src' / 'settings.ts'
            text = settings.read_text()
            if text.count(UNIT_PATCH[0]) != 1:
                raise RuntimeError(f'main-nounit: the Value Unit default anchor matched {text.count(UNIT_PATCH[0])} times')
            settings.write_text(text.replace(*UNIT_PATCH))
        (src / 'tests').mkdir(exist_ok=True)
        for name in ('build.cjs', 'source-loader.cjs', 'style-loader.cjs'):
            shutil.copy(HERE / name, src / 'tests' / name)
        os.symlink(REPO / 'node_modules', src / 'node_modules')
        subprocess.run(['node', str(src / 'tests' / 'build.cjs')], env=dict(os.environ, PBC_OUT=str(out / 'out')), check=True, capture_output=True)
        stamp.write_text(sha + '\n')
        return bundle
    # the shipped package: its own content.js and content.css, registered the way Power BI loads it
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(DIST) as z:
        name = next(n for n in z.namelist() if n.endswith('.pbiviz.json'))
        doc = json.loads(z.read(name))
    guid = doc['visual']['guid']
    js = ('window.powerbi = window.powerbi || {visuals: {plugins: {}}};\n' + doc['content']['js'] +
          f'\n;(function(){{ const p = window.powerbi.visuals.plugins[{json.dumps(guid)}];'
          ' window.ReviewVisual = { Visual: function (o) { return p.create(o); } };'
          f' const st = document.createElement("style"); st.textContent = {json.dumps(doc["content"]["css"])}; document.head.appendChild(st); }})();\n')
    bundle = out / 'visual.js'
    bundle.write_text(js)
    return bundle


def matrix(sizes, title_modes=(True, False)):
    items = []
    for mode in ('quirks', 'standards'):
        for cname in configs():
            for size in sizes:
                for padv in PADDINGS:
                    for title in title_modes:
                        items.append((mode, cname, size, padv, title, 'light'))
        for cname, (_, _, _, themes, paddings, _) in themed_configs().items():
            for size in sizes:
                for padv in paddings:
                    for title in title_modes:
                        for theme in themes:
                            items.append((mode, cname, size, padv, title, theme))
    return items


def case_name(item):
    mode, cname, size, padv, title, theme = item
    return f'{mode}/{cname}/{size[0]}x{size[1]}/pad{padv}/title-{"on" if title else "off"}' + ('' if theme == 'light' else f'/{theme}')


def mount(page, bundle, mode, rows, objects, size, theme='light', extra=None):
    page.set_content(QUIRKS if mode == 'quirks' else STANDARDS)
    page.add_script_tag(path=str(bundle))
    page.add_script_tag(path=str(HERE / 'host.js'))
    w, h = size
    config = render.deep_merge({'width': w, 'height': h, 'rows': rows, 'objects': objects, 'strings': render.strings()},
                               render.THEMES[theme])
    config.update(extra or {})
    page.evaluate('c => PBC.mountVisual(c)', config)
    page.evaluate('PBC.settle()')


def objects_for(cname, padv, title):
    """rows, objects, host extra, non-chart state (None for a populated card)."""
    if cname in themed_configs():
        rows, objects, extra, _, _, state = themed_configs()[cname]
    else:
        (rows, objects), extra, state = configs()[cname], {}, None
    o = render.deep_merge(objects, {'contentPadding': {s: padv for s in ('top', 'right', 'bottom', 'left')}})
    if title:
        o = render.deep_merge(o, {'titleSettings': {'showTitle': True, 'titleText': TITLE}})
    return rows, o, extra, state


def launch(runner):
    # ignore_default_args drops Playwright's --hide-scrollbars: classic scrollbars, as Desktop paints them
    return runner.chromium.launch(executable_path=render.CHROME, headless=True, args=['--no-sandbox'],
                                  ignore_default_args=['--hide-scrollbars'])


def run_batch(batch):
    items, bundle = batch
    results = []
    with sync_playwright() as runner:
        browser = launch(runner)
        msgs = messages()
        for item in items:
            mode, cname, size, padv, title, theme = item
            context = browser.new_context(viewport={'width': max(size[0], 40), 'height': max(size[1], 40)}, device_scale_factor=1, reduced_motion='reduce')
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            rows, objects, extra, state = objects_for(cname, padv, title)
            try:
                mount(page, bundle, mode, rows, objects, size, theme, extra)
                # no data view: the host sends no objects, so no title can be drawn (main alike); S4 expects none
                r = page.evaluate(CHECK_JS, {'title': TITLE if title and not extra.get('noDataView') else None, 'state': state, 'messages': msgs})
            except Exception as error:  # a crash is a failure, never a pass
                r = {'problems': [f'HARNESS {error}'.splitlines()[0][:200]], 'info': {}}
            if errors:
                r['problems'].append(f'page errors {errors[:2]}')
            results.append({'case': case_name(item), **r})
            context.close()
        browser.close()
    return results


def run_plants(bundle):
    caught, total, lines = 0, 0, []
    with sync_playwright() as runner:
        browser = launch(runner)
        msgs = messages()
        for name, (cname, size, mode, js, code) in PLANTS.items():
            total += 1
            context = browser.new_context(viewport={'width': size[0], 'height': size[1]}, device_scale_factor=1, reduced_motion='reduce')
            page = context.new_page()
            rows, objects, extra, state = objects_for(cname, 8, True)
            theme = themed_configs()[cname][3][0] if cname in themed_configs() else 'light'
            mount(page, bundle, mode, rows, objects, size, theme, extra)
            args = {'title': TITLE, 'state': state, 'messages': msgs}
            before = page.evaluate(CHECK_JS, args)['problems']
            page.evaluate(js)
            after = page.evaluate(CHECK_JS, args)['problems']
            new = [p for p in after if p not in before]
            hit = any(p.startswith(code) for p in new)
            caught += hit
            named = [p for p in new if p.startswith(code)][:1]
            lines.append(f'PLANT {name}: {"CAUGHT" if hit else "MISSED"} by "{code}" ({len(before)} problems before, {len(new)} new; {named or new[:1]})')
            context.close()
        browser.close()
    return caught, total, lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bundle', default='head', choices=('head', 'main', 'dist'))
    ap.add_argument('--plant', action='store_true')
    ap.add_argument('--probe', default='')
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--jobs', type=int, default=min(2, int(os.environ.get('PBC_JOBS', '2'))))
    ap.add_argument('--out', default='')
    ap.add_argument('--cases', default='', help='comma-separated substrings; keep only matching case names')
    args = ap.parse_args()
    args.jobs = max(1, min(2, args.jobs))  # at most 2 headless Chromium at a time
    bundle = render.OUT_ROOT / 'bundle' / 'visual.js' if args.bundle == 'head' else build_ref(args.bundle)
    if not bundle.exists():
        sys.exit(f'missing bundle {bundle}: run node tests/build.cjs first')
    t0 = time.perf_counter()
    if args.plant:
        caught, total, lines = run_plants(bundle)
        print('\n'.join(lines))
        print(f'SCROLLBAR PLANTS: {caught}/{total} caught ({args.bundle})')
        sys.exit(0 if caught == total else 1)
    if args.probe:
        items = [(mode, args.probe, size, 8, True, 'light') for mode in ('quirks', 'standards') for size in DESKTOP]
    else:
        items = matrix(QUICK if args.quick else SIZES) + matrix(BELOW_MIN)
        if args.cases:
            keys = [k for k in args.cases.split(',') if k]
            items = [i for i in items if any(k in case_name(i) for k in keys)]
            if not items:
                sys.exit(f'--cases {args.cases!r} matched no case (a dead filter is a harness error)')
    batches = [(items[i::args.jobs], bundle) for i in range(args.jobs)]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results = [r for part in pool.map(run_batch, batches) for r in part]
    results.sort(key=lambda r: r['case'])
    bad = [r for r in results if r['problems']]
    if args.probe:
        for r in results:
            print(r['case'], json.dumps(r['info']), r['problems'][:4])
        return
    out = Path(args.out) if args.out else render.OUT_ROOT / f'scrollbars-{args.bundle}.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=1))
    kinds = {}
    for r in bad:
        for p in r['problems']:
            kinds[p[:2]] = kinds.get(p[:2], 0) + 1
    by_config = {}
    for r in bad:
        k = r['case'].split('/')[0] + '/' + r['case'].split('/')[1]
        by_config[k] = by_config.get(k, 0) + 1
    bar = results[0]['info'].get('scrollbarW') if results and results[0].get('info') else None
    print(f'SCROLLBARS ({args.bundle}): {len(results)} renders, {len(bad)} failing; problems by rule {kinds}; '
          f'failing by page/config {by_config}; classic scrollbar {bar}px; {time.perf_counter() - t0:.0f} s')
    for r in bad[:30]:
        print('FAIL', r['case'], r['problems'][:3])
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
