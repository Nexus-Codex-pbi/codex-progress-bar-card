"use strict";

// Content padding (format pane card "Content padding", object `contentPadding`).
// Pure helpers: no DOM. The padding is applied as the INNER padding of the card's
// content container (.progress-bar-card-container), never on options.element, so the
// root stays edge-to-edge (cert 1180.2.5) and a right-click in a padding strip lands
// on the container and bubbles to the visual's existing contextmenu listener.

export interface Insets {
    top: number;
    right: number;
    bottom: number;
    left: number;
}

/** Today's spacing on every mode and size: style/visual.less
 *  `.progress-bar-card-container { padding: 8px 12px }` (measured on main 685abea: 8/12/8/12
 *  in list, grid and empty state, narrow and wide). These are
 *  the pane defaults, so a report without the object renders exactly as before. */
export const PADDING_DEFAULTS: Readonly<Insets> = { top: 8, right: 12, bottom: 8, left: 12 };

/** Pane validator range (px). */
export const PADDING_MIN = 0;
export const PADDING_MAX = 64;

/** The smallest content box padding may squeeze the content to: an 80 px track (the
 *  visual's MIN_TRACK_WIDTH) plus the 20 px inner padding its empty-state panel
 *  keep each side (120 px), and those panels' 20 px top and bottom around one 18 px line
 *  of 12 px text (58 px, rounded up to 60). */
export const MIN_CONTENT = { width: 120, height: 60 } as const;

/** A persisted side as a whole pixel count in 0..64. A missing or non-numeric value
 *  (undefined, null, text, NaN) means "not set": today's default for that side.
 *  Numbers are rounded, then held to the range (negative -> 0, > 64 or +Infinity -> 64). */
export function clampPadding(value: unknown, fallback: number): number {
    if (typeof value !== "number" || Number.isNaN(value)) return fallback;
    const n = Math.round(value);
    return Math.min(PADDING_MAX, Math.max(PADDING_MIN, n)) + 0; // + 0 folds -0 to 0
}

/** One axis of the starvation rule. `a`/`b` are the requested sides, `room` the container's
 *  inner size on that axis, `today` the default total for the axis. Padding at or under
 *  today's total is never touched (so defaults reproduce today's layout at every size).
 *  Above it, when the content would get less than min(minContent, today's content size),
 *  both sides shrink by one factor until it does not (never below today's total); in whole
 *  pixels, the first side rounds down and the second takes the remainder. */
export function yieldAxis(a: number, b: number, room: number, today: number, minContent: number): [number, number] {
    const total = a + b;
    if (total <= today) return [a, b];
    const space = Math.max(0, Number.isFinite(room) ? room : 0);
    const floor = Math.min(minContent, Math.max(0, space - today));
    // Never below today's total: a request above the default can only yield back to it
    // (on a card narrower than today's padding, content is as starved as it is today).
    const allowed = Math.max(today, space - floor);
    if (total <= allowed) return [a, b];
    // Whole pixels: the first side (left/top) rounds down and the second takes the rest,
    // so the axis total is exactly the allowed total (two floors could fall under it).
    const whole = Math.floor(allowed);
    const first = Math.floor(a * whole / total);
    return [first, Math.min(b, whole - first)];
}

/** Requested insets -> the insets actually applied for a container of inner size
 *  width x height. */
export function yieldPadding(requested: Insets, width: number, height: number): Insets {
    const [left, right] = yieldAxis(requested.left, requested.right, width,
        PADDING_DEFAULTS.left + PADDING_DEFAULTS.right, MIN_CONTENT.width);
    const [top, bottom] = yieldAxis(requested.top, requested.bottom, height,
        PADDING_DEFAULTS.top + PADDING_DEFAULTS.bottom, MIN_CONTENT.height);
    return { top, right, bottom, left };
}

export function isDefaultPadding(p: Insets): boolean {
    return p.top === PADDING_DEFAULTS.top && p.right === PADDING_DEFAULTS.right
        && p.bottom === PADDING_DEFAULTS.bottom && p.left === PADDING_DEFAULTS.left;
}
