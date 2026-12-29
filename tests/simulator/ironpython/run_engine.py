# -*- coding: utf-8 -*-
"""Runs the family engine in real IronPython 2.7 against the simulated Revit, and writes the reports.
Started by ../in_ironpython.py:  ipy run_engine.py <job.json> <out.json>"""
import clr
import io
import json
import sys
import types

sys.dont_write_bytecode = True

import System
SAMPLE = u"01234567-89ab-4cde-8f01-23456789abcd"
made = type(System.Guid.NewGuid())(SAMPLE)           # how the engine makes an id without importing anything from .NET
assert u"%s" % made == SAMPLE and made == System.Guid(SAMPLE)

with io.open(sys.argv[1], encoding="utf-8") as f:
    job = json.load(f)

LETTERS = u"Poch\u00e9 45\u00b0 \u00bd \u00d7 \u2014"              # json.dumps fails on some of these in IronPython 2.7
job["standards"]["letters"] = LETTERS                # goes into the note for the second click

import behaviours
import calls
import poche_family_recipe as R
import poche_family_report as report
import poche_family_run as run
import standin
import walls

clr.AddReference("ipy")
from Autodesk.Revit import Exceptions


class Sim(standin.Sim):
    def fail(self, exception, text, kind="Revit refused it", why=""):
        self.refused(self.now[-1] if self.now else "?", text, kind, why)
        raise getattr(Exceptions, exception, Exceptions.ApplicationException)(text)

    def is_revits(self, ex):
        try:
            return ex.clsException.GetType().Namespace == "Autodesk.Revit.Exceptions"
        except AttributeError:
            return False


call_list = calls.CallList(job["calls"])
with open(job["button"], "rb") as f:
    compile(f.read(), "button", "exec")              # its windows can't open here, but it has to be valid
reports, finished, notes = [], [], job["folder"] + "/check"
for family in job["recipe"]["families"]:
    state = behaviours.new_state(job["templates"][family["name"]])
    entry = job["standards"]["templates"][family["template"]]
    if walls.is_based(entry):
        walls.put_wall(state, entry=entry)
    inside = [x for x in finished if x[0] in R.needs(family)]
    for name, nested in inside:
        behaviours.load_family(state, name, nested)
    for name, nested in inside[:2]:                  # a second one to swap with, so that trial runs too. All of them would take hours
        behaviours.load_family(state, name + " Two", nested)
    sim = Sim(call_list, state, "pyrevit")
    for key, value in job["revit"].items():
        setattr(sim, key, value)
    sim.document = sim.make("Document", _text="Family1")
    pyrevit = types.ModuleType("pyrevit")
    pyrevit.DB = sim.module("Autodesk.Revit").DB
    sys.modules["pyrevit"] = pyrevit
    for name in ("poche_family_shared", "poche_family_engine", "poche_family_settle", "poche_family_swap"):
        sys.modules.pop(name, None)                  # they keep the DB they were imported with
    done = run.run(sim.document, job["recipe"], job["standards"], family["name"], job["folder"], u"IronPython", u"simulator", notes=notes)
    r = done["report"]
    if r["by_hand"] or r["to_place"]:                # a person ties the swapped parts or places the 2D ones, and the second click checks them
        if r["by_hand"]:
            behaviours.tie_by_hand(sim.state, r["by_hand"][0]["parameter"])
        for p in r["to_place"]:
            behaviours.place_by_hand(sim.state, p["family"], [((0, 0, 0), [h["plane"] for h in p["holds"]])], type_name=p["type"])
        r["second"] = run.check(sim.document, run.built_here(sim.document, notes), job["folder"], u"IronPython", u"simulator")["report"]
    r["said"] = [done["problems"], list(run.summary(done, job["recipe"], family["name"]))]
    reports.append(r)
    if r["break"]:
        break
    finished.append((family["name"], sim.state))
if job["set"]:                                       # and all the small parts again, in one go
    import poche_family_set as parts
    small, sim = parts.small_parts(job["recipe"]), Sim(call_list, behaviours.new_state(job["templates"][job["recipe"]["families"][0]["name"]]), "pyrevit")
    sim.template_files = dict((f["template"], job["templates"][f["name"]]) for f in small)
    pyrevit.DB = sim.module("Autodesk.Revit").DB
    for name in ("poche_family_shared", "poche_family_engine", "poche_family_settle", "poche_family_swap"):
        sys.modules.pop(name, None)
    done = parts.build(sim.make("Application", _text="Application"), job["recipe"], job["standards"], dict((t, t) for t in sim.template_files),
                       parts.new_folder(job["folder"], u"built"), job["folder"], u"IronPython", u"simulator")
    assert len(sim.saved) == len(small) and done["file"] and not done["problems"], [r["why"] for r in done["rows"]] + done["problems"]
    assert parts.summary(done, job["recipe"])[0] == u"All %d parts are built, tested and saved." % len(small)
if job["wall"]:                                      # and the trial with an opening, in an empty wall based family
    import walls
    sim = Sim(call_list, behaviours.new_state(job["wall"]), "pyrevit")
    walls.put_wall(sim.state)
    sim.document, pyrevit.DB = sim.make("Document", _text="Family1"), sim.module("Autodesk.Revit").DB
    for name in ("poche_family_shared", "poche_family_engine", "poche_family_settle", "poche_family_swap"):
        sys.modules.pop(name, None)
    import poche_family_wall as wall
    assert wall.is_wall_based(sim.document)
    done = wall.ask_revit(sim.document, job["folder"], u"IronPython", u"simulator")
    odd = [q for q in done["report"]["learned"] if q["expected"] is not None and q["answer"] != q["expected"]]
    assert [u"faces it leaves in the wall" in q["asked"] for q in odd] == [True, True], odd      # held that way it stays, as in Revit
    assert done["file"] and not done["problems"] and len(done["report"]["learned"]) > 60, [done["problems"], odd]
    assert not sim.state.all("Opening") and u"What Revit answered" in wall.page(done)
report.save(dict(reports[0], output=[LETTERS]), job["folder"], u"letters")
with io.open(job["folder"] + "/letters.json", encoding="utf-8") as f:
    assert json.load(f)["output"] == [LETTERS]
with io.open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write(report.as_json(reports))
