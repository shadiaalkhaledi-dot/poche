# -*- coding: utf-8 -*-
"""Tests of the Revit simulator (tests/simulator). What they need besides this folder: the call
list and the template data, which hold Autodesk and office content and never go into GitHub."""
import glob
import io
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "simulator"), os.path.join(HERE, "..", "lib")]
import poche_family_report as report
import simulate

FOLDER = simulate.data_folder()
if FOLDER is None:
    print("SIMULATOR TESTS SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
    sys.exit(0)


def head(path, word):
    with io.open(path, encoding="utf-8") as f:
        return next(l for l in f if l.startswith("# %s:" % word)).split(":", 1)[1].strip().split(" | ")


# ---- 1. one broken script for every past mistake, each stopping for the right reason
part = simulate.run(os.path.join(HERE, "simulator", "broken", "a_good_part.py")).sim.state
scripts = sorted(glob.glob(os.path.join(HERE, "simulator", "broken", "*.py")))
for path in scripts:
    host, category = head(path, "RUN")
    result = simulate.run(path, category, host, [("Part", part)])
    r = simulate.report_of(result)
    broke = r["break"] or {"step": "", "kind": "", "error": ""}
    got = (result.status, broke["step"], broke["kind"], broke["error"])
    for want, have in zip(head(path, "EXPECT"), got):
        assert want == "*" or want in have, "%s: wanted '%s', got %s" % (os.path.basename(path), want, got)
    assert report.as_text(r) and json.dumps(r), path
    if result.status == "stopped":
        assert broke["lines"] or "f-string" in broke["error"], path + ": no line number"
print("BROKEN SCRIPTS PASSED (%d scripts, each stopped for the right reason)" % (len(scripts) - 1))

# ---- 2. a new family starts with the template's own subcategories and pens
_, templates = simulate.data()
for name, t in templates.items():
    import behaviours
    state = behaviours.new_state(t)
    have = dict((c.name, (c.pens["Projection"], c.pens["Cut"])) for c in state.categories.values()
                if c.parent == state.family_category)
    assert have == dict((s["name"], tuple(s["pens"])) for s in t["subcategories"]), name
print("TEMPLATES PASSED (%d)" % len(templates))

# ---- 3. everything below reads project files, so it only runs where they are
PROJECT = os.environ.get("POCHE_SIM_PROJECT", "/mnt/project-files")


def project(*parts):
    path = os.path.join(PROJECT, *parts)
    return path if os.path.exists(path) else None


rules = project("Parameter and formula rules")
if rules is None:
    print("REVIT REPORT AND OLD SCRIPT TESTS SKIPPED: project files not here (POCHE_SIM_PROJECT)")
    sys.exit(0)

# the FRM_02 script, unchanged, must give the report Revit 2025 gave, line for line
home = os.environ.get("HOME")
os.environ["HOME"] = tempfile.mkdtemp()                  # the script saves into Documents
try:
    result = simulate.run(os.path.join(rules, "FRM_02_Formula_and_Visibility_Check.py"))
    saved = glob.glob(os.path.join(os.environ["HOME"], "Documents", "*", "*.txt"))
finally:
    os.environ["HOME"] = home or ""
assert result.status == "finished", result.error
mine = io.open(saved[0], encoding="utf-8").read().split("\n")
revit = io.open(os.path.join(rules, "FRM_02 result 2026-12-24.txt"), encoding="utf-8-sig").read().split("\n")
assert mine == revit, [p for p in zip(mine, revit) if p[0] != p[1]][:3]
print("FRM_02 PASSED (all %d lines as Revit gave them)" % len(revit))

# the page's formula cases, so the page and the simulator never drift apart
page = project("Family page", "test")
if page:
    import formula_cases
    count = formula_cases.check(page)
    print("FORMULA CASES SHARED WITH THE PAGE PASSED (%d)" % count)

# old family scripts must reach their end, or stop on something marked not known. The list of them
# is data, because it names real families.
old = os.path.join(FOLDER, "old scripts.json")
if os.path.isfile(old):
    done = []
    with io.open(old, encoding="utf-8") as f:
        old = json.load(f)
    for category, names in old["runs"]:
        families = []
        for n in names:
            result = simulate.run(project(old["folder"], n + ".py"), category, "dynamo", families)
            assert result.status in ("finished", "not known"), "%s: %s %s" % (n, result.status, result.error)
            r = simulate.report_of(result)
            assert r["result"] != report.PASSED
            families.append((simulate.family_name(result), result.sim.state))
            done.append(r["result"])
    print("OLD SCRIPTS PASSED (%d ran: %s)" % (len(done), ", ".join("%d %s" % (done.count(k), k) for k in sorted(set(done)))))
