# Changelog

## Unreleased

- Grid layout, small cards: when the tiles do not all fit, they switch to a denser tile (tighter padding, percentage and actual / target on one line) whenever that shows more whole rows, and share the height so no large empty band is left below the last row (owner Desktop report 2026-11-23).
- List layout, short cards: a list showing fewer than 3 whole rows now hides the "% of target" axis first, then the column headers, then uses denser rows, before showing fewer rows; the axis scale stays in each row's tooltip and accessible name. A list already showing 3 or more rows is unchanged (owner Desktop report 2026-11-23).
