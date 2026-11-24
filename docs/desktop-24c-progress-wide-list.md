# Progress Bar Card 24c wide List

The published 1.0.0.16 source reference is `685abea`. The Desktop run compared the same
authored card at 760×400 against Dev `a64f232`; the latter reserves vertical space for
a fixed axis, limiting the initial view to four rows. The published card shows nearly
six and places the axis after the rows, accessible by scrolling. The old L5 harness
called four rows certified without using that source as its comparison.

Overflowing, full-column Lists at 640 px or wider and 370 px or taller now render
the native rows and axis in a single in-flow scroller, with the card background,
border and accent stationary. The 640 px threshold limits the parity shape to the
spacious desktop layout rather than changing the 320 px fit rules; Grid, narrow
and short List layouts retain their existing fit. A short list that already fits
doesn't get a scrollbar or altered DOM. Scroll overflow remains inside the card.

`kg` is not a missing bound unit in the 24c comparison. `685abea` used a text input
default `kg` for every unconfigured card. Owner decision recorded in `2f53e67` on
2026-11-19 removed that inference, while an explicit Value Unit or model-format
literal is respected. This patch does not revert the blank default; if the sample
represents kilograms, author `kg` there rather than globally.

Roll back by discarding this isolated branch. No production package, report or
certification branch changes. Host-harness outcomes require independent confirmation
with the candidate imported into a copied Power BI Desktop fixture.
