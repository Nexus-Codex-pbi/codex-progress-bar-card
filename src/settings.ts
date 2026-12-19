"use strict";

import powerbi from "powerbi-visuals-api";

import { formattingSettings } from "powerbi-visuals-utils-formattingmodel";

import FormattingSettingsCard = formattingSettings.SimpleCard;
import FormattingSettingsSlice = formattingSettings.Slice;
import FormattingSettingsModel = formattingSettings.Model;

import { BackgroundSettings } from "./shared/backgroundSettings";
import { CodexThemeSettings } from "./shared/codexThemeSettings";
import { BorderSettings } from "./shared/borderSettings";
import { groupFromCard, PaneCard } from "./paneLayout";
import { TitleSettings } from "./shared/titleSettings";
import { LicenceSettings } from "./shared/licenceSettings";
import { alignSlice, alignSelfFor, textAlignFor, makeFontControl } from "./shared/textFormatting";
import { CardSignatureSettings } from "./shared/cardSignatureSettings";
import { PADDING_DEFAULTS, PADDING_MAX, PADDING_MIN } from "./padding";

const ConstantOrRule = powerbi.VisualEnumerationInstanceKinds.ConstantOrRule;

// TitleSettings + text-formatting helpers now live in _shared/formatting/
// (D-13, D-14). Re-exported so visual.ts can import them from "./settings"
// (stable import path).
export { TitleSettings, alignSlice, alignSelfFor, textAlignFor };

/**
 * Bar Settings Card — controls bar dimensions and layout
 */
class BarSettingsCard extends FormattingSettingsCard {
    barHeight = new formattingSettings.NumUpDown({
        name: "barHeight",
        displayName: "Bar Height",
        description: "Height of the progress bar in pixels",
        value: 12
    });

    barRadius = new formattingSettings.NumUpDown({
        name: "barRadius",
        displayName: "Bar Radius",
        description: "Corner radius of the progress bar",
        value: 6
    });

    trackColor = new formattingSettings.ColorPicker({
        name: "trackColor",
        displayName: "Track Colour",
        description: "Background colour of the bar track",
        value: { value: "#eee9dc" },
        instanceKind: ConstantOrRule
    });

    layout = new formattingSettings.ItemDropdown({
        name: "layout",
        displayName: "Layout",
        description: "Display as vertical list or responsive grid",
        items: [
            { displayName: "List", value: "list" },
            { displayName: "Grid", value: "grid" }
        ],
        value: { displayName: "List", value: "list" }
    });

    // Grid layout column count — 0 = Auto (by width: >=800px 3, >=480px 2,
    // else 1; the pre-existing behaviour). Neil 2026-07-12: wide visuals
    // "chopped to a compact bar set" with no way to pin the count.
    gridColumns = new formattingSettings.NumUpDown({
        name: "gridColumns",
        displayName: "Columns (grid)",
        description: "Number of grid columns; 0 = automatic by width",
        value: 0
    });

    rowHeight = new formattingSettings.NumUpDown({
        name: "rowHeight",
        displayName: "Row Height",
        description: "Height of each row in pixels",
        value: 48
    });

    rowBackground = new formattingSettings.ColorPicker({
        name: "rowBackground",
        displayName: "Row Background",
        description: "Background colour for each row (grid mode card background)",
        value: { value: "" },
        instanceKind: ConstantOrRule
    });

    // v2 board look (Plan 16): optional quantised LED-block track render
    // (discrete segments, brightening past the target tick) as an
    // alternative to the default solid gradient fill. Defaults OFF/false —
    // the board presents both as equally-valid options side by side, not
    // one as canonical, so this ships as a genuinely optional toggle
    // rather than a forced new default (bounded, documented choice).
    quantisedMode = new formattingSettings.ToggleSwitch({
        name: "quantisedMode",
        displayName: "Quantised (LED) Mode",
        description: "Render the track as discrete LED-style blocks instead of a solid fill",
        value: false
    });

    name: string = "barSettings";
    displayName: string = "Bar Settings";
    slices: Array<FormattingSettingsSlice> = [
        this.barHeight,
        this.barRadius,
        this.trackColor,
        this.layout,
        this.gridColumns,
        this.rowHeight,
        this.rowBackground,
        this.quantisedMode
    ];
}

/**
 * Zone Settings Card — controls colour mode and thresholds
 */
class ZoneSettingsCard extends FormattingSettingsCard {
    colorMode = new formattingSettings.ItemDropdown({
        name: "colorMode",
        displayName: "Colour Mode",
        description: "Fixed colour or zoned thresholds",
        items: [
            { displayName: "Fixed", value: "fixed" },
            { displayName: "Zoned", value: "zoned" }
        ],
        value: { displayName: "Zoned", value: "zoned" }
    });

    // Goal versus limit, stated explicitly (NEXUS cycle-10 §1). The bar's
    // colour law needs to know what the Max Value MEANS before it can judge
    // a reading against it: reaching a goal is good, reaching a limit is
    // not. "Goal" is the default and is exactly the behaviour every shipped
    // report already has — at/over Max is the safe colour. "Limit" mirrors
    // the same two thresholds so a capacity reading over its rated maximum
    // reads as danger instead of success.
    maxValueMeaning = new formattingSettings.ItemDropdown({
        name: "maxValueMeaning",
        displayName: "Max Value is",
        description: "Goal: higher is better, reaching Max is good. Limit: Max is a ceiling, reaching it is bad",
        items: [
            { displayName: "Goal", value: "goal" },
            { displayName: "Limit", value: "limit" }
        ],
        value: { displayName: "Goal", value: "goal" }
    });

    fixedColor = new formattingSettings.ColorPicker({
        name: "fixedColor",
        displayName: "Fixed Colour",
        description: "Bar colour when using fixed mode",
        value: { value: "#130064" },
        instanceKind: ConstantOrRule
    });

    // MIGRATION (NEXUS cycle-10 §1). The v2 board look replaced these two
    // controls with the shared band(value,target) ratio law and left them
    // editable but inert: the pane offered 60 and 25 while the renderer
    // judged every row at 90 and 100, so an edit changed nothing. They are
    // read again by the render path, and their DEFAULTS now state the law
    // that has actually been shipping — 100 and 90 — so an untouched report
    // renders exactly the colours it renders today and a report that DID
    // move a threshold finally gets what it asked for. Direction comes from
    // maxValueMeaning above: Goal reads at/over the upper threshold as safe,
    // Limit reads it as danger. safeColor/warningColor/dangerColor are
    // unchanged and still fully honoured (D-16).
    safeMax = new formattingSettings.NumUpDown({
        name: "safeMax",
        displayName: "Upper Threshold (%)",
        description: "Percentage of Max at or above which a Goal is met (green) — or a Limit is breached (red)",
        value: 100
    });

    warningMax = new formattingSettings.NumUpDown({
        name: "warningMax",
        displayName: "Lower Threshold (%)",
        description: "Percentage of Max at or above which the bar enters the warning band (amber)",
        value: 90
    });

    safeColor = new formattingSettings.ColorPicker({
        name: "safeColor",
        displayName: "Safe Colour",
        description: "Colour for the safe zone",
        value: { value: "#007064" },
        instanceKind: ConstantOrRule
    });

    warningColor = new formattingSettings.ColorPicker({
        name: "warningColor",
        displayName: "Warning Colour",
        description: "Colour for the warning zone",
        value: { value: "#d4920a" },
        instanceKind: ConstantOrRule
    });

    dangerColor = new formattingSettings.ColorPicker({
        name: "dangerColor",
        displayName: "Danger Colour",
        description: "Colour for the danger zone",
        value: { value: "#e60e22" },
        instanceKind: ConstantOrRule
    });

    name: string = "zoneSettings";
    displayName: string = "Zone Settings";
    slices: Array<FormattingSettingsSlice> = [
        this.colorMode,
        this.maxValueMeaning,
        this.fixedColor,
        this.safeMax,
        this.warningMax,
        this.safeColor,
        this.warningColor,
        this.dangerColor
    ];
}

/**
 * Value Settings Card — controls value display and formatting
 */
class ValueSettingsCard extends FormattingSettingsCard {
    showPercentage = new formattingSettings.ToggleSwitch({
        name: "showPercentage",
        displayName: "Show Percentage",
        description: "Display percentage text on the bar",
        value: true
    });

    showValues = new formattingSettings.ToggleSwitch({
        name: "showValues",
        displayName: "Show Values",
        description: "Display current / max values",
        value: true
    });

    valuePrefix = new formattingSettings.TextInput({
        name: "valuePrefix",
        displayName: "Value Prefix",
        description: "Prefix prepended to values (e.g. $)",
        value: "",
        placeholder: "$"
    });

    valueUnit = new formattingSettings.TextInput({
        name: "valueUnit",
        displayName: "Value Unit",
        description: "Unit label appended to values (e.g. kg)",
        // Owner decision 2026-11-19: no unit unless the report sets one (a count or an amount is not in kg)
        value: "",
        placeholder: "No unit"
    });

    fontSize = new formattingSettings.NumUpDown({
        name: "fontSize",
        displayName: "Font Size",
        description: "Font size for all text",
        value: 12
    });

    categoryColor = new formattingSettings.ColorPicker({
        name: "categoryColor",
        displayName: "Category Color",
        description: "Color of the category name text",
        value: { value: "#1a1a1a" },
        instanceKind: ConstantOrRule
    });

    // Category label text — FontControl composite reuses the existing
    // "categoryFontSize" property name (D-06/D-07: additive-only, no
    // schema rename; the "0 = use main font size" convention on
    // categoryFontSize is preserved unchanged in visual.ts) alongside NEW
    // sibling properties (family/bold/italic/underline). Bold defaults
    // true to match the pre-existing CSS-hardcoded font-weight:600 on
    // .progress-category (render-nothing-default parity — weightFor idiom
    // in visual.ts).
    private categoryFontBundle = makeFontControl("category", { fontSize: 0, bold: true });
    categoryFontFamily = this.categoryFontBundle.fontFamily;
    categoryFontSize = this.categoryFontBundle.fontSize;
    categoryBold = this.categoryFontBundle.bold;
    categoryItalic = this.categoryFontBundle.italic;
    categoryUnderline = this.categoryFontBundle.underline;
    categoryFont = this.categoryFontBundle.control;

    valuesColor = new formattingSettings.ColorPicker({
        name: "valuesColor",
        displayName: "Values Color",
        description: "Color of the values text (current/max and percentage)",
        value: { value: "#5e5d5a" },
        instanceKind: ConstantOrRule
    });

    // Values text (current/max + percentage) — reuses "valuesFontSize"
    // ("0 = use main font size" convention preserved); Bold defaults false
    // (off-state renders the pre-existing unset/normal font-weight — no
    // font-weight was ever hardcoded on .progress-values).
    private valuesFontBundle = makeFontControl("values", { fontSize: 0, bold: false });
    valuesFontFamily = this.valuesFontBundle.fontFamily;
    valuesFontSize = this.valuesFontBundle.fontSize;
    valuesBold = this.valuesFontBundle.bold;
    valuesItalic = this.valuesFontBundle.italic;
    valuesUnderline = this.valuesFontBundle.underline;
    valuesFont = this.valuesFontBundle.control;

    labelColor = new formattingSettings.ColorPicker({
        name: "labelColor",
        displayName: "Label Color",
        description: "Color of the subtitle label text",
        value: { value: "#8a8985" },
        instanceKind: ConstantOrRule
    });

    // Optional subtitle "label" text — brand-new dedicated font composite
    // (this surface had NO independent size/family/style controls before;
    // it derived its size from valuesFontSize - 2, clamped to a 9px
    // minimum). "0 = use the pre-existing derived size" preserves that
    // exact prior behaviour at default; Bold defaults false (no
    // font-weight was ever hardcoded on .progress-label).
    private labelFontBundle = makeFontControl("label", { fontSize: 0, bold: false });
    labelFontFamily = this.labelFontBundle.fontFamily;
    labelFontSize = this.labelFontBundle.fontSize;
    labelBold = this.labelFontBundle.bold;
    labelItalic = this.labelFontBundle.italic;
    labelUnderline = this.labelFontBundle.underline;
    labelFont = this.labelFontBundle.control;

    name: string = "valueSettings";
    displayName: string = "Value Settings";
    slices: Array<FormattingSettingsSlice> = [
        this.showPercentage,
        this.showValues,
        this.valuePrefix,
        this.valueUnit,
        this.fontSize,
        this.categoryFont,
        this.categoryColor,
        this.valuesFont,
        this.valuesColor,
        this.labelFont,
        this.labelColor
    ];
}

/**
 * Axis Titles Card
 */
class AxisSettingsCard extends FormattingSettingsCard {
    showAxisTitles = new formattingSettings.ToggleSwitch({
        name: "showAxisTitles",
        displayName: "Show Axis Titles",
        description: "Display titles below X axis (values) and beside Y axis (categories)",
        value: false
    });

    xAxisTitle = new formattingSettings.TextInput({
        name: "xAxisTitle",
        displayName: "X Axis Title",
        placeholder: "X axis title",
        value: ""
    });

    yAxisTitle = new formattingSettings.TextInput({
        name: "yAxisTitle",
        displayName: "Y Axis Title",
        placeholder: "Y axis title",
        value: ""
    });

    name: string = "axisSettings";
    displayName: string = "Axis Titles";
    slices: Array<FormattingSettingsSlice> = [
        this.showAxisTitles,
        this.xAxisTitle,
        this.yAxisTitle
    ];
}

/**
 * Content padding Card: insets the card's content (list, grid and empty state). Defaults are today's
 * spacing (src/padding.ts PADDING_DEFAULTS), so a saved report without the object renders
 * unchanged. Display names come from the resource strings (ContentPadding_*); the literal
 * displayName is the fallback when no localisation manager resolves the key.
 */
function paddingSide(name: "top" | "right" | "bottom" | "left", displayName: string, key: string): formattingSettings.NumUpDown {
    return new formattingSettings.NumUpDown({
        name,
        displayName,
        displayNameKey: key,
        value: PADDING_DEFAULTS[name],
        options: {
            minValue: { type: powerbi.visuals.ValidatorType.Min, value: PADDING_MIN },
            maxValue: { type: powerbi.visuals.ValidatorType.Max, value: PADDING_MAX },
        }
    });
}

class ContentPaddingCard extends FormattingSettingsCard {
    top = paddingSide("top", "Top", "ContentPadding_Top");
    right = paddingSide("right", "Right", "ContentPadding_Right");
    bottom = paddingSide("bottom", "Bottom", "ContentPadding_Bottom");
    left = paddingSide("left", "Left", "ContentPadding_Left");

    name: string = "contentPadding";
    displayName: string = "Content padding";
    displayNameKey: string = "ContentPadding_Card";
    slices: Array<FormattingSettingsSlice> = [this.top, this.right, this.bottom, this.left];
}

/**
 * Show Background (suite roll 261116-fxb): the shared Background card plus a top-level toggle, default on (today).
 * Extended here so src/shared stays untouched. Off: the content container paints no Background fill and no Codex
 * surface in any mode; text and chrome are judged against the host page the way Automatic judges them.
 */
export class PbcBackgroundSettings extends BackgroundSettings {
    show = new formattingSettings.ToggleSwitch({
        name: "show",
        displayName: "Show Background",
        description: "Turn off only when the report theme background matches the page",
        value: true
    });
    topLevelSlice = this.show;

    /** True only for an explicit boolean false (absent or a non-boolean keeps the fill, as today). */
    fillOff(): boolean {
        return this.show.value === false;
    }
}

/**
 * Visual Formatting Settings Model
 */
export class VisualFormattingSettingsModel extends FormattingSettingsModel {
    visualBorder = new BorderSettings();
    cardSignature = new CardSignatureSettings();
    titleSettings = new TitleSettings();
    barSettingsCard = new BarSettingsCard();
    zoneSettingsCard = new ZoneSettingsCard();
    valueSettingsCard = new ValueSettingsCard();
    axisSettingsCard = new AxisSettingsCard();
    background = new PbcBackgroundSettings();
    codexTheme = new CodexThemeSettings();

    constructor() {
        super();
        // D-06 default-preservation override (per-visual instance only —
        // _shared/formatting/backgroundSettings.ts itself is untouched,
        // D-11): pbiProgressBarCard's PRE-EXISTING default was "no
        // background ever painted" — confirmed via direct inspection of
        // src/visual.ts's update()/renderRow(): `this.container` (the
        // outer card-list render root appended to options.element) never
        // has a background-color set anywhere; only per-row
        // (barSettings.rowBackground) and per-bar (barSettings.trackColor)
        // colours are painted, and neither is the container/canvas layer.
        // The frozen shared Background card's own default (opaque white,
        // transparency 0) would regress every old saved report that never
        // touched this brand-new property to a suddenly-opaque white
        // container. Overriding the TRANSPARENCY default to 100 makes
        // toRgba(...) resolve to alpha 0 regardless of colour — pixel-
        // identical to "nothing painted" — while still exposing a real,
        // working Colour + Transparency control on the container layer
        // only (T-06-01: never conflated with rowBackground/trackColor).
        this.background.transparency.value = 100;
    }

    licence = new LicenceSettings();
    contentPadding = new ContentPaddingCard();

    // Grouped Format pane (#1184 standard, required for every submission from 2026-12-18): Appearance (Theme first) >
    // Chart settings > Licence. Pane-only: paneLayout.ts pins every slice to the capabilities object it has always
    // lived on, so saved reports bind exactly as on 1.0.0.20 (tests/pane_pairs.cjs).
    appearanceCard = new PaneCard("appearance", "Appearance", [
        groupFromCard(this.codexTheme, { name: "appearanceTheme", displayName: "Theme", displayNameKey: "appearanceTheme" }),
        groupFromCard(this.titleSettings, { name: "appearanceTitle", displayNameKey: "appearanceTitle", toggle: this.titleSettings.showTitle }),
        groupFromCard(this.background, { name: "appearanceBackground", displayNameKey: "appearanceBackground" }),
        groupFromCard(this.visualBorder, { name: "appearanceBorder", displayNameKey: "appearanceBorder" }),
        groupFromCard(this.cardSignature, { name: "appearanceCornerAccents", displayNameKey: "appearanceCornerAccents" }),
        groupFromCard(this.contentPadding, { name: "appearancePadding" }),
    ]);
    chartSettingsCard = new PaneCard("chartSettings", "Chart settings", [
        groupFromCard(this.barSettingsCard, { name: "chartBars", displayName: "Bars", displayNameKey: "chartBars" }),
        groupFromCard(this.zoneSettingsCard, { name: "chartZones", displayName: "Zones", displayNameKey: "chartZones" }),
        groupFromCard(this.valueSettingsCard, { name: "chartValues", displayName: "Values", displayNameKey: "chartValues" }),
        groupFromCard(this.axisSettingsCard, { name: "chartAxisTitles", displayNameKey: "chartAxisTitles" }),
    ]);
    cards: formattingSettings.Cards[] = [this.appearanceCard, this.chartSettingsCard, this.licence];
}
