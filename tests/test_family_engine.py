# -*- coding: utf-8 -*-
"""Tests of the family engine (lib/poche_family_recipe.py, lib/poche_family_engine.py) in the Revit simulator.
Passing here means no known fault. It never means that a family works in Revit."""
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "simulator"), os.path.join(HERE, "..", "lib")]
import poche_family_recipe as R
import poche_family_report as report
import sample_recipe

recipe, standards = sample_recipe.recipe(), sample_recipe.standards()
bracket, panel = recipe["families"]

# ---- 1. the recipe module, without Revit
print_1 = R.fingerprint(recipe)
other = copy.deepcopy(recipe)
other["families"][0]["note"] = "a note"
other["detail"] = "Another name"
assert R.fingerprint(other) == print_1, "a note must not undo an approval"
other["sizes"]["Plate Height"]["value"] = 161
assert R.fingerprint(other) != print_1, "a changed size must undo it"

assert len(R.why_not(recipe, standards)) == 2
ready = copy.deepcopy(recipe)
for key in ("tables_approved", "check_stamp"):
    ready["approval"][key] = {"fingerprint": print_1}
assert R.why_not(ready, standards) == []
assert len(R.why_not(dict(ready, version=2), standards)) == 2, "both approvals were for version 1"
assert len(R.why_not(dict(ready, example=True), standards)) == 1
assert len(R.why_not(ready, dict(standards, version=2))) == 1
assert len(R.why_not({"format": "something else"}, standards)) == 1

assert R.reads("if(Fin Width Fits, Fin Width, 2 * Width)", ["Width", "Fin Width", "Fin Width Fits"]) == [
    "Fin Width", "Fin Width Fits", "Width"]
assert [p["name"] for p in R.formulas(bracket)] == ["Centre Formula", "Arm Height Formula"]
circle = copy.deepcopy(bracket)
circle["parameters"][4]["formula"] = "Arm Height Formula * 2"
try:
    R.formulas(circle)
    raise AssertionError("formulas in a circle were not noticed")
except R.RecipeError:
    pass

held = dict((l["id"], (l["plane"], l["held_by"])) for l in R.locks(bracket))
assert len(held) == 12 and held["Plate/Back"] == ("Center (Front/Back)", "align")
assert held["Arm/Left"] == ("Plate_Left", "align") and held["Arm/side 2"] == ("Plate_Front", "align")
slants = [l["id"] for l in R.locks(sample_recipe.slanted()["families"][0]) if l["held_by"] == "corners"]
assert slants == ["Arm/side 5"]
names = [c["name"] for c in R.cases(recipe, panel)]
assert names[:3] == ["Thick / normal", "Thick / Panel Height min", "Thick / Panel Height max"]
assert names[9:14] == ["Thick / all min", "Thick / all max", "Thick / Show Brackets off", "Thick / Show Arms off", "Thick / Tall"]
assert len(names) == 28
print("RECIPE CHECKS PASSED")

# ---- 2. from here on the simulator's data is needed
import simulate
if simulate.data_folder() is None:
    print("ENGINE TESTS SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
    sys.exit(0)
import build_family
import compare

clean = build_family.build_all(recipe, standards)
for name, r in clean:
    assert not r["break"] and not [c for c in r["cases"] if c.get("faults")], report.as_text(r)
    assert r["result"] in (report.INCOMPLETE, report.CLEAN) and report.as_text(r) and json.dumps(r)
    assert all(l["held"] == l["tests"] and l["tests"] for l in r["locks"]), name
cases = dict((c["name"], c) for c in clean[1][1]["cases"])
n = cases["Thin / Panel Height max"]["numbers"]                  # worked out by hand
assert (n["plane:Panel_Left"], n["plane:Bracket 2_Centre"], n["lock:Bracket 2/Z"], n["nested:Bracket 2:z"]) == (-4, 675, 675, 595)
assert (n["solid:Panel:z"], n["solid:Panel:min y"], n["link:Bracket 1:Plate Height"]) == (1200, -1200, 160)
assert cases["Thick / Show Brackets off"]["numbers"]["visible:Bracket 1"] == 0
assert cases["Thick / all min"]["skipped"] and not cases["Thick / all min"]["numbers"]
print("SAMPLE FAMILIES PASSED (%d and %d test sizes)" % tuple(len(r["cases"]) for _, r in clean))

# ---- 3. the engine broken on purpose. Each time it has to be noticed: (what, old code, new code, result, words)
MISTAKES = [
    ("one lock left out", '            for key, (axis, way, plane) in sorted(self.facing(s["name"]).items()):\n                self.item',
     '            for key, (axis, way, plane) in sorted(self.facing(s["name"]).items()):\n                if key == "Plate/Top":\n'
     '                    continue\n                self.item', "FAIL", "Lock Plate/Top NOT HELD"),
    ("a dimension without its label", "d.FamilyLabel = self.params[label]", "d.IsLocked = True", "FAIL", "Plane Plate_Left is at"),
    ("a formula that is never set", '            self.fm.SetFormula(self.params[p["name"]], p["formula"])\n            if not',
     "            if not", "BROKE", "didn't keep it"),
    ("a plane with no dimension", "self.dimension(p[\"axis\"], [a, p[\"name\"], b], None)", "pass", "FAIL",
     "Plane Bracket 2_Centre is at"),
    ("a nested part without its height lock", 'for h in n["holds"]:\n                key', 'for h in n["holds"][:2]:\n                key',
     "FAIL", "Lock Bracket 2/Z NOT HELD"),
    ("a nested size not linked", 'self.link(part.LookupParameter(l["nested"])',
     'l["nested"] == "Plate Height" or self.link(part.LookupParameter(l["nested"])', "FAIL", "Plate Height inside Bracket 1 is"),
    ("a nested part locked before it is moved", "DB.ElementTransformUtils.MoveElement(self.doc, part.Id, self.xyz(move))", "pass",
     "BROKE", "not lined up"),
    ("visibility not linked", "self.link_visible(solid, s)", "pass", "FAIL", "Arm is shown. It should be hidden."),
    ("a pair labelled over half its width", 'self.dimension(p["axis"], p["pair"], p["size"])',
     'self.dimension(p["axis"], [p["centred_on"], p["pair"][1]], p["size"])', "BROKE", "after the dimensions were labelled"),
    ("test sizes left in the family", "trial.RollBack()\n        self.start(13", "trial.Commit()\n        self.start(13",
     "BROKE", "after the tests"),
    ("a misspelt name in the engine", "self.make_visibility()\n", "self.make_visibilty()\n", "BROKE", "make_visibilty"),
]
for what, old, new, result, words in MISTAKES:
    folder = tempfile.mkdtemp()
    try:
        for f in ("poche_family_engine.py", "poche_family_recipe.py", "poche_family_report.py", "poche_names.py"):
            shutil.copy(os.path.join(build_family.LIB, f), folder)
        path = os.path.join(folder, "poche_family_engine.py")
        with io.open(path, encoding="utf-8") as f:
            text = f.read()
        assert text.count(old) == 1, "%s: the engine has changed, so this test has to change too" % what
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new))
        reports = [r for _, r in build_family.build_all(recipe, standards, engine_folder=folder)]
        bad = [r for r in reports if r["result"] == result and words in report.as_text(r)]
        assert bad, "%s was not noticed: %s" % (what, [report.as_text(r)[:1500] for r in reports])
        if result == "BROKE":
            assert bad[0]["break"]["undone"] and bad[0]["break"]["lines"], what
    finally:
        shutil.rmtree(folder)
print("ENGINE MISTAKES PASSED (%d, each one noticed)" % len(MISTAKES))

# ---- 4. the wrong family open, a missing or an old nested family, a recipe the engine can't build yet
_, finished = build_family.build(recipe, standards, bracket["name"])


def breaks_with(words, r=recipe, name=panel["name"], loaded=((bracket["name"], finished),)):
    got, _ = build_family.build(r, standards, name, loaded)
    assert got["result"] == "BROKE" and words in got["break"]["error"], report.as_text(got)[:1500]


breaks_with("is not loaded", loaded=())
newer = copy.deepcopy(recipe)
newer["sizes"]["Arm Length"]["value"] = 55
breaks_with("The recipe says 55", newer)
odd = copy.deepcopy(recipe)
odd["families"][1]["arrays"] = [{"name": "Row"}]
breaks_with("can't build these yet: arrays", odd)
odd = copy.deepcopy(recipe)
odd["families"][1]["parameters"][6]["formula"] = "Show Brackets = Show Arms"
breaks_with("", odd)
odd = copy.deepcopy(recipe)
odd["families"][1]["category"] = "Doors"
odd_standards = copy.deepcopy(standards)
call_list, templates = simulate.data()
import hosts
sim = hosts.new_sim(call_list, templates["Generic Models"], "pyrevit", [(bracket["name"], finished)])
result = hosts.run_script(build_family.LAUNCH, sim, [build_family.LIB], {
    "DOC": sim.document, "RECIPE": odd, "STANDARDS": standards, "NAME": panel["name"], "WHEN": ""})
assert "This recipe needs 'Doors'" in result.out["break"]["error"]
assert not sim.state.param_named("Panel Height") and not sim.open, "the build was not undone"
print("WRONG STARTS PASSED")

# ---- 5. a slanted side has no known lock, so it must never look held
r = build_family.build_all(sample_recipe.slanted(), standards)[0][1]
assert r["result"] == "FAIL" and "Arm/side 5" in [l["id"] for l in r["locks"] if l["held"] < l["tests"]], report.as_text(r)
print("SLANTED SIDE PASSED (reported as not held)")

# ---- 6. two runs side by side
same, count = compare.compare_cases(clean[1][1]["cases"], clean[1][1]["cases"])
moved = copy.deepcopy(clean[1][1])
moved["cases"][0]["numbers"]["plane:Panel_Top"] += 0.02
del moved["cases"][1]["numbers"]["plane:Panel_Top"]
del moved["cases"][-1]
assert not same and count > 500 and len(compare.compare_cases(clean[1][1]["cases"], moved["cases"])[0]) == 3
moved["log"].insert(4, dict(moved["log"][4], name="something else"))
assert not compare.compare_logs(clean[1][1]["log"], clean[1][1]["log"]) and compare.compare_logs(clean[1][1]["log"], moved["log"])
print("COMPARISON PASSED")

# ---- 7. the same engine in real IronPython 2.7, where the .NET SDK is installed
import in_ironpython
if in_ironpython.console():
    for (name, mine), theirs in zip(clean, in_ironpython.reports(recipe, standards)):
        assert not theirs["break"], theirs["break"]
        assert compare.compare_cases(mine["cases"], theirs["cases"])[0] == [], name
        assert compare.compare_logs(mine["log"], theirs["log"]) == [], name
    print("REAL IRONPYTHON PASSED (same steps, same numbers)")
else:
    print("REAL IRONPYTHON SKIPPED: no dotnet here")

# ---- 8. project recipes against the page's own prediction, where those files are
PROJECT = os.environ.get("POCHE_SIM_PROJECT", "/mnt/project-files")
checker = os.path.join(PROJECT, "Family page", "tools", "check.mjs")
folder = os.path.join(PROJECT, "recipes")
if not (os.path.isfile(checker) and os.path.isdir(folder) and shutil.which("node")):
    print("PROJECT RECIPES SKIPPED: project files or node not here")
    sys.exit(0)
rules = R.load(build_family.STANDARDS)
for f in sorted(x for x in os.listdir(folder) if x.endswith(".json")):
    path, work = os.path.join(folder, f), tempfile.mkdtemp()
    try:
        out = os.path.join(work, "cases.json")
        subprocess.run(["node", checker, path, "--cases", out], stdout=subprocess.PIPE, check=True)
        with io.open(out, encoding="utf-8") as g:
            predicted = json.load(g)
    finally:
        shutil.rmtree(work)
    real, total = R.load(path), 0
    if any(R.not_built_yet(x) for x in real["families"]):
        print("PROJECT RECIPE NOT BUILT YET: " + f)
        continue
    built = build_family.build_all(real, rules)
    assert len(built) == len(real["families"]), report.as_text(built[-1][1])[:1500]
    for name, r in built:
        wrong, count = compare.compare_cases(r["cases"], compare.side(predicted, name)[0])
        assert not wrong, (name, wrong[:5])
        total += count
    print("PROJECT RECIPE PASSED: %s, %d numbers as the page predicts" % (f, total))
