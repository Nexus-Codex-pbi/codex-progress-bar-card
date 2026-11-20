"use strict";

import powerbi from "powerbi-visuals-api";

// Review 3 finding 4: Power BI can hand this visual an author colour as a CSS name ("Green"), an rgb()/hsl()
// function or a short hex, while every derivation downstream (gradient stops, LED over-target tint, contrast tests,
// "is default" comparisons) reads #rrggbb. Each author colour is resolved to #rrggbb ONCE, here, at the entry point
// of update(), so a name and its hex draw the same card. A colour already in #rrggbb form is returned untouched (the
// same string, so saved reports draw exactly as before). A translucent colour (rgba / 8-digit hex with alpha under
// ff) and anything the browser does not parse are passed through as given.

const cache = new Map<string, string>();
let probe: CanvasRenderingContext2D | null | undefined;
const HEX6 = /^#[0-9a-fA-F]{6}$/;

export function resolveColour(input: string): string {
    if (HEX6.test(input)) return input;
    const hit = cache.get(input);
    if (hit !== undefined) return hit;
    let out = input;
    const s = input.trim();
    const hex = /^#([0-9a-f]{3,4}|[0-9a-f]{8})$/i.exec(s);
    if (hex) {
        const h = hex[1].length <= 4 ? hex[1].split("").map((c) => c + c).join("") : hex[1];
        if (h.length === 6 || h.slice(6, 8).toLowerCase() === "ff") out = `#${h.slice(0, 6).toLowerCase()}`;
    } else if (s) {
        if (probe === undefined) probe = document.createElement("canvas").getContext("2d");
        if (probe) {
            // two different sentinels: an unparsable value leaves each in place, so the reads disagree
            probe.fillStyle = "#000001";
            probe.fillStyle = s;
            const a = String(probe.fillStyle);
            probe.fillStyle = "#000002";
            probe.fillStyle = s;
            const b = String(probe.fillStyle);
            if (a === b && HEX6.test(a)) out = a.toLowerCase();
        }
    }
    cache.set(input, out);
    return out;
}

function resolveObjects(objects: powerbi.DataViewObjects | undefined): powerbi.DataViewObjects | undefined {
    if (!objects) return objects;
    let changed = false;
    const out: powerbi.DataViewObjects = {};
    for (const name of Object.keys(objects)) {
        const card = objects[name];
        if (!card || typeof card !== "object") { out[name] = card; continue; }
        let cardOut: powerbi.DataViewObject | null = null;
        for (const prop of Object.keys(card)) {
            const v = card[prop] as powerbi.Fill | undefined;
            const color = v && typeof v === "object" && v.solid && typeof v.solid.color === "string" ? v.solid.color : null;
            if (color === null) continue;
            const resolved = resolveColour(color);
            if (resolved === color) continue;
            cardOut = cardOut || { ...card };
            cardOut[prop] = { ...v, solid: { ...v.solid, color: resolved } } as powerbi.DataViewPropertyValue;
        }
        out[name] = cardOut || card;
        if (cardOut) changed = true;
    }
    return changed ? out : objects;
}

/** The update options with every author colour (card objects and each category's per-row objects) in #rrggbb form.
 *  Options holding none to resolve are returned as the same object. */
export function withResolvedColours(options: powerbi.extensibility.visual.VisualUpdateOptions): powerbi.extensibility.visual.VisualUpdateOptions {
    const dv = options?.dataViews?.[0];
    if (!dv) return options;
    const objs = resolveObjects(dv.metadata?.objects);
    const cats = dv.categorical?.categories;
    let catsOut = cats;
    if (cats) {
        const mapped = cats.map((c) => {
            if (!c.objects) return c;
            const o = c.objects.map(resolveObjects);
            return o.some((x, i) => x !== c.objects[i]) ? { ...c, objects: o } : c;
        });
        if (mapped.some((c, i) => c !== cats[i])) catsOut = mapped;
    }
    if (objs === dv.metadata?.objects && catsOut === cats) return options;
    const dv2: powerbi.DataView = {
        ...dv,
        metadata: { ...dv.metadata, objects: objs },
        categorical: catsOut === cats ? dv.categorical : { ...dv.categorical, categories: catsOut },
    };
    return { ...options, dataViews: [dv2, ...options.dataViews.slice(1)] };
}
