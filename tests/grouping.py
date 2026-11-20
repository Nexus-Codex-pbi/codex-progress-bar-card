"""Registered class grouping-follows-pattern (owner decision 2026-11-20, "no comma by default"): the mechanical proof.

The shared formatter at eaaa4f22 prints a thousands separator only where the format pattern has a grouping comma (and
no format string prints none). A render may differ from main because of it, and only because of it. The proof uses a
counter-reference: the head built with src/shared/numberFormat.ts as at f6f61d4 (the copy before the decision,
scrollbars.build_ref('ref:HEAD+nf:f6f61d4')). Head vs that bundle isolates the formatter change; every OTHER difference
from main must be explained by the counter-reference's own verdict against main. For each render the formatter change
touches, verdict() says how:

  text    the DOM differs only by separators: with every digit-group comma removed from both, the two are equal
  layout  also numbers inside style attributes move (a value column sized to narrower text), nothing else
  fit     the narrower text changed what is drawn: after separators are removed and style numbers masked, some line
          still differs (a label shown or hidden, an ellipsis gone); counted and named separately
  added   the head has MORE separators than the counter-reference without a `#,0...%` pattern: not this class
"""
import re

SEP = re.compile(r'(?<=\d),(?=\d{3}(?!\d))')
STYLE_NUM = re.compile(r'-?\d+(?:\.\d+)?')
STYLE = re.compile(r'style="[^"]*"')


def strip_sep(dom):
    return SEP.sub('', dom)


def mask_styles(dom):
    return STYLE.sub(lambda m: STYLE_NUM.sub('#', m.group(0)), dom)


def separators(dom):
    return len(SEP.findall(dom))


def verdict(head_dom, ref_dom, pct_grouping_pattern=False):
    """'same', 'text', 'layout', 'fit' or 'added' (see module docstring)."""
    if head_dom == ref_dom:
        return 'same'
    if separators(head_dom) > separators(ref_dom) and not pct_grouping_pattern:
        return 'added'
    a, b = strip_sep(head_dom), strip_sep(ref_dom)
    if a == b:
        return 'text'
    if mask_styles(a) == mask_styles(b):
        return 'layout'
    return 'fit'


# tests/normalize.js rounds every decimal literal inside attribute values (so aria-label "2,024.0" serialises as
# "2,24": the regex reads "024.0" as a decimal). Text nodes are not touched. The proof restores the raw values of the
# text-bearing attributes before comparing, so a separator is judged on the text the visual really wrote.
TEXT_ATTRS_JS = """() => { const host = document.getElementById('host'); if (!host) return [];
  const els = [host, ...host.querySelectorAll('*')]; const out = [];
  for (const e of els) for (const n of ['aria-label', 'title']) if (e.hasAttribute(n)) out.push([n, e.getAttribute(n)]);
  return out; }"""
TEXT_ATTR = re.compile(r'\b(aria-label|title)="([^"]*)"')


def with_raw_text_attrs(dom, raw):
    """Put the raw aria-label / title values (TEXT_ATTRS_JS, document order) back into a pbcSerialize DOM."""
    found = TEXT_ATTR.findall(dom)
    if [n for n, _ in found] != [n for n, _ in raw]:
        raise ValueError(f'text attributes do not line up: {len(found)} serialised, {len(raw)} raw')
    it = iter(raw)
    return TEXT_ATTR.sub(lambda m: f'{m.group(1)}="{next(it)[1]}"', dom)


def first_difference(head_dom, ref_dom):
    """The first line that still differs after separators are removed and style numbers masked (for the report)."""
    a = mask_styles(strip_sep(head_dom)).splitlines()
    b = mask_styles(strip_sep(ref_dom)).splitlines()
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return f'line {i}: head {x.strip()[:90]!r} | counter-reference {y.strip()[:90]!r}'
    return f'line count head {len(a)} counter-reference {len(b)}'
