#!/usr/bin/env node
// Review 3 finding 2: expectations for tests/format_parity.py from the RECORDED oracle, never from a previous head.
//
// Reads _shared/tests/numberFormat.placement.oracle.json at home commit eaaa4f22 (what Microsoft's powerbi-visuals-utils-formattingutils 6.1.2
// printed, culture en-US) and this visual's vendored src/shared/numberFormat.ts. For each requested (value, format)
// it prints the reference, this formatter's output, and the named class of difference when they differ. The classes
// are classify() from _shared/tests/numberFormat.placement.cjs, taken from that file's own text (not a copy), so the
// named classes stay exactly as the shared test states them.
//
//   node tests/format_oracle.cjs sample     -> JSON {rows:[[group, value, format, ref, out, cls|null]...]}, every row
//   node tests/format_oracle.cjs eval < in  -> stdin JSON [[value, format]...], stdout JSON [out...]
const fs = require('fs');
const os = require('os');
const path = require('path');

const REPO = path.resolve(__dirname, '..');
const SHARED_TESTS = path.resolve(REPO, '..', '_shared', 'tests');
const ts = require(path.join(REPO, 'node_modules', 'typescript'));
const js = ts.transpileModule(fs.readFileSync(path.join(REPO, 'src', 'shared', 'numberFormat.ts'), 'utf8'),
    { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'pbc-nf-')), 'numberFormat.js');
fs.writeFileSync(file, js);
const NF = require(file);
const fmt = (v, f) => { try { return String(NF.formatModelNumber(v, f, 'en-US')); } catch (e) { return 'THROW ' + String(e).slice(0, 80); } };

// Pinned to the home commit this visual's src/shared/numberFormat.ts was copied from (eaaa4f22, owner decision
// 2026-11-20): home commit fa1de0ba deleted numberFormat.placement.cjs and moved the formatter on, so the oracle
// inputs are read from git at that sha, never from the live home tree.
const SHARED_SHA = 'eaaa4f22';
const { execFileSync } = require('child_process');
const shared = name => execFileSync('git', ['-C', SHARED_TESTS, 'show', `${SHARED_SHA}:./${name}`], { encoding: 'utf8', maxBuffer: 1 << 28 });
const placement = shared('numberFormat.placement.cjs');
const start = placement.indexOf('const dig = ');
const end = placement.indexOf('\nconst byGroup');
if (start < 0 || end < 0) throw new Error('classify() not found in numberFormat.placement.cjs');
// eslint-disable-next-line no-new-func
const classify = new Function(placement.slice(start, end) + '\nreturn classify;')();

if (process.argv[2] === 'sample') {
    const { rows } = JSON.parse(shared('numberFormat.placement.oracle.json'));
    const out = rows.map(([group, v, f, ref]) => {
        const got = fmt(v, f);
        return [group, v, f, ref, got, got === ref ? null : classify(v, f, ref, got)];
    });
    process.stdout.write(JSON.stringify({ rows: out }));
} else if (process.argv[2] === 'eval') {
    const pairs = JSON.parse(fs.readFileSync(0, 'utf8'));
    process.stdout.write(JSON.stringify(pairs.map(([v, f]) => fmt(v, f))));
} else {
    console.error('usage: format_oracle.cjs sample|eval');
    process.exit(2);
}
