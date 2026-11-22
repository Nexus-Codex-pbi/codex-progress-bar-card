#!/usr/bin/env node
// Review 3 finding 2: expectations for tests/format_parity.py from the RECORDED oracle, never from a previous head.
//
// Reads the shared formatter's own oracle from the LIVE home tree, the files that belong to the numberFormat.ts this
// visual vendors (src/shared/numberFormat.ts is a byte copy of _shared/formatting/numberFormat.ts; round 4 follow-up
// Step S, home commit fa1de0ba):
//   _shared/tests/numberFormat.sweep.oracle.json.gz  what Microsoft's powerbi-visuals-utils-formattingutils 6.1.2
//                                                     printed, keyed [value, format, locale]
//   _shared/tests/numberFormat.placement.oracle.json  2,996 grouped rows [group, value, format, reference]
//   _shared/tests/numberFormat.sweep.extra.json       review findings, standard strings, wide values
//   _shared/tests/numberFormat.sweep.cjs              expect(v, f): the ONE text the shared suite accepts for a pair
//                                                     and the named class that decided it, taken from that file's
//                                                     own text (not a copy), so the classes stay as the shared test
//                                                     states them.
// Read-only: nothing under _shared is written.
//
//   node tests/format_oracle.cjs sample     -> JSON {rows:[[group, value, format, ref, out, cls|null]...]}, every
//                                              placement row plus the extra pairs (group "extra") with a finite value
//                                              and a format string; cls is null where out equals the reference, the
//                                              shared class name where out is the text that class derives, and null
//                                              (an unnamed row, a failure) otherwise
//   node tests/format_oracle.cjs eval < in  -> stdin JSON [[value, format]...], stdout JSON [out...]
//   node tests/format_oracle.cjs expect < in -> stdin JSON [[value, format]...], stdout JSON [[text, cls]...]
const fs = require('fs');
const os = require('os');
const path = require('path');
const zlib = require('zlib');

const REPO = path.resolve(__dirname, '..');
const SHARED_TESTS = process.env.PBC_SHARED_TESTS || path.resolve(REPO, '..', '_shared', 'tests');
const ts = require(path.join(REPO, 'node_modules', 'typescript'));
const js = ts.transpileModule(fs.readFileSync(process.env.PBC_NF_SRC || path.join(REPO, 'src', 'shared', 'numberFormat.ts'), 'utf8'),
    { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'pbc-nf-')), 'numberFormat.js');
fs.writeFileSync(file, js);
const NF = require(file);
const fmt = (v, f) => { try { return String(NF.formatModelNumber(v, f, 'en-US')); } catch (e) { return 'THROW ' + String(e).slice(0, 80); } };

// expect(v, f) from the shared sweep: the slice between its "the reference" and "the pairs" markers declares the
// recorded oracle, the format reader and expect(); it needs only fs, path, zlib and the ORACLE and CURRENCY paths.
// CURRENCY (numberFormat.sweep.currency.json, the owner's currency rows) is read inside that slice since home 450df653
// (currency prints 2 decimals, owner rule 2026-11-22); before that the slice needed ORACLE only.
const sweep = fs.readFileSync(path.join(SHARED_TESTS, 'numberFormat.sweep.cjs'), 'utf8');
const start = sweep.indexOf('// ---- the reference');
const end = sweep.indexOf('// ---- the pairs');
if (start < 0 || end < 0) throw new Error('expect() not found in numberFormat.sweep.cjs');
// eslint-disable-next-line no-new-func
const { expect, ms } = new Function('fs', 'path', 'zlib', 'ORACLE', 'CURRENCY', 'process', 'require',
    sweep.slice(start, end) + '\nreturn { expect, ms };')(fs, path, zlib, path.join(SHARED_TESTS, 'numberFormat.sweep.oracle.json.gz'),
    path.join(SHARED_TESTS, 'numberFormat.sweep.currency.json'), { env: {} }, require);
const toNumber = (v) => (v === '-0' ? -0 : typeof v === 'string' ? Number(v) : v);
const classOf = (v, f, got) => {
    const want = expect(v, f);
    return got === want.text && want.cls !== 'equal' ? want.cls : null;
};

if (process.argv[2] === 'sample') {
    const placement = JSON.parse(fs.readFileSync(path.join(SHARED_TESTS, 'numberFormat.placement.oracle.json'), 'utf8')).rows;
    const extra = JSON.parse(fs.readFileSync(path.join(SHARED_TESTS, 'numberFormat.sweep.extra.json'), 'utf8')).pairs
        .filter(([v, f]) => typeof f === 'string' && f !== '' && Number.isFinite(toNumber(v)))
        .map(([v, f]) => ['extra', toNumber(v), f, ms(toNumber(v), f)]);
    const out = [...placement, ...extra].map(([group, v0, f, ref]) => {
        const v = toNumber(v0);
        if (ref !== ms(v, f)) throw new Error(`placement reference differs from the sweep oracle at ${JSON.stringify([v0, f])}`);
        const got = fmt(v, f);
        return [group, v, f, ref, got, got === ref ? null : classOf(v, f, got)];
    });
    process.stdout.write(JSON.stringify({ rows: out }));
} else if (process.argv[2] === 'eval') {
    const pairs = JSON.parse(fs.readFileSync(0, 'utf8'));
    process.stdout.write(JSON.stringify(pairs.map(([v, f]) => fmt(v, f))));
} else if (process.argv[2] === 'expect') {
    const pairs = JSON.parse(fs.readFileSync(0, 'utf8'));
    process.stdout.write(JSON.stringify(pairs.map(([v, f]) => { const w = expect(toNumber(v), f); return [w.text, w.cls]; })));
} else {
    console.error('usage: format_oracle.cjs sample|eval|expect');
    process.exit(2);
}
