"use strict";

import powerbi from "powerbi-visuals-api";
import { limitRows } from "./rowLimit";
import { FormattingSettingsService } from "powerbi-visuals-utils-formattingmodel";
import "./../style/visual.less";

import VisualConstructorOptions = powerbi.extensibility.visual.VisualConstructorOptions;
import VisualUpdateOptions = powerbi.extensibility.visual.VisualUpdateOptions;
import IVisual = powerbi.extensibility.visual.IVisual;
import IVisualEventService = powerbi.extensibility.IVisualEventService;
import ILocalizationManager = powerbi.extensibility.ILocalizationManager;
import ISelectionManager = powerbi.extensibility.ISelectionManager;
import ISelectionId = powerbi.visuals.ISelectionId;
import ITooltipService = powerbi.extensibility.ITooltipService;
import VisualTooltipDataItem = powerbi.extensibility.VisualTooltipDataItem;
import ISandboxExtendedColorPalette = powerbi.extensibility.ISandboxExtendedColorPalette;
import IVisualHost = powerbi.extensibility.visual.IVisualHost;
import DataView = powerbi.DataView;

import { dataViewWildcard } from "powerbi-visuals-utils-dataviewutils";
import { ColorHelper } from "powerbi-visuals-utils-colorutils";

import { VisualFormattingSettingsModel, alignSelfFor, textAlignFor } from "./settings";
import { toRgba, compositeOver, surfaceTone, contrastInk, contrastRatio, mutedInk } from "./shared/colorHelpers";
import { clamp, safeNumber, CODEX_TOKENS } from "./utils";

// v3 appearance engine (frozen, Plan 15) — the KPI-family v2 look.
// `band()` itself is deliberately NOT imported: this visual judges a row with
// zoneBand() below, which honours the exposed thresholds and the Goal/Limit
// meaning (NEXUS cycle-10 §1). The Band type and the shared colour tokens are
// unchanged.
import { Band, Theme, bandColor, targetToken } from "./shared/bandEngine";
import { surfaceTokens, mix, accentBarGradient, TABULAR_NUMS } from "./shared/designTokens";
import { applyBorder } from "./shared/borderSettings";
import { makeCornerBrackets, CardSignatureHandle } from "./shared/cardSignature";
import { applyCardSignature } from "./shared/cardSignatureSettings";
import { resolveCodexTheme, backgroundColorIsUnset, neonColorFor, neonShadow, forcedInk, forcedChrome, isFxResolved, ResolvedCodexTheme, flareHexFor } from "./shared/codexThemeSettings";
import { settle } from "./shared/motion";
import { applyHighContrast, statusGlyph } from "./shared/highContrast";
import { LicenseGate } from "./shared/licensing";
import { formatModelNumber } from "./shared/numberFormat";
import { Insets, PADDING_DEFAULTS, clampPadding, isDefaultPadding, yieldPadding } from "./padding";
import { holdMarkContrast, holdChromeContrast, seenOver } from "./markContrast";
import { withResolvedColours } from "./colourInput";

/** Parsed row data for a single progress bar */
interface BarRow {
    category: string;
    currentValue: number;
    maxValue: number;
    currentFormat: string | undefined;
    maxFormat: string | undefined;
    label: string | null;
    sortOrder: number | null;
    selectionId: ISelectionId | null;
    /** The per-instance object overrides (fx / "set for this row" swatches)
     *  belonging to THIS category, captured at parse time from
     *  `categories.objects[i]`. Carried on the row so a later sort or a
     *  skipped row can never re-key a conditional colour by display
     *  position (NEXUS cycle-10 §2). */
    objects: powerbi.DataViewObjects | undefined;
}

// v2 board look (Codex Progress Bar Card v2.dc.html): the track scale runs
// to 120% so the shared violet target token sits IN-track (never at the
// edge), and value past target physically crosses it, brightening as it
// goes. TICK_PCT is the fixed left-offset (as a % of track width) at which
// "100% of target" sits — the SAME position on every row, because each
// row's own value is normalised against its OWN target.
const SCALE = 120;
const TICK_PCT = (100 / SCALE) * 100; // 83.33%
// The widest ratio the 96px value column can show as an exact number. Past
// it the label reads as a BOUND (">999%"), never as an exact figure the data
// never had — see the pctText derivation in renderRow (NEXUS cycle-10 §4).
const PCT_DISPLAY_LIMIT = 999;
const QUANTISED_BLOCKS = 24;
const MIN_TRACK_WIDTH = 80;
/** Desktop fix rounds 1-2: a list showing fewer whole lines than this sheds its chrome and densifies rows, showing at
 *  most this many (round 2: 4, so the count never falls where the full list shows 3; 760x400 shows 4, unchanged). */
const SHORT_ROWS = 4;
/** Desktop round 8 (owner 2026-11-24, "move the switch point up"): the card height (px) from which an overflowing
 *  List shows its full rows with the headers and the axis; below it the compact list stays unless the full rows show as
 *  many whole rows. Between the 360 and 380 px steps, so the owner's 320-wide List switches at 360 -> 380 (was
 *  300 -> 320). */
const LIST_FULL_MIN_H = 370;
/** A full-width List has room to keep the authored columns and full 7-tick axis in document flow.
 *  Keep this separate from the narrow-height switch: a 320-wide List still uses the compact/fit path. */
const LIST_WIDE_MIN_W = 640;

/** Review 2 finding 2: does the model's formatted text already print the saved unit? The unit is trimmed and matched
 *  case-sensitively at either end of the number (a sign or accounting parentheses set aside). A unit made only of
 *  digits and separators never matches (it would match the number itself). */
/** The list axis's tick step for a track width (0..SCALE). */
function axisStep(trackWidth: number): number {
    return trackWidth < 180 ? (trackWidth < 60 ? SCALE : 60) : 20;
}

/** Review 3 finding 3: only a whole token counts. The unit must stand at either end of the number and be bounded
 *  on its inner side by a space or a digit (or be the whole text), so a saved "g" is not swallowed by a model "kg". */
function modelPrintsUnit(formatted: string, unit: string): boolean {
    const u = unit.trim();
    if (!u || /^[\d.,\s]+$/.test(u)) return false;
    const body = formatted.trim().replace(/^[-(]+/, "").replace(/\)+$/, "").trim();
    const bound = (ch: string | undefined): boolean => ch === undefined || /[\s\d]/.test(ch);
    return (body.endsWith(u) && bound(body[body.length - u.length - 1]))
        || (body.startsWith(u) && bound(body[u.length]));
}

// Luminance-based theme pick now comes from the shared surfaceTone() helper
// (src/shared/colorHelpers.ts) — same Rec.601 weights and same 0.55
// threshold this file used locally, so opaque surfaces resolve identically.
// The local themeFor() is gone because its `visible=false -> dark` branch
// was the class-1 defect in miniature: it judged ink from a surface the
// viewer never sees (NEXUS cycle-10 §6).

export class Visual implements IVisual {
    private target: HTMLElement;
    private container: HTMLDivElement;
    private formattingSettings = new VisualFormattingSettingsModel();
    private formattingSettingsService: FormattingSettingsService;
    private host: IVisualHost;
    private events: IVisualEventService;
    private localizationManager: ILocalizationManager;
    /** Content padding applied this render (after clamping and the starvation rule). */
    private pad: Insets = { ...PADDING_DEFAULTS };
    private selectionManager: ISelectionManager;
    private tooltipService: ITooltipService;
    private isHighContrast: boolean = false;
    private colorPalette: ISandboxExtendedColorPalette;

    // State for the Fixed Colour fx wiring (TRANS-04) — per-row selectionIds
    // AND the per-instance object overrides are both carried on BarRow
    // (BarRow.objects, captured in parseData while the raw category index
    // is still valid), so nothing here keys off a display position.
    private fixedColorHelper: ColorHelper | null = null;
    // fx (TEXT-02) state — Values/percentage label colour
    private valuesColorHelper: ColorHelper | null = null;
    private layoutMode: string = "list";
    private themeBaseHex: string = "#ffffff";
    // ─── Nexus Codex Theme (#819) ──────────────────────────────────────
    // ONE resolved object per update(), resolved in update() beside the
    // theme pick and read by renderTitle/renderRow/renderEmptyState — the
    // card is never resolved twice, and every renderer sees the same
    // surface/glow budget.
    private codex: ResolvedCodexTheme | null = null;
    private allRows: BarRow[] = [];
    private wildcardInkCache = new Map<string, string>();
    /** Show Background (suite roll 261116-fxb). Off (and not high contrast): no fill and no Codex surface; inks and
     *  chrome resolve as Automatic against the host page (`codex` above is then that Automatic resolution), and
     *  `markTheme` keeps the forced mode's token set for the target tick. On: markTheme === the ink theme. */
    private fillOff = false;
    /** Review 3 item D: default bar and LED colours are held at >= 3:1 against the track and surface painted, with
     *  Show Background off (as before) and wherever the card paints its Background (transparency under 100). */
    private barGuard = false;
    private markTheme: Theme = "light";
    private compactRows = false;
    private valuesWidth = 96;
    private trackWidth = 0;
    private fitScaled = false;
    private fitLabelled = false;
    /** Desktop round 2: the LED strips drawn this frame (fitLedStrips), whether the fit shed the list's axis
     *  (its scale then rides on every row's accessible name and tooltip) and whether both value roles are bound. */
    private ledStrips: HTMLElement[] = [];
    private axisShed = false;
    private rolesBound = false;
    /** Review 2 finding 4: which value role is bound, kept apart so the setup message names only the missing one. */
    private currentBound = false;
    private maxBound = false;

    private get gridTemplate(): string {
        return this.compactRows ? "minmax(0, 1fr)" : `90px minmax(0, 1fr) ${this.valuesWidth}px`;
    }

    // v3 card signature — one corner-bracket pair for the whole card
    // (the board tints it with the brand cyan accent, not a per-row band —
    // §4/§2: the target token and the accent token are distinct signals).
    private cornerSignature: CardSignatureHandle | null = null;

    // v3 motion — only re-settles a row's value text when it changes,
    // tracked per category so a full-rebuild render (this.container is
    // cleared and rebuilt every update()) doesn't replay every row.
    private lastPctByCategory: Map<string, string> = new Map();

    private licenseGate: LicenseGate;

    private lastUpdateOptions: VisualUpdateOptions | null = null;
    private destroyed = false;
    /** Fix round 5 P5: true while settleAccent draws a frame a second time. */
    private accentPass = false;
    private rowListeners: Array<() => void> = [];
    private readonly onContextMenu = (e: MouseEvent): void => {
        this.selectionManager.showContextMenu({}, { x: e.clientX, y: e.clientY });
        e.preventDefault();
    };
    // Fix round 5 P6 (owner 2026-11-21: "follow same actions as power bi visuals do"): selection as Microsoft's own
    // sample bar chart draws it (github.com/microsoft/PowerBI-visuals-sampleBarChart, src/barChart.ts): a click on
    // empty space clears the selection; while one exists the selected rows are drawn at opacity 1 and the others
    // at 0.4 (BarChart.Config solidOpacity / transparentOpacity), here raised where a row's text would read under
    // 3:1. Each row's identity, text inks and surface, kept for the frame.
    private rowSelection: Array<{ el: HTMLElement; id: ISelectionId | null; inks: string[]; surface: string }> = [];
    private selectionShown = false;
    private readonly onEmptyClick = (e: MouseEvent): void => {
        if (e.button !== 0) return;
        void this.selectionManager.clear();
        this.applySelection([]);
    };


    constructor(options: VisualConstructorOptions) {

        // NO FREE TIER — an unlicensed user gets the whole visual blocked.

        // The check is async, so re-run the last update once it resolves.

        this.licenseGate = new LicenseGate(options.host, () => {

            if (this.lastUpdateOptions) this.update(this.lastUpdateOptions);

        }, "progress-bar-card");
        this.target = options.element;
        this.host = options.host;
        this.events = options.host.eventService;
        this.localizationManager = options.host.createLocalizationManager();
        // The localisation manager resolves pane displayNameKeys (Content padding card);
        // cards without a key keep their literal displayName exactly as before.
        this.formattingSettingsService = new FormattingSettingsService(this.localizationManager);
        this.selectionManager = options.host.createSelectionManager();
        this.tooltipService = options.host.tooltipService;
        this.colorPalette = options.host.colorPalette as ISandboxExtendedColorPalette;

        // Context menu on right-click
        this.target.addEventListener("contextmenu", this.onContextMenu);
        // a left click anywhere a row does not take it (rows stop it) clears the selection, as Power BI's visuals do
        this.target.addEventListener("click", this.onEmptyClick);
        // a selection the host restores (a bookmark, another visual) redraws the dimming
        this.selectionManager.registerOnSelectCallback(() => this.applySelection());

        // Create scrollable container
        this.container = document.createElement("div");
        this.container.className = "progress-bar-card-container";
        this.container.style.position = "relative";
        this.target.appendChild(this.container);

        // Corner-bracket card signature — accent-tinted (not band-tinted;
        // the accent cyan is the card's own identity, distinct from any
        // row's status band), appended last so it paints above everything.
        this.cornerSignature = makeCornerBrackets(this.container, "#00d9ff", {
            variant: "cornerBracket",
            mirror: true,
        });
    }

    public update(options: VisualUpdateOptions): void {
        if (this.destroyed) return;
        this.events.renderingStarted(options);
        // review 3 finding 4: every author colour in #rrggbb form before anything derives from it
        options = withResolvedColours(options);
        this.lastUpdateOptions = options;

        if (this.licenseGate.blockedThisFrame(options.dataViews)) {
            this.target.style.display = "none";
            this.events.renderingFinished(options);
            return;
        }
        this.target.style.display = "";
        try {
            // Refresh high contrast state
            this.isHighContrast = !!this.colorPalette.isHighContrast;

            this.formattingSettings = this.formattingSettingsService.populateFormattingSettingsModel(
                VisualFormattingSettingsModel,
                options.dataViews?.[0]
            );

            // ─── Dedicated background layer (D-05) ─────────────────────
            // Suite-wide shared Background card (Colour + Transparency,
            // sourced from _shared/formatting/), painted on `this.container`
            // — the outer card-list render root appended directly to
            // options.element — never on the existing per-row
            // `rowEl.style.backgroundColor` (barSettings.rowBackground) or
            // per-bar `track`/`fill` colours (T-06-01: no bleed between the
            // container layer and per-row/per-bar colour layers). Applied
            // unconditionally (before the empty-state early return) so an
            // empty-state render also honours it. Its transparency default
            // is overridden to 100 in settings.ts specifically so an OLD
            // saved report (this property never previously existed) renders
            // alpha 0 — pixel-identical to "nothing painted" (D-06) — while
            // still exposing a real, working Colour + Transparency control.
            // Preserves the existing isHighContrast short-circuit: never
            // applies the new colour/transparency when high contrast is on.
            const background = this.formattingSettings.background;
            const bgHex = background.backgroundColor.value?.value ?? "#ffffff";
            const bgTransparencyPct = background.transparency.value ?? 100;
            // Show Background off (suite roll 261116-fxb): no fill at all, high contrast excepted (unchanged).
            const fillOff = this.formattingSettings.background.fillOff() && !this.isHighContrast;
            this.fillOff = fillOff;
            this.container.style.backgroundColor = this.isHighContrast
                ? this.colorPalette.background.value
                : fillOff ? "transparent" : toRgba(bgHex, bgTransparencyPct);
            this.container.style.setProperty("--pbc-scrollbar", this.isHighContrast ? this.colorPalette.foreground.value : "#cccccc");
            // Visual's own Border card (suite kit).
            applyBorder(this.container, this.formattingSettings.visualBorder, {
                hcActive: this.isHighContrast,
                hcColor: this.colorPalette?.foreground?.value,
                palette: this.host.colorPalette,
                metadataObjects: options.dataViews?.[0]?.metadata?.objects,
            });

            // Theme pick for the v3 token set — judged on the surface a
            // viewer ACTUALLY SEES (NEXUS cycle-10 §6, class 1). The
            // container paints bgHex at bgTransparencyPct; whatever shows
            // through it is the report/theme background the host reports.
            // Composite the two FIRST, then pick the tone: a user-set black
            // background at 100% transparency paints nothing, so it must not
            // drag the ink light (the old ladder trusted a USER-SET hex even
            // at full transparency and chose near-white ink over a white
            // report), and an untouched default still falls through to the
            // palette background exactly as before.
            const paletteBg = this.colorPalette?.background?.value || "#ffffff";
            // Fill off: the viewer sees the host page, so Automatic resolves against it (fill = page, opaque),
            // never against a saved colour that is no longer painted. On: exactly the stored fill, as before.
            const autoBgHex = fillOff ? paletteBg : bgHex;
            const autoPct = fillOff ? 0 : bgTransparencyPct;
            let visibleSurfaceHex = compositeOver(autoBgHex, autoPct, paletteBg);
            const autoTheme: Theme = surfaceTone(visibleSurfaceHex);
            const hc = applyHighContrast(this.colorPalette, { fallbackColor: "#00d9ff" });

            // ─── Nexus Codex Theme (#819): a mode switch ABOVE the automatic
            // pick, inserted at the ONE place this visual derives its theme.
            // Auto returns exactly the values derived above (zero pixel
            // change); Dark/Light/Neon paint the Codex surface at the card's
            // own Surface Transparency instead of the user's Background
            // colour and force the token set. High contrast already collapsed
            // to Auto inside the resolver — no HC branch of our own here.
            // Review 3 item A (shared round 2): Automatic follows a dark report page only where the Background is
            // painted (fill on, not high contrast, transparency under 100) and no colour was saved or rule-resolved.
            const autoBgIsUnset = !fillOff && !this.isHighContrast && bgTransparencyPct < 100
                && backgroundColorIsUnset(options.dataViews?.[0]?.metadata?.objects);
            const resolved = resolveCodexTheme(this.formattingSettings.codexTheme, {
                hcActive: hc.active, autoTheme, autoBgHex, autoTransparencyPct: autoPct,
                behindHex: paletteBg, autoBgIsUnset,
            });
            // Fill off: a forced mode keeps only its neon flare and its mark tokens (markTheme); surfaces, inks,
            // chrome and every guard resolve exactly as Automatic against the page. On: the resolution itself.
            let codex: ResolvedCodexTheme = fillOff
                ? { ...resolved, mode: "auto", theme: autoTheme, bgHex: autoBgHex, transparencyPct: autoPct, surfaceHex: visibleSurfaceHex }
                : resolved;
            // Review 2 finding 6 (owner rule): a Background Colour the author set (saved, and not the default white)
            // survives a forced mode; the mode supplies the fill only when it is at default. Its transparency is the
            // author's when saved, else the mode's Surface Transparency (this visual's own default of 100 would
            // otherwise paint the chosen colour invisible). Every guard then judges against the fill painted.
            if (codex.mode !== "auto" && this.authorSet("background", "backgroundColor", bgHex, "#ffffff")) {
                const savedPct = options.dataViews?.[0]?.metadata?.objects?.background?.transparency !== undefined;
                const pct = savedPct ? bgTransparencyPct : codex.transparencyPct;
                codex = { ...codex, bgHex, transparencyPct: pct, surfaceHex: compositeOver(bgHex, pct, paletteBg) };
            }
            this.codex = codex;
            this.markTheme = resolved.theme;
            const theme: Theme = codex.theme;
            const paintedPct = codex.mode !== "auto" || codex.bgHex !== autoBgHex ? codex.transparencyPct : bgTransparencyPct;
            if (codex.mode !== "auto" || codex.bgHex !== autoBgHex) {
                visibleSurfaceHex = codex.surfaceHex;
                this.container.style.backgroundColor = toRgba(codex.bgHex, codex.transparencyPct);
            }
            this.barGuard = fillOff || (!this.isHighContrast && paintedPct < 100);
            // Every renderer judges its ink against THIS — header captions,
            // axis ticks, the axis caption, axis titles and the empty state
            // are already unconditionally adaptive off themeBaseHex, so
            // repointing it at the Codex surface is all they need.
            this.themeBaseHex = visibleSurfaceHex;

            // The previous frame's rows go before the accent is styled (fix round 5 P1): it reads the card's
            // inner size, and with thousands of rows still attached that read laid them all out again at the new
            // size of a resize. The card keeps the previous frame's fit until resetFit below, so the size read is
            // the one it read before; the accent elements are attached for the read and appended last again below.
            this.releaseRowListeners();
            this.rowSelection = [];
            this.selectionShown = false;
            while (this.container.firstChild) this.container.removeChild(this.container.firstChild);
            this.cornerSignature?.elements.forEach((el) => this.container.appendChild(el));

            // Corner-bracket re-tint each update (created once in the constructor).
            // The signature is an ACCENT: under Neon it takes the flare colour
            // (scope "flare") and the card's glow budget.
            const signatureParams = {
                autoHex: this.offMark(neonColorFor("#00d9ff", codex), [paletteBg]),
                // F3 colour audit: a Custom Color the author set (Auto Color off) is painted as set under Neon
                // too; the flare replaces only the visual's own auto colour
                flareHex: this.formattingSettings.cardSignature.autoColor.value
                    ? this.offFlare(flareHexFor(codex), paletteBg) : undefined,
                hcActive: hc.active,
                hcColor: hc.color,
                mirror: true,
                glowMix: hc.active ? 0 : codex.neon ? codex.glow : (theme === "dark" ? 55 : 0),
                muted: false,
            };
            applyCardSignature(this.cornerSignature, this.formattingSettings.cardSignature, signatureParams);

            while (this.container.firstChild) this.container.removeChild(this.container.firstChild);
            this.ledStrips = [];
            this.axisShed = false;
            this.rolesBound = false;
            this.currentBound = this.maxBound = false;
            this.resetFit();
            this.applyContentPadding();
            // NOTE: the corner-bracket elements are re-appended at the very
            // end of this method (after title/rows/axis/axis-titles-wrap),
            // never here — makeCornerBrackets' own contract is "append
            // last so it paints above everything" (cardSignature.ts), and
            // clearing the container above detaches them from the DOM.

            // ─── Visual Title (iframe-internal, Policy 1180.2.5) ───────
            // Painted on the outer container layer only (T-06-01, matching
            // the Background card scope) — a plain in-flow div ahead of
            // the row list / empty state, so it appears whether or not
            // data is bound.
            this.renderTitle();

            const dataView: DataView = options.dataViews?.[0];
            if (!dataView?.categorical) {
                this.renderEmptyState(hc, false);
                this.events.renderingFinished(options);
                return;
            }

            // 1180.2.4 Many Rows (src/rowLimit.ts): only the first rows in display order are drawn.
            const limited = limitRows(this.parseData(dataView));
            const rows = limited.rows;
            this.allRows = rows;
            this.wildcardInkCache.clear();
            if (rows.length === 0) {
                // both value roles bound and still no row: the fields hold no valid values (not "add the fields")
                this.renderEmptyState(hc, this.rolesBound);
                this.events.renderingFinished(options);
                return;
            }

            // ─── Conditional formatting (fx) wiring — Fixed Colour (TRANS-04) ──
            // The zoneSettings.fixedColor ColorPicker already carried a bare
            // `instanceKind: ConstantOrRule` declaration, but with no
            // `selector`/`altConstantSelector` wired it was inert (Pitfall
            // 5). Wired here: a dataViewWildcard selector (so a rule can
            // match this property's instances/totals) + an
            // altConstantSelector bound to the first row's selectionId (the
            // "set for all" swatch edit path), resolved per-row at render
            // via ColorHelper.getColorForMeasure against each category's own
            // per-instance object overrides (BarRow.objects, bound to the
            // row's identity in parseData) — same pattern already proven on
            // pbiTimeBreakdown's Total Colour.
            const zoneSettingsFx = this.formattingSettings.zoneSettingsCard;
            zoneSettingsFx.fixedColor.selector = dataViewWildcard.createDataViewWildcardSelector(
                dataViewWildcard.DataViewWildcardMatchingOption.InstancesAndTotals
            );
            zoneSettingsFx.fixedColor.altConstantSelector = undefined; // card-level constant persistence: swatch edits apply to ALL instances + round-trip into the pane (first-instance binding persisted a row-0-only override); fx rules stay per-instance via the wildcard selector;
            this.fixedColorHelper = new ColorHelper(
                this.host.colorPalette,
                { objectName: "zoneSettings", propertyName: "fixedColor" },
                zoneSettingsFx.fixedColor.value.value
            );

            // ─── Conditional formatting (fx) wiring — Values/Percentage
            // Label Colour (TEXT-02). Same wildcard-selector +
            // altConstantSelector + ColorHelper.getColorForMeasure pattern
            // as Fixed Colour above, resolved per-row against each
            // category's own per-instance object overrides.
            const valueSettingsFx = this.formattingSettings.valueSettingsCard;
            valueSettingsFx.valuesColor.selector = dataViewWildcard.createDataViewWildcardSelector(
                dataViewWildcard.DataViewWildcardMatchingOption.InstancesAndTotals
            );
            valueSettingsFx.valuesColor.altConstantSelector = undefined; // card-level constant persistence: swatch edits apply to ALL instances + round-trip into the pane (first-instance binding persisted a row-0-only override); fx rules stay per-instance via the wildcard selector;
            this.valuesColorHelper = new ColorHelper(
                this.host.colorPalette,
                { objectName: "valueSettings", propertyName: "valuesColor" },
                valueSettingsFx.valuesColor.value.value
            );

            // ─── Review 2 finding 5: the seven other repeating colours (track, row background, category text,
            // subtitle text, the three zoned fills) are wired the same way, so a rule the pane offers lands on each
            // row's own identity (resolved per row in renderRow, rowColor) with the card-level value as fallback.
            const repeating = [
                this.formattingSettings.barSettingsCard.trackColor, this.formattingSettings.barSettingsCard.rowBackground,
                valueSettingsFx.categoryColor, valueSettingsFx.labelColor,
                zoneSettingsFx.safeColor, zoneSettingsFx.warningColor, zoneSettingsFx.dangerColor,
            ];
            for (const slice of repeating) {
                slice.selector = dataViewWildcard.createDataViewWildcardSelector(
                    dataViewWildcard.DataViewWildcardMatchingOption.InstancesAndTotals
                );
                slice.altConstantSelector = undefined;
            }

            const barSettings = this.formattingSettings.barSettingsCard;
            const layout = barSettings.layout.value?.value || "list";
            this.layoutMode = layout as string;
            const quantised = !!barSettings.quantisedMode?.value;

            // Set layout class
            this.container.className = layout === "grid"
                ? "progress-bar-card-container layout-grid"
                : "progress-bar-card-container layout-list";

            const axis = this.formattingSettings.axisSettingsCard;
            const values = this.formattingSettings.valueSettingsCard;
            const yGutter = axis.showAxisTitles.value && axis.yAxisTitle.value ? (values.fontSize.value || 12) + 8 : 0;
            const availableWidth = Math.max(0, this.container.clientWidth - (this.pad.left + this.pad.right) - yGutter);
            const userCols = barSettings.gridColumns?.value ?? 0;
            const cols = layout === "grid" ? (userCols > 0
                ? Math.min(6, Math.max(1, Math.round(userCols)))
                : Math.max(1, Math.min(6, Math.floor((availableWidth + 10) / 350)))) : 1;
            this.container.style.gridTemplateColumns = "";
            const rowWidth = Math.max(0, (availableWidth - (cols - 1) * 10) / cols - (layout === "grid" ? 22 : 0));
            const context = document.createElement("canvas").getContext("2d");
            const valueSize = values.valuesFontSize.value > 0 ? values.valuesFontSize.value : values.fontSize.value || 12;
            if (context) context.font = `${values.valuesItalic.value ? "italic " : ""}${values.valuesBold.value ? "700" : "400"} ${valueSize}px ${values.valuesFontFamily.value || "Segoe UI"}`;
            this.valuesWidth = 96;
            if (values.showValues.value && context) {
                for (const row of rows) {
                    const text = this.readingPair(row);
                    this.valuesWidth = Math.max(this.valuesWidth, Math.ceil(context.measureText(text).width) + 10);
                }
            }
            this.valuesWidth = Math.min(280, this.valuesWidth);
            // Review 3 (tightening review 2 finding 8): holding the compact list to keep seven axis labels cost the
            // header, the gridlines and whole visible rows wherever it applied, so it is withdrawn and the layout
            // switches where main switches. The tick drop at that switch is an open owner question.
            this.compactRows = rowWidth - 118 - this.valuesWidth < MIN_TRACK_WIDTH;
            this.trackWidth = this.compactRows ? rowWidth : rowWidth - 118 - this.valuesWidth;

            // ─── v2 header row (list layout only): "Segment" / "Actual /
            // target" captions above the row list, matching the board's
            // .prow.phead — the design's own "axis + titles" ask. Skipped
            // in grid layout, which has no equivalent in the design board
            // (each row is already its own mini-card there).
            let headerEl: HTMLElement | null = null;
            if (layout === "list" && !this.compactRows) {
                headerEl = this.renderHeaderRow(theme, hc.active ? hc.color : null);
                this.container.appendChild(headerEl);
            }

            // ─── Row list, with a shared position:relative wrapper so the
            // v2 vertical gridlines overlay (list layout only) can sit
            // BEHIND every row's (opaque) track. ─────────────────────────
            const rowsWrap = document.createElement("div");
            rowsWrap.className = "progress-rows";
            rowsWrap.style.position = "relative";
            rowsWrap.style.minWidth = "0";
            rowsWrap.style.flexShrink = "0";
            if (layout === "grid") {
                rowsWrap.style.display = "grid";
                rowsWrap.style.gridTemplateColumns = `repeat(${cols}, minmax(0, 1fr))`;
                rowsWrap.style.gap = "10px";
            }

            let gridlines: HTMLElement | null = null;
            if (layout === "list" && !this.compactRows) {
                gridlines = this.renderGridlines(theme);
                rowsWrap.appendChild(gridlines);
            }

            for (const row of rows) {
                rowsWrap.appendChild(this.renderRow(row, theme, hc, quantised));
            }
            // 1180.2.4 Many Rows: more rows were received than are drawn; say so after the last row (not a
            // .progress-row, so the row fitting ignores it; spans every grid column).
            if (limited.limited) {
                const count = (v: number): string => v.toLocaleString(this.host?.locale || undefined);
                const notice = document.createElement("div");
                notice.className = "progress-row-limit-notice";
                notice.style.gridColumn = "1 / -1";
                notice.style.fontSize = "11px";
                notice.style.padding = "6px 0 4px";
                notice.style.color = hc.active ? hc.color : this.mutedOn(this.themeBaseHex);
                notice.textContent = this.localizationManager.getDisplayName("Visual_RowLimit")
                    .replace("{0}", count(rows.length)).replace("{1}", count(limited.total));
                rowsWrap.appendChild(notice);
            }
            this.container.appendChild(rowsWrap);

            // ─── v2 numeric axis (list layout only): tick labels + "% of
            // target" caption under the row list, aligned to the same
            // 90px/1fr/96px column grid as every row. ───────────────────
            let axisEl: HTMLElement | null = null, captionEl: HTMLElement | null = null;
            if (layout === "list") {
                axisEl = this.renderAxisRow(theme);
                captionEl = this.renderAxisCaption(theme, hc.active ? hc.color : null);
                this.container.appendChild(axisEl);
                this.container.appendChild(captionEl);
            }

            // Axis titles
            const axisSettings = this.formattingSettings.axisSettingsCard;
            const showAxisTitles = axisSettings.showAxisTitles.value;
            const xAxisTitle = axisSettings.xAxisTitle.value || "";
            const yAxisTitle = axisSettings.yAxisTitle.value || "";

            if (showAxisTitles && (xAxisTitle || yAxisTitle)) {
                const baseFontSize = this.formattingSettings.valueSettingsCard.fontSize.value || 12;
                const axisTitleFontSize = baseFontSize + 2;
                const hcFg = this.isHighContrast ? this.colorPalette.foreground.value : null;
                // Adaptive ink, same law as the category/values text: the
                // #1a1a1a literal stayed dark-on-dark on a dark report
                // (NEXUS cycle-10 §6). High contrast still wins outright.
                const titleColor = hcFg || this.inkOn(this.themeBaseHex, "#1a1a1a");

                // Wrap existing content for Y axis title
                if (yAxisTitle) {
                    const existingChildren = Array.from(this.container.children).filter(child => !child.classList.contains("progress-bar-card-title"));
                    const wrapper = document.createElement("div");
                    wrapper.style.display = "flex";
                    wrapper.style.flexDirection = "row";
                    wrapper.style.alignItems = "stretch";
                    wrapper.style.width = "100%";
                    wrapper.style.minWidth = "0";
                    wrapper.style.flexShrink = "0";

                    const yTitleEl = document.createElement("div");
                    yTitleEl.style.display = "flex";
                    yTitleEl.style.alignItems = "center";
                    yTitleEl.style.justifyContent = "center";
                    yTitleEl.style.writingMode = "vertical-rl";
                    yTitleEl.style.transform = "rotate(180deg)";
                    yTitleEl.style.fontSize = axisTitleFontSize + "px";
                    yTitleEl.style.fontWeight = "600";
                    yTitleEl.style.color = titleColor;
                    yTitleEl.style.fontFamily = "Segoe UI, Tahoma, Geneva, Verdana, sans-serif";
                    yTitleEl.style.paddingRight = "6px";
                    yTitleEl.textContent = yAxisTitle;
                    wrapper.appendChild(yTitleEl);

                    const innerContainer = document.createElement("div");
                    innerContainer.style.flex = "1";
                    innerContainer.style.minWidth = "0";
                    innerContainer.style.display = "flex";
                    innerContainer.style.flexDirection = "column";
                    innerContainer.style.gap = "6px";
                    for (const child of existingChildren) {
                        innerContainer.appendChild(child);
                    }
                    wrapper.appendChild(innerContainer);
                    this.container.appendChild(wrapper);
                }

                if (xAxisTitle) {
                    const xTitleEl = document.createElement("div");
                    xTitleEl.style.textAlign = "center";
                    xTitleEl.style.fontSize = axisTitleFontSize + "px";
                    xTitleEl.style.fontWeight = "600";
                    xTitleEl.style.color = titleColor;
                    xTitleEl.style.fontFamily = "Segoe UI, Tahoma, Geneva, Verdana, sans-serif";
                    xTitleEl.style.paddingTop = "6px";
                    xTitleEl.style.overflowWrap = "anywhere";
                    xTitleEl.textContent = xAxisTitle;
                    this.container.appendChild(xTitleEl);
                }
            }

            // Corner-bracket card signature — appended LAST, after title/
            // header/rows/axis/axis-titles-wrap, so it always paints above
            // (cardSignature.ts contract).
            this.cornerSignature?.elements.forEach((el) => this.container.appendChild(el));

            // Desktop round 1: nothing half drawn; a list too long for the card scrolls in ONE registered
            // scroller that ends on a whole row. Content that fits keeps today's DOM exactly.
            this.fitProgress(rowsWrap, gridlines, [captionEl, axisEl, headerEl]);
            // the selection manager's state on every frame (a fresh mount with a restored selection draws the same)
            this.applySelection();
            if (this.settleAccent(options, signatureParams)) return;

            this.events.renderingFinished(options);
        } catch (e) {
            this.events.renderingFailed(options, String(e));
        }
    }

    /** Fix round 5 P5: the accent is styled before this frame's fit, against the card as the previous frame left
     *  it, so after an in-place resize its arm had the previous card's size (120x80 to 1280x720: 36 px where a
     *  fresh mount draws 52). It is styled again against the fitted card; where that changes it, the frame is
     *  drawn once more (the host hears of one render), so the fit also keeps clear of the accent as drawn. A fresh
     *  mount reaches the same state through the licence check's second update. True when that second pass drew it. */
    private settleAccent(options: VisualUpdateOptions, params: Parameters<typeof applyCardSignature>[2]): boolean {
        const sig = this.cornerSignature;
        if (!sig || this.accentPass) return false;
        const before = sig.elements.map((el) => el.outerHTML).join("");
        applyCardSignature(sig, this.formattingSettings.cardSignature, params);
        if (sig.elements.map((el) => el.outerHTML).join("") === before) return false;
        const events = this.events;
        let failure: string | null = null;
        this.events = {
            renderingStarted: () => undefined,
            renderingFinished: () => undefined,
            renderingFailed: (_o: VisualUpdateOptions, reason?: string) => { failure = reason ?? "render failed"; },
        } as unknown as IVisualEventService;
        this.accentPass = true;
        try {
            this.update(options);
        } finally {
            this.accentPass = false;
            this.events = events;
        }
        if (failure !== null) events.renderingFailed(options, failure);
        else events.renderingFinished(options);
        return true;
    }

    /** The corner signature's painted strokes in page px: its arms (glass tube), its bar (flat bar) or the
     *  border strips of the bracket box, never the empty inside of the L. */
    private signatureStrokes(): DOMRect[] {
        const out: DOMRect[] = [];
        for (const el of this.cornerSignature?.elements || []) {
            const b = el.getBoundingClientRect();
            if (!b.width || !b.height || getComputedStyle(el).display === "none") continue;
            if (el.children.length) {
                for (const ch of Array.from(el.children)) out.push(ch.getBoundingClientRect());
                continue;
            }
            const cs = getComputedStyle(el), k = el.offsetWidth ? b.width / el.offsetWidth : 1;
            if (cs.backgroundImage !== "none" || !/rgba\(.*,\s*0\)$|transparent/.test(cs.backgroundColor)) { out.push(b); continue; }
            const t = parseFloat(cs.borderTopWidth) * k, r = parseFloat(cs.borderRightWidth) * k;
            const bo = parseFloat(cs.borderBottomWidth) * k, l = parseFloat(cs.borderLeftWidth) * k;
            if (t) out.push(new DOMRect(b.left, b.top, b.width, t));
            if (bo) out.push(new DOMRect(b.left, b.bottom - bo, b.width, bo));
            if (l) out.push(new DOMRect(b.left, b.top, l, b.height));
            if (r) out.push(new DOMRect(b.right - r, b.top, r, b.height));
        }
        return out;
    }

    /** Undo the previous frame's fit (scroller, shed title label, scale-down) before a new layout. */
    private resetFit(): void {
        const c = this.container;
        if (this.fitScaled) {
            c.style.removeProperty("width");
            c.style.removeProperty("height");
            c.style.removeProperty("transform");
            c.style.removeProperty("transform-origin");
            this.fitScaled = false;
        }
        if (this.fitLabelled) {
            c.removeAttribute("aria-label");
            this.fitLabelled = false;
        }
    }

    /** The title never breaks mid-word: whole-word wrapping as before, and a word wider than the card
     *  shortens the title to one line with an ellipsis, the full text kept as its tooltip. */
    private fitTitle(): HTMLElement | null {
        const title = this.container.querySelector<HTMLElement>(":scope > .progress-bar-card-title");
        if (!title) return null;
        // "anywhere" (as before) stays whenever no single word is wider than the title: the wrap is then the
        // same whole-word wrap and the DOM is unchanged
        title.style.overflowWrap = "normal";
        // a word wider than the title overhangs its line box; scrollWidth rounds, so read the line rects
        const range = document.createRange();
        range.selectNodeContents(title);
        const box = title.getBoundingClientRect();
        const edge = box.left + title.clientLeft + title.clientWidth - parseFloat(getComputedStyle(title).paddingRight);
        const tooWide = Array.from(range.getClientRects()).some((r) => r.right > edge + 0.01);
        if (!tooWide) title.style.overflowWrap = "anywhere";
        else {
            title.style.whiteSpace = "nowrap";
            title.style.overflow = "hidden";
            title.style.textOverflow = "ellipsis";
            title.title = title.textContent || "";
        }
        return title;
    }

    /** Fit the Progress rows to the card (Desktop round 1, items 1 and 2):
     *  1. everything fits: nothing changes (today's DOM, byte for byte);
     *  2. rows overflow: the row list becomes the one registered scroller ([data-pbc-scroller]), its height
     *     a whole number of rows, snapping row by row, so no row is ever half drawn at the edge;
     *  3. not one whole row fits: shed the axis caption, axis, header, then the title (kept as the card's
     *     aria-label), in that order;
     *  4. still not one row: draw at the smallest size that holds one row and scale down to the card
     *     (the Annotated Trend / Control Chart pattern; hit testing follows the CSS transform).
     *  Then (Desktop round 2): a shed axis keeps its scale on every row's accessible name (and tooltip, see
     *  renderRow), and every LED strip is fitted inside its track at its final width. */
    private fitProgress(rowsWrap: HTMLElement, gridlines: HTMLElement | null, sheddable: (HTMLElement | null)[]): void {
        this.fitRows(rowsWrap, gridlines, sheddable);
        if (this.axisShed) {
            for (const r of Array.from(rowsWrap.children)) {
                if (!r.classList.contains("progress-row")) continue;
                r.setAttribute("aria-label", `${r.getAttribute("aria-label") || ""}, ${this.scaleText()}`);
            }
        }
        this.fitLedStrips();
    }

    /** The list axis in words, for a card too small to draw it (item 3): its range and what it measures. */
    private scaleText(): string {
        return `scale 0 to ${SCALE}% of target`;
    }

    /** Every LED block inside its track (Desktop round 2, item 1). A high-contrast unlit block's 1 px border
     *  is width the flex row cannot shrink, so on a narrow track 24 bordered blocks and their gaps ran past the
     *  track and were clipped. Only a strip that overflows changes (a strip that fits keeps today's DOM): its
     *  unlit blocks trade the border (layout width) for an inset ring (paint only), or for a baseline when a
     *  block is too narrow for a ring to read as hollow beside a lit one. Measured at the final width (after
     *  the scroller's scrollbar and any scale-down), using the same half-layout-pixel tolerance as gate S5:
     *  flex rounding inside that tolerance should preserve the original border and rendered pixels. */
    private fitLedStrips(): void {
        for (const strip of this.ledStrips) {
            const blocks = Array.from(strip.children) as HTMLElement[];
            if (!strip.isConnected || !blocks.length) continue;
            const box = strip.getBoundingClientRect();
            const k = strip.offsetWidth ? box.width / strip.offsetWidth : 1;
            const tolerance = 0.5 * k;
            const outside = (b: HTMLElement): boolean => {
                const r = b.getBoundingClientRect();
                return r.left < box.left - tolerance || r.right > box.right + tolerance;
            };
            // the blocks run left to right in one flex row, so only the first and the last can be outside the track
            // (fix round 5 P1: was every block of every strip, read one by one)
            if (!outside(blocks[0]) && !outside(blocks[blocks.length - 1])) continue;
            const ringed = blocks.filter((b) => b.style.borderStyle && b.style.borderStyle !== "none");
            const inks = ringed.map((b) => b.style.borderColor);
            ringed.forEach((b) => b.style.removeProperty("border"));
            const w = blocks[0].getBoundingClientRect().width / k;
            ringed.forEach((b, i) => {
                b.style.boxShadow = w >= 3 ? `inset 0 0 0 1px ${inks[i]}` : `inset 0 -1px 0 0 ${inks[i]}`;
            });
        }
    }

    /** Desktop fix round 1: the dense row/tile (no Row height floor, grid tiles 4 px top and bottom, a stacked
     *  row's gaps halved and its percentage and actual / target on one line; fonts and every text unchanged, so
     *  nothing is cut). Kept only when it shows more whole lines than the natural rows; otherwise every touched
     *  style attribute is restored byte for byte. In grid the dense tiles then grow back toward their natural
     *  height so the whole lines share the space (what is left under the last line is under one px per line). */
    private densify(rows: HTMLElement[], measure: () => { top: number; bottom: number }[], avail: () => number): { top: number; bottom: number }[] {
        const grid = this.layoutMode === "grid";
        // grid: whole lines of whole-px tiles, as the scroller lays them out (one height for every tile, rounded up)
        const tallest = (ls: { top: number; bottom: number }[]): number => Math.max(...ls.map((l) => Math.ceil(l.bottom - l.top - 0.01)));
        const gapOf = (ls: { top: number; bottom: number }[]): number => ls.length > 1 ? Math.max(0, ls[1].top - ls[0].bottom) : 0;
        const fits = (ls: { top: number; bottom: number }[]): number => grid
            ? Math.min(ls.length, Math.max(0, Math.floor((avail() + gapOf(ls) + 0.01) / (tallest(ls) + gapOf(ls)))))
            : ls.filter((l) => l.bottom <= avail() + 0.01).length;
        const natural = measure();
        const before = fits(natural);
        const touched: Array<[HTMLElement, string | null]> = [];
        const keep = (e: HTMLElement): void => { touched.push([e, e.getAttribute("style")]); };
        for (const r of rows) {
            keep(r);
            r.style.minHeight = "0px";
            if (grid) {
                r.style.paddingTop = "4px";
                r.style.paddingBottom = "4px";
            } else {
                // Desktop round 3 item 1 (owner report e920983, 320x200 List showed 3 of 8 rows): in Segoe UI a
                // "normal" line is 1.33 em (Arial's 1.15 em), so a dense two-line row was 38.4 px and only 3 fit.
                // The dense list row takes 1.2 lines (the percentage line's own height) and 3 px top and bottom:
                // 34.8 px in Segoe UI. Text and font sizes are unchanged.
                r.style.paddingTop = "3px";
                r.style.paddingBottom = "3px";
                r.style.lineHeight = "1.2";
            }
            if (!this.compactRows) continue;
            const g = r.firstElementChild as HTMLElement | null;
            if (!g) continue;
            keep(g);
            g.style.gap = "4px";
            const v = g.lastElementChild as HTMLElement | null;
            if (v && v.childElementCount > 1) {
                keep(v);
                v.style.display = "flex";
                v.style.flexWrap = "wrap";
                v.style.alignItems = "baseline";
                v.style.columnGap = "8px";
            }
        }
        let lines = measure();
        const n = fits(lines);
        if (n <= before) {
            for (const [e, s] of touched) {
                if (s === null) e.removeAttribute("style");
                else e.setAttribute("style", s);
            }
            return natural;
        }
        if (grid && n > 0) {
            const gap = gapOf(lines);
            const share = Math.floor((avail() - (n - 1) * gap + 0.01) / n);
            const h = Math.min(tallest(natural), Math.max(tallest(lines), share));
            for (const r of rows) {
                r.style.boxSizing = "border-box";
                r.style.minHeight = `${h}px`;
            }
            lines = measure();
        }
        return lines;
    }

    /** On a spacious, overflowing List, preserve the certified in-flow header, rows and axis in one
     *  scroll viewport. In particular the axis does not reserve height above remaining rows. Keep
     *  the root and painted signature stationary; no nested list scroller or hard-coded row count. */
    private fitWideList(card: HTMLElement): void {
        const viewport = document.createElement("div");
        viewport.className = "pbc-wide-list";
        viewport.setAttribute("data-pbc-scroller", "wide-list");
        viewport.tabIndex = 0;
        viewport.setAttribute("role", "region");
        viewport.setAttribute("aria-label", "Scroll progress bars");
        for (const child of Array.from(card.children)) {
            if (!child.classList.contains("codex-card-signature")) viewport.appendChild(child);
        }
        card.prepend(viewport);
        const strip = viewport.offsetWidth - viewport.clientWidth;
        if (strip > 0) {
            const box = viewport.getBoundingClientRect();
            let right = 0, bottom = 0;
            for (const stroke of this.signatureStrokes()) {
                if (stroke.left >= box.right || stroke.right <= box.right - strip
                    || stroke.top >= box.bottom || stroke.bottom <= box.top) continue;
                const inward = box.right - stroke.left, lift = box.bottom - stroke.top;
                if (stroke.top > box.top && lift < inward) bottom = Math.max(bottom, lift);
                else right = Math.max(right, inward);
            }
            if (right > 0) viewport.style.marginRight = `${Math.ceil(right)}px`;
            if (bottom > 0) viewport.style.marginBottom = `${Math.ceil(bottom)}px`;
        }
        if (viewport.scrollHeight <= viewport.clientHeight) {
            viewport.removeAttribute("data-pbc-scroller");
            viewport.removeAttribute("tabindex");
            viewport.removeAttribute("role");
            viewport.removeAttribute("aria-label");
        }
    }

    private fitRows(rowsWrap: HTMLElement, gridlines: HTMLElement | null, sheddable: (HTMLElement | null)[]): void {
        const c = this.container;
        const title = this.fitTitle();
        if (c.scrollHeight <= c.clientHeight) return;
        if (this.layoutMode === "list" && !this.compactRows
            && this.target.clientWidth >= LIST_WIDE_MIN_W && this.target.clientHeight >= LIST_FULL_MIN_H) {
            this.fitWideList(c);
            return;
        }
        const rows = Array.from(rowsWrap.children).filter((e): e is HTMLElement => e.classList.contains("progress-row") && (e as HTMLElement).style.display !== "none");
        if (!rows.length) return;
        // visual lines (a grid line holds several rows) as [top, bottom] in layout px from the row list's top,
        // measured from the rendered boxes (sub-pixel exact, scale-aware)
        const measure = (): { top: number; bottom: number }[] => {
            const ratio = c.offsetHeight ? c.getBoundingClientRect().height / c.offsetHeight : 1;
            const origin = rowsWrap.getBoundingClientRect().top - rowsWrap.scrollTop * ratio;
            const lines: { top: number; bottom: number }[] = [];
            for (const r of rows) {
                const b = r.getBoundingClientRect();
                const top = (b.top - origin) / ratio, bottom = (b.bottom - origin) / ratio;
                // rows are in document order, so a row can share only the line begun last (fix round 5 P1: a search
                // of every line was O(n^2) where every row is its own line, list and LED)
                const line = lines.length ? lines[lines.length - 1] : undefined;
                if (line && Math.abs(line.top - top) < 1) line.bottom = Math.max(line.bottom, bottom);
                else lines.push({ top, bottom });
            }
            return lines.sort((a, b) => a.top - b.top);
        };
        // the height left for the row list once everything else in the card is laid out
        // (the card's own height set to auto for a moment: scrollHeight never reads below clientHeight)
        const space = (): number => {
            const height = rowsWrap.style.height, overflow = rowsWrap.style.overflow, cardHeight = c.style.height;
            const client = c.clientHeight;
            rowsWrap.style.height = "0px";
            rowsWrap.style.overflow = "hidden";
            c.style.height = "auto";
            const other = c.clientHeight;
            c.style.height = cardHeight;
            rowsWrap.style.height = height;
            rowsWrap.style.overflow = overflow;
            return client - other;
        };
        let lines = measure();
        const axisParts = sheddable.slice(0, 2).filter((e): e is HTMLElement => !!e);
        const shed = sheddable.filter((e): e is HTMLElement => !!e && e.isConnected);
        if (title) shed.push(title);
        let avail = space();
        // Desktop fix round 1 (owner report 2026-11-23, "320x200 is cramped"): at short heights rows come before
        // chrome. Grid (overflowing only): tiles take their dense form whenever that shows more whole lines, then
        // share the height so the whole lines fill it. List: only a list that overflows AND shows fewer than
        // SHORT_ROWS whole lines changes (one already showing that many keeps today's DOM): see round 2 below. The
        // title still goes only when not one line fits (below).
        const wholeLines = (): number => lines.filter((l) => l.bottom <= avail + 0.01).length;
        const want = Math.min(lines.length, SHORT_ROWS);
        // Desktop round 8 (owner 2026-11-24, "keep 760x400 [as certified] and move the switch point up"): below
        // LIST_FULL_MIN_H an overflowing list with its headers or axis keeps the compact list unless the full rows show
        // at least as many whole rows; the full list with headers and axis returns from that height (320 wide: at
        // 360 -> 380 high, where it was 300 -> 320). The spacious wide-overflow case was handled above.
        const cardH = this.target.clientHeight || c.offsetHeight;
        const hasChrome = sheddable.slice(0, 3).some((p) => !!p && p.isConnected && p.style.display !== "none");
        const shortCard = cardH < LIST_FULL_MIN_H && hasChrome && wholeLines() < lines.length;
        let shareRows = false;
        if (this.layoutMode !== "grid" && (wholeLines() < want || shortCard)) {
            // Desktop fix round 2 (rows never fall as the card grows): the list first takes its best count, the
            // dense rows with the axis and the headers both gone; the headers, then the axis, come back (rows at
            // their natural height) only where that still shows that count.
            const visible = (e: (HTMLElement | null)[]): HTMLElement[] => e.filter((p): p is HTMLElement => !!p && p.isConnected && p.style.display !== "none");
            const heads = visible(sheddable.slice(2, 3)), axis = visible(axisParts);
            const saved = [...heads, ...axis].map((p): [HTMLElement, string | null] => [p, p.getAttribute("style")]);
            const restore = (list: Array<[HTMLElement, string | null]>): void => {
                for (const [e, s] of list) {
                    if (s === null) e.removeAttribute("style");
                    else e.setAttribute("style", s);
                }
            };
            // every style attribute densify can touch (a row, its first child, that child's last child)
            const rowStyles: Array<[HTMLElement, string | null]> = [];
            for (const r of rows) {
                const g = r.firstElementChild as HTMLElement | null, v = g ? g.lastElementChild as HTMLElement | null : null;
                for (const e of [r, g, v]) if (e) rowStyles.push([e, e.getAttribute("style")]);
            }
            const layout = (on: HTMLElement[], dense: boolean): number => {
                restore(rowStyles);
                restore(saved);
                for (const [p] of saved) if (!on.includes(p)) p.style.display = "none";
                avail = space();
                lines = dense ? this.densify(rows, measure, () => avail) : measure();
                return wholeLines();
            };
            const denseCount = layout([], true);
            const best = Math.min(want, denseCount);
            // Desktop round 8: below LIST_FULL_MIN_H the full rows must show as many whole rows as the compact list
            const need = shortCard ? Math.max(best, denseCount) : best;
            const kept = [[...heads, ...axis], heads].find((on) => on.length && layout(on, false) >= need) ?? (layout([], true), []);
            shareRows = !kept.length;
            for (const p of [...heads, ...axis]) {
                if (kept.includes(p)) continue;
                if (axisParts.includes(p)) this.axisShed = true;
                if (shed.includes(p)) shed.splice(shed.indexOf(p), 1);
            }
        }
        while (avail < lines[0].bottom && shed.length) {
            const e = shed.shift() as HTMLElement;
            if (axisParts.includes(e)) this.axisShed = true;
            if (e === title) {
                c.setAttribute("aria-label", title.textContent || "");
                this.fitLabelled = true;
            }
            e.style.display = "none";
            avail = space();
        }
        const ratio = (): number => c.offsetHeight ? c.getBoundingClientRect().height / c.offsetHeight : 1;
        // scale-down is measured against the visual's own box (options.element): padding that cannot yield
        // below today's total can make the card's border box wider than a tiny viewport
        const boxW = this.target.clientWidth || c.offsetWidth, boxH = this.target.clientHeight || c.offsetHeight;
        const scaleTo = (needed: number): void => {
            const scale = Math.min(1, boxH / needed);
            c.style.width = `${boxW / scale}px`;
            c.style.height = `${needed}px`;
            c.style.transformOrigin = "0 0";
            c.style.transform = `scale(${scale})`;
            this.fitScaled = true;
        };
        if (avail < lines[0].bottom) {
            scaleTo(Math.ceil(c.offsetHeight - avail + lines[0].bottom) + 1);
            if (c.scrollHeight <= c.clientHeight) return;
            avail = space();
        }
        const keepClear = (): number => {
            // the scrollbar strip keeps clear of the corner signature's painted strokes, whichever costs less:
            // the list moves inward past a stroke (a vertical stroke), or ends above it (a horizontal stroke).
            // Returns the px the list must end higher.
            const box = rowsWrap.getBoundingClientRect(), k = ratio();
            const bar = (rowsWrap.offsetWidth - rowsWrap.clientWidth) * k, bottom = box.top + avail * k;
            let shift = 0, lift = 0;
            for (const r of this.signatureStrokes()) {
                if (!(r.left < box.right && r.right > box.right - bar && r.bottom > box.top && r.top < bottom)) continue;
                const inward = (box.right - r.left) / k, up = (bottom - r.top) / k;
                if (r.top > box.top && up < inward) lift = Math.max(lift, up);
                else shift = Math.max(shift, inward);
            }
            if (shift > 0) rowsWrap.style.marginRight = `${Math.ceil(shift)}px`;
            return Math.ceil(lift);
        };
        // the tiles (grid) or the dense rows (a short list, round 2) share the height the scroller will have: the space
        // less what keeps its scrollbar clear of the corner signature (read with the scrollbar on; every style it
        // touches is removed again)
        const usable = (): number => {
            rowsWrap.style.overflowY = "scroll";
            rowsWrap.style.height = `${Math.max(1, avail)}px`;
            const lift = keepClear();
            rowsWrap.style.removeProperty("overflow-y");
            rowsWrap.style.removeProperty("height");
            rowsWrap.style.removeProperty("margin-right");
            return avail - lift;
        };
        if (this.layoutMode === "grid") {
            lines = this.densify(rows, measure, usable);
        }
        // Desktop round 3 item 2 (owner report e920983: from 220 to 300 high the 4 rows spread apart): the short list's
        // dense rows keep their own height at every card height (they were grown to share it); the window takes all
        // the height, so more height shows more rows and the next row shows cut by the window's edge (the scroll cue,
        // as Power BI's table).
        let room = avail;
        rowsWrap.setAttribute("data-pbc-scroller", "");
        rowsWrap.style.overflowX = "hidden";
        for (let pass = 0; ; pass++) {
            // the scroller at its final width (scrollbar forced on while measuring); each row keeps its natural
            // height, rounded up to whole pixels so a whole number of rows is a whole number of pixels
            rowsWrap.style.overflowY = "scroll";
            rowsWrap.style.removeProperty("height");
            rowsWrap.style.removeProperty("margin-right");
            for (const r of rows) {
                r.style.removeProperty("height");
                r.style.removeProperty("scroll-snap-align");
            }
            room = avail - keepClear();
            // one row height for the whole list (the tallest, in whole px): the window then holds a whole
            // number of rows at every row the scroll can snap to, not only at the top. Every row rect is read
            // in one pass before any style write (fix round 5 P1), then each row's height is written; its snap
            // point is written at the end (below)
            const k0 = ratio();
            let h = 0;
            for (const r of rows) h = Math.max(h, Math.ceil(r.getBoundingClientRect().height / k0 - 0.01));
            for (const r of rows) {
                r.style.boxSizing = "border-box";
                r.style.height = `${h}px`;
            }
            rowsWrap.style.overflowY = "auto";
            rowsWrap.style.height = `${Math.max(1, room)}px`;
            lines = measure();
            // the narrower scroller can make the first row taller than the space: draw taller, scale again
            if (lines[0].bottom <= room + 0.01 || pass >= 3) break;
            scaleTo(Math.ceil(c.offsetHeight - room + lines[0].bottom) + 1);
            avail = space();
        }
        // the largest whole number of lines; the height includes the gap after the last whole line when it
        // fits, so the end of the scroll lands on a line boundary too
        let k = 1;
        while (k < lines.length && lines[k].bottom <= room + 0.01) k++;
        const candidates = [k < lines.length ? lines[k].top : lines[k - 1].bottom, lines[k - 1].bottom].filter(h => h <= room + 0.01);
        const tries = candidates.length ? candidates : [lines[0].bottom];
        // fix round 5 P1: while a line lies below the k-th, the list overflows at every height tried, so its scrollbar
        // stays and no row moves: the scroll end at a height is the content height (read once, now, at the layout
        // measure() just made) less the window's client height, which for a whole-px height is that height plus what
        // the box adds or takes (read once, at room). Whole-px heights at scale 1 only; anything else is laid out and
        // read at each height as before.
        const exact = k < lines.length && ratio() === 1 && Number.isInteger(room) && room >= 1 && tries.every((h) => Number.isInteger(h));
        const contentHeight = exact ? rowsWrap.scrollHeight : 0, clientExtra = exact ? rowsWrap.clientHeight - room : 0;
        const whole = (h: number): boolean => {
            const end = exact ? contentHeight - (h + clientExtra) : rowsWrap.scrollHeight - rowsWrap.clientHeight;
            // lines are sorted by top, so the first line whose top passes end - 1 is the only one that can be
            // within 1 px of the end (fix round 5 P1: binary search, was a scan of every line per candidate)
            let lo = 0, hi = lines.length;
            while (lo < hi) {
                const mid = (lo + hi) >> 1;
                if (lines[mid].top <= end - 1) lo = mid + 1;
                else hi = mid;
            }
            return lo < lines.length && lines[lo].top < end + 1;
        };
        let set = tries[0];
        for (const h of tries) {
            rowsWrap.style.height = `${h}px`;
            set = h;
            if (whole(h)) break;
        }
        if (shareRows && k < lines.length && room > set) {
            const wholeSet = set;
            set = Math.floor(room);
            rowsWrap.style.height = `${set}px`;
            // the card never scrolls itself (scrollbars S1): where the space read above runs past the card (measured:
            // 12 px with a long title at 320x240), the window gives that back, down to the whole-row height at most
            const over = c.scrollHeight - c.clientHeight;
            if (over > 0) {
                set = Math.max(wholeSet, set - over);
                rowsWrap.style.height = `${set}px`;
            }
        }
        // both known before the gridlines are sized (fix round 5 P1): the gridlines never reach past the rows, so
        // neither number changes; on the arithmetic path above they are not read at all, so the list is not laid
        // out again here only to read them
        const scrollHeight = exact ? contentHeight : rowsWrap.scrollHeight;
        const holdsAll = scrollHeight <= (exact ? set + clientExtra : rowsWrap.clientHeight);
        if (gridlines) {
            gridlines.style.removeProperty("bottom");
            gridlines.style.height = `${scrollHeight}px`;
        }
        // item 5: a window that holds every row has nothing to scroll; it keeps its whole-row height but is no
        // longer the registered scroller (no registration, no snapping, nothing that could paint a track)
        if (holdsAll) {
            rowsWrap.removeAttribute("data-pbc-scroller");
            rowsWrap.style.overflowY = "hidden";
        } else {
            // the snap points and snapping are written last (fix round 5 P1): a row with a snap point made every
            // later layout re-measure each row's snap area (measured at 30000 rows: about 11 s per layout, three
            // layouts), and a window that holds every row never needs them. Each row's style attribute ends in the
            // same order as before (box-sizing, height, scroll-snap-align).
            for (const r of rows) r.style.scrollSnapAlign = "start";
            rowsWrap.style.scrollSnapType = "y mandatory";
        }
    }

    /** Render the shared Visual Title (D-14) as a plain in-flow div ahead
     *  of the row list / empty state. Painted on `this.container` only
     *  (T-06-01 — same layer scope as the Background card, never
     *  conflated with per-row/per-bar colours). No-op (renders nothing)
     *  when Show Title is off or Title Text is empty (D-06). */
    /** Content padding: the container's own inner padding (options.element keeps none,
     *  cert 1180.2.5). Clamped per side (src/padding.ts), then the starvation rule yields
     *  padding above today's total before the content box drops under its minimum. At
     *  today's values nothing is written, so the stylesheet's 8px 12px stays in force and
     *  the DOM is byte-identical to a report without the object. Runs with the container
     *  emptied, so its inner size has no scrollbar in it. */
    private applyContentPadding(): void {
        const card = this.formattingSettings.contentPadding;
        const requested: Insets = {
            top: clampPadding(card.top.value, PADDING_DEFAULTS.top),
            right: clampPadding(card.right.value, PADDING_DEFAULTS.right),
            bottom: clampPadding(card.bottom.value, PADDING_DEFAULTS.bottom),
            left: clampPadding(card.left.value, PADDING_DEFAULTS.left),
        };
        if (this.container.style.padding) this.container.style.removeProperty("padding");
        const pad = isDefaultPadding(requested) ? requested
            : yieldPadding(requested, this.container.clientWidth, this.container.clientHeight);
        if (!isDefaultPadding(pad)) this.container.style.padding = `${pad.top}px ${pad.right}px ${pad.bottom}px ${pad.left}px`;
        this.pad = pad;
    }

    private renderTitle(): void {
        const t = this.formattingSettings.titleSettings;
        if (!t?.showTitle?.value || !t?.titleText?.value) return;

        const titleAlignVal = String((t as any).titleAlign?.value || "left");
        const titleEl = document.createElement("div");
        titleEl.className = "progress-bar-card-title";
        titleEl.textContent = String(t.titleText.value);
        if (t.titleFontFamily?.value) titleEl.style.fontFamily = t.titleFontFamily.value;
        if (t.titleFontSize?.value) titleEl.style.fontSize = `${t.titleFontSize.value}px`;
        titleEl.style.fontWeight = t.titleBold?.value ? "700" : "400";
        titleEl.style.fontStyle = t.titleItalic?.value ? "italic" : "normal";
        titleEl.style.textDecoration = t.titleUnderline?.value ? "underline" : "none";
        titleEl.style.alignSelf = alignSelfFor(titleAlignVal);
        titleEl.style.textAlign = textAlignFor(titleAlignVal);
        if (t.titleColor?.value?.value) {
            // Adaptive default (D-16 sentinel): untouched shared-Title navy
            // swaps to the dark text token on dark surfaces.
            const setTitle = t.titleColor.value.value;
            // #819 rule 3: Auto keeps the user's ink; a forced mode takes the
            // mode default when the pane is still at its default, and KEEPS an
            // explicitly chosen ink whenever it still reads on the forced
            // surface — the one shared rule (forcedInk), not a local one.
            const adaptiveTitle = this.guardInk(
                setTitle, this.inkOn(this.themeBaseHex, setTitle), this.codex,
                this.authorSet("titleSettings", "titleColor", setTitle, "#1a1a2e"), this.themeBaseHex);
            titleEl.style.color = this.isHighContrast ? this.colorPalette.foreground.value : adaptiveTitle;
        }
        titleEl.style.padding = "8px 10px 0";
        titleEl.style.boxSizing = "border-box";
        titleEl.style.maxWidth = "100%";
        titleEl.style.minWidth = "0";
        titleEl.style.flexShrink = "0";
        titleEl.style.overflowWrap = "anywhere";
        // Grid layout mode sets `display:grid` directly on this.container
        // (see barSettings.layout === "grid" in update()) — span all
        // columns so the title renders as its own full-width row instead
        // of being squeezed into a single grid cell alongside the bars.
        // No-op (ignored) when layout is "list" (flex/block, not grid).
        titleEl.style.gridColumn = "1 / -1";
        this.container.appendChild(titleEl);
    }

    /** v2 header row (list layout): "Segment" / "Actual / target" captions,
     *  aligned to the same 90px/1fr/96px grid as every row (board's
     *  .prow.phead). Text colour follows the muted token, HC-routed. */
    private renderHeaderRow(theme: Theme, hcColor: string | null): HTMLElement {
        const row = document.createElement("div");
        row.className = "pbc-phead";
        row.style.display = "grid";
        row.style.gridTemplateColumns = this.gridTemplate;
        row.style.gap = "14px";
        row.style.alignItems = "end";
        row.style.marginBottom = "10px";

        const muted = hcColor || this.mutedOn(this.themeBaseHex);

        const segLabel = document.createElement("span");
        segLabel.textContent = "Segment";
        segLabel.style.fontSize = "10px";
        segLabel.style.fontWeight = "700";
        segLabel.style.letterSpacing = "0";
        segLabel.style.textTransform = "uppercase";
        segLabel.style.color = muted;
        segLabel.style.opacity = "1";
        segLabel.style.textAlign = "right";
        row.appendChild(segLabel);

        row.appendChild(document.createElement("span"));

        const valLabel = document.createElement("span");
        valLabel.textContent = "Actual / target";
        valLabel.style.fontSize = "10px";
        valLabel.style.fontWeight = "700";
        valLabel.style.letterSpacing = "0";
        valLabel.style.textTransform = "uppercase";
        valLabel.style.color = muted;
        valLabel.style.opacity = "1";
        valLabel.style.textAlign = "right";
        valLabel.style.paddingRight = "10px";
        valLabel.style.boxSizing = "border-box";
        row.appendChild(valLabel);

        return row;
    }

    /** v2 vertical gridlines (list layout): faint lines at each 20%-of-
     *  target tick, spanning the row list's track column only. Appended
     *  BEHIND the row elements so each row's own (opaque) track paints
     *  over the segment where a bar sits — the gridline only reads in the
     *  gaps, matching the board. */
    private renderGridlines(theme: Theme): HTMLElement {
        const overlay = document.createElement("div");
        overlay.style.position = "absolute";
        overlay.style.left = "104px"; // 90px label col + 14px gap
        overlay.style.right = `${this.valuesWidth + 14}px`;
        overlay.style.top = "0";
        overlay.style.bottom = "0";
        overlay.style.pointerEvents = "none";

        const border = this.isHighContrast ? this.colorPalette.foreground.value : surfaceTokens(theme).border;
        for (let v = 0; v <= SCALE; v += 20) {
            const line = document.createElement("div");
            line.style.position = "absolute";
            line.style.top = "0";
            line.style.bottom = "0";
            line.style.left = `${(v / SCALE) * 100}%`;
            line.style.width = "1px";
            // Fill off: the faint token over the bare page is held at >= 1.3:1, painted opaque (fill on: unchanged).
            const held = this.isHighContrast ? null : this.offChrome(border, this.themeBaseHex, 0.7);
            line.style.background = held || border;
            line.style.opacity = this.isHighContrast || held ? "1" : "0.7";
            overlay.appendChild(line);
        }
        return overlay;
    }

    /** v2 numeric axis row (list layout): tick labels 0/20/40/.../120,
     *  aligned to the same column grid as the gridlines above. */
    private renderAxisRow(theme: Theme): HTMLElement {
        const row = document.createElement("div");
        row.style.position = "relative";
        row.style.margin = this.compactRows ? "8px 0 0" : `8px ${this.valuesWidth + 14}px 0 104px`;
        row.style.height = "16px";
        row.style.flexShrink = "0";

        const muted = this.isHighContrast ? this.colorPalette.foreground.value : this.mutedOn(this.themeBaseHex);
        const step = axisStep(this.trackWidth);
        for (let v = 0; v <= SCALE; v += step) {
            const label = document.createElement("span");
            label.textContent = String(v);
            label.style.position = "absolute";
            label.style.left = `${(v / SCALE) * 100}%`;
            label.style.transform = v === 0 ? "" : v === SCALE ? "translateX(-100%)" : "translateX(-50%)";
            label.style.fontSize = "10.5px";
            label.style.fontWeight = "600";
            label.style.color = muted;
            label.style.fontFeatureSettings = TABULAR_NUMS;
            row.appendChild(label);
        }
        if (this.trackWidth < 40) row.style.display = "none";
        return row;
    }

    /** v2 axis caption ("% of target"), HC-routed. */
    private renderAxisCaption(theme: Theme, hcColor: string | null): HTMLElement {
        const cap = document.createElement("div");
        cap.textContent = "% OF TARGET";
        cap.style.textAlign = "center";
        cap.style.margin = this.compactRows ? "2px 0 0" : `2px ${this.valuesWidth + 14}px 0 104px`;
        cap.style.fontSize = "10.5px";
        cap.style.fontWeight = "700";
        cap.style.letterSpacing = "0";
        cap.style.overflowWrap = "anywhere";
        cap.style.color = hcColor || this.mutedOn(this.themeBaseHex);
        return cap;
    }

    /** Parse the categorical dataView into typed row objects */
    private parseData(dataView: DataView): BarRow[] {
        const categorical = dataView.categorical;
        const catColumn = categorical.categories?.[0];
        const valueColumns = categorical.values || [];

        // Find column indices by role
        let currentValueCol: powerbi.DataViewValueColumn | null = null;
        let maxValueCol: powerbi.DataViewValueColumn | null = null;
        let labelCol: powerbi.DataViewValueColumn | null = null;
        let sortOrderCol: powerbi.DataViewValueColumn | null = null;

        for (const col of valueColumns) {
            const roles = col.source.roles;
            if (roles["currentValue"]) currentValueCol = col;
            if (roles["maxValue"]) maxValueCol = col;
            if (roles["label"]) labelCol = col;
            if (roles["sortOrder"]) sortOrderCol = col;
        }

        this.currentBound = !!currentValueCol;
        this.maxBound = !!maxValueCol;
        this.rolesBound = this.currentBound && this.maxBound;
        if (!currentValueCol || !maxValueCol) {
            return [];
        }
        const categories = catColumn?.values ?? (currentValueCol.values.length
            ? [currentValueCol.source.displayName || "Current Value"] : []);

        const rows: BarRow[] = [];
        for (let i = 0; i < categories.length; i++) {
            const current = safeNumber(currentValueCol.values[i]);
            const max = safeNumber(maxValueCol.values[i]);

            // A non-positive maximum has no meaningful ratio. It used to be
            // accepted: 50/-100 rendered "0%" in the SUCCESS colour and
            // -50/-100 rendered "50%" in the success colour, because the
            // shared band() reads a non-positive target as "met". This visual
            // has no negative-domain design — inventing one is a product
            // decision, not a render fix — so the row is rejected exactly as
            // a zero maximum already was (NEXUS cycle-10 §4).
            if (current === null || max === null || !(max > 0)) continue;

            const labelValue = labelCol ? labelCol.values[i] : null;
            const sortValue = sortOrderCol ? safeNumber(sortOrderCol.values[i]) : null;

            const builder = this.host.createSelectionIdBuilder();
            const selectionId = (catColumn
                ? builder.withCategory(catColumn, i)
                : builder.withMeasure(currentValueCol.source.queryName)).createSelectionId();

            rows.push({
                // F3: a numeric category prints through its column's model format, as Power BI's own visuals do
                category: this.fieldText(categories[i], catColumn?.source.format) ?? "",
                currentValue: current,
                maxValue: max,
                currentFormat: currentValueCol.source.format,
                maxFormat: maxValueCol.source.format,
                // F2: a non-finite Label measure (NaN or Infinity from a division) is blank, like a null one;
                // F3: a numeric one prints through the measure's model format (it printed String(value))
                label: this.fieldText(labelValue, labelCol?.source.format),
                // NB: no `percentage` field. It used to hold
                // clamp((current/max)*100, 0, 100) and was read by nothing —
                // the row's percentage TEXT is derived truthfully at render
                // time (§4) and the bar's geometry clamps separately. Leaving
                // a pre-clamped 0-100 number on the row invited a future
                // reader to render the lie again, so the field is gone
                // rather than merely unclamped.
                sortOrder: sortValue,
                selectionId,
                // Bind the per-instance overrides to the row's own identity
                // HERE, while `i` still indexes the raw category column —
                // after the sort below (or after a skipped row) the render
                // position no longer matches this index (§2).
                objects: catColumn?.objects?.[i]
            });
        }

        // Sort by sortOrder ascending if any row has a sort order value
        const hasSortOrder = rows.some(r => r.sortOrder !== null);
        if (hasSortOrder) {
            rows.sort((a, b) => {
                if (a.sortOrder === null) return b.sortOrder === null ? 0 : 1;
                if (b.sortOrder === null) return -1;
                return a.sortOrder - b.sortOrder;
            });
        }

        return rows;
    }

    /**
     * zoneBand(current, max, zoneSettings): the Zoned colour law.
     *
     * Replaces the shared `band(value, target)` call for this visual, which
     * hard-coded both the boundaries (90 / 100) and the direction, leaving
     * the exposed "Upper/Lower Threshold (%)" controls inert (NEXUS cycle-10
     * §1). Here the thresholds ARE the boundaries and `maxValueMeaning`
     * states the direction:
     *
     *   Goal  (default) — higher is better. >= upper -> success,
     *                     >= lower -> warning, else danger.
     *   Limit           — Max is a ceiling. >= upper -> danger,
     *                     >= lower -> warning, else success.
     *
     * The two modes are exact mirrors of one another over the same two
     * numbers. With the shipped defaults (upper 100, lower 90) Goal is the
     * law this visual already renders, so an untouched report is unchanged;
     * Limit is what a rated-capacity story needs, so 224/200 reads danger
     * instead of the success colour.
     *
     * A row only reaches this method with a finite current and a max > 0
     * (parseData rejects the rest, §4), so there is no non-positive-target
     * special case to make here. Non-finite threshold input falls back to
     * the shipped defaults rather than poisoning the comparison.
     */
    private zoneBand(
        current: number,
        max: number,
        zoneSettings: VisualFormattingSettingsModel["zoneSettingsCard"]
    ): Band {
        const threshold = (raw: number | undefined, fallback: number): number =>
            Number.isFinite(raw) ? (raw as number) : fallback;
        const first = threshold(zoneSettings.safeMax.value, 100);
        const second = threshold(zoneSettings.warningMax.value, 90);
        const upper = Math.max(first, second);
        const lower = Math.min(first, second);
        zoneSettings.safeMax.value = upper;
        zoneSettings.warningMax.value = lower;
        const percent = (current / max) * 100;
        if ((zoneSettings.maxValueMeaning.value?.value || "goal") === "limit") {
            if (percent >= upper) return "danger";
            if (percent >= lower) return "warning";
            return "success";
        }
        if (percent >= upper) return "success";
        if (percent >= lower) return "warning";
        return "danger";
    }

    /** Render a single progress bar row — v2 board look: 90px label /
     *  1fr track (120%-scaled, violet target-in-track tick, brightening
     *  overflow, optional quantised LED blocks) / 96px band-tinted value
     *  + muted actual/target sub-value. */
    private renderRow(
        row: BarRow,
        theme: Theme,
        hc: ReturnType<typeof applyHighContrast>,
        quantised: boolean
    ): HTMLElement {
        const barSettings = this.formattingSettings.barSettingsCard;
        const zoneSettings = this.formattingSettings.zoneSettingsCard;
        const valueSettings = this.formattingSettings.valueSettingsCard;
        const codex = this.codex;

        const barHeight = Math.max(1, barSettings.barHeight.value ?? 12);
        const barRadius = Math.max(0, barSettings.barRadius.value ?? 6);
        const rowHeight = Math.max(0, barSettings.rowHeight.value ?? 48);
        const fontSize = Math.max(1, valueSettings.fontSize.value ?? 12);

        // High contrast overrides (pre-existing convention, unchanged)
        const hcFg = this.isHighContrast ? this.colorPalette.foreground.value : null;
        const hcBg = this.isHighContrast ? this.colorPalette.background.value : null;

        // trackColor/rowBackground semantics are NOT disturbed by the v2
        // look (established constraint) — same resolution as before.
        //
        // #819 rule 2, GUARDED (pass 2): the track is CHROME, not data. Its
        // shipped fill is a warm light cream authored for a light card, so a
        // FORCED Codex mode re-tones it — but only when the picker is still at
        // that shipped default. A track colour the user deliberately chose is
        // KEPT whenever it still separates from the forced surface (≥ 1.3:1 —
        // a track has to be visible, not readable), so the picker never goes
        // inert. `forcedChrome` is the one place that law lives. The unlit
        // quantised blocks read this same value and re-tone with it. Auto and
        // high contrast are untouched; the bar fill (data) stays the user's.
        const barOverrides = this.lastUpdateOptions?.dataViews?.[0]?.metadata?.objects?.barSettings;
        const setTrackColor = barSettings.trackColor.value?.value || "#eee9dc";
        // Review 2 finding 5: a rule's per-row colour (this row's own identity) wins over the card-level value and,
        // as data the author chose, is painted as resolved under every mode (finding 6); high contrast still wins.
        const rowTrack = this.rowColor(row, "barSettings", "trackColor");
        const trackGuarded = this.isHighContrast ? hcBg
            : rowTrack ?? this.guardChrome(setTrackColor, surfaceTokens(codex?.theme).track, codex,
                !barOverrides?.trackColor, this.authorSet("barSettings", "trackColor", setTrackColor, "#eee9dc"));
        const rowBg = this.isHighContrast ? hcBg
            : (this.rowColor(row, "barSettings", "rowBackground") ?? (barSettings.rowBackground.value?.value || ""));

        // The surface this row's TEXT actually sits on: an explicit row
        // background wins; grid mini-cards have their own panel (themed
        // dark below, CSS #faf9f6 on light); list rows are transparent
        // over the outer surface. Adaptive defaults key on THIS, not the
        // outer theme (Neil 2026-07-12: grid panels stayed light on a
        // dark visual, so theme-keyed text vanished).
        const gridPanelHex = theme === "dark" ? surfaceTokens("dark").card : "#faf9f6";
        const rowSurfaceHex = (rowBg && rowBg.length > 0) ? compositeOver(rowBg, 0, this.themeBaseHex)
            : (this.layoutMode === "grid" ? gridPanelHex : this.themeBaseHex);
        // Show Background off (fill off only, never high contrast): a DEFAULT track must still separate from what it
        // sits on (>= 1.3:1); an explicit Track Colour is painted as set. Fill on: exactly the guarded colour.
        const trackColor = (!this.isHighContrast && !barOverrides?.trackColor && !rowTrack
            && this.offChrome(trackGuarded, rowSurfaceHex)) || trackGuarded;

        // Text settings (adaptive on untouched defaults, per row surface)
        // Each ink below runs the ONE shared rule 3 law (#819): Auto keeps the
        // pane value, a forced mode takes the mode default on an untouched
        // pane and keeps an explicit ink that still reads on the forced
        // surface. `forcedInk` is the only place that law lives.
        const wcCategory = this.authorSet("valueSettings", "categoryColor", valueSettings.categoryColor.value?.value, "#1a1a1a")
            ? "" : this.wildcardConstantInk("valueSettings", "categoryColor", codex);
        const setCategoryColor = wcCategory || valueSettings.categoryColor.value?.value || "#1a1a1a";
        const adaptiveCategoryDefault = this.guardInk(
            setCategoryColor, this.inkOn(rowSurfaceHex, setCategoryColor), codex,
            !!wcCategory || this.authorSet("valueSettings", "categoryColor", setCategoryColor, "#1a1a1a"), rowSurfaceHex);
        const categoryColor = this.isHighContrast ? hcFg
            : (wcCategory ? null : this.rowColor(row, "valueSettings", "categoryColor")) ?? adaptiveCategoryDefault;
        const catFontSize = valueSettings.categoryFontSize.value > 0
            ? valueSettings.categoryFontSize.value : fontSize;

        const instanceObjects = row.objects;
        const wcValues = this.authorSet("valueSettings", "valuesColor", valueSettings.valuesColor.value?.value, "#5e5d5a")
            ? "" : this.wildcardConstantInk("valueSettings", "valuesColor", codex);
        const setValuesColor = wcValues || valueSettings.valuesColor.value?.value || "#5e5d5a";
        const valuesAuthorSet = !!wcValues || this.authorSet("valueSettings", "valuesColor", setValuesColor, "#5e5d5a");
        const adaptiveValuesDefault = this.guardInk(
            setValuesColor, this.mutedOn(rowSurfaceHex), codex, valuesAuthorSet, rowSurfaceHex);
        // #819, pass 2 — ONE suite-wide fx test. A host-evaluated rule and a
        // pane swatch arrive on the same `valuesColor` field, so the only
        // signal is that the RESOLVED colour differs from the pane's static
        // value: `isFxResolved` is that test, and it replaces this repo's
        // local `hasValuesOverride` presence idiom. ColorHelper.getColorForMeasure
        // returns its constructed default (the card's swatch value) whenever the
        // row carries no override, so an unstyled row tests false and keeps the
        // adaptive default above — the NEXUS cycle-10 §6 defect (raw actual/target
        // stuck on #5e5d5a over a dark report) stays fixed. True → the colour is
        // DATA: painted verbatim under every mode, never through forcedInk.
        const resolvedValuesColor = this.valuesColorHelper?.getColorForMeasure(instanceObjects, "valuesColor");
        const valuesIsFx = !wcValues && isFxResolved(resolvedValuesColor, setValuesColor);
        const valuesInk = valuesIsFx ? resolvedValuesColor : adaptiveValuesDefault;
        const subValueColor = this.isHighContrast ? hcFg : valuesInk;
        const valFontSize = valueSettings.valuesFontSize.value > 0
            ? valueSettings.valuesFontSize.value : fontSize;
        const wcLabel = this.authorSet("valueSettings", "labelColor", valueSettings.labelColor.value?.value, "#8a8985")
            ? "" : this.wildcardConstantInk("valueSettings", "labelColor", codex);
        const setLabelColor = wcLabel || valueSettings.labelColor.value?.value || "#8a8985";
        const adaptiveLabelDefault = this.guardInk(
            setLabelColor, this.mutedOn(rowSurfaceHex), codex,
            !!wcLabel || this.authorSet("valueSettings", "labelColor", setLabelColor, "#8a8985"), rowSurfaceHex);
        const labelColor = this.isHighContrast ? hcFg
            : (wcLabel ? null : this.rowColor(row, "valueSettings", "labelColor")) ?? adaptiveLabelDefault;
        const lblFontSize = valueSettings.labelFontSize.value > 0
            ? valueSettings.labelFontSize.value
            : Math.max((valFontSize || fontSize) - 2, 9);

        const weightFor = (bold: boolean | undefined, restWeight: string): string => bold ? "700" : restWeight;

        const categoryFontFamily = valueSettings.categoryFontFamily.value || "Segoe UI, Tahoma, Geneva, Verdana, sans-serif";
        const categoryWeight = weightFor(valueSettings.categoryBold.value, "600");
        const categoryStyle = valueSettings.categoryItalic.value ? "italic" : "normal";
        const categoryDecoration = valueSettings.categoryUnderline.value ? "underline" : "none";

        const valuesFontFamily = valueSettings.valuesFontFamily.value || "Segoe UI, Tahoma, Geneva, Verdana, sans-serif";
        const valuesWeight = weightFor(valueSettings.valuesBold.value, "400");
        const valuesStyle = valueSettings.valuesItalic.value ? "italic" : "normal";
        const valuesDecoration = valueSettings.valuesUnderline.value ? "underline" : "none";

        const labelFontFamily = valueSettings.labelFontFamily.value || "Segoe UI, Tahoma, Geneva, Verdana, sans-serif";
        const labelWeight = weightFor(valueSettings.labelBold.value, "400");
        const labelStyle = valueSettings.labelItalic.value ? "italic" : "normal";
        const labelDecoration = valueSettings.labelUnderline.value ? "underline" : "none";

        // ─── v3 band engine: ONE colour token for the fill/tick/value ──
        // "Fixed" colour mode keeps its own literal override untouched
        // (existing TRANS-04 fx wiring, unchanged semantics — no band
        // applies). "Zoned" mode resolves its fill/value colour against the
        // EXISTING safeColor/warningColor/dangerColor pickers so a user's
        // custom colours still resolve (D-16).
        //
        // The v2 look replaced the exposed safeMax/warningMax thresholds
        // with the shared band(value,target) ratio law and left the controls
        // editable but INERT: the pane offered 60 and 25 while every row was
        // judged at 90 and 100, so editing them changed nothing (NEXUS
        // cycle-10 §1). They are read again here, through zoneBand() below.
        // Their DEFAULTS now state the law that has actually been shipping —
        // 100 and 90 — so an untouched report is pixel-identical and only a
        // report that really moved a threshold changes.
        //
        // shared band() is no longer the call for this visual because it
        // hard-codes both the boundaries AND the direction, and a progress
        // bar's Max is not always a goal: the capacity sample's 224/200
        // "Over capacity — investigate" row was painted the success colour
        // by the goal-attainment law. maxValueMeaning states which it is;
        // Limit mirrors the same two thresholds. bandEngine.ts itself is
        // shared and frozen — it is not edited, only bypassed for the
        // threshold-aware path.
        const colorMode = zoneSettings.colorMode.value?.value || "zoned";
        const zoneOverrides = this.lastUpdateOptions?.dataViews?.[0]?.metadata?.objects?.zoneSettings;
        let rowBand: Band | null = null;
        let signalHex: string;
        // Show Background off: is this row's bar colour a DEFAULT (no swatch, no fx rule)? Only defaults are held
        // at 3:1 (offMark below); a colour the report set is painted as set.
        let signalIsDefault: boolean;
        if (colorMode === "fixed") {
            const fixedColorDefault = zoneSettings.fixedColor.value?.value || CODEX_TOKENS.primary;
            signalHex = this.fixedColorHelper?.getColorForMeasure(instanceObjects, "fixedColor") ?? fixedColorDefault;
            signalIsDefault = !zoneOverrides?.fixedColor && !isFxResolved(signalHex, fixedColorDefault);
        } else {
            rowBand = this.zoneBand(row.currentValue, row.maxValue, zoneSettings);
            const colorFor: Record<Band, { value?: { value?: string } }> = {
                success: zoneSettings.safeColor,
                warning: zoneSettings.warningColor,
                danger: zoneSettings.dangerColor,
            };
            const fallback: Record<Band, string> = {
                success: CODEX_TOKENS.success, warning: CODEX_TOKENS.warning, danger: CODEX_TOKENS.danger,
            };
            const bandProperty: Record<Band, string> = { success: "safeColor", warning: "warningColor", danger: "dangerColor" };
            const rowZone = this.rowColor(row, "zoneSettings", bandProperty[rowBand]);
            signalHex = rowZone ?? (colorFor[rowBand].value?.value || fallback[rowBand]);
            signalIsDefault = !zoneOverrides?.[bandProperty[rowBand]] && !rowZone;
        }
        // The bar borders the track and, along the track's outline, the row surface: a default bar colour is
        // held at 3:1 against both with the fill off (unchanged with the fill on).
        const markBehind = [trackColor, rowSurfaceHex];
        if (signalIsDefault && !hc.active) signalHex = this.barMark(signalHex, markBehind);
        const glowMix = hc.active ? 0 : (theme === "dark" ? 50 : 0);

        // ─── Neon (#819) ───────────────────────────────────────────────
        // Neon glows the FILLED portion of a track (bar fill, over-target
        // block, lit LED segments) and the percentage readout, at the card's
        // Glow Strength. What it deliberately does NOT touch: the empty
        // track / unlit blocks (no glow at all, unchanged), and the violet
        // TARGET TICK + the gridlines — those are threshold/axis marks, not
        // data marks, so they keep their legacy dark-theme `glowMix` budget
        // and never scale with the Glow Strength slider.
        //
        // The bar keeps the user's band / fixed colour AND glows in that same
        // hue under every scope (#819 rule 1): a band verdict is SEMANTIC —
        // danger red, warning amber, good green — so the flare colour must
        // never restate it. `neonColorFor` is for accents only; the card
        // signature above is the one accent this visual has.
        const neon = !!codex && codex.neon && !hc.active;
        const neonGlow = codex?.glow ?? 0;

        // ─── 120%-scale target-in-track geometry ───────────────────────
        const rawPct = (row.currentValue / row.maxValue) * 100;
        const hasOver = rawPct > 100;
        // Clamp the GEOMETRY at both ends: a negative reading used to produce
        // a negative CSS width, which the browser rejects outright, leaving
        // the fill with no width declaration at all (§4). 0% is the honest
        // bar for a reading below the track's origin; the label carries the
        // real number.
        const wBase = (clamp(rawPct, 0, 100) / SCALE) * 100;
        const wOver = hasOver ? ((Math.min(rawPct, SCALE) - 100) / SCALE) * 100 : 0;

        // Row container: label / track / value, 90px/1fr/96px grid
        // (board's .prow), plus the optional subtitle label below.
        const rowEl = document.createElement("div");
        rowEl.className = "progress-row";
        rowEl.tabIndex = 0;
        rowEl.setAttribute("role", "button");
        rowEl.style.color = categoryColor;
        rowEl.style.display = "flex";
        rowEl.style.flexDirection = "column";
        rowEl.style.gap = "3px";
        rowEl.style.minHeight = `${rowHeight}px`;
        rowEl.style.minWidth = "0";
        rowEl.style.fontSize = `${fontSize}px`;
        if (hc.active) rowEl.style.borderColor = hc.color;
        // Grid panels carry the stylesheet's #eee9dc edge. Fill off, that edge sits on the bare page: held at
        // >= 1.3:1 against it (never under high contrast; fill on: untouched).
        if (!hc.active && this.layoutMode === "grid") {
            const edge = this.offChrome("#eee9dc", this.themeBaseHex);
            if (edge) rowEl.style.borderColor = edge;
        }
        if (rowBg && rowBg.length > 0) {
            rowEl.style.backgroundColor = rowBg;
        } else if (this.layoutMode === "grid" && theme === "dark") {
            // Grid mini-card panel takes the dark card token (CSS default
            // #faf9f6 stays for light — pixel-identical shipped look).
            rowEl.style.backgroundColor = surfaceTokens("dark").card;
            rowEl.style.padding = "6px 10px";
            rowEl.style.borderRadius = "6px";
        }

        const grid = document.createElement("div");
        grid.style.display = "grid";
        grid.style.gridTemplateColumns = this.gridTemplate;
        grid.style.gap = this.compactRows ? "8px" : "14px";
        grid.style.minWidth = "0";
        grid.style.alignItems = "center";

        // Category label (right-aligned, matching the board's .plab)
        const categoryEl = document.createElement("span");
        categoryEl.className = "progress-category";
        categoryEl.textContent = row.category;
        categoryEl.style.color = categoryColor;
        const inks = [categoryColor];
        categoryEl.style.fontSize = `${catFontSize}px`;
        categoryEl.style.fontFamily = categoryFontFamily;
        categoryEl.style.fontWeight = categoryWeight;
        categoryEl.style.fontStyle = categoryStyle;
        categoryEl.style.textDecoration = categoryDecoration;
        categoryEl.style.textAlign = this.compactRows ? "left" : "right";
        categoryEl.style.whiteSpace = "nowrap";
        categoryEl.style.overflow = "hidden";
        categoryEl.style.textOverflow = "ellipsis";
        grid.appendChild(categoryEl);

        // Track: fill/blocks + overflow highlight + violet target tick
        const track = document.createElement("div");
        track.className = "progress-track";
        track.style.position = "relative";
        track.style.height = `${barHeight}px`;
        track.style.boxSizing = "border-box";
        track.style.minWidth = "0";
        track.style.borderRadius = `${barRadius}px`;
        track.style.background = quantised ? "none" : trackColor;
        if (hc.active) {
            track.style.border = `${hc.borderWidth}px solid ${hc.color}`;
        }

        if (quantised) {
            const blocksEl = document.createElement("div");
            blocksEl.style.position = "absolute";
            blocksEl.style.left = "0";
            blocksEl.style.right = "0";
            blocksEl.style.top = "0";
            blocksEl.style.bottom = "0";
            blocksEl.style.display = "flex";
            blocksEl.style.gap = "min(3px, 2%)";
            for (let i = 0; i < QUANTISED_BLOCKS; i++) {
                const pos = ((i + 0.5) / QUANTISED_BLOCKS) * SCALE;
                const on = pos <= rawPct;
                const over = on && pos > 100;
                const block = document.createElement("span");
                block.style.flex = "1 1 0";
                block.style.minWidth = "0";
                block.style.boxSizing = "border-box";
                block.style.borderRadius = "2px";
                if (!on) {
                    block.style.background = hc.active ? "transparent" : trackColor;
                    block.style.border = hc.active ? `1px solid ${hc.color}` : "none";
                } else if (hc.active) {
                    block.style.background = hc.color;
                } else if (over) {
                    const overHex = mix(signalHex, "#ffffff", 0.45);
                    block.style.background = signalIsDefault ? this.barMark(overHex, markBehind) : overHex;
                    block.style.boxShadow = neon
                        ? neonShadow(signalHex, neonGlow)
                        : glowMix > 0
                            ? `0 0 8px color-mix(in srgb, ${signalHex} 70%, transparent)` : "none";
                } else {
                    block.style.background = signalHex;
                    block.style.boxShadow = neon
                        ? neonShadow(signalHex, neonGlow)
                        : glowMix > 0
                            ? `0 0 5px color-mix(in srgb, ${signalHex} ${glowMix}%, transparent)` : "none";
                }
                blocksEl.appendChild(block);
            }
            track.appendChild(blocksEl);
            this.ledStrips.push(blocksEl);
        } else {
            const fill = document.createElement("div");
            fill.className = "progress-fill";
            fill.style.position = "absolute";
            fill.style.left = "0";
            fill.style.top = "0";
            fill.style.bottom = "0";
            fill.style.width = `${wBase}%`;
            fill.style.borderRadius = `${barRadius}px`;
            fill.style.minWidth = wBase > 0 ? "2px" : "0";
            if (hc.active) {
                fill.style.background = hc.color;
            } else {
                fill.style.background = accentBarGradient(signalHex);
                fill.style.boxShadow = neon
                    ? neonShadow(signalHex, neonGlow)
                    : glowMix > 0
                        ? `0 0 8px color-mix(in srgb, ${signalHex} ${glowMix}%, transparent)` : "none";
            }
            track.appendChild(fill);

            if (hasOver) {
                const over = document.createElement("div");
                over.style.position = "absolute";
                over.style.left = `${TICK_PCT}%`;
                over.style.top = "0";
                over.style.bottom = "0";
                over.style.width = `${wOver}%`;
                over.style.borderRadius = `0 ${barRadius}px ${barRadius}px 0`;
                if (hc.active) {
                    over.style.background = hc.color;
                } else {
                    over.style.background = `linear-gradient(180deg, #ffffff, ${mix(signalHex, "#ffffff", 0.4)} 60%, ${signalHex})`;
                    over.style.boxShadow = neon
                        ? neonShadow(signalHex, neonGlow)
                        : `0 0 12px color-mix(in srgb, ${signalHex} 75%, transparent)`;
                }
                track.appendChild(over);
            }
        }

        // Violet target tick — NEVER a band colour (bandEngine.ts contract).
        const tick = document.createElement("div");
        tick.style.position = "absolute";
        tick.style.left = `${TICK_PCT}%`;
        tick.style.top = "-5px";
        tick.style.bottom = "-5px";
        tick.style.width = "3px";
        tick.style.borderRadius = "2px";
        // Fill off: the tick keeps the forced mode's target token (markTheme) and is held at 3:1 against the
        // track and the row surface. Fill on: targetToken(theme), as before (markTheme === theme).
        const tickHex = this.fillOff ? this.offMark(targetToken(this.markTheme), markBehind) : targetToken(theme);
        tick.style.background = hc.active ? hc.color : tickHex;
        // Deliberately `glowMix`, not the Neon budget: the target tick is a
        // threshold mark, and Neon's flare belongs to the filled portion of
        // the track (see the Neon note above). Do not "fix" this to neonShadow.
        if (!hc.active && glowMix > 0) {
            tick.style.boxShadow = `0 0 6px color-mix(in srgb, ${tickHex} ${glowMix}%, transparent)`;
        }
        track.appendChild(tick);
        grid.appendChild(track);

        // Value wrap: band-tinted percentage + muted actual/target sub-value
        const valueWrap = document.createElement("div");
        valueWrap.style.textAlign = "right";
        // Breathing room against the row's right edge — visible whenever a
        // row background makes the edge a hard line (Neil 2026-07-13).
        valueWrap.style.paddingRight = this.compactRows ? "0" : "10px";
        valueWrap.style.boxSizing = "border-box";
        valueWrap.style.minWidth = "0";
        valueWrap.style.overflowWrap = "anywhere";
        if (this.compactRows) {
            valueWrap.style.textAlign = "left";
        }

        // Bounded geometry, truthful text (NEXUS cycle-10 §4). The track only
        // draws to the 120% scale, but the label must not assert a figure the
        // data never had: 1250/100 read exactly "999%" — in the tooltip too —
        // and -25/100 read "0%" beside a -25 reading. Out-of-range ratios now
        // read as a bound; a negative ratio keeps its sign.
        const roundedPct = Math.round(rawPct);
        const pctText = roundedPct > PCT_DISPLAY_LIMIT
            ? `>${PCT_DISPLAY_LIMIT}%`
            : roundedPct < -PCT_DISPLAY_LIMIT
                ? `<-${PCT_DISPLAY_LIMIT}%`
                : `${roundedPct}%`;
        const pairText = this.readingPair(row);
        rowEl.setAttribute("aria-label", `${row.category || "(Blank)"}: ${pairText ? `${pairText}, ` : ""}${pctText}${row.label ? `, ${row.label}` : ""}`);
        if (valueSettings.showPercentage.value) {
            const pv = document.createElement("div");
            pv.style.fontSize = `${valFontSize}px`;
            pv.style.fontFamily = valuesFontFamily;
            pv.style.fontWeight = valuesWeight;
            pv.style.fontStyle = valuesStyle;
            pv.style.textDecoration = valuesDecoration;
            pv.style.fontFeatureSettings = TABULAR_NUMS;
            pv.style.lineHeight = "1.2";
            // An fx / "set for this row" resolved colour is DATA and is EXEMPT
            // from the forced-mode override entirely (#819 rule 3), decided by
            // the one shared test above; the card-level constant is a pane INK
            // and runs the shared law, whose mode default here is the
            // band-derived ink.
            const pctColor = hc.active ? hc.color
                : valuesIsFx ? resolvedValuesColor
                    : this.guardInk(setValuesColor, this.inkOn(rowSurfaceHex, signalHex), codex,
                        valuesAuthorSet, rowSurfaceHex);
            pv.style.color = pctColor;
            inks.push(pctColor);
            // Neon: the row's headline readout flares in ITS OWN hue. It is a
            // band-coloured readout — the verdict restated as a number — so it
            // is SEMANTIC (#819 rule 1) and the flare colour never tints it.
            // The actual/target sub-value below is body text and never flares.
            pv.style.textShadow = neon ? neonShadow(pctColor, neonGlow) : "";
            const glyph = hc.active && rowBand ? `${statusGlyph(rowBand)} ` : "";
            pv.textContent = glyph + pctText;
            valueWrap.appendChild(pv);

            // v3 motion: settle the percentage once when its displayed
            // text changes for this category (skipped under
            // prefers-reduced-motion — see motion.ts).
            const lastPct = this.lastPctByCategory.get(row.category);
            if (lastPct !== pctText) {
                settle(pv, [
                    { opacity: 0.35, transform: "translateY(2px)" },
                    { opacity: 1, transform: "translateY(0)" },
                ], { duration: 200 });
                this.lastPctByCategory.set(row.category, pctText);
            }
        }

        if (valueSettings.showValues.value && pairText) {
            const sub = document.createElement("div");
            sub.style.fontSize = `${valFontSize}px`;
            sub.style.fontFamily = valuesFontFamily;
            sub.style.fontWeight = valuesWeight;
            sub.style.fontStyle = valuesStyle;
            sub.style.textDecoration = valuesDecoration;
            sub.style.color = subValueColor;
            inks.push(subValueColor);
            sub.style.fontFeatureSettings = TABULAR_NUMS;
            // one formatter for the pair, the tooltip and the accessible name (review 2 finding 2)
            sub.textContent = pairText;
            valueWrap.appendChild(sub);
        }
        grid.appendChild(valueWrap);

        rowEl.appendChild(grid);

        // Optional label subtitle (pre-existing "label" data role — not
        // part of the v2 board grammar, kept unchanged below the row so a
        // saved report bound to it still shows the text/colour/font).
        if (row.label) {
            const labelEl = document.createElement("div");
            labelEl.className = "progress-label";
            labelEl.textContent = row.label;
            labelEl.style.fontSize = `${lblFontSize}px`;
            labelEl.style.color = labelColor;
            inks.push(labelColor);
            labelEl.style.fontFamily = labelFontFamily;
            labelEl.style.fontWeight = labelWeight;
            labelEl.style.fontStyle = labelStyle;
            labelEl.style.textDecoration = labelDecoration;
            rowEl.appendChild(labelEl);
        }

        // Tooltip on hover
        rowEl.style.cursor = "pointer";
        this.listenRow(rowEl, "mousemove", (e: MouseEvent) => {
            const currentText = this.formatReading(row.currentValue, row.currentFormat, true);
            const maxText = this.formatReading(row.maxValue, row.maxFormat, true);
            // F1: an absent reading is left out, never shown as a lone prefix or unit
            const tooltipItems: VisualTooltipDataItem[] = [
                { displayName: "Category", value: row.category },
                ...(currentText ? [{ displayName: "Current", value: currentText }] : []),
                ...(maxText ? [{ displayName: "Max", value: maxText }] : []),
                { displayName: "Progress", value: pctText }
            ];
            if (row.label) {
                tooltipItems.push({ displayName: "Label", value: row.label });
            }
            // item 3: the card was too small for the axis, so the tooltip states its scale
            if (this.axisShed) {
                tooltipItems.push({ displayName: "Scale", value: `0 to ${SCALE}% of target` });
            }
            this.tooltipService.show({
                coordinates: [e.clientX, e.clientY],
                isTouchEvent: false,
                dataItems: tooltipItems,
                identities: row.selectionId ? [row.selectionId] : []
            });
        });
        this.listenRow(rowEl, "mouseleave", () => {
            this.tooltipService.hide({ isTouchEvent: false, immediately: false });
        });

        // Cross-filtering on click
        this.listenRow(rowEl, "contextmenu", (e: MouseEvent) => {
            this.selectionManager.showContextMenu(row.selectionId || {}, { x: e.clientX, y: e.clientY });
            e.preventDefault();
            e.stopPropagation();
        });
        this.listenRow(rowEl, "click", (e: MouseEvent) => {
            if (row.selectionId) this.selectRow(row.selectionId, e.ctrlKey || e.metaKey || e.shiftKey);
            e.stopPropagation();
        });
        this.listenRow(rowEl, "keydown", (e: KeyboardEvent) => {
            if (e.key === "Enter" || e.key === " ") {
                if (row.selectionId) this.selectRow(row.selectionId, e.ctrlKey || e.metaKey || e.shiftKey);
            } else if (e.key === "ContextMenu" || (e.shiftKey && e.key === "F10")) {
                const rect = rowEl.getBoundingClientRect();
                this.selectionManager.showContextMenu(row.selectionId || {}, { x: rect.x + rect.width / 2, y: rect.y + rect.height / 2 });
            } else {
                return;
            }
            e.preventDefault();
            e.stopPropagation();
        });

        this.rowSelection.push({ el: rowEl, id: row.selectionId, inks, surface: rowSurfaceHex });
        return rowEl;
    }

    /** Fix round 5 P6: Ctrl, Shift (or Cmd) adds a row to the selection; a plain click selects only that row, and
     *  on the only selected row clears the selection. */
    private selectRow(id: ISelectionId, multi: boolean): void {
        const ids = (this.selectionManager.getSelectionIds() || []) as ISelectionId[];
        if (!multi && ids.length === 1 && ids[0]?.equals?.(id)) {
            void this.selectionManager.clear();
            this.applySelection([]);
            return;
        }
        void this.selectionManager.select(id, multi).then((now) => this.applySelection(now as ISelectionId[]));
    }

    /** Fix round 5 P6: the dimming for a selection (the selection manager's own when none is passed). With no
     *  selection nothing is written, so an unselected card is exactly as before. High contrast draws no opacity
     *  (it would break the system contrast): the selected rows carry an inset bar in the system foreground. */
    private applySelection(ids?: ISelectionId[]): void {
        if (this.destroyed) return;
        const sel = (ids ?? this.selectionManager.getSelectionIds() ?? []) as ISelectionId[];
        const active = sel.length > 0;
        if (!active && !this.selectionShown) return;
        this.selectionShown = active;
        const cue = this.isHighContrast ? this.colorPalette.foreground.value : null;
        const memo = new Map<string, number>();
        for (const r of this.rowSelection) {
            const selected = active && !!r.id && sel.some((s) => !!s && r.id.equals(s));
            if (!active || selected) r.el.style.removeProperty("opacity");
            if (cue) {
                if (selected) r.el.style.boxShadow = `inset 4px 0 0 0 ${cue}`;
                else r.el.style.removeProperty("box-shadow");
                continue;
            }
            if (!active || selected) continue;
            const key = `${r.surface}|${r.inks.join("|")}`;
            let a = memo.get(key);
            if (a === undefined) memo.set(key, a = this.dimOpacity(r.inks, r.surface));
            r.el.style.opacity = String(a);
        }
    }

    /** Microsoft's 0.4, raised in 0.05 steps until every text ink on the row reads at 3:1 or more against the row
     *  surface it sits on, both seen through the opacity over the card (an ink already under 3:1 keeps its own
     *  contrast). The colours themselves are never changed. */
    private dimOpacity(inks: string[], surface: string): number {
        const behind = this.themeBaseHex;
        for (let step = 8; step < 20; step++) {
            const a = step / 20;
            const seen = (hex: string): string => compositeOver(hex, (1 - a) * 100, behind);
            const back = seen(surface);
            if (inks.every((ink) => contrastRatio(seen(ink), back) >= Math.min(3, contrastRatio(ink, surface)))) return a;
        }
        return 1;
    }

    private listenRow<K extends keyof HTMLElementEventMap>(
        element: HTMLElement, type: K, listener: (event: HTMLElementEventMap[K]) => void
    ): void {
        element.addEventListener(type, listener);
        this.rowListeners.push(() => element.removeEventListener(type, listener));
    }

    private releaseRowListeners(): void {
        this.rowListeners.splice(0).forEach(remove => remove());
    }

    /** The shared forcedInk guard for a card-level TEXT colour. Desktop round 8 (owner rule 2026-11-23, superseding
     *  review 2 finding 6's "an author-set colour survives a forced mode verbatim"): under Codex Theme Dark / Light an
     *  explicit colour is kept only where it reads 4.5:1 on the surface it actually sits on (`surfaceHex`: the row
     *  surface for row text), else the mode's ink; an untouched default takes the mode's ink; Automatic paints the set
     *  colour (forcedInk). A per-row fx / "set for this row" colour is DATA and never comes here. Callers keep high
     *  contrast ahead of this. */
    private guardInk(userHex: string, modeDefaultHex: string, codex: ResolvedCodexTheme, authorSet: boolean, surfaceHex?: string): string {
        return forcedInk(userHex, modeDefaultHex, codex, !authorSet, surfaceHex ?? codex?.surfaceHex);
    }

    /** The same rule through the chrome guard (forcedChrome): a set Track Colour is kept verbatim, exactly as
     *  Automatic paints it. */
    private guardChrome(userHex: string, modeTokenHex: string, codex: ResolvedCodexTheme, isDefault: boolean, authorSet = false): string {
        if (authorSet) return userHex;
        return forcedChrome(userHex, modeTokenHex, codex, isDefault);
    }

    /** Review 2 finding 6, review 3 item C: a card-level colour the author set, i.e. saved in the report. Power BI saves
     *  a property only once the author picks it, so a colour picked equal to its pane default counts as set too.
     *  A whole-card rule's result arrives the same way. (`value` and `defaultHex` are kept for the call sites' reading;
     *  presence alone decides.) */
    private authorSet(objectName: string, propertyName: string, value: string | undefined, defaultHex: string): boolean {
        void defaultHex;
        const saved = this.lastUpdateOptions?.dataViews?.[0]?.metadata?.objects?.[objectName]?.[propertyName];
        return !!saved && !!value;
    }

    /** Review 2 finding 5: the colour a conditional-formatting rule evaluated for THIS row (its category identity's
     *  objects, bound in parseData), or null when the row carries none. */
    /** Desktop 2026-11-28 (Lyra, test-report-a0940f5b): Power BI Desktop saves a CONSTANT text-colour swatch under the
     *  all-instances wildcard selector only, so metadata.objects carries nothing, authorSet() reads "untouched", and
     *  every row arrives with the same per-instance colour, which the fx/rowColor path painted verbatim. #F5F5F5
     *  values on forced Light vanished. A colour identical on every row is the author's constant ink, not a rule:
     *  under a forced mode it takes the shared guard like a saved swatch. Automatic is unchanged. "" when the rows
     *  differ, any row lacks the property, or the mode is Automatic. */
    private wildcardConstantInk(objectName: string, propertyName: string, codex: ResolvedCodexTheme | null): string {
        if (!codex || codex.mode === "auto" || this.allRows.length === 0) return "";
        const key = objectName + "." + propertyName;
        const hit = this.wildcardInkCache.get(key);
        if (hit !== undefined) return hit;
        let common = "";
        for (const r of this.allRows) {
            const c = this.rowColor(r, objectName, propertyName);
            if (!c || (common && c.toLowerCase() !== common.toLowerCase())) { common = ""; break; }
            common = c;
        }
        this.wildcardInkCache.set(key, common);
        return common;
    }

    private rowColor(row: BarRow, objectName: string, propertyName: string): string | null {
        const color = (row.objects?.[objectName]?.[propertyName] as powerbi.Fill | undefined)?.solid?.color;
        return typeof color === "string" && color ? color : null;
    }

    /** A DEFAULT bar or LED colour, held at >= 3:1 (review 3 item D): with Show Background off against the track and
     *  the row surface it borders (as before); with a Background painted under 100% transparency against the track it
     *  sits in (a light track on a dark painted card cannot hold 3:1 against both). At 100% (nothing painted, every
     *  legacy report) and in high contrast the colour is unchanged. Never called with a user-set or fx colour. */
    private barMark(hex: string, behind: string[]): string {
        if (!this.barGuard) return hex;
        return holdMarkContrast(hex, this.fillOff ? behind : behind.slice(0, 1));
    }

    /** Fill off only: a DEFAULT mark colour held at >= 3:1 against everything it borders (src/markContrast.ts).
     *  Fill on, or high contrast: the colour unchanged. Never called with a user-set or fx colour. */
    private offMark(hex: string, behind: string[]): string {
        if (!this.fillOff) return hex;
        return holdMarkContrast(hex, behind);
    }

    /** The Neon flare colour for the corner brackets: a Flare Colour the report set is painted as set; the
     *  default flare is a default mark (offMark). */
    private offFlare(flareHex: string | undefined, pageHex: string): string | undefined {
        if (!flareHex || !this.fillOff) return flareHex;
        if (this.lastUpdateOptions?.dataViews?.[0]?.metadata?.objects?.codexTheme?.neonColor) return flareHex;
        return holdMarkContrast(flareHex, [pageHex]);
    }

    /** Fill off only: a DEFAULT chrome colour (css as painted, at `opacity`) held at >= 1.3:1 against the surface it
     *  sits on. Returns null when nothing needs to change (fill on, already separating, or not a plain colour). */
    private offChrome(css: string, surfaceHex: string, opacity = 1): string | null {
        if (!this.fillOff) return null;
        const seen = seenOver(css, surfaceHex, opacity);
        if (!seen) return null;
        const held = holdChromeContrast(seen, surfaceHex);
        return held === seen ? null : held;
    }

    private inkOn(surface: string, preferred: string): string {
        const ink = contrastInk(surface, "#000000", "#ffffff");
        for (let step = 0; step <= 10; step++) {
            const candidate = mix(preferred, ink, step / 10);
            if (contrastRatio(candidate, surface) >= 4.5) return candidate;
        }
        return ink;
    }

    private mutedOn(surface: string): string {
        return mutedInk(contrastInk(surface, "#000000", "#ffffff"), surface);
    }

    /** A category or Label value as text (round 4 follow-up F2, F3): null when blank; a number prints through the
     *  column's model format, and one that is not finite, or whose format prints nothing for it, is blank. */
    private fieldText(value: powerbi.PrimitiveValue | undefined, format: string | undefined): string | null {
        if (value === null || value === undefined) return null;
        if (typeof value !== "number") return String(value);
        if (!Number.isFinite(value)) return null;
        const text = formatModelNumber(value, format, this.host.locale);
        return text.trim() ? text : null;
    }

    /** Round 4 follow-up F1: the value pair as drawn, read and announced. An absent value side removes the whole
     *  pair (""); an absent target side leaves the value alone, with the unit the pair would have closed with. */
    private readingPair(row: BarRow): string {
        const current = this.formatReading(row.currentValue, row.currentFormat);
        if (!current) return "";
        const max = this.formatReading(row.maxValue, row.maxFormat, true);
        return max ? `${current} / ${max}` : this.formatReading(row.currentValue, row.currentFormat, true);
    }

    /** One reading with the Value Prefix (and the Value Unit when asked). "" when the model format prints nothing
     *  for the number (F1: `#` with 0, an empty zero section, a section of spaces): the reading is absent, so no
     *  prefix or unit stands alone. */
    private formatReading(value: number, format: string | undefined, includeUnit = false): string {
        const settings = this.formattingSettings.valueSettingsCard;
        const prefix = settings.valuePrefix.value || "";
        // F2: a non-finite number is a blank reading; "NaN" / "Infinity" never reach the card
        if (!Number.isFinite(value)) return "";
        const formatted = formatModelNumber(value, format, this.host.locale);
        if (!formatted.trim()) return "";
        let text = formatted;
        // A model currency symbol and the same explicit prefix are one unit.
        const unsigned = text.startsWith("-") ? text.slice(1) : text;
        if (prefix && !unsigned.startsWith(prefix)) {
            text = text.startsWith("-") ? `-${prefix}${unsigned}` : `${prefix}${text}`;
        }
        const unit = includeUnit ? settings.valueUnit.value : "";
        // Review 2 finding 2: a saved unit the model format already prints (`0.0%` with unit "%", `0.0" kg"`
        // with "kg") is printed once. The match is on the model's own text, trimmed and case-sensitive; a unit
        // on a unitless model still prints.
        return unit && !modelPrintsUnit(formatted, unit) ? `${text} ${unit}` : text;
    }

    /** Render the non-chart state: the value fields are not bound (or there is no data view), or both are bound
     *  and no row holds a valid reading (`noValidValues`). */
    private renderEmptyState(hc: ReturnType<typeof applyHighContrast>, noValidValues: boolean): void {
        this.container.className = "progress-bar-card-container";
        const t = (key: string): string => this.localizationManager.getDisplayName(key);
        const empty = document.createElement("div");
        empty.className = "progress-empty";

        const iconEl = document.createElement("div");
        iconEl.className = "progress-empty-icon";
        iconEl.textContent = "☰";
        empty.appendChild(iconEl);

        const textEl = document.createElement("div");
        textEl.className = "progress-empty-text";
        // Review 2 finding 4: one value role bound names only the missing one (full, short and accessible
        // message alike); nothing bound keeps today's prompt.
        const missingOne = !noValidValues && this.currentBound !== this.maxBound
            ? t(this.currentBound ? "Visual_Field_MaxValue" : "Visual_Field_CurrentValue") : null;
        if (!noValidValues) textEl.appendChild(document.createTextNode(t("Visual_EmptyState_Prefix")));
        const fields: HTMLElement[] = [];
        if (missingOne) {
            const only = document.createElement("strong");
            only.textContent = missingOne;
            textEl.appendChild(only);
            fields.push(only);
            textEl.appendChild(document.createTextNode(" " + t("Visual_EmptyState_SuffixOne")));
        } else {
            const b1 = document.createElement("strong");
            b1.textContent = t("Visual_Field_CurrentValue");
            textEl.appendChild(b1);
            textEl.appendChild(document.createTextNode(" " + t("Visual_EmptyState_And") + " "));
            const b2 = document.createElement("strong");
            b2.textContent = t("Visual_Field_MaxValue");
            textEl.appendChild(b2);
            fields.push(b1, b2);
            textEl.appendChild(document.createTextNode(" " + t(noValidValues ? "Visual_NoValid_Suffix" : "Visual_EmptyState_Suffix")));
        }
        empty.appendChild(textEl);

        if (this.isHighContrast) {
            iconEl.style.color = this.colorPalette.foreground.value;
            iconEl.style.opacity = "1";
            textEl.style.color = this.colorPalette.foreground.value;
            fields.forEach(field => field.style.color = this.colorPalette.foreground.value);
        } else {
            const ink = this.mutedOn(this.themeBaseHex);
            iconEl.style.color = ink;
            iconEl.style.opacity = "1";
            textEl.style.color = ink;
            fields.forEach(field => field.style.color = ink);
        }

        this.container.appendChild(empty);
        // The empty state re-applies the signature AFTER update()'s own
        // high-contrast-aware call (~:221), so omitting hcActive/hcColor here
        // silently overwrote the resolved foreground with the muted brand
        // violet: measured rgb(143, 138, 184) at opacity 0.4 on a black
        // high-contrast page, while the populated card correctly painted
        // rgb(255, 255, 255). Route the same palette the rest of the empty
        // state already uses (iconEl/textEl above) — the resolver's own
        // "high contrast outranks muted" branch (cardSignatureSettings.ts)
        // cannot fire unless hcActive reaches it. glowMix 0 keeps high
        // contrast glow-free exactly as update() does.
        applyCardSignature(this.cornerSignature, this.formattingSettings?.cardSignature, {
            autoHex: "#00d9ff",
            flareHex: flareHexFor(this.codex),
            hcActive: hc.active,
            hcColor: hc.color,
            mirror: true,
            glowMix: 0,
            muted: true,
        });
        this.cornerSignature?.elements.forEach((el) => this.container.appendChild(el));
        const message = textEl.textContent || "";
        this.fitEmptyState(empty, iconEl, textEl, message,
            noValidValues ? `${message} ${t("Visual_NoValid_Detail")}` : message,
            missingOne ? `${t("Visual_EmptyState_Prefix")}${missingOne}` : t(noValidValues ? "Visual_NoValid_Short" : "Visual_EmptyState_Short"));
    }

    /** Non-chart states never scroll the card (Desktop round 2, item 2). A message that fits keeps today's DOM.
     *  Otherwise the full explanation becomes the state's accessible name and the state steps down until it
     *  fits: a compact panel, no icon, a shorter one-line message (ellipsis, the full message as its tooltip),
     *  the title shed (kept as the card's aria-label), no panel padding, and last no visible message. Every
     *  step leaves each piece of text whole or absent. */
    private fitEmptyState(empty: HTMLElement, iconEl: HTMLElement, textEl: HTMLElement, message: string, explanation: string, short: string): void {
        const c = this.container;
        const cardFits = (): boolean => c.scrollHeight <= c.clientHeight && c.scrollWidth <= c.clientWidth;
        if (cardFits()) return;
        // Review 3 finding 6: the card not scrolling is not enough (a flex child shrinks and clips its text while the
        // card still passes). Each piece of text shown must be drawn whole: its own box holds all of its lines, and
        // that box lies inside every clipping box around it (the panel when it clips, the card). An ellipsis (the
        // short message, the one-line title) is a whole, intended form.
        const whole = (el: HTMLElement | null): boolean => {
            if (!el || el.style.display === "none" || !el.getClientRects().length) return true;
            if (el.scrollHeight > el.clientHeight + 0.5) return false;
            const b = el.getBoundingClientRect();
            for (const box of [empty, c]) {
                if (getComputedStyle(box).overflowY === "visible") continue;
                const r = box.getBoundingClientRect();
                const top = r.top + box.clientTop, bottom = top + box.clientHeight;
                if (b.top < top - 0.5 || b.bottom > bottom + 0.5) return false;
            }
            return true;
        };
        const fits = (): boolean => cardFits() && whole(textEl) && whole(iconEl);
        empty.setAttribute("role", "note");
        empty.setAttribute("aria-label", explanation);
        // Review 3 finding 7: the note's name already carries the whole explanation; the visible icon and message are
        // hidden from assistive technology so it is read once.
        iconEl.setAttribute("aria-hidden", "true");
        textEl.setAttribute("aria-hidden", "true");
        const title = this.fitTitle();
        const steps: Array<() => void> = [
            () => { empty.style.padding = "4px 0"; empty.style.gap = "4px"; },
            () => { iconEl.style.display = "none"; },
            // review 3 finding 6: a title that wraps to two lines once no single word is too wide for it would take
            // the message's room at the next pixel; it goes to one line (ellipsis, full text on hover) first
            () => {
                if (!title || title.style.whiteSpace === "nowrap") return;
                title.style.whiteSpace = "nowrap";
                title.style.overflow = "hidden";
                title.style.textOverflow = "ellipsis";
                title.title = title.textContent || "";
            },
            () => {
                textEl.textContent = short;
                textEl.title = message;
                textEl.style.whiteSpace = "nowrap";
                textEl.style.overflow = "hidden";
                textEl.style.textOverflow = "ellipsis";
                textEl.style.maxWidth = "100%";
                textEl.style.alignSelf = "stretch";
            },
            () => {
                if (!title) return;
                c.setAttribute("aria-label", title.textContent || "");
                this.fitLabelled = true;
                title.style.display = "none";
            },
            () => { empty.style.padding = "0"; },
            () => { textEl.style.display = "none"; },
        ];
        for (const step of steps) {
            if (fits()) break;
            step();
        }
        // below the corner signature's own size (about 52 px) nothing is left to shed: draw at the height
        // that holds it and scale down to the card, as the populated card does (fitRows)
        if (!fits()) {
            const boxW = this.target.clientWidth || c.offsetWidth, boxH = this.target.clientHeight || c.offsetHeight;
            const needed = Math.max(c.scrollHeight, boxH);
            const scale = Math.min(1, boxH / needed);
            c.style.width = `${boxW / scale}px`;
            c.style.height = `${needed}px`;
            c.style.transformOrigin = "0 0";
            c.style.transform = `scale(${scale})`;
            this.fitScaled = true;
        }
    }

    public destroy(): void {
        if (this.destroyed) return;
        this.destroyed = true;
        // Drop the in-flight licence check FIRST: its redraw callback replays
        // update() against a torn-down target otherwise (NEXUS lifecycle finding).
        this.licenseGate.dispose();
        this.lastUpdateOptions = null;
        this.releaseRowListeners();
        this.target?.removeEventListener("contextmenu", this.onContextMenu);
        this.target?.removeEventListener("click", this.onEmptyClick);
        this.lastPctByCategory.clear();
        this.fixedColorHelper = null;
        this.valuesColorHelper = null;
        this.cornerSignature?.destroy();
        this.cornerSignature = null;
        this.container?.remove();
        this.container = null;
        this.target = null;
    }

    /**
     * Returns properties pane formatting model content hierarchies,
     * properties and latest formatting values.
     */
    public getFormattingModel(): powerbi.visuals.FormattingModel {
        this.formattingSettings.codexTheme.reveal();
        return this.formattingSettingsService.buildFormattingModel(this.formattingSettings);
    }
}
