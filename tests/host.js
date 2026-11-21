// Synthetic Power BI host for the Progress Bar Card test harness. Runs in the page, next to the
// compiled bundle (window.ReviewVisual.Visual). Adapted from the pbiNowVsThen harness (feat/comet-styles).
// This file never reaches the .pbiviz package (tests/package_check.sh greps for the sentinel).
const PBC_HARNESS_SENTINEL = "PBC_HARNESS_SENTINEL_4e7a";

(function () {
    const TAGS = {
        '@@undef': undefined, '@@Inf': Infinity, '@@-Inf': -Infinity, '@@NaN': NaN,
        '@@MAX': Number.MAX_VALUE, '@@-MAX': -Number.MAX_VALUE, '@@false': false, '@@true': true,
    };
    // JSON cannot carry undefined / Infinity / NaN / booleans-as-measure-values: decode tagged strings.
    const decode = value => (typeof value === 'string' && Object.prototype.hasOwnProperty.call(TAGS, value)) ? TAGS[value] : value;

    // Measure columns in the order capabilities.json binds them. `current2` is a SECOND column carrying
    // the currentValue role (ambiguous binding fixture); it is emitted after the first.
    const MEASURES = [
        ['currentValue', 'current', 'numeric'], ['currentValue', 'current2', 'numeric'],
        ['maxValue', 'max', 'numeric'], ['label', 'label', 'text'], ['sortOrder', 'sortOrder', 'numeric'],
    ];
    const has = (r, key) => Object.prototype.hasOwnProperty.call(r, key);

    // rows: [{category?, category2?, current?, current2?, max?, label?, sortOrder?}] -> categorical dataView.
    // The category column exists only when some row carries `category` (category is optional);
    // a measure column exists only when some row carries its key.
    // options: {segment: bool, formats: {current: '#,0', ...}}
    function buildDataView(rows, objects, options = {}) {
        // Desktop round 2 item 6 (owner decision 2026-11-19): the Value Unit default moved from "kg" to none.
        // A suite comparing against a reference built before that sets window.PBC_IMPLICIT_UNIT = 'kg'
        // (render.make_page, PBC_IMPLICIT_KG=1): a report that saved no unit then saves "kg" explicitly, which is
        // what the reference drew by default. A unit the fixture saved (even "") is never touched.
        if (typeof window.PBC_IMPLICIT_UNIT === 'string' && !(objects && objects.valueSettings && has(objects.valueSettings, 'valueUnit'))) {
            objects = Object.assign({}, objects, { valueSettings: Object.assign({}, objects && objects.valueSettings, { valueUnit: window.PBC_IMPLICIT_UNIT }) });
        }
        const columns = [];
        const categories = [];
        const formats = options.formats || {};
        const catKeys = [['category', 't.category'], ['category2', 't.category2']];
        for (const [key, queryName] of catKeys) {
            if (!rows.some(r => has(r, key))) continue;
            // round 4 follow-up F3: formats.category gives the category column a model format (a numeric category)
            const source = { displayName: key === 'category' ? 'Category' : 'Category 2', queryName, roles: { category: true }, type: { text: true },
                format: key === 'category' ? formats.category : undefined };
            columns.push(source);
            categories.push({ source, values: rows.map(r => decode(r[key])), identity: rows.map((r, i) => ({ index: i })), objects: options.categoryObjects });
        }
        const values = [];
        for (const [role, key, kind] of MEASURES) {
            if (!rows.some(r => has(r, key))) continue;
            const source = {
                displayName: key === 'current2' ? 'Current Value 2' : role, queryName: `t.${key}`, roles: { [role]: true },
                type: kind === 'text' ? { text: true } : { numeric: true },
                // a text measure (Label) carries a format only when formats.label gives one (F3: a numeric Label measure)
                format: kind === 'text' ? formats[key] : (formats[key] !== undefined ? formats[key] : '#,0'), isMeasure: true,
            };
            columns.push(source);
            values.push({ source, values: rows.map(r => decode(has(r, key) ? r[key] : null)) });
        }
        values.grouped = () => [{ values }];
        const categorical = { values };
        if (categories.length) categorical.categories = categories;
        return { metadata: Object.assign({ columns, objects: objects || {} }, options.segment ? { segment: {} } : {}), categorical };
    }

    function makeHost(config, receipts) {
        const constant = !!config.constantIdentity;
        const keyOf = index => constant ? 'row0' : `cat:${index}`;
        const makeIdentity = (index, measure) => ({
            index,
            getKey: () => measure ? `measure:${measure}` : keyOf(index),
            equals: o => !!o && o.getKey() === (measure ? `measure:${measure}` : keyOf(index)),
            includes: o => !!o && o.getKey() === (measure ? `measure:${measure}` : keyOf(index)),
            hasIdentity: () => true,
            getSelector: () => ({ data: [{ index }] }),
            getSelectorsByColumn: () => ({}),
        });
        // The builder records the category index handed to withCategory: a constant identity would let
        // every identity assertion pass vacuously, so this one encodes the index; the constantIdentity
        // flag exists only for the negative control.
        const makeBuilder = () => {
            let index = -1;
            let measure = null;
            const builder = {
                withTable: () => builder, withSeries: () => builder,
                withMeasure: (m) => { measure = m; return builder; },
                withCategory: (column, i) => { index = i; return builder; },
                createSelectionId: () => makeIdentity(index, measure),
            };
            return builder;
        };
        const keysOf = id => Array.isArray(id) ? id.map(x => x && x.getKey ? x.getKey() : null) : [id && id.getKey ? id.getKey() : null];
        // Fix round 5 P6: the selection manager keeps its state as Power BI's does: select replaces the selection, or with
        // multi toggles each id in or out; clear empties it; select resolves with the ids now selected; getSelectionIds
        // reads them. config.selected (category indices) is a selection the host restores at mount (a bookmark), and
        // PBC.hostSelect sets one from the host side and calls the visual's registerOnSelectCallback.
        let selected = (config.selected || []).map(i => makeIdentity(i, null));
        let onSelect = null;
        const has = (list, id) => list.some(x => x.getKey() === id.getKey());
        const selection = {
            select: (id, multi) => {
                receipts.selectCalls.push({ keys: keysOf(id), isArray: Array.isArray(id), multi: !!multi });
                const ids = (Array.isArray(id) ? id : [id]).filter(x => x && x.getKey);
                if (multi) for (const x of ids) selected = has(selected, x) ? selected.filter(s => s.getKey() !== x.getKey()) : selected.concat([x]);
                else selected = ids.slice();
                return Promise.resolve(selected.slice());
            },
            clear: () => { receipts.clearCalls++; selected = []; return Promise.resolve([]); },
            getSelectionIds: () => selected.slice(),
            showContextMenu: (id) => { receipts.contextMenus.push({ keys: id && id.getKey ? [id.getKey()] : [], empty: !(id && id.getKey) }); return Promise.resolve(); },
            registerOnSelectCallback: (cb) => { onSelect = cb; }, hasSelection: () => selected.length > 0,
            hostSelect: (indices) => { selected = indices.map(i => makeIdentity(i, null)); if (onSelect) onSelect(selected.slice()); },
        };
        const hc = !!config.highContrast;
        const page = config.pageBackground || '#ffffff';
        // hcForeground / hcBackground: a non-white high-contrast palette (e.g. yellow on black).
        // paletteForeground: the theme foreground outside high contrast (default #14141f, as before).
        const host = {
            colorPalette: {
                isHighContrast: hc,
                foreground: { value: hc ? (config.hcForeground || '#ffffff') : (config.paletteForeground || '#14141f') },
                background: { value: hc ? (config.hcBackground || '#000000') : page },
                hyperlink: { value: '#ffff00' }, foregroundSelected: { value: '#ffff00' },
                getColor: () => ({ value: '#0078d4' }),
            },
            locale: 'en-US', allowInteractions: true,
            createSelectionIdBuilder: makeBuilder,
            createSelectionManager: () => selection, __selection: selection,
            // The mock localisation returns config.strings[key] (render.py loads the real resjson), else the key.
            createLocalizationManager: () => ({ getDisplayName: key => (config.strings && config.strings[key] !== undefined) ? config.strings[key] : key }),
            tooltipService: {
                show: args => receipts.tooltipShows.push({
                    items: (args.dataItems || []).map(d => [d.displayName, d.value]),
                    keys: (args.identities || []).map(i => i.getKey()),
                    coordinates: args.coordinates || null,
                }),
                hide: () => { receipts.tooltipHides++; }, move: () => {}, enabled: () => true,
            },
            eventService: {
                renderingStarted: () => { receipts.started++; },
                renderingFinished: () => { receipts.finished++; },
                renderingFailed: (...args) => { receipts.failed.push(args.slice(1).map(v => String(v))); },
            },
            persistProperties: () => { receipts.persistCalls++; }, applyJsonFilter: () => {}, launchUrl: () => {},
        };
        let resolveLicence;
        receipts.licence = new Promise(resolve => { resolveLicence = resolve; });
        const plans = config.licencePlans || { isLicenseInfoAvailable: true, isLicenseUnsupportedEnv: false, plans: [{ state: 1, spIdentifier: 'review-plan' }] };
        // noLicenseManager: a host older than the licence API (fail-open path).
        // licenceDelayMs: the plan answer arrives late (disposal-during-resolution case).
        if (config.noLicenseManager) { setTimeout(resolveLicence, 0); return host; }
        const delay = config.licenceDelayMs || 0;
        const later = value => delay ? new Promise(resolve => setTimeout(() => resolve(value), delay)) : Promise.resolve(value);
        host.licenseManager = {
            getAvailableServicePlans: () => {
                receipts.licenceCalls++;
                if (config.licenceReject) return later(null).then(() => Promise.reject(new Error('licence service error'))).finally(() => setTimeout(resolveLicence, 0));
                return later(plans).then(p => { setTimeout(resolveLicence, 0); return p; });
            },
            notifyLicenseRequired: () => { receipts.licenceNotices++; return Promise.resolve(true); },
            notifyFeatureBlocked: () => { receipts.licenceNotices++; return Promise.resolve(true); },
            clearLicenseNotification: () => Promise.resolve(),
        };
        return host;
    }

    const instances = {};

    // config: {width, height, pageBackground, highContrast, objects, rows, constantIdentity, segment, strings, selected}
    function mountVisual(config, hostId = 'host') {
        let root = document.getElementById(hostId);
        if (!root) {
            root = document.createElement('div');
            root.id = hostId;
            document.body.appendChild(root);
        }
        root.style.width = `${config.width || 480}px`;
        root.style.height = `${config.height || 260}px`;
        document.body.style.background = config.pageBackground || '#ffffff';
        const receipts = { failed: [], started: 0, finished: 0, selectCalls: [], clearCalls: 0, tooltipShows: [], tooltipHides: 0, contextMenus: [], persistCalls: 0, licenceCalls: 0, licenceNotices: 0 };
        const host = makeHost(config, receipts);
        const visual = new window.ReviewVisual.Visual({ element: root, host });
        const inst = { root, receipts, visual, config, host };
        instances[hostId] = inst;
        inst.options = {
            type: 2, viewport: { width: config.width || 480, height: config.height || 260 },
            dataViews: config.noDataView ? [] : [buildDataView(config.rows || [], config.objects, config)],
        };
        visual.update(inst.options);
        return true;
    }

    // Re-run update() with changed data / objects / size on a mounted instance.
    function updateVisual(hostId, change = {}) {
        const inst = instances[hostId];
        const config = Object.assign(inst.config, change);
        inst.root.style.width = `${config.width}px`;
        inst.root.style.height = `${config.height}px`;
        inst.options = {
            type: 2, viewport: { width: config.width, height: config.height },
            dataViews: config.noDataView ? [] : [buildDataView(config.rows || [], config.objects, config)],
        };
        inst.visual.update(inst.options);
    }

    const frame = () => new Promise(resolve => requestAnimationFrame(() => resolve()));
    // Settle rule: licence resolved, no running animations, two frames, 150 ms.
    async function settle(hostId = 'host') {
        const inst = instances[hostId];
        await inst.receipts.licence;
        await new Promise(r => setTimeout(r, 20));
        const deadline = Date.now() + 4000;
        while (document.getAnimations().length > 0 && Date.now() < deadline) await new Promise(r => setTimeout(r, 25));
        await frame(); await frame();
        await new Promise(r => setTimeout(r, 150));
        return true;
    }

    function formattingDescriptors(hostId = 'host') {
        const inst = instances[hostId];
        const found = [];
        const cards = [];
        let error = null;
        const visit = value => {
            if (!value || typeof value !== 'object') return;
            if (value.descriptor && value.descriptor.objectName && value.descriptor.propertyName) {
                found.push({ object: value.descriptor.objectName, property: value.descriptor.propertyName, value: value.value });
            }
            for (const child of Object.values(value)) if (child && typeof child === 'object') visit(child);
        };
        try {
            const model = inst.visual.getFormattingModel();
            (model.cards || []).forEach(c => cards.push(c.uid || c.displayName));
            visit(model);
        } catch (e) { error = String(e); }
        return { found, cards, error };
    }

    // Fix round 5 P6: a selection made on the host side (another visual, a bookmark), by category index.
    function hostSelect(hostId, indices) { instances[hostId].host.__selection.hostSelect(indices); }

    window.PBC = { buildDataView, mountVisual, updateVisual, settle, formattingDescriptors, instances, decode, hostSelect, sentinel: PBC_HARNESS_SENTINEL };
})();
