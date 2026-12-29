# -*- coding: utf-8 -*-
"""Tests of the family engine (lib/poche_family_recipe.py, lib/poche_family_engine.py) in the Revit simulator.
Passing here means no known fault. It never means that a family works in Revit."""
import concurrent.futures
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
import poche_family_page
import poche_family_run
import sample_recipe
import walls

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

bare = copy.deepcopy(bracket)
bare["solids"][0]["x"] = [0, 12.5]
assert ["numbers in place of planes" in str(R.not_built_yet(f)) for f in (bracket, panel, bare, dict(bracket, fixed=True))] == [False, False, True, True]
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

# a quarter turn cut short: radius 50, corners 60 apart, centre in front. Worked out by hand.
assert R.arc_middle([-30, 0], [30, 0], (50, "-Y"), ["X", "Y"]) == [0, 10]
assert R.arc_middle([30, 0], [-30, 0], (50, "+Y"), ["X", "Y"]) == [0, -10]
assert [[round(v, 9) for v in p] for p in R.arc_reach([-30, 0], [0, 10], [30, 0])] == [[0, 10]]
try:
    R.arc_middle([-30, 0], [30, 0], (30, "-Y"), ["X", "Y"])
    raise AssertionError("an arc of half a circle was not noticed")
except R.RecipeError:
    pass
tube = sample_recipe.tube()
ids = [(l["id"], l["held_by"]) for l in R.locks(tube["families"][0])]
assert ids[12:18] == [("Tube/Bottom", "align"), ("Tube/Top", "align"), ("Tube/side 1", "align"), ("Tube/side 2", "align"),
                      ("Tube/side 3", "align"), ("Tube/side 4", "align")] and ("Tube/hole 1 side 4", "align") in ids
assert ids[-8:] == [("Cap/corner 1", "none"), ("Cap/side 1", "arc"), ("Cap/corner 2", "none"), ("Cap/side 2", "corners"),
                    ("Cap/corner 3", "none"), ("Cap/side 3", "corners"), ("Cap/corner 4", "none"), ("Cap/side 4", "corners")], ids

assert R.catalog(recipe, panel) is None and len(panel["types"]) < 6
assert R.catalog(recipe, dict(panel, catalog=True)) == (
    ",Panel Height##LENGTH##MILLIMETERS,Panel Thickness##LENGTH##MILLIMETERS,First Offset##LENGTH##MILLIMETERS,"
    "Plate Height##LENGTH##MILLIMETERS\r\nThick,1000,12,150,160\r\nThin,1000,8,150,160\r\n")
try:
    R.catalog(recipe, dict(panel, catalog=True, types=[{"name": "Thick, clear", "set": {}}]))
    raise AssertionError("a comma in a type name was not noticed")
except R.RecipeError:
    pass
# what a person locks in Family Types: typed sizes measured from a plane that another size moves. Not one from a pinned plane
assert R.to_lock(bracket) == [] and R.to_lock(panel) == [], (R.to_lock(bracket), R.to_lock(panel))
hung = copy.deepcopy(bracket)
[p for p in hung["parameters"] if p["name"] == "Arm Length"][0].pop("locked")
assert R.to_lock(hung) == [("Dimensions", ["Arm Length"])], "Plate Thickness moves the plane it starts from"
hung = copy.deepcopy(panel)
[p for p in hung["planes"] if p.get("name") == "Bracket 1_Centre"][0].update({"from": "Panel_Top", "direction": -1})
assert R.to_lock(hung) == [("Dimensions", ["First Offset"])], R.to_lock(hung)
hung["planes"].append({"name": "Cap", "axis": "Z", "from": "Bracket 2_Centre", "direction": 1, "distance": "Plate Height"})
assert R.to_lock(hung) == [("Dimensions", ["First Offset", "Plate Height"])], "a plane midway between two moves with either"
print("RECIPE CHECKS PASSED")

# ---- 2. from here on the simulator's data is needed
import simulate
if simulate.data_folder() is None:
    print("ENGINE TESTS SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
    sys.exit(0)
import build_family
import compare
import behaviours
import model as M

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
    ("one lock left out", '        hit = [f for f in faces if', '        if key == "Plate/Top":\n            return\n'
     '        hit = [f for f in faces if', "FAIL", "Plate/Top NOT HELD to its plane"),
    ("a dimension without its label", "d.FamilyLabel = self.params[label]", "d.IsLocked = True", "FAIL", "Plane Plate_Left is at"),
    ("a formula that is never set", "lambda: self.put_formula(p)", "lambda: None", "FAIL", "Its formula gives"),
    ("a plane with no dimension", "self.dimension(p[\"axis\"], [a, p[\"name\"], b], None)", "pass", "FAIL",
     "Plane Bracket 2_Centre is at"),
    ("a nested part without its height lock", 'for h in n["holds"]:\n                key', 'for h in n["holds"][:2]:\n                key',
     "FAIL", "Bracket 2/Z NOT HELD to its plane"),
    ("a nested size not linked", 'lambda: self.link_part(n, part, l)',
     'lambda: l["nested"] == "Plate Height" or self.link_part(n, part, l)', "FAIL", "Plate Height inside Bracket 1 is"),
    ("a nested part locked before it is moved", "DB.ElementTransformUtils.MoveElement(self.doc, part.Id, DB.XYZ(*[m / MM for m in move]))", "pass",
     "BROKE", "not lined up"),
    ("visibility not linked", "self.link_visible(solid, s)", "pass", "FAIL", "Arm is shown. It should be hidden."),
    ("a pair labelled over half its width", 'self.dimension(p["axis"], p["pair"], p["size"])',
     'self.dimension(p["axis"], [p["centred_on"], p["pair"][1]], p["size"])', "BROKE", "after the dimensions were labelled"),
    ("test sizes left in the family", "trial.RollBack()\n                row[", "trial.Commit()\n                row[",
     "BROKE", "after the tests"),
    ("a misspelt name in the engine", "self.make_visibility()\n", "self.make_visibilty()\n", "BROKE", "make_visibilty"),
]
for what, old, new, result, words in MISTAKES:
    folder = tempfile.mkdtemp()
    try:
        for f in ("poche_family_engine.py", "poche_family_recipe.py", "poche_family_report.py", "poche_family_shared.py", "poche_names.py"):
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
odd["families"][1]["lines"] = [{"name": "Swing"}]
breaks_with("can't build these yet: a line that doesn't say which plane it lies on", odd)
odd = sample_recipe.drawing()
odd["families"][0]["fills"] = [{"name": "Hatch", "outline": {"centre": {}, "radius": "Depth"}}]
got = build_family.build(odd, standards, odd["main"].replace("Section", "Square"))[0]
assert got["result"] == "BROKE" and "can't build these yet: a circle as a fill's outline or hole" in got["break"]["error"], report.as_text(got)
odd = copy.deepcopy(recipe)
odd["families"][1]["parameters"][6]["formula"] = "Show Brackets = Show Arms"
breaks_with("", odd)
odd = copy.deepcopy(recipe)
odd["families"][1]["category"] = "Casework"
odd_standards = copy.deepcopy(standards)
call_list, templates = simulate.data()
import hosts
sim = hosts.new_sim(call_list, templates["Generic Models"], "pyrevit", [(bracket["name"], finished)])
result = hosts.run_script(build_family.LAUNCH, sim, [build_family.LIB], {
    "DOC": sim.document, "RECIPE": odd, "STANDARDS": standards, "NAME": panel["name"], "WHEN": ""})
assert "This recipe needs 'Casework'" in result.out["break"]["error"], result.out["break"]
assert not sim.state.param_named("Panel Height") and not sim.open, "the build was not undone"
print("WRONG STARTS PASSED")

# ---- 5. a slanted side has no known lock, so it must never look held
def no_sketch_ends(sim):
    sim.deny = lambda member, args: "No." if member == "Line.GetEndPointReference" else None
slant = sample_recipe.slanted()
r = build_family.build(slant, standards, slant["families"][0]["name"], prepare=no_sketch_ends)[0]
assert r["result"] == "FAIL" and "Arm/side 5" in [l["id"] for l in r["locks"] if l["held"] < l["tests"]], report.as_text(r)
assert [m for m in r["log"] if m["what"].startswith("Extra hold refused, by the end of an edge")], report.as_text(r)
# held at both its ends, it follows
r = build_family.build(slant, standards, slant["families"][0]["name"])[0]
taken = [m["name"] for m in r["log"] if m["what"] == "Extra hold taken by the end of a line in the sketch"]
assert not r["break"] and not [c for c in r["cases"] if c.get("faults")] and all(l["held"] == l["tests"] for l in r["locks"]), report.as_text(r)
assert taken == ["Arm/corner 1, Y", "Arm/corner 5, Z"], taken
# an arc between held corners and a corner that is left loose stay as they built in Revit
assert not [e for s in tube["families"][0]["solids"] for l in R.outline(s, tube["sizes"])["loops"] for e in R.slant_ends(l)]
print("SLANTED SIDE PASSED (held by its ends, and reported as not held without them)")

# ---- 5a. what Revit might do that nobody has seen yet
def with_revit(prepare, name=bracket["name"], loaded=()):
    return build_family.build(recipe, standards, name, loaded, prepare=prepare)[0]


def fine(r):
    return not r["break"] and not [c for c in r["cases"] if c.get("faults")] and all(l["held"] == l["tests"] for l in r["locks"])


# it refuses three things that have nothing to do with each other: one run has to name all three
def three(sim):
    count = {}

    def deny(member, args):
        count[member] = count.get(member, 0) + 1
        if (member, count[member]) in (("Dimension.FamilyLabel", 1), ("FamilyItemFactory.NewAlignment", 3), ("FamilyItemFactory.NewAlignment", 6)):
            return "Refused for the test.\nParameter name: number %d" % count[member]
    sim.deny = deny
r = with_revit(three)
assert r["result"] == "BROKE" and r["break"]["undone"] and len(r["refused"]) == 3 and len(r["cases"]) == 12, report.as_text(r)
assert r["break"]["step"] == "dimensions and labels" and "3 things were refused" in r["break"]["error"]
assert [x["step"] for x in r["refused"]] == ["dimensions and labels", "locks", "locks"] and "number 6" in report.as_text(r)

# the level has two references, a nested part may want the level: the other way is taken, and the report says which
def no_plane_reference(sim):
    sim.deny = lambda member, args: "No." if member == "Level.GetPlaneReference" else None
def needs_level(sim):
    sim.deny = lambda member, args: "A level is required." if member.endswith(".NewFamilyInstance") and len(args) == 3 else None
def refuses_level(sim):
    sim.deny = lambda member, args: "No." if member in ("Level.GetPlaneReference", "Reference") else None
r = with_revit(no_plane_reference)
assert fine(r) and [m for m in r["log"] if "GetPlaneReference was refused" in m["what"]], report.as_text(r)
r = with_revit(needs_level, panel["name"], ((bracket["name"], finished),))
assert fine(r) and len([m for m in r["log"] if m["what"] == "Nested part, placed on the level"]) == 2, report.as_text(r)
r = with_revit(refuses_level)
assert r["result"] == "BROKE" and len(r["refused"]) > 2 and "other reference" in r["refused"][0]["error"]

# the template uses other names for its planes and views
def other_names(sim):
    for e in sim.state.elements.values():
        if getattr(e, "name", None) in ("Center (Left/Right)", "Center (Front/Back)", "Front", "Ref. Level"):
            e.name = "Office " + e.name
r = with_revit(other_names)
assert fine(r) and [m for m in r["log"] if m["name"] == "Office Front"], report.as_text(r)

# a view that isn't there: the text report lists what is
def no_front(sim):
    for e in [e for e in sim.state.elements.values() if getattr(e, "name", None) == "Front"]:
        sim.state.remove(e.id)
text = report.as_text(with_revit(no_front))
assert "view 'Front' was not found" in text and "WHAT THE OPEN TEMPLATE HAS" in text and "- plane: Center (Left/Right), is reference 1" in text, text

# it has something to say when the change is kept, and a person presses a button
def says(window):
    def prepare(sim):
        sim.posted, sim.window = [("Warning", "Slightly off axis."), ("Error", "Constraints are not satisfied.")], window
    return prepare
assert with_revit(says("cancel"))["result"] == "BROKE"
r = with_revit(says("remove constraints"))
assert r["result"] == "FAIL" and "Lock Plate/Top is no longer locked." in r["cases"][-1]["faults"], report.as_text(r)
timed = [c for c in r["cases"] if "seconds" in c]
assert len(timed) == 12 and "Each size took" in report.as_text(r)
print("UNKNOWN REVIT PASSED (one run names every refusal, and lost locks are noticed)")

# ---- 5aa. the first run in Revit, 2026-12-25: it kept "Plate Height / 2", but didn't call it determined by formula
odd = [f for f in clean[0][1]["formulas"] if not f["determined"] and f["name"] == "Centre Formula"]
assert [(f["name"], f["text"], f["when"]) for f in odd] == [("Centre Formula", "Plate Height / 2", w) for w in (
    "in the empty family", "in the built family")], clean[0][1]["formulas"]
assert "determined by formula: no" in report.as_text(clean[0][1])


def drops(how, times, first=2):
    """Revit drops a formula in the built family. The first time one goes in is in the empty family."""
    def prepare(sim):
        count = {}

        def drop(name):
            count[name] = count.get(name, 0) + 1
            return how if name == "Centre Formula" and first <= count[name] < first + times else None
        sim.drops = drop
    return prepare
r = with_revit(drops("gone", 1))
assert fine(r) and [f["text"] for f in r["formulas"] if f["name"] == "Centre Formula"] == ["Plate Height / 2", "", "Plate Height / 2"]
r = with_revit(drops("gone", 9))
assert r["result"] == "BROKE" and r["break"]["undone"] and "twice but didn't keep it" in r["break"]["error"], report.as_text(r)
assert len(r["cases"]) == 12 and "Its formula gives" in report.as_text(r)      # the other steps still ran and were measured
r = with_revit(drops("keeps its text", 9))
assert r["result"] == "FAIL" and "Centre Formula is" in report.as_text(r) and "Its formula gives" in report.as_text(r)


def unreadable(sim):
    sim.deny = lambda member, args: "No." if member == "FamilyManager.get_Parameter" and args == ("Centre Formula",) else None
r = with_revit(unreadable)
assert fine(r) and "It could not be read: No." in report.as_text(r), report.as_text(r)


# the two together: the formula is dropped in silence, and there was nothing to compare it with
def no_answers(sim):
    drops("keeps its text", 9)(sim)
    sim.deny = lambda member, args: "No." if member == "Document.Regenerate" and sim.state.param_named("Centre Formula") and \
        not sim.state.all("Extrusion") and sim.state.param_named("Centre Formula").formula else None
r = with_revit(no_answers)
assert len([c for c in r["cases"] if c.get("no_answers")]) == 12 and "FORMULAS NOT CHECKED at 12 sizes" in report.as_text(r), report.as_text(r)
again = report.make_report("revit", "x", "", {}, cases=r["cases"], locks=r["locks"])
assert not r["break"] and again["result"] == "INCOMPLETE" and report.make_report("revit", "x", "", {}, cases=[
    dict(c, no_answers=False) for c in r["cases"]], locks=r["locks"])["result"] == "PASS"

# one size of one type refused: every test still runs, so the report shows the rest too
def one_size(always):
    def prepare(sim):
        seen, first = [], []

        def deny(member, args):
            seen.append(member)
            if member != "FamilyManager.Set" or seen.count("FamilyManager.NewType") != 2:
                return None
            if not first:
                first.append(str(args[0]))
                return "No."
            return "No." if always and str(args[0]) == first[0] else None
        sim.deny = deny
    return prepare
r = with_revit(one_size(True), panel["name"], ((bracket["name"], finished),))
assert r["result"] == "BROKE" and [x["step"] for x in r["refused"]] == ["types"] and len(r["cases"]) > 12, report.as_text(r)
r = with_revit(one_size(False), panel["name"], ((bracket["name"], finished),))      # refused once only: set again after the others
assert fine(r) and not r["refused"] and len([m for m in r["log"] if m["what"].startswith("Set after the others")]) == 1, report.as_text(r)
print("FORMULA READ BACK PASSED (kept, set again, dropped, dropped in silence, and not readable)")


# ---- 5ab. what a hidden part gives when it is measured: its shape as always, only when asked for hidden shapes, or nothing
def unseen(asked_helps):
    def prepare(sim):
        sim.unseen = lambda rec, asked: rec.settings.get("IS_VISIBLE_PARAM", 1) == 0 and not (asked and asked_helps)
    return prepare
r = with_revit(unseen(True))
assert r["found_hidden"] == ["Arm"] and fine(r) and not [c for c in r["cases"] if c.get("not_measured")], report.as_text(r)
r = with_revit(unseen(False))
assert fine(r) and [c for c in r["cases"] if c.get("not_measured")], report.as_text(r)
print("HIDDEN PARTS PASSED")

# ---- 5b. a hollow part and an arc on fixed corners: both build, and every corner is measured
r = build_family.build_all(tube, standards)[0][1]
n = r["cases"][0]["numbers"]
assert (n["corner:Tube:1:x"], n["corner:Tube:hole 1:3:x"], n["corner:Tube:hole 1:3:y"]) == (-40, 36, -4 + 0.0)
assert (n["solid:Cap:y"], n["corner:Cap:2:x"]) == (20, 30) and "lock:Cap/side 1" not in n
# nothing holds the cap, so Revit ties its sides to the nearest planes, as it did with the first bent plate on 2026-12-25. The
# tube, with every side locked, still follows
off = sorted(set(l["id"] for l in r["locks"] if l["held"] < l["tests"]))
assert r["result"] == "FAIL" and off and not [l for l in off if not l.startswith("Cap/")], report.as_text(r)
wide = [c["numbers"] for c in r["cases"] if c["name"].endswith("Plate Width max")][0]
assert wide["corner:Cap:2:x"] - 30 == wide["plane:Plate_Right"] - n["plane:Plate_Right"] > 0 and wide["corner:Cap:2:y"] == n["corner:Cap:2:y"], wide
assert [q for q in r["not_known"] if "that no lock holds moves with" in q["what"]], r["not_known"]
print("HOLLOW AND ARC PASSED")

# ---- 5b0. a door part starts in Metric Generic Model.rft: the engine switches the category itself, or names the step
to_doors = json.loads(json.dumps(recipe).replace('"Generic Models"', '"Doors"'))
switching = json.loads(json.dumps(standards).replace('"Generic Models"', '"Doors"'))
switching["templates"]["Metric Generic Model.rft"].update(category="Generic Models", category_by_hand=["Doors"])


def still_generic(sim, **how):
    import behaviours
    sim.state = behaviours.new_state(build_family.simulate.data()[1]["Generic Models"])
    sim.__dict__.update(how)
by_a_person = build_family.build(to_doors, switching, bracket["name"])[0]
by_itself, state = build_family.build(to_doors, switching, bracket["name"], prepare=still_generic)
assert fine(by_a_person) and fine(by_itself) and [c["numbers"] for c in by_itself["cases"]] == [c["numbers"] for c in by_a_person["cases"]], report.as_text(by_itself)
assert state.kind == "Doors" and state.categories[state.family_category].name == "Doors" and "Category, was Generic Models" in [l["what"] for l in by_itself["log"]]
for how, words in (({"category_switches": ()}, "not appropriate"), ({"category_stays": True}, "the category stayed 'Generic Models'")):
    r, state = build_family.build(to_doors, switching, bracket["name"], prepare=lambda sim: still_generic(sim, **how))
    assert r["break"] and words in r["break"]["error"] and "Change it by hand in Create > Family Category" in r["break"]["error"], r["break"]
    assert state.kind == "Generic Models" and not state.all("Extrusion")
not_allowed = copy.deepcopy(switching)               # only where the standards allow it
not_allowed["templates"]["Metric Generic Model.rft"]["category_by_hand"] = []
r = build_family.build(to_doors, not_allowed, bracket["name"], prepare=still_generic)[0]
assert "This recipe needs 'Doors'" in r["break"]["error"] and "by hand" not in r["break"]["error"], r["break"]
print("CATEGORY PASSED (switched by the engine, or named as a step)")

# ---- 5b1. every reference plane gets the subcategory of its type, and a refusal costs nothing
def typed(r, kind):
    return [p["plane"] for p in r["plane_types"] if p["type"] == kind and p["read"] == p["wanted"] == "Sample " + kind.capitalize()]


of_types = copy.deepcopy(recipe)
of_types["families"][0]["planes"][-1]["type"] = "cut"
cut_name = (of_types["families"][0]["planes"][-1].get("pair") or [of_types["families"][0]["planes"][-1]["name"]])
r, state = build_family.build(of_types, standards, bracket["name"])
assert fine(r) and typed(r, "cut") == cut_name and typed(r, "pinned") == ["Center (Left/Right)", "Center (Front/Back)"], report.as_text(r)
assert len(r["plane_types"]) == len(state.all("ReferencePlane")) and all("CLINE_SUBCATEGORY" in p.settings for p in state.all("ReferencePlane"))
colours = dict((c.name, c.color) for c in state.categories.values() if c.name.startswith("Sample "))
assert tuple(colours["Sample Cut"]) == (230, 120, 0) and "Sample Curve" not in colours, colours
assert [p["colour"] for p in r["plane_types"] if p["type"] == "cut"] == [[230, 120, 0]] * len(cut_name) and all("pattern" in p for p in r["plane_types"]), r["plane_types"]
r = build_family.build(recipe, standards, panel["name"], ((bracket["name"], state),))[0]
assert typed(r, "part") == ["Bracket 1_Centre", "Bracket 2_Centre"], r["plane_types"]


def no_type(sim):
    sim.deny = lambda m, a: "No." if m == "Parameter.Set" and getattr(a[0], "_id", None) in sim.state.categories else None


def no_style(sim):
    sim.deny = lambda m, a: "No." if m.endswith("NewSubcategory") and a[-1] in ("Sample Pinned", "Sample Size") else None
usual_run = build_family.build(recipe, standards, bracket["name"])[0]
for prepare in (no_type, no_style):
    r, state = build_family.build(recipe, standards, bracket["name"], prepare=prepare)
    assert not [c.name for c in state.categories.values() if c.name in ("Sample Pinned", "Sample Size")]      # made for no plane, so not left behind
    assert fine(r) and not r["refused"] and not [p for p in r["plane_types"] if p["read"] != "No."], report.as_text(r)
    assert "Not set to Sample Size: Plate_Left" in report.as_text(r) and [c["numbers"] for c in r["cases"]] == [c["numbers"] for c in usual_run["cases"]]
bare = copy.deepcopy(standards)
bare["object_styles"]["reference_planes"]["types"]["size"]["pattern"] = "Sample Dots"
r = build_family.build(recipe, bare, bracket["name"])[0]
assert fine(r) and len(typed(r, "size")) == 8 and "no line pattern called 'Sample Dots'" in report.as_text(r), report.as_text(r)
older = copy.deepcopy(standards)                     # standards without the types: nothing is done or said
del older["object_styles"]["reference_planes"]
r = build_family.build(recipe, older, bracket["name"])[0]
assert r["plane_types"] == [] and "TYPES OF THE REFERENCE" not in report.as_text(r)
print("TYPES OF PLANES PASSED")

# ---- 5b1a. a hole in the template's own wall, held to its planes, and a plane that goes with the wall's face
holed = sample_recipe.in_a_wall()
hole, plate = holed["main"], build_family.build(holed, standards, bracket["name"])[1]


def in_the_wall(given=holed, **change):
    return build_family.build(given, standards, hole, ((bracket["name"], plate),), prepare=lambda sim: [setattr(sim, k, v) for k, v in change.items()])


r, state = in_the_wall()
numbers = r["cases"][0]["numbers"]
assert fine(r) and not r["refused"] and not r["without"], report.as_text(r)
assert [numbers["opening:" + s] for s in ("left", "right", "bottom", "top")] == [-450, 450, 0, 2000] and numbers["plane:Trim_Front"] == numbers["nested:Left Bracket:y"] == -95, numbers
assert dict((l["id"], l["moved"] > 0) for l in r["locks"] if l["held_by"] in ("opening_edge", "wall_face")) == {
    "Opening/left": True, "Opening/right": True, "Opening/top": True, "Opening/bottom": False, "Wall_Face/face": False}
thicker = lambda r: [q["answer"] == q["expected"] for q in r["learned"] if "thicker wall" in q["settles"]]
assert thicker(r) == [True] and len(state.all("WallType")) == 1 and state.kind == "Doors" and [c.name for c in state.all("Control")] == ["VerticalArrow"], r["learned"]
assert [state.values[t.id][state.param_named("Default Elevation").id] for t in state.types] == [0, 0] and state.param_named("Width").formula == "0 mm"
assert abs(state.all("Opening")[0].loops[0]["v"][0][0] - (40 - 450) / 304.8) < 1e-9, "Revit's own 0 lies 40 beside the middle of this wall"
strict = copy.deepcopy(holed)                        # locks the recipe doesn't leave open: a refusal stops it, and is named
strict["families"][1].pop("locks")
no = lambda test: lambda m, a: "No." if test(m, a) else None
to_a = lambda *kinds: no(lambda m, a: m.endswith("NewAlignment") and [x for x in a if getattr(x, "_ref", [""])[0] in kinds])
r = in_the_wall(strict, deny=to_a("wallface"))[0]
assert r["break"] and "No." in r["break"]["error"] and "Wall_Face/face to the wall's interior face" in report.as_text(r), report.as_text(r)
r = in_the_wall(deny=to_a("wallface"))[0]            # left open: it comes out right in this wall, and the thicker one shows it
assert not [c for c in r["cases"] if c.get("faults")] and thicker(r) == [False] and [w["id"] for w in r["without"]] == ["Wall_Face/face"], report.as_text(r)
assert "Don't use this family in a wall of another thickness yet" in report.as_text(r) and "plane Wall_Face is at -75.000 and should be at -150.000" in report.as_text(r)
for change in (dict(deny=to_a("reveal")), dict(no_sketch_lines=True)):       # the hole stays where it is: every size that moves it says so
    r = in_the_wall(**change)[0]
    assert len(r["without"]) == 4 and [c for c in r["cases"] if [f for f in c.get("faults") or [] if "Opening/left NOT HELD" in f]], report.as_text(r)
r = in_the_wall(opening_at=9)[0]
assert r["break"] and "The opening could not be created." in r["break"]["error"], report.as_text(r)
r = in_the_wall(deny=no(lambda m, a: m.endswith("NewControl")))[0]
assert fine(r) and "In the view 'Ref. Level' click Create > Control, pick Single Vertical" in r["refused"][0]["why"], r["refused"]
r = in_the_wall(deny=no(lambda m, a: m.endswith("Duplicate")))[0]
assert fine(r) and thicker(r) == [False] and not r["refused"], r["learned"]        # it couldn't be tried: the page says so
assert [w for w in poche_family_page.wrong(r) if w.startswith("The check in a thicker wall didn't run: No.")] and not [w for w in poche_family_page.wrong(in_the_wall()[0]) if "thicker" in w]
on_its_face = copy.deepcopy(holed["families"][1])    # held to the wall's face, with a part of its own and no hole
on_its_face.pop("opening")
assert R.not_built_yet(on_its_face) == []
on_its_face["solids"] = copy.deepcopy(bracket["solids"])
assert "Put them in a part of their own" in R.not_built_yet(on_its_face)[0]
other_wall = copy.deepcopy(standards)
other_wall["templates"]["Sample Wall.rft"]["host_wall"]["faces"]["interior"] = -100
r = build_family.build(holed, other_wall, hole, ((bracket["name"], plate),))[0]
assert "The interior face of the template's wall is at -75.000 mm. It should be at -100.000." in r["break"]["error"], r["break"]
r = build_family.build(holed, standards, hole, ((bracket["name"], plate),), prepare=lambda sim: walls.cut(sim.state, sim.state.all("Wall")[0], [[0, 0, 0], [1, 0, 0], [1, 0, 1], [0, 0, 1]]))[0]
assert "has an opening already" in r["break"]["error"], r["break"]
r = build_family.build(holed, standards, hole, ((bracket["name"], plate),), prepare=lambda sim: sim.state.remove(sim.state.all("Wall")[0].id))[0]
assert "The open family has 0 walls. This recipe needs the template 'Sample Wall.rft'" in r["break"]["error"], r["break"]
drawn = copy.deepcopy(holed)
drawn["families"][1]["solids"] = [copy.deepcopy(bracket["solids"][0])]
assert "Put them in a part of their own" in R.not_built_yet(drawn["families"][1])[0]
print("HOLE IN A WALL PASSED")

# ---- 5b2. round parts and round holes follow the planes of their centre
bolted = sample_recipe.bolted()
r = build_family.build_all(bolted, standards)[0][1]
assert fine(r), report.as_text(r)
n = dict((c["name"], c["numbers"]) for c in r["cases"])
assert (n["Standard / normal"]["lock:Plate/hole 1 centre X"], n["Standard / Bolt Edge max"]["lock:Bolt/centre X"]) == (20, 10)
assert (n["Standard / normal"]["circle:Plate:hole 1:radius"], n["Standard / normal"]["circle:Bolt:radius"]) == (6, 5)
assert n["Standard / normal"]["solid:Bolt:min z"] == 15 and not [k for k in n["Standard / normal"] if k.startswith("corner:Bolt")]


def bolts(deny):
    return build_family.build(bolted, standards, bracket["name"], prepare=lambda sim: setattr(sim, "deny", deny))[0]
# the view that looks at the circle is refused: the usual view does it
seen = []
def first_view(member, args):
    if member.endswith("NewAlignment") and args[2]._ref[0] == "centre" and args[2]._ref not in seen:
        seen.append(args[2]._ref)
        return "Not in this view."
r = bolts(first_view)
assert fine(r) and len([m for m in r["log"] if m["what"].startswith("Locked in the usual view")]) == 2, report.as_text(r)
# no centre can be locked at all, and the recipe needs them: every one is named, and the hole and the bolt are seen to stay behind
no_centre = lambda member, args: "Invalid reference." if member.endswith("NewAlignment") and args[2]._ref[0] == "centre" else None


def leaves_open(*names):
    r = copy.deepcopy(bolted)
    r["families"][0]["locks"] = [{"id": n, "open": True, "reason": "made up"} for n in names]
    return build_family.build(r, standards, bracket["name"], prepare=lambda sim: setattr(sim, "deny", no_centre))[0]
r = leaves_open()
assert r["result"] == "BROKE" and [x["item"] for x in r["refused"]] == [
    "Plate/hole 1 centre X to Bolt_Centre", "Plate/hole 1 centre Z to Bolt_Level",
    "Bolt/centre X to Bolt_Centre", "Bolt/centre Z to Bolt_Level"], report.as_text(r)
assert [l["held"] < l["tests"] for l in r["locks"]] == [" centre " in l["id"] or "/centre " in l["id"] for l in r["locks"]]
assert "In the usual view: Invalid reference. In the view of the circle: Invalid" in r["refused"][0]["words"], r["refused"]
# the recipe leaves some or all of them open: a refusal is named and costs nothing, but a part that stays behind is still a FAIL
r = leaves_open("Bolt/*", "Plate/hole 1 centre Z")
assert r["result"] == "BROKE" and [x["item"] for x in r["refused"]] == ["Plate/hole 1 centre X to Bolt_Centre"], report.as_text(r)
assert [l["id"] for l in r["without"]] == ["Plate/hole 1 centre Z", "Bolt/centre X", "Bolt/centre Z"]
r = leaves_open("Bolt/*", "Plate/*")
assert r["result"] == "FAIL" and not r["refused"] and len(r["without"]) == 4 and "NOT HELD" in str(r["cases"]), report.as_text(r)
assert "CAN DO WITHOUT (4)" in report.as_text(r)
# Revit lists two arcs for one circle, and may take the centre of only one
once = []
def second_arc(member, args):
    if member.endswith("NewAlignment") and args[2]._ref[0] == "centre":
        once.append(1)
        return "Overconstrained." if len(once) % 3 else None
r = bolts(second_arc)
assert fine(r) and [m for m in r["log"] if m["what"].startswith("One of the circle's 2 arcs was refused")] and not r["without"], report.as_text(r)
r = bolts(lambda member, args: "No sketch." if member == "Extrusion.Sketch" else None)
assert [x["id"] for x in r["without"]] == ["Plate/hole 1 centre X", "Bolt/centre X"], report.as_text(r)
# when it keeps the family, Revit takes out one of the two locks on every centre: no lock is lost, and the page says nothing
def one_each(state):
    seen, gone = set(), 0
    for d in [d for d in state.all("Dimension") if getattr(d, "locked", False)]:
        key = repr(sorted(r[:3] for r in d.refs)) if [r for r in d.refs if r[0] == "centre"] else None
        if key in seen:
            state.remove(d.id)
            gone += 1
        elif key:
            seen.add(key)
    return gone
real, M.drop_doubles = M.drop_doubles, one_each
try:
    r = bolts(None)
finally:
    M.drop_doubles = real
assert fine(r) and len(r["dropped"]["doubles"]) == 4 and not r["dropped"]["locks"] and not r["dropped"]["not judged"], report.as_text(r)
assert "took out 4 locks that it had twice" in report.as_text(r) and "took out" not in poche_family_page.page(
    dict(r, result="PASS"), "GEN", "", []).split("click a line to open it")[0]
print("CIRCLES PASSED (built, followed, and noticed when they stay behind)")

# ---- 5b2a. a 2D family placed in views of a 3D one, which is itself nested in another
flat_part = sample_recipe.with_part()
dot, holder, outer = [f["name"] for f in flat_part["families"]]
dot_state = build_family.build(flat_part, standards, dot)[1]


def with_part(name=holder, given=flat_part, loaded=((dot, dot_state),), folder=build_family.LIB, **more):
    return build_family.build(given, standards, name, loaded, engine_folder=folder, prepare=lambda sim: [setattr(sim, k, v) for k, v in more.items()])


r, holder_state = with_part()
assert fine(r) and not r["refused"] and not r["dropped"]["locks"], report.as_text(r)
held = dict((l["id"], l["plane"]) for l in r["locks"] if " Dot/" in l["id"] and l["held"] == l["tests"])
assert held == {"Upper Dot/on": "Center (Left/Right)", "Upper Dot/Y": "Plate_Front", "Upper Dot/Z": "Bracket_Centre", "Side Dot/on": "Center (Left/Right)",
                "Side Dot/Y": "Plate_Front", "Side Dot/Z": "Plate_Top", "Plan Dot/on": "Ref. Level", "Plan Dot/X": "Plate_Left", "Plan Dot/Y": "Plate_Front"}, held
parts = holder_state.all("FamilyInstance")
assert [(e.settings["FOREGROUND"], e.settings["GEOM_VISIBILITY_PARAM"]) for e in parts] == [(1, 49154)] * 3
# in the view from the left its own left points to the back, so the middle of the one held by it lies 8 mm in front
assert abs((parts[1].point[1] - parts[0].point[1]) * 304.8 + 8) < 1e-6, [e.point for e in parts]
r = with_part(outer, loaded=((holder, holder_state),))[0]
assert fine(r), report.as_text(r)
# no setting to draw it in front: a step for a person, never silence
r = with_part(no_foreground=True)[0]
assert fine(r) and [x["why"] for x in r["refused"]] == ["Select the 2D part '%s' and tick Draw in Foreground in its Properties" % n for n in (
    "Upper Dot", "Side Dot", "Plan Dot")], report.as_text(r)
# Revit takes one way or another, starts the part a quarter turn off, or lays it mirrored: it ends up in the same place
def spots(state):
    return [([round(v * 304.8, 6) for v in e.point], e.frame) for e in state.all("FamilyInstance")]
for way, words in (("view", "placed in the view"), ("direction", "work plane, with a direction. Refused in the view: Family cannot be placed as hosted"), ("own face", "on that work plane as on a face")):
    for turned in (False, True):
        r, state = with_part(flat_ways=(way,), turned_2d=turned) if way != "view" or not turned else (r, state)
        assert fine(r) and not r["to_place"] and words in str(r["log"]) and spots(state) == spots(holder_state), (way, turned, report.as_text(r))
for way in ("datum", "face"):                           # the plane faces away from the view, so there it is mirrored: its left would be on the wrong side
    r, state = with_part(flat_ways=(way,))
    assert [p["part"] for p in r["to_place"]] == ["Side Dot"] and "It is mirrored there" in report.as_text(r) and "It lies mirrored in the view 'Left'" in str([m["what"] for m in r["log"]]), report.as_text(r)
# no way at all, or no lock: the rest is built and tested, a person places the parts, and the report says how
no_lock = lambda member, args: "No." if member.endswith("NewAlignment") and "inst" in (args[1]._ref[0], args[2]._ref[0]) else None
for more, words in (({"flat_ways": ()}, "is not ViewBased"), ({"flat_ways": ("point", "level")}, "It doesn't lie in the view 'Left'."), ({"deny": no_lock}, "All four ways were refused. The first: No.")):
    r, state = with_part(**more)
    left = [p["part"] for p in r["to_place"]]
    assert fine(r) and r["result"] == "INCOMPLETE" and not r["refused"] and left == ["Upper Dot", "Side Dot", "Plan Dot"][:2 if "point" in str(more) else 3], report.as_text(r)
    assert len(state.all("FamilyInstance")) == 3 - len(left) and words in str([q["answer"] for q in r["learned"]]), r["learned"]
    assert not [l for l in r["locks"] if l["id"].split("/")[0] in left] and not [d for d in state.all("Dimension") if d.sub == "align" and [
        x for x in d.refs if x[1] not in state.elements]], r["locks"]
text = report.as_text(r)
for words in ("PLACE 3 2D PARTS", "Upper Dot: click Modify > Align, then the plane Bracket_Centre, then the level centre line of the part.",
              "Side Dot: click Modify > Align, then the plane Plate_Front, then the left side of the part.", "Plan Dot: open the view Ref. Level", "Placement Plane is Reference Plane : Center (Left/Right)", "Placement Plane is Level : Ref. Level",
              "tick only medium and fine", "Select all 3 and see that Draw in Foreground is ticked"):
    assert words.lower() in text.lower(), (words, text)
own = copy.deepcopy(flat_part)                         # at every level: nothing to do
for part in own["families"][1]["nested"]:
    part.pop("detail")
assert [p["detail"] for p in with_part(given=own, flat_ways=())[0]["to_place"]] == [None] * 3
# an older 2D family is no reason to try another way, or to place it by hand
older = copy.deepcopy(flat_part)
older["sizes"]["Dot Width"]["value"] = 9
older["families"][0]["types"][1]["set"] = {"Dot Width": 15}
r = with_part(given=older)[0]
assert r["result"] == "BROKE" and "Build and load its latest version" in r["break"]["error"], report.as_text(r)
r = with_part(own_depth=500.0)[0]                     # Revit decides how deep a part lies in its view: written down, not judged, and no 0 in its place
assert fine(r) and not r["refused"] and len([m for m in r["log"] if "another depth" in m["what"] and m["numbers"]["at"] == 500]) == 3, report.as_text(r)
assert not [l for l in r["locks"] if l["id"].endswith("Dot/on")] and [k for k in sorted(r["cases"][0]["numbers"]) if k.startswith("nested:")] == [
    "nested:Plan Dot:x", "nested:Plan Dot:y", "nested:Side Dot:y", "nested:Side Dot:z", "nested:Upper Dot:y", "nested:Upper Dot:z"], sorted(r["cases"][0]["numbers"])
# Revit gives the part's directions in a way nobody foresaw: no matter when its middle is held, a step by hand when a side is
middles = copy.deepcopy(flat_part)
for n in middles["families"][1]["nested"]:
    n["holds"][0]["ref"] = "centre_lr"
r = with_part(given=middles, odd_ways=True, flat_ways=("view",))[0]
assert fine(r) and not r["refused"] and not r["to_place"] and len([m for m in r["log"] if "can't be held along" in m["what"]]) == 6, report.as_text(r)
r = with_part(odd_ways=True, flat_ways=("view",))[0]
assert [p["part"] for p in r["to_place"]] == ["Side Dot", "Plan Dot"] and "can't be held along Y by left" in report.as_text(r), report.as_text(r)
for change, words in (                                # a recipe that has the two references the wrong way round never comes out clean
        (lambda f: f["nested"][0]["holds"][0].update(ref="centre_fb"), "are not lined up"),
        (lambda f: f["nested"][1]["holds"][0].update(ref="front"), "has no plane marked front")):
    odd = copy.deepcopy(flat_part)
    change(odd["families"][1])
    r = with_part(given=odd)[0]
    assert r["result"] == "INCOMPLETE" and len(r["to_place"]) == 1 and words in report.as_text(r), report.as_text(r)
for change, words in (
        (lambda f: f["nested"][0].pop("on"), "is a 2D family, and the recipe doesn't say which plane it lies on"),
        (lambda f: f["nested"][0].update(on="Plate_Left"), "a 2D part on a plane that the recipe makes"),
        (lambda f: f["nested"][0].update(links=[{"host": "Plate Width", "nested": "Dot Width"}]), "links or a swap on a 2D part"),
        (lambda f: f["nested"][0]["holds"].pop(), "isn't held to two planes")):
    odd = copy.deepcopy(flat_part)
    change(odd["families"][1])
    r = with_part(given=odd)[0]
    assert r["result"] == "BROKE" and r["break"]["undone"] and words in report.as_text(r), report.as_text(r)
odd = copy.deepcopy(flat_part)
odd["families"][2]["nested"][0]["on"] = "Center (Left/Right)"
assert "is not a 2D family" in report.as_text(with_part(outer, odd, ((holder, holder_state),))[0]) or R.not_built_yet(odd["families"][2])

# ---- 5b2b. symbolic lines in a 3D family: a circle seen from the side, a line in plan, a slanted one on a plane that moves
symbolic = sample_recipe.with_lines()


def with_lines(folder=build_family.LIB, **more):
    return build_family.build(symbolic, standards, symbolic["main"], engine_folder=folder, prepare=lambda sim: [setattr(sim, k, v) for k, v in more.items()])
r, state = with_lines()
n = dict((c["name"], c["numbers"]) for c in r["cases"])
assert fine(r) and not r["refused"] and not r["without"] and len(r["locks"]) == 24, report.as_text(r)
assert [n["Standard / normal"]["lock:" + k] for k in ("Dot/centre Y", "Dot/centre Z", "Across/line", "Across/end", "Brace/end Z")] == [-4, 80, -4, 40, 102.5]
assert [n["Standard / Plate Height max"]["lock:" + k] for k in ("Dot/centre Z", "Brace/end Z")] == [100, 127.5]
assert [n["Standard / normal"]["lock:%s/on" % k] for k in ("Dot", "Across", "Brace")] == [0, 0, -54]
assert [l["held_by"] for l in R.locks(symbolic["families"][0])][-12:] == [
    "sketch_plane", "centre", "centre", "sketch_plane", "line", "line_end", "line_end", "sketch_plane"] + ["line_end"] * 4
assert n["Standard / normal"]["circle:Dot:radius"] == 4 and n["Standard / Arm Visible off"]["visible:Brace"] == 0
seen = [e.visibility for e in state.all("SymbolicCurve")]
assert seen == [{"_IsShownInCoarse": False, "_IsShownInMedium": False, "_IsShownInFine": True}] * 2 + [None], seen
assert len(set(e.settings["FAMILY_ELEM_SUBCATEGORY"] for e in state.all("SymbolicCurve"))) == 1
assert all(e.foreground for e in state.all("SymbolicCurve")), "a line inside a solid would be hidden by it"
r, _ = with_lines(deny=lambda member, args: "No." if member == "SymbolicCurve.IsDrawnInForeground" and args else None)
assert fine(r) and [x["why"] for x in r["refused"]] == ["Select the line '%s' and tick Draw in Foreground in its Properties" % n for n in ("Dot", "Across", "Brace")], report.as_text(r)
r, state = with_lines()
# a circle that can't be locked is left out, and becomes a step for a person. The rest of the family is built and tested
centre = lambda member, args: "Invalid reference." if member.endswith("NewAlignment") and "centre" in (args[1]._ref[0], args[2]._ref[0]) else None
r, state = with_lines(deny=centre)
assert fine(r) and len(state.all("SymbolicCurve")) == 2 and not r["without"] and [x["why"][:44] for x in r["refused"]] == [
    "Revit wouldn't lock the circle 'Dot', so it "], report.as_text(r)
assert "radius of 4 mm on 'Center (Left/Right)', with its centre where Plate_Front and Bracket_Centre cross" in report.as_text(r)
only_z = []                                          # the first of its two locks took, and goes with it
r, state = with_lines(deny=lambda member, args: centre(member, args) and (only_z.append(1) or len(only_z) > 1 and "No." or None))
assert fine(r) and len(r["refused"]) == 1 and len(state.all("SymbolicCurve")) == 2 and not r["dropped"]["locks"], report.as_text(r)
# a line that can't be locked is left out too, straight or sloped
r, state = with_lines(deny=lambda member, args: "No." if member.endswith("NewAlignment") and "curve" in (args[1]._ref[0], args[2]._ref[0]) else None)
assert fine(r) and len(state.all("SymbolicCurve")) == 2 and "the line 'Across', so it was left out. To add it, draw a symbolic line on 'Ref. Level', from where Plate_Left and Plate_Front cross to" in r["refused"][0]["why"], report.as_text(r)


def for_line(member_ends, slope, ask):
    """refuses a call when it is about a symbolic line that slopes, or not only then."""
    def prepare(sim):
        def deny(member, args):
            e = sim.state.elements.get(ask(args)) if member.endswith(member_ends) else None
            return "No." if e is not None and e.cls == "SymbolicCurve" and not e.circle and (not slope or min(
                abs(v - w) for v, w in zip(e.a[::2], e.b[::2])) > 1e-6) else None
        sim.deny = deny
    return prepare
ends = lambda args: ([r._ref[1] for r in args[1:] if r._ref[0] == "end"] or [None])[0]
r, state = build_family.build(symbolic, standards, symbolic["main"], prepare=for_line("NewAlignment", True, ends))
assert fine(r) and [x["call"] for x in r["refused"]] == ["The lock on Brace"] and len(state.all("SymbolicCurve")) == 2, report.as_text(r)
assert "from where Plate_Left and Arm_Bottom cross to where Plate_Right and Arm_Top cross. Lock each end to its two" in r["refused"][0]["why"] and \
    r["refused"][0]["why"].endswith("Then click the small box beside Visible and pick Arm Visible"), r["refused"]
# its Visible setting can't be tied: a hand step, and the sizes aren't blamed for it
r, state = build_family.build(symbolic, standards, symbolic["main"], prepare=for_line("AssociateElementParameterToFamilyParameter", False, lambda args: args[0]._eid))
assert fine(r) and [x["why"] for x in r["refused"]] == [
    "Select the line 'Brace', click the small box beside Visible in its Properties and pick Arm Visible"], report.as_text(r)
# the call for its detail levels may be refused: then the number behind it does it
r, state = with_lines(deny=lambda member, args: "No." if member == "SymbolicCurve.SetVisibility" else None)
assert fine(r) and not r["refused"] and [e.settings.get("GEOM_VISIBILITY_PARAM") for e in state.all("SymbolicCurve")][:2] == [32830] * 2, [
    e.settings.get("GEOM_VISIBILITY_PARAM") for e in state.all("SymbolicCurve")]
# a line that stays where it was when the plane it is drawn on moves
r = build_family.build(symbolic, standards, bracket["name"], prepare=lambda sim: setattr(sim.state, "lines_stay", True))[0]
bad = [c["faults"] for c in r["cases"] if c["faults"]]
assert r["result"] == "FAIL" and "Brace/on NOT HELD to its plane: it is 10.000 mm from Arm_Front." in str(bad), bad
odd = copy.deepcopy(symbolic)
odd["families"][0]["lines"][1].update({"on": "Plate_Top", "from": {"y": "Plate_Front", "z": "Plate_Top"}, "to": {"y": "Center (Front/Back)", "z": "Plate_Top"}})
assert "is square to Z" in build_family.build(odd, standards, bracket["name"])[0]["break"]["error"]
# an arc in the plane that moves, its centre above it
bow = copy.deepcopy(symbolic)
bow["sizes"]["Bow Radius"] = dict(bow["sizes"]["Dot Radius"], value=100, min=100, max=100)
bow["families"][0]["lines"][2]["arc"] = {"radius": "Bow Radius", "centre": "+Z"}
r = build_family.build(bow, standards, symbolic["main"])[0]
assert fine(r) and [l["held_by"] for l in R.locks(bow["families"][0])][-6:] == ["sketch_plane"] + ["arc_end"] * 4 + ["arc"], report.as_text(r)
# a pattern the template doesn't have: drawn solid, and named for a person to set
dashed = copy.deepcopy(standards)
dashed["object_styles"]["categories"]["Generic Models"]["subcategories"]["Sample Metal"]["pattern"] = "No Such Pattern"
r = build_family.build(symbolic, dashed, bracket["name"])[0]
assert fine(r) and [x["why"] for x in r["refused"]] == ["'Sample Metal' was drawn solid. In Manage > Object Styles, set its line pattern to No Such Pattern"], report.as_text(r)
print("LINES IN A 3D FAMILY PASSED")

# ---- 5b3. 2D: lines between planes, a sloped one, a nested part, a tick and detail levels
drawing = sample_recipe.drawing()
flat = build_family.build_all(drawing, standards)
square = build_family.build(drawing, standards, "DET_Sample Square")[1]
for name, r in flat:
    assert fine(r) and not r["refused"], report.as_text(r)
n = dict((c["name"], c["numbers"]) for c in flat[1][1]["cases"])
usual, deep, off = [n["Standard / " + k] for k in ("normal", "Depth max", "Show Swing off")]      # worked out by hand
assert [usual["lock:" + k] for k in ("Mitre/end X", "Mitre/end Y", "Swing/line", "Tube/Y", "Face/end")] == [20, 20, 45, 45, 400]
assert [deep["lock:" + k] for k in ("Mitre/end X", "Face Inside/line", "Swing/end")] == [30, 30, 55]
assert (deep["nested:Tube:x"], deep["nested:Tube:y"], "nested:Tube:z" in deep) == (55, 55, False)
assert (usual["visible:Swing"], off["visible:Swing"], off["visible:Tube"] if "visible:Tube" in off else 1) == (1, 0, 1)
assert len(flat[1][1]["locks"]) == 15 and not [m for m in flat[1][1]["log"] if "was refused" in m["what"]]


def draw(prepare=None, folder=build_family.LIB):
    return build_family.build(drawing, standards, drawing["main"], (("DET_Sample Square", square),), engine_folder=folder, prepare=prepare)[0]


# a 2D part in a 2D family: nobody has seen how Revit takes it. In a 3D family it refused the first way on 2026-12-26
plain = json.loads(json.dumps(drawing))
del plain["families"][1]["nested"][0]["links"]


def draw_part(recipe, ways=None, more=None):
    def prepare(sim):
        if more:
            more(sim)
        if ways is not None:
            sim.flat_in_flat, sim.flat_ways = True, ways
    return build_family.build(recipe, standards, drawing["main"], (("DET_Sample Square", square),), prepare=prepare)[0]
for one in (plain, drawing):                         # without links and with them
    for ways, how in ((None, "placed in the view"), (("sketch", "point"), "placed on a work plane that faces the view. Refused in the view: Family cannot be placed")):
        r = draw_part(one, ways)
        assert fine(r) and not r["refused"] and not r["to_place"] and [m for m in r["log"] if how in m["what"]], report.as_text(r)
        assert [q["answer"] for q in r["learned"] if q["asked"] == "the placement type of DET_Sample Square"] == ["ViewBased"], r["learned"]
# a way that lays it mirrored is no way: the tests see only where its middle is
for one in (plain, drawing):
    turn = lambda *ways: lambda sim: setattr(sim, "mirrored_ways", ways)
    r = draw_part(one, ("sketch", "point"), turn("sketch"))
    assert fine(r) and not r["to_place"] and [m for m in r["log"] if "placed at a point. Refused" in m["what"] and "It is mirrored there" in m["what"]], report.as_text(r)
    r = draw_part(one, ("view",), turn("view"))
    assert fine(r) and [p["part"] for p in r["to_place"]] == ["Tube"] and "It is turned or mirrored there" in report.as_text(r), report.as_text(r)
    assert len(r["to_link"]) == len(one["families"][1]["nested"][0].get("links", [])), r["to_link"]
# a lock that Revit refuses is a reason to try the next way too, also when the part is linked
only = []
r = draw_part(drawing, ("sketch", "point"), lambda sim: setattr(sim, "deny", lambda m, a: "No." if m.endswith("NewAlignment") and "inst" in (
    a[1]._ref[0], a[2]._ref[0]) and (only.append(1) or len(only) < 3) else None))
assert fine(r) and not r["to_place"] and not r["to_link"] and "No." in str([m["what"] for m in r["log"]]) and len(r["locks"]) == 15, report.as_text(r)
r = draw_part(plain, ())                             # no way at all: the rest is built, and a person places it
steps = str(report.place_step(r))
assert r["result"] == "INCOMPLETE" and [p["part"] for p in r["to_place"]] == ["Tube"] and "takes no way" not in report.as_text(r), report.as_text(r)
assert "Click Create > Detail Component and pick DET_Sample Square, type Standard" in steps and "Work Plane" not in steps and "Foreground" not in steps, steps
r = draw_part(drawing, ())                           # with links a person makes those too
steps = str(report.place_step(r) + report.link_step(r))
assert fine(r) and r["result"] == "INCOMPLETE" and r["to_link"] == [{"part": "Tube", "nested": "Square Size", "host": "Tube Size"}], report.as_text(r)
assert "at the right end of the row Square Size, pick Tube Size and click OK" in steps and "Link one size by hand" in steps, steps
print("2D PART IN A 2D FAMILY PASSED")


def levels(sim_seen):
    sim = sim_seen[0]
    got = sorted(e.settings["GEOM_VISIBILITY_PARAM"] for e in sim.state.elements.values()
                 if "GEOM_VISIBILITY_PARAM" in getattr(e, "settings", {}))
    return [[k for k, bit in ((u"coarse", 13), (u"medium", 14), (u"fine", 15)) if v >> bit & 1] for v in got]
sims = []
assert fine(draw(sims.append)) and levels(sims) == [["medium", "fine"], ["fine"]] or levels(sims) == [["fine"], ["medium", "fine"]], levels(sims)
# Revit wants the line named first: the other order does it, and the report says so
order = lambda member, args: "No." if member.endswith("NewAlignment") and args[2]._ref[0] in ("curve", "end") else None
r = draw(lambda sim: setattr(sim, "deny", order))
assert fine(r) and len([m for m in r["log"] if "the line first." in m["what"]]) == 13, report.as_text(r)
# Revit only takes the plane as a whole: the third way does it
r = draw(lambda sim: setattr(sim, "deny", lambda member, args: "No." if member == "ReferencePlane.GetReference" and sim.now and [
    e for e in sim.state.all("DetailCurve")] and not sim.state.all("FamilyInstance") else None))
assert fine(r) and len([m for m in r["log"] if "the whole plane first" in m["what"]]) == 13, report.as_text(r)
# no end can be locked any way: each one is named, and seen to stay behind
r = draw(lambda sim: setattr(sim, "deny", lambda member, args: "Invalid." if member.endswith("NewAlignment") and "end" in (
    args[1]._ref[0], args[2]._ref[0]) else None))
assert r["result"] == "BROKE" and r["break"]["undone"] and len(r["refused"]) == 10, report.as_text(r)
assert set(l["id"] for l in r["locks"] if l["held"] < l["tests"]) >= {"Mitre/end X", "Mitre/end Y", "Face/end", "Swing/end"}


# Revit ticks all three levels at the first number: the second one does it. At every number: a hand step that names both
r = draw(lambda sim: setattr(sim, "all_ticked", "first"))
assert fine(r) and not r["refused"], report.as_text(r)
r = draw(lambda sim: setattr(sim, "all_ticked", "always"))
assert r["result"] == "INCOMPLETE" and fine(r) and len(r["refused"]) == 2 and "It was -1. Set to 49214, it reads 57406. Set to 49214, it reads 57406." in [
    x["error"] for x in r["refused"]], r["refused"]
# the number behind the detail levels can't be changed, or doesn't mean what Autodesk said: a hand step, never silence
def frozen(sim):
    sim.deny = lambda m, args: "Read-only." if m == "Parameter.Set" and args[0] in (57344, 32768, 32768 + 62, 49152, 49152 + 62) else None
r = draw(frozen)
assert r["result"] == "INCOMPLETE" and fine(r) and [x["why"] for x in r["refused"]] == [
    "Select 'Swing', click Visibility Settings and tick only medium, fine",
    "Select 'Tube', click Visibility Settings and tick only fine"], report.as_text(r)
for what, old, new, words in (
        ("a sloped line's end left loose", '            for key, plane, how, axis in R.line_holds(l):\n',
         '            for key, plane, how, axis in R.line_holds(l):\n                if key == "Mitre/end Y":\n                    continue\n', "Mitre/end Y NOT HELD to its plane"),
        ("a line's tick not linked", "            self.link_visible(element, entry)", "            pass", "Swing is shown. It should be hidden.")):
    folder = tempfile.mkdtemp()
    try:
        for f in ("engine", "recipe", "report", "shared"):
            shutil.copy(os.path.join(build_family.LIB, "poche_family_%s.py" % f), folder)
        shutil.copy(os.path.join(build_family.LIB, "poche_names.py"), folder)
        path = os.path.join(folder, "poche_family_engine.py")
        with io.open(path, encoding="utf-8") as f:
            text = f.read()
        assert text.count(old) == 1, what
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new))
        r = draw(folder=folder)
        assert r["result"] == "FAIL" and words in report.as_text(r), (what, report.as_text(r))
    finally:
        shutil.rmtree(folder)
print("2D DETAILS PASSED")


# ---- 5b4. 2D arcs and circles
bent = sample_recipe.round_drawing()


def draw_round(prepare=None):
    return build_family.build(bent, standards, bent["main"], (("DET_Sample Square", square),), prepare=prepare)[0]


r = draw_round()
assert fine(r) and not r["refused"], report.as_text(r)
n = dict((c["name"], c["numbers"]) for c in r["cases"])
usual, long, deep = [n["Standard / " + k] for k in ("normal", "Length max", "Depth max")]      # worked out by hand
assert [usual["lock:" + k] for k in ("Fillet/start X", "Fillet/start Y", "Fillet/end X", "Fillet/end Y")] == [400, 0, 410, 10]
assert [long["lock:" + k] for k in ("Fillet/start X", "Fillet/end X", "Bump/end X", "Pin/centre X")] == [500, 510, 510, 45]
assert [deep["lock:" + k] for k in ("Bump/start Y", "Bump/end Y", "Pin/centre X", "Pin/centre Y")] == [30, 30, 55, 55]
assert deep["circle:Pin:radius"] == 5 and "lock:Fillet/arc" not in usual and "circle:Fillet:radius" not in usual
held = dict((l["id"], l) for l in r["locks"])
assert len(held) == 15 + 5 + 5 + 2 and held["Fillet/arc"]["plane"] == "-" and all(l["held"] == l["tests"] for l in r["locks"])
assert held["Fillet/arc"]["moved"] and held["Bump/arc"]["moved"] > held["Fillet/arc"]["moved"]
told = dict((m["name"], m) for m in r["log"] if m["what"] in ("Arc", "Circle"))
assert told["Fillet"]["numbers"] == {"from x": 400, "from y": 0, "to x": 410, "to y": 10, "radius": 10}, told
assert told["Pin"]["numbers"] == {"centre x": 45, "centre y": 45, "radius": 5}, told

# Revit may run an arc from its other end. The right end still goes to the right plane
r = draw_round(lambda sim: setattr(sim, "turned_arcs", True))
assert fine(r) and not r["refused"] and len([m for m in r["log"] if "the other way round" in m["what"]]) == 2, report.as_text(r)
assert [c["numbers"] for c in r["cases"]] == [n[c["name"]] for c in r["cases"]]
# the ends follow but the curve between them doesn't: a fault that gives the radius, never a pass
r = draw_round(lambda sim: setattr(sim.state, "stiff_arcs", True))
assert r["result"] == "FAIL" and "Fillet/arc NOT HELD to its plane" in report.as_text(r) and "Fillet has a radius of" in report.as_text(r), report.as_text(r)
# a circle gives its centre only once its mark is on, or never
r = draw_round(lambda sim: setattr(sim, "no_centre", "mark"))
assert fine(r) and [m for m in r["log"] if "Center Mark Visible had to be turned on" in m["what"] and m["name"].startswith("Pin/")], report.as_text(r)
r = draw_round(lambda sim: setattr(sim, "no_centre", "ever"))
assert r["result"] == "BROKE" and r["break"]["undone"] and [x["item"] for x in r["refused"]] == [
    "Pin/centre X to Tube_Across", "Pin/centre Y to Tube_Middle"], report.as_text(r)
assert "Pin/centre X NOT HELD to its plane" in report.as_text(r)
# an arc that can't reach from one end to the other stops the build
odd = copy.deepcopy(bent)
odd["sizes"]["Bump Radius"]["value"] = 5
r = build_family.build(odd, standards, odd["main"], (("DET_Sample Square", square),))[0]
assert r["result"] == "BROKE" and "An arc of radius 5" in r["break"]["error"], report.as_text(r)
print("ROUND LINES PASSED")


# ---- 5b5. 2D fills: hollow, slanted, with a round corner, one in front, and an arc round a point
hatched = sample_recipe.hatched_drawing()
seen = []
tube = build_family.build(hatched, standards, "DET_Sample Square", prepare=seen.append)
assert fine(tube[0]) and not tube[0]["refused"], report.as_text(tube[0])
n = dict((c["name"], c["numbers"]) for c in tube[0]["cases"])
thin, thick = [n["Standard / " + k] for k in ("normal", "Square Wall max")]      # worked out by hand: 50 wide, 6 and 10 thick
assert [thin["lock:Tube Wall/" + k] for k in ("side 1", "side 2", "hole 1 side 2", "hole 1 side 4")] == [-25, 25, 19, -19]
assert (thick["corner:Tube Wall:hole 1:1:x"], thick["corner:Tube Wall:1:x"], thick["lock:Tube Wall/hole 1 side 2"]) == (-15, -25, 15)
made = [e for e in seen[0].state.all("FillPatternElement") if e.name == "Sample Hatch"][0]
assert [round(g[1] * 304.8, 6) for g in made.grids] == [3, 3] and [round(v * 304.8, 4) for v in made.grids[1][2]] == [-0.5657, 0.5657]
kind = [e for e in seen[0].state.all("FilledRegionType") if e.name == "Sample Hatch"][0]
assert (kind.ForegroundPatternId, kind.LineWeight, kind.masking) == (made.id, 1, True)


def draw_fills(prepare=None, change=None):
    r = copy.deepcopy(hatched)
    if change:
        change(r)
    return build_family.build(r, standards, r["main"], (("DET_Sample Square", tube[1]),), prepare=prepare)[0]


seen = []
r = draw_fills(seen.append)
assert fine(r) and not r["refused"], report.as_text(r)
n = dict((c["name"], c["numbers"]) for c in r["cases"])
usual, long, deep, off = [n["Standard / " + k] for k in ("normal", "Length max", "Depth max", "Show Swing off")]
assert [long["corner:Clip:%d:%s" % c] for c in ((1, "x"), (2, "x"), (4, "x"), (5, "x"), (5, "y"))] == [510, 540, 500, 500, 10]
assert [deep["corner:Skin:%d:%s" % c] for c in ((3, "y"), (4, "x"), (4, "y"))] == [30, 30, 30]
assert (usual["lock:Skin/side 1"], usual["lock:Skin/side 2"]) == (0, 400) and "lock:Skin/side 4" not in usual and "lock:Clip/side 5" not in usual
assert (usual["circle:Leaf Swing:radius"], long["circle:Leaf Swing:radius"], long["lock:Leaf Swing/end Y"]) == (200, 250, 250)
assert (usual["visible:Clip"], off["visible:Clip"], off["visible:Skin"]) == (1, 0, 1)
held = dict((l["id"], l) for l in r["locks"])
assert held["Clip/side 5"]["held_by"] == "arc" and held["Skin/side 4"]["held_by"] == "corners" and held["Skin/side 1"]["held_by"] == "fill_edge"
assert all(l["held"] == l["tests"] for l in r["locks"]) and held["Clip/side 5"]["moved"] and held["Leaf Swing/arc"]["moved"]
assert held["Leaf Swing/centre X"]["held_by"] == "centre" and (usual["lock:Leaf Swing/centre X"], usual["lock:Leaf Swing/centre Y"]) == (45, 0)
made = [seen[0].state.elements[i].cls for i in sorted(seen[0].state.elements)]
made = [c for c in made if c in ("FilledRegion", "DetailCurve", "FamilyInstance")]       # in the order they were made: the clip is last
assert made[:2] + made[-2:] == ["FilledRegion", "DetailCurve", "FamilyInstance", "FilledRegion"], made
assert [m["numbers"] for m in r["log"] if m["what"] == "Edges that can be locked"] == [{"before": 4, "after": 4}, {"before": 5, "after": 5}]
assert [m["name"] for m in r["log"] if m["what"].startswith("Made last, to lie in front")] == ["Clip"]

# one hold of an arc's centre is made. Where Revit refuses it the other is tried, and with none the arc doesn't follow
assert [m["name"] for m in r["log"] if "is enough" in m["what"]] == ["Leaf Swing/centre Y"]
for refused in (("centre Y",), ("centre X", "centre Y")):
    r = draw_fills(lambda sim: setattr(sim, "deny", lambda m, args: "Over-constrained." if m.endswith("NewAlignment") and [
        1 for a, b in ((args[1]._ref, args[2]._ref), (args[2]._ref, args[1]._ref)) if a[0] == "centre" and sim.state.elements[a[1]].mid
        and "centre " + "XY"[M.where(sim.state, b)[0]] in refused] else None))
    assert len([x for x in r["log"] if "Extra hold refused" in x["what"] and x["name"].startswith("Leaf Swing/centre")]) == len(refused)
    assert [m["name"] for m in r["log"] if "is enough" in m["what"]] == ["Leaf Swing/centre X"][len(refused) - 1:], report.as_text(r)
    assert not r["refused"] and (fine(r) if len(refused) == 1 else r["result"] == "FAIL" and "Leaf Swing has a radius of" in report.as_text(r)), (
        report.as_text(r))
# Revit has no detail levels for a fill that a script can set (seen on 2026-12-25): a hand step
r = draw_fills(change=lambda r: r["families"][1]["fills"][0].update(detail=["fine"]))
assert fine(r) and [(x["call"], "tick only fine" in x["why"]) for x in r["refused"]] == [("Visibility Settings of Clip", True)], report.as_text(r)
# no invisible border: a hand step, and the build stays
r = draw_fills(lambda sim: setattr(sim, "no_invisible", True))
assert fine(r) and ["<Invisible lines>" in x["why"] for x in r["refused"]] == [True, True], report.as_text(r)
# the ends of the clip's round corner are held by the edge, else by the sketch. With neither, the tests see it stay behind
taken = lambda r, how: len([m for m in r["log"] if m["what"] == "Extra hold taken by the end of " + how])
r = draw_fills()
assert (taken(r, "an edge"), taken(r, "a line in the sketch")) == (4, 0), report.as_text(r)
r = draw_fills(lambda sim: setattr(sim, "deny", lambda m, args: "No." if m == "Edge.GetEndPointReference" else None))
assert fine(r) and (taken(r, "an edge"), taken(r, "a line in the sketch")) == (0, 4), report.as_text(r)
r = draw_fills(lambda sim: setattr(sim, "deny", lambda m, args: "No." if m.endswith(("GetDependentElements", "Edge.GetEndPointReference")) else None))
assert r["result"] == "FAIL" and "Skin/side 4 NOT HELD to its plane" in report.as_text(r) and "can't reach over" in report.as_text(r), report.as_text(r)
assert [x for x in r["log"] if x["what"] == "Extra hold refused, by the end of a line in the sketch: No." and x["name"] == "Clip/corner 1, X"], report.as_text(r)
# a size that leaves the clip a side Revit can't draw is a size that breaks
r = draw_fills(change=lambda r: r["sizes"]["Clip Leg"].update({"min": r["sizes"]["Fillet"]["value"] + 0.5}))
assert "a fill has a side of 0.5 mm" in report.as_text(r), report.as_text(r)
# a fill gives nothing any more once its border is invisible: only noted. A type that isn't masking is made so first
r = draw_fills(lambda sim: (setattr(sim, "no_edges", "border"), [setattr(t, "masking", False) for t in sim.state.all("FilledRegionType")]))
assert fine(r) and not r["refused"], report.as_text(r)
assert [m["numbers"] for m in r["log"] if m["what"] == "Edges that can be locked"] == [{"before": 4, "after": 0}, {"before": 5, "after": 0}]
# a fill gives nothing to lock at all: every side is named and the build is undone
r = draw_fills(lambda sim: setattr(sim, "no_edges", "ever"))
assert r["result"] == "BROKE" and r["break"]["undone"] and [x["item"] for x in r["refused"]][:2] == [
    "Skin/side 1 to Center (Front/Back)", "Skin/side 2 to Skin_Cut"] and len(r["refused"]) == 7, report.as_text(r)
# Revit reads the angle of a hatch another way than it was given
r = draw_fills(lambda sim: setattr(sim, "grid_turn", 57.3))
assert r["result"] == "BROKE" and "The hatch reads back as" in r["break"]["error"], report.as_text(r)
# an arc whose ends aren't equally far from its centre, a fill type nobody described, a hatch without lines
for change, words in ((lambda r: r["families"][1]["planes"][-1].update(distance="Length"), "They should be equally far"),
                      (lambda r: r["families"][1]["fills"][0].update(fill_type="Nothing"), "no fill type called 'Nothing'")):
    r = draw_fills(change=change)
    assert r["result"] == "BROKE" and words in r["break"]["error"], report.as_text(r)
named = copy.deepcopy(standards)
named["object_styles"]["categories"]["Detail Items"]["fill_types"]["Sample Hatch"] = {"pattern": "An office hatch"}
r = build_family.build(hatched, named, "DET_Sample Square")[0]
assert r["result"] == "BROKE" and "don't say how to draw it" in r["break"]["error"], report.as_text(r)
print("FILLS PASSED")

# ---- 5b5b. a fill draws its own outline, one side on another line and one with none
lined = sample_recipe.outlined_drawing()
drawn_as = lambda r: dict(line.split(", drawn as ") for line in r["outlines"])
ring = build_family.build(lined, standards, "DET_Sample Square")
assert fine(ring[0]) and not ring[0]["refused"] and drawn_as(ring[0]) == {"Tube Wall": "Sample Cut"}, report.as_text(ring[0])
assert not ring[1].all("DetailCurve") and ring[0]["dropped"] == {"locks": [], "not judged": [], "doubles": [], "sizes": len(ring[0]["cases"]), "of": len(ring[0]["cases"])} and len(ring[0]["locks"]) == 8


def draw_lined(prepare=None):
    return build_family.build(lined, standards, lined["main"], (("DET_Sample Square", ring[1]),), prepare=prepare)


r, state = draw_lined()
assert not [m for m in r["log"] if "It offers: " in m["what"]] and [m for m in r["log"] if m["what"] == "Outline drawn as Sample Cut"], r["log"]
assert fine(r) and not r["refused"], report.as_text(r)
assert drawn_as(r) == {"Clip": "<Invisible lines>, Sample Cut", "Skin": "Sample Cut, Sample Swing"}, drawn_as(r)
skin = [f.id for f in state.all("FilledRegion") if len(f.loops[0]["v"]) == 4][0]
named = [state.elements[l.style].name for l in sorted(state.all("DetailLine"), key=lambda l: l.side) if l.owner == skin]
assert named == ["Sample Cut", "Sample Cut", "Sample Swing", "Sample Cut"], named
assert [m["numbers"] for m in r["log"] if m["what"] == "Edges that can be locked"] == [{"before": 4, "after": 4}, {"before": 5, "after": 5}]
# one side can't have its own line: a hand step that names the side, and the build stays
r = draw_lined(lambda sim: setattr(sim, "one_outline", True))[0]
assert fine(r) and [(x["call"], x["why"]) for x in r["refused"]] == [
    ("Skin/side 3, outline", "Select 'Skin', click Edit Boundary, pick side 3 and give it the line style Sample Swing")], report.as_text(r)
assert "Clip, side 4 keeps its line. Revit refused to hide it: " in report.as_text(r), r["outlines"]     # only a remark
# the whole outline is refused, or Revit doesn't offer our line for it: side by side instead. With neither, a hand step
r = draw_lined(lambda sim: setattr(sim, "deny", lambda m, args: "No." if m == "FilledRegion.SetLineStyleId" else None))[0]
assert fine(r) and not r["refused"] and drawn_as(r) == {"Clip": "<Invisible lines>, Sample Cut", "Skin": "Sample Cut, Sample Swing"}, report.as_text(r)
r = draw_lined(lambda sim: setattr(sim, "not_offered", "Sample Cut"))[0]
assert fine(r) and drawn_as(r)["Skin"] == "<Thin Lines>, Sample Swing" and "It offers: <Invisible lines>, " in r["refused"][0]["error"], report.as_text(r)
assert "kept the line on <Thin Lines>" in r["refused"][0]["error"] and r["result"] == "INCOMPLETE", report.as_text(r)
# our name can't be made under Lines, as before 2026-12-28: a hand step, never a clean pass. The pens are the standards'
r = draw_lined(lambda sim: setattr(sim, "deny", lambda m, args: "No." if m == "Category.GetCategory" else None))[0]
assert fine(r) and r["result"] == "INCOMPLETE" and set(drawn_as(r)["Skin"].split(", ")) == {"<Thin Lines>"}, report.as_text(r)
told = dict((q["asked"], q["answer"]) for q in r["learned"])
assert told["making Sample Cut under Lines"].endswith(" No.") and told["one line in the sketch of Skin: the lines it accepts"] == "<Invisible lines>, <Thin Lines>", told
assert told["one line in the sketch of Skin: its Subcategory in Properties"] == "no such setting" and "Sample Cut under Lines" in report.as_text(r), told
# a family that has no Lines category at all is still built
r = draw_lined(lambda sim: [setattr(c, "builtin", None) for c in sim.state.categories.values() if c.builtin == "OST_Lines"])[0]
assert fine(r) and r["result"] == "INCOMPLETE" and "This family has no Lines category." in report.as_text(r), report.as_text(r)
# Revit takes every line without a word and keeps its own: each one is a hand step
r = draw_lined(lambda sim: setattr(sim, "silent_lines", True))[0]
assert fine(r) and r["result"] == "INCOMPLETE" and any("without a word, but draws <Thin Lines>" in x["error"] or "kept the line on" in x["error"] for x in r["refused"]), report.as_text(r)
r = draw_fills(lambda sim: setattr(sim, "silent_lines", True))
assert fine(r) and [x for x in r["refused"] if x["call"] == "Leaf Swing, line" and "set its Subcategory to" in x["why"]], report.as_text(r)
pens = lambda s, name: [(c.pens["Projection"], tuple(c.color), c.pattern) for c in s.categories.values() if c.name == name]
assert len(pens(state, "Sample Cut")) == 2 and len(set(pens(state, "Sample Cut"))) == 1, pens(state, "Sample Cut")
r = draw_lined(lambda sim: (setattr(sim, "not_offered", "Sample Cut"), setattr(sim, "one_outline", True)))[0]
assert fine(r) and "pick its lines and give it the line style Sample Cut" in r["refused"][0]["why"], report.as_text(r)
print("OUTLINES PASSED")

# ---- 5b5b2. round corners whose radius follows the wall, outside and inside
rounded = sample_recipe.round_tube()


def draw_round(prepare=None):
    return build_family.build(rounded, standards, rounded["main"], prepare=prepare)[0]


r = draw_round()
holds = [m["name"] for m in r["log"] if m["what"] == "One of the two holds of its centre is enough"]
assert fine(r) and not r["refused"] and drawn_as(r) == {"Tube Wall": "Sample Cut"} and len(holds) == 8, report.as_text(r)
assert len([m for m in r["log"] if m["what"] == "Extra hold taken by the end of an edge"]) == 16 and not [m for m in r["log"] if "refused" in m["what"]], r["log"]
assert [l["held_by"] for l in r["locks"]] == ["fill_edge", "arc", "centre", "centre"] * 8 and all(l["held"] == l["tests"] for l in r["locks"]), r["locks"]
assert [l["id"] for l in r["locks"]][16:20] == ["Tube Wall/hole 1 side 1", "Tube Wall/hole 1 side 2", "Tube Wall/hole 1 side 2 centre X", "Tube Wall/hole 1 side 2 centre Y"]
radii = [(c["numbers"]["circle:Tube Wall:side 2:radius"], c["numbers"]["circle:Tube Wall:hole 1:side 2:radius"]) for c in r["cases"]]
assert radii[0] == (12, 6) and (20, 10) in radii and (6, 3) in radii, radii
assert R.outline(dict(rounded["families"][0]["fills"][0], kind="extrusion", along="Z", between=[], profile=rounded["families"][0]["fills"][0]["outline"]))[
    "loops"][0]["corners"][1]["arc"] == (None, ("Corner_Right", "Corner_Front"))
# the first plane is refused: the other one does. Neither: the arc keeps its radius while the wall changes, and the tests see it
r = draw_round(lambda sim: setattr(sim, "deny", lambda m, args: "No." if m.endswith("NewAlignment") and [
    1 for a, b in ((args[1]._ref, args[2]._ref), (args[2]._ref, args[1]._ref)) if a[0] == "centre" and M.where(sim.state, b)[0] == 0] else None))
assert fine(r) and len([m for m in r["log"] if "is enough" in m["what"] and m["name"].endswith("centre Y")]) == 8, report.as_text(r)
r = draw_round(lambda sim: setattr(sim, "no_centre", "mark"))
assert fine(r) and len([m for m in r["log"] if "Center Mark Visible had to be turned on" in m["what"]]) == 8, report.as_text(r)
r = draw_round(lambda sim: setattr(sim, "no_centre", "ever"))
assert r["result"] == "FAIL" and not r["break"] and "Tube Wall/side 2" in report.as_text(r), report.as_text(r)
r = draw_round(lambda sim: setattr(sim, "deny", lambda m, args: "No." if m.endswith(("GetDependentElements", "Edge.GetEndPointReference")) else None))
assert r["result"] == "FAIL" and not r["break"], report.as_text(r)
# Revit may draw the family at every value on the way. A small tube with the thick wall of the first type can't be drawn
rounded["sizes"] = {"Square Size": sample_recipe.size(90, 88, 100), "Square Wall": sample_recipe.size(20, 18, 21)}
rounded["families"][0]["types"].append({"name": "Small", "set": {"Square Size": 40, "Square Wall": 6}})
rounded["families"][0]["skip"] = [{"case": c, "reason": "no straight side is left"} for c in ("Square Wall max", "Square Size min", "all min")]
easy, hard = draw_round(), draw_round(lambda sim: setattr(sim, "each_set", True))
late = [m["name"] for m in hard["log"] if m["what"].startswith("Set after the others")]
assert fine(easy) and fine(hard) and not hard["refused"] and late and not [m for m in easy["log"] if "Set after" in m["what"]], (late, report.as_text(hard))
assert [c["numbers"] for c in easy["cases"]] == [c["numbers"] for c in hard["cases"]]
print("ROUND CORNERS PASSED")

# ---- 5b5c. Revit takes out the locks that are doubles, as it did with the first hatched tube on 2026-12-25
tube_locks = lambda r: sorted(l.split("/")[1] for l in r["dropped"]["locks"])
r = build_family.build(hatched, standards, "DET_Sample Square")[0]
assert fine(r) and r["dropped"]["sizes"] == len(r["cases"]) and tube_locks(r) == ["end", "line", "line", "line"], report.as_text(r)
assert "4 of them had to move in the tests, and their parts still did" in report.as_text(r) and "NOT JUDGED" not in report.as_text(r) and all(l["tests"] == len(r["cases"]) for l in r["locks"])
r, state = build_family.build(hatched, standards, "DET_Sample Square", prepare=lambda sim: setattr(sim.state, "lines_apart", True))
last = r["cases"][-1]
assert r["result"] == "FAIL" and last["name"] == "after Revit kept the changes" and "Something changed" in report.as_text(r), report.as_text(r)
assert [f for f in last["faults"] if f.endswith(" is gone.")] and [f for f in last["faults"] if "max" in f], last
# fixed sizes are formulas by then. They are freed for the last test, and stay fixed in the family that is kept
r, state = build_family.build(recipe, standards, bracket["name"])
set_ones = [p["name"] for p in bracket["parameters"] if p.get("locked")]
assert fine(r) and set_ones and r["dropped"]["sizes"] == len(r["cases"]) and all(state.param_named(n).formula for n in set_ones), r["dropped"]
r = build_family.build(recipe, standards, bracket["name"], prepare=lambda sim: setattr(
    sim, "deny", lambda m, args: "No." if m == "FamilyManager.SetFormula" and args[1] is None else None))[0]
assert fine(r) and 0 < r["dropped"]["sizes"] < len(r["cases"]) == r["dropped"]["of"], report.as_text(r)
assert "%d of %d sizes were tested again" % (r["dropped"]["sizes"], len(r["cases"])) in report.as_text(r)
# the last test can't even start: the report still names the locks that went
started = []
r, state = build_family.build(hatched, standards, "DET_Sample Square", prepare=lambda sim: setattr(
    sim, "deny", lambda m, args: "No." if m == "Transaction.Start" and (started.append(m) or len(started) == 2) else None))
assert r["result"] == "BROKE" and not r["break"]["undone"] and "NOT undone" in report.as_text(r), report.as_text(r)
assert len([f for f in r["cases"][-1]["faults"] if f.endswith(" is gone.")]) == 4 and state.all("FilledRegion"), r["cases"][-1]
# a lock on a plane that never moves is named apart
r = draw_fills()
face = [l for l in r["dropped"]["locks"] if l.startswith("Lock Fillet/") or l.startswith("Lock Bump/")]
assert face and "NOT JUDGED" in report.as_text(r) and set(r["dropped"]["not judged"]) < set(r["dropped"]["locks"]), r["dropped"]
# a pass on the page still names them in the open part. A section that is only a title stays, and so does where it broke
top, below = poche_family_page.page(dict(r, result="PASS", unused=["GEN_Spare"]), "DET", "", []).split("click a line to open it")
assert "%d of them could not be judged" % len(r["dropped"]["not judged"]) in top and r["dropped"]["not judged"][0] in top, top
assert "Loaded but not used, take out before you save: GEN_Spare" in below, below
stopped = dict(r, result="BROKE", **{"break": report.make_break("dimensions", "No.", call="NewDimension", item="Plate_Top")})
assert "Doing: NewDimension, Plate_Top" in poche_family_page.page(stopped, "DET", "", []).split("click a line to open it")[1]
report.as_text(dict(r, dropped=dict((k, v) for k, v in r["dropped"].items() if k != "of")))      # an engine 8 report
print("DOUBLE LOCKS PASSED")

# ---- 5b4. a template with a wall: its opening, planes and dimensions are taken over, and what it has too much is left out
house = sample_recipe.door()
simulate.data()[1]["Sample Door.rft"] = sample_recipe.door_template(simulate.data()[1]["Generic Models"])
doors = build_family.build_all(house, standards)
leaf = build_family.build(house, standards, "DOR_Sample Leaf")[1]
for name, r in doors:
    assert fine(r) and not r["refused"], report.as_text(r)
n = dict((c["name"], c["numbers"]) for c in doors[1][1]["cases"])
usual, wide, deep = n["Narrow / normal"], n["Narrow / Leaf Width max"], n["Deep / Leaf Height max"]      # worked out by hand
assert [usual["opening:" + k] for k in ("left", "right", "top")] == [-455, 455, 2105]
assert (wide["opening:left"], wide["plane:Opening_Right"], wide["opening:top"]) == (-605, 605, 2105)
assert (deep["opening:top"], deep["plane:Leaf_Face"], deep["lock:Leaf/Z"], deep["plane:Inside"]) == (2405, -40, 2400, -100)
assert not [l for l in doors[1][1]["locks"] if "pening" in l["id"]]


def hang(prepare=None, folder=build_family.LIB, loaded=(("DOR_Sample Leaf", leaf),)):
    """(report, the simulated Revit) of the family with the wall."""
    held = []

    def keep(sim):
        held.append(sim)
        if prepare:
            prepare(sim)
    return build_family.build(house, standards, house["main"], loaded, engine_folder=folder, prepare=keep)[0], held[0]


def whats(r, words):
    return [m["name"] for m in r["log"] if words in m["what"]]


def only(member, test=lambda args: True):
    return lambda sim: setattr(sim, "deny", lambda m, args: "No." if m == member and test(args) else None)


r, sim = hang()
have = [p.name for p in sim.state.params.values()]
planes = [p.name for p in sim.state.all("ReferencePlane")]
assert "Trim Width" not in have and [sim.state.param_named(k).formula for k in ("Width", "Height")] == ["0 mm", "0 mm"]
assert sorted(planes) == ["Center (Front/Back)", "Center (Left/Right)", "Inside", "Leaf_Face", "Leaf_Top", "Opening_Left",
                          "Opening_Right", "Opening_Top", "Outside"], planes
assert whats(r, "Hidden. Refused before that") and [e.settings["IS_VISIBLE_PARAM"] for e in sim.state.all("SymbolicCurve")] == [0]
r, sim = hang(lambda sim: setattr(sim, "may_delete", True))
assert fine(r) and not sim.state.all("SymbolicCurve") and whats(r, "Deleted"), report.as_text(r)
# Revit keeps the name of a template's plane: the build knows the plane all the same
r, sim = hang(only("ReferencePlane.Name", lambda args: args and args[0] in ("Center (Front/Back)", "Opening_Top")))
assert fine(r) and len(whats(r, "keeps its name")) == 2, report.as_text(r)
# a label can't be changed, but it can be taken off first
labels = []


def one_label(sim):
    def deny(m, args):
        if m == "Dimension.FamilyLabel" and args:
            labels.append(args[0])
            return "No." if args[0] is not None and labels[-2:-1] != [None] else None
    sim.deny = deny
r, sim = hang(lambda sim: (one_label(sim), setattr(sim, "deny", (lambda f: lambda m, a: f(m, a) if not sim.state.all("FamilyInstance") and len(
    sim.state.all("ReferencePlane")) == 7 else None)(sim.deny))))
assert fine(r) and len(whats(r, "cleared, then relabelled. Refused before that: relabelled: No.")) == 2, report.as_text(r)


# a template's dimension takes no label of ours at all: a new one does the work, and the old one holds nothing
def own_only(sim):
    sim.deny = lambda m, args: "No." if m == "Dimension.FamilyLabel" and args and args[0] is not None and \
        not [d for d in sim.state.all("Dimension") if not getattr(d, "template", False)] else None
r, sim = hang(own_only)
old = [d for d in sim.state.all("Dimension") if getattr(d, "template", False)]
assert fine(r) and len(whats(r, "left loose, with a new one beside it")) >= 1 and [d for d in old if not (d.label or d.eq or d.locked)], report.as_text(r)
# what only tidies up never costs the build: it becomes a hand step
r, sim = hang(only("FamilyManager.RemoveParameter"))
assert fine(r) and r["result"] == "INCOMPLETE" and [x["why"] for x in r["refused"]] == ["Remove the parameter 'Trim Width' in Family Types"]
r, sim = hang(only("FamilyManager.SetFormula", lambda args: args[1] == "0 mm"))
assert fine(r) and not r["refused"] and len(whats(r, "Built-in size, set to 0. Refused")) == 2, report.as_text(r)
# a line that can't be hidden either: Set says no, or there is no such setting
for prepare, words in ((lambda sim: setattr(sim, "unhideable", "no"), "Hidden: Revit doesn't let a script change its Visible setting."),
                       (lambda sim: setattr(sim, "unhideable", "none"), "Hidden: It has no Visible setting.")):
    r, sim = hang(prepare)
    assert fine(r) and r["result"] == "INCOMPLETE" and len(r["refused"]) == 1, report.as_text(r)
    assert "Deleted: ElementId cannot be deleted." in r["refused"][0]["error"] and words in r["refused"][0]["error"], r["refused"]
    assert r["refused"][0]["why"] == "Delete the lines on 'Sample Swing' in the elevation views"


# lines on another subcategory than the standards say: a hand step that names it
def other_style(sim):
    next(c for c in sim.state.categories.values() if c.name == "Sample Swing").name = "Other Swing"
r, sim = hang(other_style)
assert fine(r) and r["result"] == "INCOMPLETE" and "They are on: Other Swing." in r["refused"][0]["error"], report.as_text(r)


# all three ways to give our label are refused, each for its own reason: the report has all three
def three_ways(sim):
    def deny(m, args):
        if m == "Dimension.FamilyLabel" and args:
            return "Reason B." if args[0] is None else "Reason A."
    sim.deny = deny
r, sim = hang(three_ways)
assert r["result"] == "BROKE" and r["break"]["undone"] and r["break"]["error"].startswith(
    "Every way was refused. relabelled: Reason A. cleared, then relabelled: Reason B. left loose"), r["break"]
assert "Reason B." in report.as_text(r)
# an opening that doesn't follow is named side by side, the build carries on to learn the rest, and is undone
r, sim = hang(lambda sim: setattr(sim, "stuck", True))
assert r["result"] == "BROKE" and r["break"]["undone"] and [x["item"] for x in r["refused"]] == [
    "wall opening, left", "wall opening, right", "wall opening, top"], report.as_text(r)
assert len(r["cases"]) > 10 and all(c["faults"] for c in r["cases"] if not c.get("skipped")), report.as_text(r)      # the rest still ran
assert "Template has dimension: Height, between Same Name (8), something else" in report.as_text(r) or [m for m in r["log"] if m["name"] ==
    "Height, between Same Name (8), something else"], [m["name"] for m in r["log"]]


def stuck_later(sim):
    sim.deny = lambda m, args: setattr(sim, "stuck", True) if m == "FamilyManager.NewType" else None
r, sim = hang(stuck_later)
assert r["result"] == "FAIL" and "The left of the wall opening is at -400.000. It should be at -455.000, on Opening_Left." in report.as_text(r)


# a template without its opening, or with the wall's planes elsewhere: nothing is made
def no_opening(sim):
    for e in sim.state.all("Opening"):
        sim.state.remove(e.id)


def thick(sim):
    next(p for p in sim.state.all("ReferencePlane") if p.name == "Inside").bubble[1] -= 0.1
for prepare, words in ((no_opening, "has 0 wall openings"), (thick, "'Inside' is at -130.480 mm")):
    r, sim = hang(prepare)
    assert r["result"] == "BROKE" and words in r["break"]["error"] and r["break"]["undone"], report.as_text(r)
print("WALL OPENING PASSED")

# ---- 5c. a size Revit refuses is a FAIL of that size, and the other sizes are still tested
too_thin = copy.deepcopy(recipe)
too_thin["families"] = [too_thin["families"][0]]
too_thin["sizes"]["Plate Thickness"]["min"] = 0.5
thin_cases = ["Standard / Plate Thickness min", "Standard / all min"]
refused_sizes = lambda r: [c["name"] for c in r["cases"] if [f for f in c["faults"] if "couldn't build this size" in f]]
r = build_family.build_all(too_thin, standards)[0][1]
assert r["result"] == "FAIL" and refused_sizes(r) == thin_cases and len(r["cases"]) == 12, report.as_text(r)
refused = copy.deepcopy(too_thin)
refused["sizes"]["Plate Thickness"]["value"] = 0.5
r = build_family.build_all(refused, standards)[0][1]
assert r["result"] == "BROKE" and r["break"]["undone"], report.as_text(r)
print("REFUSED SIZES PASSED")

# ---- 6. two runs side by side
same, count = compare.compare_cases(clean[1][1]["cases"], clean[1][1]["cases"])
moved = copy.deepcopy(clean[1][1])
moved["cases"][0]["numbers"]["plane:Panel_Top"] += 0.02
del moved["cases"][1]["numbers"]["plane:Panel_Top"]
del moved["cases"][-1]
assert not same and count > 500 and len(compare.compare_cases(clean[1][1]["cases"], moved["cases"])[0]) == 3
moved["log"].insert(-4, dict(moved["log"][-4], name="something else"))
assert not compare.compare_logs(clean[1][1]["log"], clean[1][1]["log"]) and compare.compare_logs(clean[1][1]["log"], moved["log"])
print("COMPARISON PASSED")

# ---- 6b. shared parameters: made with the office's id, read back by it, and Revit's own file setting put back
shared, before = sample_recipe.with_shared(), u"X:\\made up\\office parameters.txt"


def with_shared(prepare=None, folder=build_family.LIB):
    """(report, the simulated Revit) of the first family."""
    held = []

    def keep(sim):
        held.append(sim)
        if prepare:
            prepare(sim)
    return build_family.build(shared, standards, bracket["name"], engine_folder=folder, prepare=keep)[0], held[0]


for name, r in build_family.build_all(shared, standards):
    assert fine(r) and [s["name"] for s in r["shared"]] == ["Plate_Height", "Metal_Finish"], report.as_text(r)
    assert not [s for s in r["shared"] if s["different"]] and "OFFICE SHARED PARAMETERS (2)" in report.as_text(r)
r, sim = with_shared()
assert sim.shared_file == before and not [f for f in sim.shared_groups if os.path.exists(f)]
assert len(sim.shared_groups) == 2 and all(len(g["Poche"]) == 1 for g in sim.shared_groups.values()), "one file for each, just before it is added"
mine = [p for p in sim.state.params.values() if p.guid]
assert sorted((p.name, str(p.guid)) for p in mine) == sorted(sample_recipe.IDS.items()) and mine[0].description == "Plate_Height"

# nothing set in Revit before: nothing is set after
r, sim = with_shared(lambda sim: setattr(sim, "shared_file", u""))
assert fine(r) and sim.shared_file == u""

# Revit may throw when it is asked for a file that was never set
asked = []


def never_set(sim):
    sim.shared_file = u""
    sim.deny = lambda m, args: asked.append(1) or "No." if m == "Application.SharedParametersFilename" and not args and not asked else None
r, sim = with_shared(never_set)
assert fine(r) and asked and sim.shared_file == u"", report.as_text(r)

# wherever Revit refuses, all is undone and the person's own file is back
for member in ("DefinitionGroups.Create", "Definitions.Create", "FamilyManager.AddParameter", "Application.OpenSharedParameterFile"):
    r, sim = with_shared(lambda sim: setattr(sim, "deny", lambda m, args: "No." if m == member else None))
    assert r["result"] == "BROKE" and r["break"]["step"] == "parameters" and r["break"]["undone"], report.as_text(r)
    assert sim.shared_file == before and "No." in r["break"]["error"], (member, r["break"])


def stuck(sim):
    sim.deny = lambda m, args: "No." if m == "Application.SharedParametersFilename" and args == (before,) else None
r, sim = with_shared(stuck)
assert r["result"] == "INCOMPLETE" and "could not be put back" in report.as_text(r) and before in r["refused"][0]["why"], report.as_text(r)

# an engine that loses the id: the name and the kind are right, and it still isn't the office's
folder = tempfile.mkdtemp()
try:
    for f in ("engine", "recipe", "report", "shared"):
        shutil.copy(os.path.join(build_family.LIB, "poche_family_%s.py" % f), folder)
    shutil.copy(os.path.join(build_family.LIB, "poche_names.py"), folder)
    path = os.path.join(folder, "poche_family_shared.py")
    with io.open(path, encoding="utf-8") as f:
        text = f.read()
    assert text.count("options.GUID = mine") == 1
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(text.replace("options.GUID = mine", "pass"))
    r, sim = with_shared(folder=folder)
    assert r["result"] == "BROKE" and "no parameter with its id" in r["break"]["error"] and len(r["refused"]) == 2, report.as_text(r)
    # and one that lets go of the file while its definitions are still to be used, as before 2026-12-29
    assert text.count("self.held = [book, group]") == 1
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(text.replace("self.held = [book, group]", "pass"))
    r, sim = with_shared(folder=folder)
    assert r["result"] == "BROKE" and r["break"]["item"] == "Plate_Height" and "not valid" in r["break"]["error"] and sim.shared_file == before, report.as_text(r)
finally:
    shutil.rmtree(folder)
assert R.not_built_yet(shared["families"][0]) == []
for guid, missing in ((None, 1), (u"", 1), (u"01234567", 1), (sample_recipe.IDS["Plate_Height"].upper(), 0)):
    f = json.loads(json.dumps(shared["families"][0]))
    f["parameters"][0]["guid"] = guid
    assert R.not_built_yet(f) == [u"shared parameters without the office's id"] * missing, guid
print("SHARED PARAMETERS PASSED")

# ---- 6d. a built-in subcategory that Revit didn't list at first: making it is refused, and it is found after all
def built_in(sim):
    def deny(member, args):
        if member == "Categories.NewSubcategory":
            hosts.behaviours.add_category(sim.state, args[1], sim.state.family_category)
            return "The name is already in use."
    sim.deny = deny
r = build_family.build(recipe, standards, bracket["name"], prepare=built_in)[0]
assert fine(r) and [m for m in r["log"] if m["what"] == "Template has subcategories"], report.as_text(r)

# ---- 6c. the swap trial: a second bracket is loaded, so it is asked before the panel is built, and every loss shows
second = json.loads(json.dumps(recipe).replace(bracket["name"], "GEN_Second Bracket"))
second["families"][0]["parameters"].insert(0, sample_recipe.param("Plate Extra", instance=True, size="Plate Width"))
second = build_family.build(second, standards, "GEN_Second Bracket")[1]


def button_run(recipe, name, loaded, prepare=None, folder=None, sim=None, spoil=u"", category="Generic Models"):
    """(everything poche_family_run gives, the simulated Revit). With a sim from before it is the second click: check().
    spoil = lines that run first, to break something in the engine."""
    calls, templates = simulate.data()
    first = sim is None
    if first:
        sim = hosts.new_sim(calls, templates[category], "pyrevit", loaded)
        if prepare:
            prepare(sim)
    work = folder or tempfile.mkdtemp()
    try:
        path = os.path.join(work, "launch.py")
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(spoil + u"import poche_family_run as run\nNOTES = FOLDER + u'/check'\n" + (
                u"OUT = run.run(DOC, RECIPE, STANDARDS, NAME, FOLDER, u'test', u'simulator', code=u'x', notes=NOTES)\n" if first else
                u"NOTE = run.built_here(DOC, NOTES)\nOUT = NOTE and run.check(DOC, NOTE, FOLDER, u'test', u'simulator', code=u'x')\n"))
        done = hosts.run_script(path, sim, [build_family.LIB], {"DOC": sim.document, "RECIPE": recipe, "STANDARDS": standards,
                                                               "NAME": name, "FOLDER": work}, watch="poche_family_engine.py")
        assert done.out or done.status == "finished", (done.status, done.error)
        return done.out, sim
    finally:
        if not folder:
            shutil.rmtree(work)


# ---- 6b2. one part placed twice, each with its own length, in a 2D family. Revit takes the links, or a person makes them
def parts_twice():
    zero, face = "Center (Left/Right)", "Center (Front/Back)"
    boards = sample_recipe.boards()
    board = build_family.build(boards, standards, "DET_Sample Board")[1]
    r = build_family.build(boards, standards, boards["main"], (("DET_Sample Board", board),))[0]
    assert fine(r) and not r["refused"] and not r["to_link"] and len(r["locks"]) == 4 and all(l["held"] == len(r["cases"]) for l in r["locks"]), report.as_text(r)
    lengths = set((c["numbers"]["link:Front Board:Board Length"], c["numbers"]["link:Back Board:Board Length"]) for c in r["cases"])
    assert (300, 180) in lengths and len(set(a for a, _ in lengths)) == 3 and len(set(b for _, b in lengths)) > 3, lengths
    refuse = lambda sim: setattr(sim, "deny", lambda m, args: "No." if m.endswith("AssociateElementParameterToFamilyParameter") and args[0]._key[0] == "nested" else None)
    folder = tempfile.mkdtemp()
    try:
        done, sim = button_run(boards, boards["main"], (("DET_Sample Board", board),), refuse, folder, category="Detail Items")
        first, said = done["report"], poche_family_run.summary(done, boards, boards["main"])
        assert fine(first) and first["result"] == "INCOMPLETE" and [l["part"] for l in first["to_link"]] == ["Front Board", "Back Board"], report.as_text(first)
        assert "One step is left" in said[0] and "Link 2 sizes by hand" in poche_family_page.page(first, "DET", *said), said
        assert [c["numbers"] for c in first["cases"]] == [c["numbers"] for c in r["cases"]], "the tests typed the same lengths"
        again = lambda: button_run(boards, boards["main"], (), None, folder, sim)[0]["report"]
        left = again()
        assert [l["part"] for l in left["to_link"]] == ["Front Board", "Back Board"] and not left["cases"] and not left["break"], report.as_text(left)
        behaviours.link_by_hand(sim.state, [(0, "Board Length", "Front Length")])
        left = again()
        assert [l["part"] for l in left["to_link"]] == ["Back Board"], report.as_text(left)
        behaviours.link_by_hand(sim.state, [(1, "Board Length", "Back Length Formula")])
        left = again()
        assert fine(left) and not left["to_link"] and [c["numbers"] for c in left["cases"]] == [c["numbers"] for c in r["cases"]], report.as_text(left)
    finally:
        shutil.rmtree(folder)
    # and no way to place it at all: a person places both, links them, and the second click finds them
    def nothing(sim):
        sim.flat_in_flat, sim.flat_ways = True, ()
    folder = tempfile.mkdtemp()
    try:
        done, sim = button_run(boards, boards["main"], (("DET_Sample Board", board),), nothing, folder, category="Detail Items")
        first = done["report"]
        assert fine(first) and len(first["to_place"]) == len(first["to_link"]) == 2, report.as_text(first)
        places = [((0, 0, 0), (zero, face)), ((90, 60, 0), ("Back_Face", "Back_Bottom"))]
        behaviours.place_by_hand(sim.state, "DET_Sample Board", places, frame=behaviours.MIRRORED)
        for frame in (behaviours.MIRRORED, behaviours.QUARTER):
            for e in sim.state.all("FamilyInstance"):
                e.frame = frame
            left = again()
            assert "Front Board is turned or mirrored. Delete it and place it again" in report.as_text(left), report.as_text(left)
        for e in sim.state.all("FamilyInstance"):        # placed again, the right way round
            del e.frame
        left = again()
        assert not left["to_place"] and len(left["to_link"]) == 2 and not left["cases"], report.as_text(left)
        behaviours.link_by_hand(sim.state, [(0, "Board Length", "Front Length"), (1, "Board Length", "Back Length Formula")])
        left = again()
        assert fine(left) and left["cases"] and left["placed"] == ["Front Board", "Back Board"], report.as_text(left)
    finally:
        shutil.rmtree(folder)
    print("ONE PART TWICE PASSED")


parts_twice()


def swap_run(loaded, prepare=None):
    """(the panel's report, {question: answer} of the swap trial, {question: answer} where it isn't what we hope)."""
    r = button_run(recipe, panel["name"], loaded, prepare)[0]["report"]
    rows = [q for q in r["learned"] if "be swapped" in q["settles"]]
    return r, dict((q["asked"], q["answer"]) for q in rows), dict((q["asked"], q["answer"]) for q in rows if q["answer"] != q["expected"])


both = ((bracket["name"], finished), ("GEN_Second Bracket", second))
r, rows, off = swap_run(both)
assert fine(r) and len(rows) == 18 and not off, (len(rows), off, report.as_text(r))
assert rows["after swapping to GEN_Second Bracket, the placed part"] == "GEN_Second Bracket"
assert r["unused"] == ["GEN_Second Bracket"] and "take out before you save: GEN_Second Bracket" in report.as_text(r)
assert not r["to_lock"] and "\nNothing to lock in Family Types" in report.as_text(dict(r, result="PASS")) and "to lock" not in report.as_text(r), report.as_text(r)
r["to_lock"] = [{"group": "Dimensions", "names": ["Panel Height", "Panel Thickness", "First Offset"]}]
steps = poche_family_run.summary({"report": dict(r, result="PASS"), "file": None, "catalog": None}, recipe, panel["name"])[1]
assert steps[0] == "Tick Lock beside the 3 parameters listed above." and "right-click GEN_Second Bracket and pick Delete" in steps[1], steps
assert steps[2] == "Look at it in the 3D view. Then save it as GEN_Sample Panel.rfa", steps
# the parameters to lock come first in the report too, and only after a full pass in Revit
first = report.as_text(dict(r, result="PASS")).split("\n\n")[1]
assert first.startswith("PARAMETERS TO LOCK IN FAMILY TYPES, BEFORE YOU SAVE (3)") and "Dimensions: Panel Height, " in first, first
for result in ("FAIL", "INCOMPLETE", "BROKE"):
    text = report.as_text(dict(r, result=result, where="revit"))
    assert "PARAMETERS TO LOCK" not in text and "Don't tick Lock beside any parameter yet" in text, text
# without a second family the part is still moved, but not swapped
r, rows, off = swap_run(both[:1])
assert fine(r) and len(rows) == 6 and not off and not r["unused"], (rows, off)
assert "Not run. No second family is loaded that could take the place of GEN_Sample Bracket." in report.as_text(r), report.as_text(r)
r, rows, off = swap_run(both, lambda sim: setattr(sim.state, "swap_loses", "links"))
assert fine(r) and "Plate Height" in off["after swapping to GEN_Second Bracket, links lost"] and \
    off["after swapping to GEN_Second Bracket, linked sizes that didn't follow (1 changed)"] == "Plate Height"
r, rows, off = swap_run(both, lambda sim: setattr(sim.state, "swap_loses", "locks"))
assert fine(r) and off["after swapping to GEN_Second Bracket, locks still there"] == 0
print("SWAP TRIAL PASSED")

# ---- 6d1. a material set once in the family reaches its parts. No test size changes one, so a lost link has to be looked for
def materials_reach():
    folder, loaded = tempfile.mkdtemp(), [(bracket["name"], finished)]
    links = [(i, l["nested"], l["host"]) for i, n in enumerate(panel["nested"]) for l in n["links"]]
    said = lambda r: [q["answer"] for q in r["learned"] if "whether a material set" in q["settles"]]
    both = [{"part": "Bracket %d" % n, "nested": "Metal Finish", "host": "Metal Finish"} for n in (1, 2)]
    try:
        r = button_run(recipe, panel["name"], loaded)[0]["report"]
        assert fine(r) and said(r) == ["2 of 2"] and not r["to_link"], report.as_text(r)
        r, state = build_family.build(recipe, standards, panel["name"], loaded)
        assert not state.all("Material"), "the trial's material was left behind"

        def refused(sim):
            sim.deny = lambda m, a: "No." if m.endswith("AssociateElementParameterToFamilyParameter") and a[0]._key[0] == "nested" else None
        for how in (refused, lambda sim: setattr(sim, "loose_links", ("Metal Finish",))):
            done, sim = button_run(recipe, panel["name"], loaded, how, folder)
            r, silent = done["report"], how is not refused
            assert r["result"] == "INCOMPLETE" and not [c for c in r["cases"] if c.get("faults")] and [l for l in r["to_link"] if l["host"] == "Metal Finish"] == both
            assert said(r) == (["0 of 2"] if silent else []) and (not silent or r["to_link"] == both), r["to_link"]
            sim.deny, sim.loose_links = None, ()
            behaviours.link_by_hand(sim.state, [l for l in links if l[2] != "Metal Finish"])
            r = button_run(recipe, panel["name"], (), None, folder, sim)[0]["report"]
            assert r["to_link"] == both and not r["cases"] and "Metal Finish" in report.as_text(r), report.as_text(r)
            behaviours.link_by_hand(sim.state, [l for l in links if l[2] == "Metal Finish"])
            r = button_run(recipe, panel["name"], (), None, folder, sim)[0]["report"]
            assert not r["to_link"] and r["cases"] and fine(r) and said(r) == ["2 of 2"], report.as_text(r)
        for how, answer in ((lambda sim: None, "2 of 2"), (lambda sim: setattr(sim, "loose_links", ("Metal Finish",)), "0 of 2")):
            r = button_run(recipe, panel["name"], loaded, lambda sim: (setattr(sim, "no_formula", ""), how(sim)))[0]["report"]
            assert said(r) == [answer], said(r)      # an empty text for "no formula" must not pass for a formula, or nothing is tried
        no_material = lambda sim: setattr(sim, "deny", lambda m, a: "No." if m == "Material.Create" else None)
        r = button_run(recipe, panel["name"], loaded, no_material)[0]["report"]
        assert fine(r) and said(r) == ["No."] and not r["to_link"], report.as_text(r)      # it couldn't be tried: said, and nothing more
    finally:
        shutil.rmtree(folder)
    print("MATERIALS REACH THE PARTS PASSED")


materials_reach()


def second_click_in_a_wall():
    """the wall family with its links refused: a person makes them, and the second click finds the wall, its middle and the opening again."""
    folder, loaded = tempfile.mkdtemp(), [(bracket["name"], plate)]

    def refused(sim):
        walls.put_wall(sim.state, entry=standards["templates"]["Sample Wall.rft"])
        sim.deny = lambda m, a: "No." if m.endswith("AssociateElementParameterToFamilyParameter") and a[0]._key[0] == "nested" else None
    try:
        done, sim = button_run(holed, hole, loaded, refused, folder)
        first = done["report"]
        assert first["result"] == "INCOMPLETE" and len(first["to_link"]) == 4 and not [c for c in first["cases"] if c.get("faults")], report.as_text(first)
        sim.deny = None
        behaviours.link_by_hand(sim.state, [(i, l["nested"], l["host"]) for i, n in enumerate(holed["families"][1]["nested"]) for l in n["links"]])
        r = button_run(holed, hole, (), None, folder, sim)[0]["report"]
        assert fine(r) and not r["to_link"] and len(r["cases"]) == len(first["cases"]) and compare.compare_cases(in_the_wall()[0]["cases"], r["cases"])[0] == [], report.as_text(r)
    finally:
        shutil.rmtree(folder)
    print("SECOND CLICK IN A WALL PASSED")


second_click_in_a_wall()

# ---- 6d2. a part that swaps: built and tested by the engine, tied by a person, then checked with Revit doing the swapping
swapping = sample_recipe.swapping()
kinds, name = [f["name"] for f in swapping["families"][:2]], panel["name"]
inner = [(kinds[0], finished), (kinds[1], build_family.build(swapping, standards, kinds[1])[1])]
assert poche_family_run.needs(swapping["families"][2]) == sorted(kinds) and [f["name"] for f in poche_family_run.after(swapping, kinds[1])] == [name]


def clicks(tie=None, prepare=None, meanwhile=None, r_=swapping, loaded=inner, spoil=u""):
    """[the report of each click]. tie = which placed parts a person ties, None = all. meanwhile(sim) = what else they do."""
    folder = tempfile.mkdtemp()
    try:
        done, sim = button_run(r_, name, loaded, prepare, folder, spoil=spoil)
        out = [done]
        if done["report"]["by_hand"]:
            behaviours.tie_by_hand(sim.state, "Bracket Type", tie)
            if meanwhile:
                meanwhile(sim)
            before = sorted(sim.state.elements), dict(sim.state.values[sim.state.current]), dict(sim.state.assoc)
            again = button_run(r_, name, loaded, None, folder, sim)[0]
            out.append(again)
            assert again is None or before == (sorted(sim.state.elements), dict(sim.state.values[sim.state.current]), dict(sim.state.assoc)), "the check changed something"
        return out
    finally:
        shutil.rmtree(folder)


def reads_right(r, now):
    """every place holds the bracket its type or test asks for."""
    for c in [c for c in r["cases"] if not c.get("skipped")]:
        want = 2 if "Long" in c["name"] else 1
        assert [c["numbers"]["swap:Bracket %d" % i] for i in (1, 2)] == [want, want], (now, c["name"], c["numbers"])


one, two = [d["report"] for d in clicks()]
for r in (one, two):
    assert not r["break"] and not r["refused"] and not [c for c in r["cases"] if c.get("faults")] and len(r["cases"]) == 45, report.as_text(r)
    reads_right(r, r["when"])
assert one["result"] == "INCOMPLETE" and two["checked"] and two["result"] in ("INCOMPLETE", "NO DIFFERENCE EXPECTED") and not two["by_hand"]
assert compare.compare_cases(one["cases"], two["cases"])[0] == [], "tied by hand it does what the engine did itself"
assert [c["now"] for c in one["choices"]] == ["GEN_Sample Bracket : Standard"] * 2 + ["GEN_Sample Bracket-Long : Standard"] == [c["now"] for c in two["choices"]]
hand = one["by_hand"][0]
assert (hand["parameter"], hand["families"], hand["parts"]) == ("Bracket Type", kinds[:1], ["Bracket 1", "Bracket 2"]) and len(hand["ids"]) == 2
text = report.as_text(one)
assert text.index("TIE THE 2 PARTS TO BRACKET TYPE (1 STEP)") < text.index("FAMILY TYPE PARAMETERS, READ BACK") and "pick Bracket Type" in text, text
assert not [q for q in one["learned"] if "be swapped" in q["settles"]], "the trial is left out: the build itself answers it"
assert [q["answer"] for q in two["learned"] if "what the type of Bracket 1 is tied to" in q["asked"]] == ["nothing"] and "expected Bracket Type" not in report.as_text(two)
# the second report can pass in Revit, the first one never
as_revit = lambda r: report.make_report("revit", name, "", {}, r["break"], r["refused"], r["log"], r["cases"], locks=r["locks"], by_hand=r["by_hand"])["result"]
assert (as_revit(one), as_revit(two)) == ("INCOMPLETE", "PASS")
# every type counts from the recipe's own sizes, not from the type before it or the first one
mixed = copy.deepcopy(swapping)
mixed["families"][2]["types"][0]["set"], mixed["families"][2]["tests"] = {"First Offset": 130}, []
r = clicks(r_=mixed)[-1]["report"]
assert r.get("checked"), report.as_text(r)
n = dict((c["name"], c["numbers"]) for c in r["cases"])
assert [(n[t + " / normal"]["param:First Offset"], n[t + " / normal"]["param:Panel Thickness"]) for t in ("Thick", "Thin", "Thick Long")] == [(130, 12), (150, 8), (150, 12)], n["Thin / normal"]
# one part isn't tied: it is named, and the sizes aren't tried
two = clicks([0])[1]["report"]
assert [h["parts"] for h in two["by_hand"]] == [["Bracket 2"]] and not two["cases"] and as_revit(two) == "INCOMPLETE", report.as_text(two)
assert "Select the placed GEN_Sample Bracket (Bracket 2)." in report.as_text(two), report.as_text(two)
assert [h["parts"] for h in clicks([])[1]["report"]["by_hand"]] == [["Bracket 1", "Bracket 2"]]
# what a person changed in between and no size can show: every one is named, and nothing is called a pass
def first(sim, cls, **want):
    return [e for e in sim.state.all(cls) if all(getattr(e, k, None) == v for k, v in want.items())][0]


def wider(sim):
    """another version of the swapped family was loaded."""
    for e in sim.state.all("Family"):
        if e.name == kinds[1]:
            nested = e.nested
            nested.values[nested.current][nested.param_named("Plate Width").id] += 10 * M.MM


def also(cls):
    return lambda sim: sim.state.add(copy.deepcopy(first(sim, cls)))


def unlink(sim):
    solid = first(sim, "Extrusion")
    del sim.state.assoc[(solid.id, ("setting", "MATERIAL_ID_PARAM"))]
for change, words in (
        (wider, "has Plate Width at"), (also("Extrusion"), "The number of solids was 1 when it was built, and is now 2."),
        (also("FamilyInstance"), "The number of placed parts was 2"), (also("ReferencePlane"), "The number of reference planes was"),
        (unlink, "The material of Panel was"),
        (lambda sim: setattr(sim.state.param_named("First Offset"), "instance", True), "The kind of the parameter First Offset was type"),
        (lambda sim: setattr(first(sim, "ReferencePlane", name="Panel_Top"), "is_ref", 14), "Is Reference of the plane Panel_Top was"),
        (lambda sim: setattr(first(sim, "Extrusion"), "visibility", {"_IsShownInCoarse": False}), "The detail levels of Panel was coarse, medium, fine"),
        (lambda sim: first(sim, "Extrusion").settings.update(FAMILY_ELEM_SUBCATEGORY=-1), "The subcategory of Panel was")):
    two = clicks(meanwhile=change)[1]["report"]
    assert as_revit(two) in ("FAIL", "BROKE") and words in report.as_text(two), (words, report.as_text(two))
# Revit has no such setting on a placed part, or can't list the parts to compare: the report is still there
parts_have = behaviours.SETTINGS["FamilyInstance"]
kept_setting, parts_have["GEOM_VISIBILITY_PARAM"] = parts_have["GEOM_VISIBILITY_PARAM"], None
try:
    one, two = [d["report"] for d in clicks()]
    assert as_revit(one) == "INCOMPLETE" and as_revit(two) == "PASS", report.as_text(two)
    for r in (one, two):
        assert [q["asked"] for q in r["learned"] if ("%s" % q["answer"]).startswith("not readable")] == [
            "The visibility setting of Bracket 1", "The visibility setting of Bracket 2"], r["learned"]
    two = clicks(meanwhile=lambda sim: parts_have.update(GEOM_VISIBILITY_PARAM=kept_setting))[1]["report"]
    assert as_revit(two) == "PASS", "what could not be read the first time is not compared"
    out = clicks(spoil=u"import poche_family_engine\npoche_family_engine.Build.made = lambda self: None.UniqueId\n")
    assert len(out) == 1 and out[0]["report"]["result"] == "BROKE" and not out[0]["report"]["break"]["undone"], out
    assert out[0]["report"]["break"]["item"] == "writing down what was made, for the check" and len(out[0]["report"]["cases"]) == 45
finally:
    parts_have["GEOM_VISIBILITY_PARAM"] = kept_setting
# swapping loses something: the build itself sees it, so nobody is asked to tie anything
for what, words in (("locks", "NOT HELD"), ("links", "Plate Height inside Bracket")):
    out = clicks(prepare=lambda sim: setattr(sim.state, "swap_loses", what))
    assert len(out) == 1 and out[0]["report"]["result"] == "FAIL" and words in report.as_text(out[0]["report"]), report.as_text(out[0]["report"])
    two = clicks(meanwhile=lambda sim: setattr(sim.state, "swap_loses", what))[1]["report"]
    assert two["result"] == "FAIL" and words in report.as_text(two), report.as_text(two)
# somebody typed a size, picked another bracket in a type, took a lock out or deleted a part since
def typed(sim):
    sim.state.values[sim.state.current][sim.state.param_named("Panel Height").id] = 950 / 304.8
two = clicks(meanwhile=typed)[1]["report"]
assert [c["name"] for c in two["cases"]] == ["the open family"] and "Panel Height is 950.0000 in the type Thick. The recipe says 1000" in report.as_text(two), report.as_text(two)
def picked(sim):
    p = sim.state.param_named("Bracket Type").id
    last = [t.id for t in sim.state.types][-1]
    sim.state.values[last][p] = sim.state.values[sim.state.current][p]
assert "Bracket Type is GEN_Sample Bracket : Standard in the type Thick Long. It should be GEN_Sample Bracket-Long" in report.as_text(clicks(meanwhile=picked)[1]["report"])
def unlocked(sim):
    d = [d for d in sim.state.all("Dimension") if d.sub == "align" and [r for r in d.refs if r[0] == "inst"]][-1]
    sim.state.remove(d.id)
two = clicks(meanwhile=unlocked)[1]["report"]
assert two["result"] == "FAIL" and "Lock Bracket 2/Z is gone." in report.as_text(two), report.as_text(two)
def deleted(sim):
    sim.state.remove(sim.state.all("FamilyInstance")[-1].id)
two = clicks([0], meanwhile=deleted)[1]["report"]
assert two["result"] == "BROKE" and "gone from the open family" in two["break"]["error"] and two["break"]["undone"], report.as_text(two)
# another family is open: a plane is gone or has another name
assert clicks(meanwhile=lambda sim: setattr([p for p in sim.state.all("ReferencePlane") if p.name == "Panel_Top"][0], "name", "Else"))[1] is None
# a loaded family that isn't the recipe's, one that lacks what the swap needs, and no folder for the note
old = copy.deepcopy(swapping)
old["sizes"]["Long Arm Length"]["value"] = 95
r = clicks(r_=old)[0]["report"]
assert r["result"] == "BROKE" and "The loaded 'GEN_Sample Bracket-Long' has Long Arm Length at 90" in r["break"]["error"], r["break"]
bare = copy.deepcopy(swapping)
bare["families"][1]["parameters"] = [p for p in bare["families"][1]["parameters"] if p["name"] != "Arm Visible"]
bare["families"][1]["solids"][1].pop("visible")
less = [inner[0], (kinds[1], build_family.build(bare, standards, kinds[1])[1])]
r = clicks(r_=bare, loaded=less)[0]["report"]
assert "'GEN_Sample Bracket-Long' has no instance parameter 'Arm Visible'" in r["break"]["error"] and r["break"]["undone"], r["break"]
assert "is not loaded" in clicks(loaded=inner[:1])[0]["report"]["break"]["error"]
r = build_family.build(swapping, standards, name, inner)[0]
assert r["by_hand"] and not r["break"], report.as_text(r)
flat_swap = dict(swapping["families"][2], kind="2d")
assert "a swapped part in a 2D family" in R.not_built_yet(flat_swap) and not R.not_built_yet(swapping["families"][2])
assert R.catalog(swapping, dict(swapping["families"][2], catalog=True)) is None
print("PARTS THAT SWAP PASSED (built, tied by hand, checked, and every loss named)")

# ---- 6d3. a stamped recipe for an older version of the standards
newer = lambda parts: dict(standards, version=2, next_version={"changed_parts": {"list": parts}})
assert R.why_not(ready, newer([])) == [] and len(R.why_not(dict(ready, standards=3), newer([]))) == 3
assert R.why_not(ready, newer(["templates/Sample Door.rft", "object_styles/Detail Items/subcategories/Sample Cut"])) == []
for part in ("templates/Metric Generic Model.rft", "parameters", "object_styles/Generic Models/subcategories/Sample Metal", "a typing mistake",
             "templates/Nothing.rft", "object_styles/Generic Models/subcategories/Nothing"):
    assert len(R.why_not(ready, newer([part]))) == 1, part
assert len(R.why_not(ready, dict(standards, version=2))) == 1, "no list counts as changed"
r = build_family.build(recipe, newer([]), bracket["name"])[0]
assert "Written for standards version 1, built with version 2" in report.as_text(r) and "Written for" not in report.as_text(clean[0][1])
print("OLDER STANDARDS PASSED")

# ---- 6e. a nested part that stays behind when only one plane moves, as in Revit on 2026-12-26. Asked again it comes, or it comes
# only in two steps, or never. The locks are counted once whatever happens
def stubborn(mode):
    """a simulated Revit whose nested parts stay behind when they move along Z alone."""
    def prepare(sim):
        real, seen = M.regenerate, {}

        def regenerate(state, note):
            was = dict((e.id, list(e.point)) for e in state.all("FamilyInstance")) if state is sim.state else {}
            real(state, note)
            for i, old in was.items():
                e = state.elements[i]
                far = abs(e.point[2] - old[2]) * 304.8
                if far > 1 and testing[0] > 1 and (mode == "never" or mode in ("asked twice", "only before") and not seen.get(i) or mode == "two steps" and far > 60):
                    e.point, seen[i] = old, True
                else:
                    seen[i] = False
        M.regenerate = regenerate
        undo.append(lambda: setattr(M, "regenerate", real))
        sim.deny = lambda member, args: testing.__setitem__(0, 0 if member == "Transaction.Commit" and mode == "only before" else
                                                            testing[0] + (member == "FamilyManager.NewType"))
    testing, undo = [0], []                          # the second type is made last, so the tests start after it
    try:
        return build_family.build(recipe, standards, panel["name"], [(bracket["name"], finished)], prepare=prepare)[0]
    finally:
        for back in undo:
            back()


usual = build_family.build(recipe, standards, panel["name"], [(bracket["name"], finished)])[0]
r = stubborn("only before")                         # right at once after Revit kept the family: a pass, and the report names it
assert fine(r) and r["late"] and not r["look"] and not [l for l in r["late"] if l["kept"]], report.as_text(r)
assert "it was right at once" in report.as_text(r)
top = poche_family_page.page(dict(r, result="PASS"), "GEN", "", []).split("click a line to open it")[0]
assert "Something was right only when Revit was asked twice" in top and "right at once" in top and " mm" in top and "Look at" in top
r = stubborn("asked twice")                         # late in the kept family too: a person looks, and then locks and saves
assert fine(r) and r["late"] and "NOT HELD" in r["late"][0]["first"], report.as_text(r)
seen = report.make_report("revit", "x", "", {}, cases=r["cases"], locks=r["locks"], late=r["late"])
assert seen["result"] == "INCOMPLETE" and seen["look"] == r["late"] and all(l["kept"] for l in r["late"]), seen["look"]
seen["to_lock"] = [{"group": "Dimensions", "names": ["First Offset", "Panel Height"]}]
words = poche_family_run.summary({"report": seen, "file": "r.json", "catalog": None, "problems": []}, recipe, panel["name"])
assert "asked twice, so look at them first" in words[0] and words[1][0].startswith("Look at the") and "Tick Lock" in words[1][1] and "save it as" in words[1][2], words
top = poche_family_page.page(seen, "GEN", words[0], words[1]).split("click a line to open it")[0]
assert "1 step left" in top and "before you save" in top and "Then set it back: " in top and "Tick Lock beside these" in top and "What went wrong" not in top, top
order = [top.index(w) for w in ("Tick Lock beside these parameters (2)", "Leave the others open", "Dimensions<", "<b>First Offset</b>", "<b>Panel Height</b>", "What to do now")]
assert order == sorted(order), top
assert "wasn't tested again" in report.as_text(dict(r, late=[dict(l, untested=True) for l in r["late"]]))
assert "isn't ready" not in top and "LOOK AT" in report.as_text(seen)
assert report.make_report("revit", "x", "", {}, cases=r["cases"], locks=r["locks"], late=r["late"], refused=[{"error": "No."}])["look"] == []
assert [l["tests"] for l in r["locks"]] == [l["tests"] for l in usual["locks"]] and [c["numbers"] for c in r["cases"]] == [c["numbers"] for c in usual["cases"]]
assert "CAME RIGHT ONLY WHEN REVIT WAS ASKED TWICE" in report.as_text(r)
for mode, words in (("two steps", True), ("never", False)):
    r = stubborn(mode)
    bad = [c for c in r["cases"] if c["faults"]]
    assert r["result"] == "FAIL" and not r["late"] and bad, report.as_text(r)
    assert bool([c for c in bad if "It came right when the size was reached in two steps." in c["faults"]]) == words, (mode, bad)
    assert [l["tests"] for l in r["locks"]] == [l["tests"] for l in usual["locks"]]
print("PARTS THAT STAY BEHIND PASSED")

# ---- 7. the same engine in real IronPython 2.7, where the .NET SDK is installed
import in_ironpython
if in_ironpython.console():
    twice = sample_recipe.boards()
    door = json.loads(json.dumps(recipe).replace('"Generic Models"', '"Doors"'))      # its category was switched by hand
    by_hand = json.loads(json.dumps(standards).replace('"Generic Models"', '"Doors"'))
    by_hand["templates"]["Metric Generic Model.rft"].update(category="Generic Models", category_by_hand=["Doors"])
    # each is a run of its own, so three go at a time and wait here until they are asked for
    pool = concurrent.futures.ThreadPoolExecutor(3)
    going = dict((id(x), pool.submit(in_ironpython.reports, x, by_hand if x is door else standards, in_one_go=x is twice)) for x in (
        recipe, twice, swapping, symbolic, shared, drawing, hatched, flat_part, holed, house, door, too_thin, refused))
    real = lambda x: going[id(x)].result()
    for (name, mine), theirs in zip(clean, real(recipe)):
        assert not theirs["break"], theirs["break"]
        assert compare.compare_cases(mine["cases"], theirs["cases"])[0] == [], name
        assert compare.compare_logs(mine["log"], theirs["log"]) == [], name
        assert not theirs["said"][0] and all(q["answer"] == q["expected"] for q in theirs["learned"]), theirs["learned"]
        assert len([q for q in theirs["learned"] if "be swapped" in q["settles"]]) == (18 if name == panel["name"] else 0), name
    for (which, mine), theirs in zip(build_family.build_all(twice, standards), real(twice)):
        assert compare.compare_cases(mine["cases"], theirs["cases"])[0] == [] and fine(theirs), which
    one, two = real(swapping)[2], None
    two = one["second"]
    for r in (one, two):
        assert not r["break"] and compare.compare_cases(clicks()[0]["report"]["cases"], r["cases"])[0] == [], report.as_text(r)
    assert one["by_hand"] and not two["by_hand"] and not one["said"][0], one["said"]
    theirs = real(symbolic)[0]
    assert compare.compare_cases(with_lines()[0]["cases"], theirs["cases"])[0] == [] and not theirs["said"][0] and not theirs["refused"], report.as_text(theirs)
    for r in real(shared):
        assert not r["break"] and len(r["shared"]) == 2 and not [s for s in r["shared"] if s["different"]], report.as_text(r)
    for r in (drawing, hatched, flat_part):
        for (name, mine), theirs in zip(build_family.build_all(r, standards), real(r)):
            assert not theirs["break"] and not theirs["refused"], report.as_text(theirs)
            assert compare.compare_cases(mine["cases"], theirs["cases"])[0] == [], name
            assert compare.compare_logs(mine["log"], theirs["log"]) == [], name
            assert not theirs["said"][0], theirs["said"]
            if name == holder:
                asked = [q for q in theirs["learned"] if q["asked"].startswith(dot)]
                assert len(asked) == 54 and all(q["answer"] == q["expected"] or q["expected"] is None or ", placing it " in q["asked"] for q in asked), asked
    # no way works there either: the parts are placed by hand, and the second click finds them
    for n in middles["families"][1]["nested"]:
        n.pop("detail", None)
    middles["families"][1]["nested"].pop()
    one = in_ironpython.reports(middles, standards, flat_ways=[])[1]
    assert len(one["to_place"]) == 2 and one["second"]["placed"] == ["Upper Dot", "Side Dot"] and not one["second"]["to_place"], one["to_place"]
    assert compare.compare_cases(with_part(given=middles)[0]["cases"], one["second"]["cases"])[0] == [], report.as_text(one["second"])
    for (name, mine), theirs in zip(build_family.build_all(holed, standards), real(holed)):
        assert theirs["result"] == "NO DIFFERENCE EXPECTED" and fine(mine), report.as_text(theirs)
        assert compare.compare_cases(mine["cases"], theirs["cases"])[0] == [] and thicker(theirs) == thicker(mine), report.as_text(theirs)
    for (name, mine), theirs in zip(doors, real(house)):
        assert not theirs["break"] and compare.compare_cases(mine["cases"], theirs["cases"])[0] == [], report.as_text(theirs)
        assert compare.compare_logs(mine["log"], theirs["log"]) == [], name
    assert not [r["break"] for r in real(door) if r["break"]]
    thin = real(too_thin)[0]
    assert thin["result"] == "FAIL" and refused_sizes(thin) == thin_cases, (thin["break"], refused_sizes(thin))
    late = real(refused)[0]["break"]
    assert late["kind"] == "a size that breaks" and late["error_type"] == "ApplicationException", late
    print("REAL IRONPYTHON PASSED (same steps, same numbers, Revit's own errors told apart from ours)")
else:
    print("REAL IRONPYTHON SKIPPED: no dotnet here")

# ---- 8. project recipes against the page's own prediction, where those files are
PROJECT = os.environ.get("POCHE_SIM_PROJECT", "/mnt/project-files")
checker = os.path.join(PROJECT, "Family page", "tools", "check.mjs")
folder = os.path.join(PROJECT, "recipes")
if not (os.path.isfile(checker) and os.path.isdir(folder) and shutil.which("node")):
    print("PROJECT RECIPES SKIPPED: project files or node not here")
    sys.exit(0)
def in_revit(recipe, name):
    """the newest report of exactly this family from Revit, or None."""
    place, found = os.path.join(PROJECT, "Revit simulator", "reports", recipe["id"]), []
    for x in os.listdir(place) if os.path.isdir(place) else []:
        if x.startswith("%s v%s revit " % (name, recipe["version"])) and x.endswith(".json"):
            found.append(x)
    if not found:
        return None
    with io.open(os.path.join(place, max(found)), encoding="utf-8") as g:
        return json.load(g)


def built_of(path, rules, name, loaded):
    return build_family.build(R.load(path), rules, name, loaded)


def all_built(paths, rules):
    """{path: {family: report}}, four families at a time. Each goes in once the families it holds are done, and with only those loaded."""
    done, going = dict((p, {}) for p in paths), {}
    todo = [(p, f) for p in paths for f in R.load(p)["families"]]
    with concurrent.futures.ProcessPoolExecutor(4) as pool:
        while todo or going:
            for p, f in [(p, f) for p, f in todo if all(n in done[p] for n in R.needs(f))]:
                loaded = [(n, done[p][n][1]) for n in R.needs(f)]
                going[pool.submit(built_of, p, rules, f["name"], loaded)] = (p, f["name"])
                todo.remove((p, f))
            assert going, todo
            for x in concurrent.futures.wait(going, return_when=concurrent.futures.FIRST_COMPLETED)[0]:
                p, name = going.pop(x)
                done[p][name] = x.result()
    return dict((p, dict((n, r[0]) for n, r in done[p].items())) for p in paths)


rules, to_build = R.load(build_family.STANDARDS), []
for f in sorted(x for x in os.listdir(folder) if x.endswith(".json")):
    path = os.path.join(folder, f)
    if R.load(path)["standards"] >= 2 and [x for x in R.load(path)["families"] if R.own_planes(x) > 20]:
        print("PROJECT RECIPE CLOSED, TOO MANY PLANES: " + f)
    elif any(R.not_built_yet(x) for x in R.load(path)["families"]):
        print("PROJECT RECIPE NOT BUILT YET: " + f)
    else:
        to_build.append(path)
every = all_built(to_build, rules)
for path in to_build:
    f, work = os.path.basename(path), tempfile.mkdtemp()
    try:
        out = os.path.join(work, "cases.json")
        subprocess.run(["node", checker, path, "--cases", out], stdout=subprocess.PIPE, check=True)
        with io.open(out, encoding="utf-8") as g:
            predicted = json.load(g)
    finally:
        shutil.rmtree(work)
    real, total = R.load(path), 0
    built = [(x["name"], every[path][x["name"]]) for x in real["families"]]
    for name, r in built:
        assert r["cases"] and not r["break"], report.as_text(r)[:1500]
        broken = [c["name"] for c in r["cases"] if c.get("faults")]
        if broken:                                   # the page only does the sums. Such a part must have failed in Revit just so
            theirs = in_revit(real, name)
            assert theirs and broken == [c["name"] for c in theirs["cases"] if c.get("faults")], report.as_text(r)
            corners = [dict(c, numbers=dict((k, v) for k, v in c["numbers"].items() if k.startswith("corner:"))) for c in theirs["cases"]]
            ours = [dict(c, numbers=dict((k, v) for k, v in c["numbers"].items() if k.startswith("corner:"))) for c in r["cases"]]
            assert compare.compare_cases(ours, corners)[0] == [], compare.compare_cases(ours, corners)[0][:5]
            print("AS IN REVIT: %s fails at the same %d of %d sizes, every corner where Revit has it" % (name, len(broken), len(ours)))
            continue
        wrong, count = compare.compare_cases(r["cases"], compare.side(predicted, name)[0])
        assert not wrong, (name, wrong[:5])
        total += count
    print("PROJECT RECIPE PASSED: %s, %d numbers as the page predicts" % (f, total))
