/*
 * Mark and chrome contrast with the fill off (suite roll 261116-fxb; holdMarkContrast mirrors pbiKpiWall
 * src/markContrast.ts on feat/tile-grid-map). Repo-local: src/shared is not edited.
 *
 * With Background > Show Background off the card paints nothing, so a default mark (bar fill, lit LED block,
 * target tick, corner brackets) and default chrome (track, unlit blocks, gridlines, grid panel edge) sit on the
 * bare page, whatever colour the page is. WCAG 1.4.11 asks 3:1 of a graphical object; the suite's chrome rule
 * asks 1.3:1 (a track has to be visible, not readable). A DEFAULT colour is moved until it clears the floor;
 * a user-set or conditional-formatting colour never comes here (callers paint those verbatim), and nothing
 * calls this with the fill on.
 */
import { contrastRatio } from "./shared/colorHelpers";
import { mix } from "./shared/designTokens";

/** The floors and targets: each target leaves a margin above its floor so a value rounded on the way to the
 *  screen still clears it. */
export const MARK_MIN = 3;
const MARK_TARGET = 3.05;
export const CHROME_MIN = 1.3;
const CHROME_TARGET = 1.35;

const HEX6 = /^#[0-9a-f]{6}$/i;

function toHsl(hex: string): [number, number, number] {
    const n = parseInt(hex.slice(1), 16);
    const r = ((n >> 16) & 255) / 255, g = ((n >> 8) & 255) / 255, b = (n & 255) / 255;
    const max = Math.max(r, g, b), min = Math.min(r, g, b);
    const l = (max + min) / 2;
    if (max === min) return [0, 0, l];
    const d = max - min;
    const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
    const h = max === r ? (g - b) / d + (g < b ? 6 : 0) : max === g ? (b - r) / d + 2 : (r - g) / d + 4;
    return [h / 6, s, l];
}

function fromHsl(h: number, s: number, l: number): string {
    const f = (p: number, q: number, t: number): number => {
        if (t < 0) t += 1;
        if (t > 1) t -= 1;
        if (t < 1 / 6) return p + (q - p) * 6 * t;
        if (t < 1 / 2) return q;
        if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
        return p;
    };
    let r = l, g = l, b = l;
    if (s > 0) {
        const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
        const p = 2 * l - q;
        r = f(p, q, h + 1 / 3); g = f(p, q, h); b = f(p, q, h - 1 / 3);
    }
    return "#" + [r, g, b].map(v => Math.round(Math.max(0, Math.min(1, v)) * 255).toString(16).padStart(2, "0")).join("");
}

const worst = (hex: string, behind: string[]): number => Math.min(...behind.map(b => contrastRatio(hex, b)));

/** `hex` (a #rrggbb mark colour) unchanged when it already reaches 3:1 against every colour in `behind`;
 *  otherwise the same hue and saturation at the nearest HSL lightness that reaches the target against all of
 *  them. If no lightness can (backdrops that disagree), the best-contrasting one is returned. */
export function holdMarkContrast(hex: string, behind: string[]): string {
    if (!HEX6.test(hex) || behind.length === 0) return hex;
    const plain = behind.filter(b => HEX6.test(b));
    if (plain.length === 0 || worst(hex, plain) >= MARK_MIN) return hex;
    const [h, s, l] = toHsl(hex);
    let best = hex, bestRatio = worst(hex, plain);
    for (let step = 0.01; step <= 1.0001; step += 0.01) {
        for (const dl of [-step, step]) {
            const nl = l + dl;
            if (nl < 0 || nl > 1) continue;
            const c = fromHsl(h, s, nl);
            const r = worst(c, plain);
            if (r >= MARK_TARGET) return c;
            if (r > bestRatio) { best = c; bestRatio = r; }
        }
    }
    return best;
}

/** A default chrome colour as SEEN (opaque #rrggbb) unchanged when it separates from `surfaceHex` by >= 1.3:1;
 *  otherwise mixed toward black or white, whichever reaches 1.35:1 with the smaller change. */
export function holdChromeContrast(seenHex: string, surfaceHex: string): string {
    if (!HEX6.test(seenHex) || !HEX6.test(surfaceHex)) return seenHex;
    if (contrastRatio(seenHex, surfaceHex) >= CHROME_MIN) return seenHex;
    for (let step = 1; step <= 40; step++) {
        for (const ink of ["#000000", "#ffffff"]) {
            const c = mix(seenHex, ink, step / 40);
            if (contrastRatio(c, surfaceHex) >= CHROME_TARGET) return c;
        }
    }
    return contrastRatio("#000000", surfaceHex) >= contrastRatio("#ffffff", surfaceHex) ? "#000000" : "#ffffff";
}

/** The opaque colour a viewer sees for `css` (#rrggbb or rgba(r,g,b,a)) painted at `opacity` over `surfaceHex`.
 *  Anything else (a colour name, a gradient) returns null: callers leave such a colour alone. */
export function seenOver(css: string, surfaceHex: string, opacity = 1): string | null {
    if (!HEX6.test(surfaceHex)) return null;
    let hex: string, alpha = 1;
    const m = /^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*([\d.]+)\s*)?\)$/i.exec(css || "");
    if (m) {
        hex = "#" + [m[1], m[2], m[3]].map(v => Math.min(255, Number(v)).toString(16).padStart(2, "0")).join("");
        alpha = m[4] === undefined ? 1 : Number(m[4]);
    } else if (HEX6.test(css || "")) {
        hex = css;
    } else {
        return null;
    }
    return mix(surfaceHex, hex, Math.max(0, Math.min(1, alpha * opacity)));
}
