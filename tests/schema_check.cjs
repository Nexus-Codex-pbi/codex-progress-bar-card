// P2: capabilities.json against main. Roles count, mappings deep-equal, objects only added (here: contentPadding), every
// pre-existing object deep-equal once the declared added PROPERTIES are taken out (fxbg round: background.show and
// codexTheme.keepReportColours, each checked against its literal and its position), every non-objects top-level key
// deep-equal; then ajv against the installed API schema. Usage: node tests/schema_check.cjs [baseRef=main]
const { execSync } = require('child_process');
const path = require('path');
const assert = require('assert');
const repo = path.resolve(__dirname, '..');
const ref = process.argv[2] || 'main';
const before = JSON.parse(execSync(`git show ${ref}:capabilities.json`, { cwd: repo }).toString());
const after = require(path.join(repo, 'capabilities.json'));
const same = (a, b) => { try { assert.deepStrictEqual(a, b); return true; } catch { return false; } };
// Declared added properties: [object, property, literal, the property it must follow (null = first)].
const ADDED_PROPS = [
    ['background', 'show', { displayName: 'Show Background', description: 'Turn off only when the report theme background matches the page', type: { bool: true } }, null],
    ['codexTheme', 'keepReportColours', { displayName: 'Keep report colours', description: 'In Dark, Light and Neon modes, keep every colour set in this report (including conditional formatting) instead of replacing low-contrast ones', type: { bool: true } }, 'surfaceTransparency'],
];
const propFindings = [];
const afterObjects = JSON.parse(JSON.stringify(after.objects));
for (const [obj, prop, literal, follows] of ADDED_PROPS) {
    const props = afterObjects[obj] && afterObjects[obj].properties;
    if (!props || !(prop in props)) { propFindings.push(`${obj}.${prop} missing`); continue; }
    if (before.objects[obj] && before.objects[obj].properties && prop in before.objects[obj].properties) propFindings.push(`${obj}.${prop} already on ${ref}`);
    if (!same(props[prop], literal)) propFindings.push(`${obj}.${prop} literal ${JSON.stringify(props[prop])}`);
    const keys = Object.keys(props);
    const at = keys.indexOf(prop);
    if ((follows === null && at !== 0) || (follows !== null && keys[at - 1] !== follows)) propFindings.push(`${obj}.${prop} position ${at} after ${keys[at - 1]}`);
    delete props[prop];
    if (before.objects[obj] && !same(Object.keys(props), Object.keys(before.objects[obj].properties))) propFindings.push(`${obj} property order differs from ${ref}`);
}
const added = Object.keys(after.objects).filter(k => !(k in before.objects));
const EXPECTED_ADDED = ['contentPadding'];
const addedExact = same([...added].sort(), [...EXPECTED_ADDED].sort());
const removed = Object.keys(before.objects).filter(k => !(k in after.objects));
const changed = Object.keys(before.objects).filter(k => k in afterObjects && !same(before.objects[k], afterObjects[k]));
const topChanged = [...new Set([...Object.keys(before), ...Object.keys(after)])].filter(k => k !== 'objects' && !same(before[k], after[k]));
console.log(`dataRoles ${before.dataRoles.length} -> ${after.dataRoles.length}; dataRoles deep-equal ${same(before.dataRoles, after.dataRoles)}`);
console.log(`dataViewMappings deep-equal ${same(before.dataViewMappings, after.dataViewMappings)}`);
console.log(`objects ${Object.keys(before.objects).length} -> ${Object.keys(after.objects).length}; added [${added.join(',')}]; removed [${removed.join(',')}]; pre-existing changed [${changed.join(',')}]`);
console.log(`added properties [${ADDED_PROPS.map(a => a[0] + '.' + a[1]).join(',')}] taken out before comparing; findings [${propFindings.join('; ')}]`);
console.log(`added objects exactly [${EXPECTED_ADDED.join(',')}]: ${addedExact}`);
console.log(`other top-level keys changed [${topChanged.join(',')}]`);
const Ajv = require(path.join(repo, 'node_modules', 'ajv'));
const ajv = new (Ajv.default || Ajv)({ strict: false, allErrors: true, logger: false });
const schema = require(path.join(repo, 'node_modules', 'powerbi-visuals-api', 'schema.capabilities.json'));
const valid = ajv.validate(schema, after);
console.log(`ajv valid ${valid}; errors ${JSON.stringify(ajv.errors)}`);
process.exitCode = (after.dataRoles.length === before.dataRoles.length && same(before.dataViewMappings, after.dataViewMappings)
    && removed.length === 0 && changed.length === 0 && topChanged.length === 0 && propFindings.length === 0 && addedExact && valid) ? 0 : 1;
