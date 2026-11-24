# Changelog

## Unreleased

- List layout, switch point moved up (owner 2026-11-24): below 370 px high an overflowing List keeps the compact rows until the full rows show as many, so a 320-wide List now switches to the full rows with headers and axis at 360 -> 380 px high (was 300 -> 320); 760x400 draws exactly as before (4 rows, headers, axis).
- Forced Dark / Light text (owner rule 2026-11-23): a title, category, values or label colour you set is kept where it reads (4.5:1 on the row or card it sits on) and otherwise drawn in the mode's ink, so navy text no longer disappears on Dark and near-white text on Light; Automatic and per-row fx colours are unchanged.
- Grid layout, small cards: when the tiles do not all fit, they switch to a denser tile (tighter padding, percentage and actual / target on one line) whenever that shows more whole rows, and share the height so no large empty band is left below the last row (owner Desktop report 2026-11-23).
- List layout, short cards: a list showing fewer than 4 whole rows now hides the "% of target" axis and the column headers and shows up to 4 denser rows that share the height; the headers, then the axis, come back only where they fit without showing fewer rows, so making the card taller never shows fewer rows. The axis scale stays in each row's tooltip and accessible name. A list already showing 4 or more rows is unchanged (owner Desktop report 2026-11-23).
- List layout, short cards: a denser row is 3.6 px shorter (1.2 line spacing, 3 px top and bottom), so a 320x200 List shows 4 rows in Power BI Desktop's Segoe UI, where it showed 3 (owner Desktop report e920983).
- List layout, short cards: the denser rows keep their own height as the card grows instead of spreading apart to fill it; the extra height shows more rows, the next one cut by the card's edge as the cue to scroll (owner Desktop report e920983).
