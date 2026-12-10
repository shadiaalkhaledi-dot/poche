// Sheet Clash page engines against the shared fixture (same cases as tests/test_sheetcheck.py).
// Run: node tests/test_engines.js
const fs = require("fs"), path = require("path"), assert = require("assert");
const SC = require(path.join(__dirname, "..", "lib", "sheetclash", "engines.js"));
const F = JSON.parse(fs.readFileSync(path.join(__dirname, "fixtures", "sheetcheck_fixture.json"), "utf8"));
const runs = F.runs.map(r => Object.assign({ result: { flags: [], models: {} } }, r));
const all = SC.runAll(runs);
const found = [].concat(...Object.values(all)).map(x => [x.rule, x.model, x.uid]);
const has = (rule, model, uid) => found.some(x => x[0] === rule && x[1] === model && x[2] === uid);
for (const [rule, model, uid] of F.expect.history) {
  if (rule === "SAME-SHEET") {
    assert(has("SAME-SHEET", model, uid), "missing SAME-SHEET " + uid);
    assert(!has("HIST-RENUM", model, uid), "M42.07.60 must not be a renumber");
    continue;
  }
  assert(has(rule, model, uid), `missing ${rule} ${model} ${uid}; got ${JSON.stringify(found)}`);
}
// the unloaded electrical model's sheets are not "deleted"
assert(!found.some(x => x[0] === "HIST-DELETED" && x[1] === "elec"), "unloaded link reported as deleted");
// renumbered with a new revision is not RENUM-NOREV; the cooling schematic got "Add 1"
assert(!has("HIST-RENUM-NOREV", "mech-b", "b-cool"));
assert.strictEqual(SC.norm(" m42.07.60 "), "M42.7.60");
assert.strictEqual(SC.wdiff("Penthouse 1, 2, & 3 - Plans", "Typical Penthouse (1,2,3) - Plans").includes("<mark>Typical</mark>"), true);
const d = SC.diff(runs, 0, 1);
assert(d.find(x => x.kind === "renumbered" && x.uid === "b-cool"));
assert(d.find(x => x.kind === "removed" && x.uid === "a-x"));
assert(!d.find(x => x.kind === "removed" && x.model === "elec"));
console.log("ENGINES PASSED (" + found.length + " findings)");
