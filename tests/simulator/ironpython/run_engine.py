# -*- coding: utf-8 -*-
"""Runs the family engine in real IronPython 2.7 against the simulated Revit, and writes the reports.
Started by ../in_ironpython.py:  ipy run_engine.py <job.json> <out.json>"""
import io
import json
import sys
import types

sys.dont_write_bytecode = True

with io.open(sys.argv[1], encoding="utf-8") as f:
    job = json.load(f)

import behaviours
import calls
import poche_family_recipe as R
import standin

call_list = calls.CallList(job["calls"])
with io.open(job["templates"], encoding="utf-8") as f:
    templates = json.load(f)
reports, finished = [], []
for family in job["recipe"]["families"]:
    state = behaviours.new_state(templates[family["category"]])
    for name, nested in finished:
        behaviours.load_family(state, name, nested)
    sim = standin.Sim(call_list, state, "pyrevit")
    sim.document = sim.make("Document", _text="Family1")
    pyrevit = types.ModuleType("pyrevit")
    pyrevit.DB = sim.module("Autodesk.Revit").DB
    sys.modules["pyrevit"] = pyrevit
    sys.modules.pop("poche_family_engine", None)     # it keeps the DB it was imported with
    import poche_family_engine
    r = poche_family_engine.build(sim.document, job["recipe"], job["standards"], family["name"], u"simulator", u"")
    reports.append(r)
    if r["break"]:
        break
    finished.append((family["name"], sim.state))
with io.open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write(u"" + json.dumps(reports))
