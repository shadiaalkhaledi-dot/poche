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

import behaviours
import calls
import poche_family_run as run
import standin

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
with io.open(job["templates"], encoding="utf-8") as f:
    templates = json.load(f)
with open(job["button"], "rb") as f:
    compile(f.read(), "button", "exec")              # its windows can't open here, but it has to be valid
reports, finished = [], []
for family in job["recipe"]["families"]:
    state = behaviours.new_state(templates[family["category"]])
    for name, nested in finished:
        behaviours.load_family(state, name, nested)
        behaviours.load_family(state, name + " Two", nested)      # a second one to swap with, so that trial runs too
    sim = Sim(call_list, state, "pyrevit")
    sim.document = sim.make("Document", _text="Family1")
    pyrevit = types.ModuleType("pyrevit")
    pyrevit.DB = sim.module("Autodesk.Revit").DB
    sys.modules["pyrevit"] = pyrevit
    for name in ("poche_family_shared", "poche_family_engine", "poche_family_settle", "poche_family_swap"):
        sys.modules.pop(name, None)                  # they keep the DB they were imported with
    done = run.run(sim.document, job["recipe"], job["standards"], family["name"], job["folder"], u"IronPython", u"simulator")
    r = done["report"]
    r["said"] = [done["problems"], list(run.summary(done, job["recipe"], family["name"]))]
    reports.append(r)
    if r["break"]:
        break
    finished.append((family["name"], sim.state))
with io.open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write(u"" + json.dumps(reports))
