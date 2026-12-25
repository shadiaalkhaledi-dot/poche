# -*- coding: utf-8 -*-
"""Run scripts through the simulator and write their break reports.

    python simulate.py [--2d] [--pyrevit] [--out <folder>] script.py [script.py ...]

Scripts run in the order given. Each finished family is loaded into the next one, the way you
load it by hand: "Dome.py Row.py Strip.py" builds a dome, a row of domes and a strip of rows.
Data (call list, templates) comes from the folder in POCHE_SIM_DATA, see README.md."""
import io
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.join(HERE, "..", "..", "lib")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import calls
import hosts
import poche_family_report as report
import standin

VERSION = "1"
PLACES = (os.environ.get("POCHE_SIM_DATA"), os.path.join(HERE, "..", "..", "sources", "simulator"),
          "/mnt/project-files/Revit simulator/data")
_loaded = {}


def data_folder():
    """the folder with the call list and the templates, or None."""
    for p in PLACES:
        if p and os.path.isfile(os.path.join(p, "revit-2025-calls.json")):
            return p
    return None


def data():
    if not _loaded:
        folder = data_folder()
        with io.open(os.path.join(folder, "templates.json"), encoding="utf-8") as f:
            _loaded["templates"] = json.load(f)
        _loaded["calls"] = calls.CallList(os.path.join(folder, "revit-2025-calls.json"))
    return _loaded["calls"], _loaded["templates"]


def run(path, category="Generic Models", host="dynamo", families=(), folders=()):
    call_list, templates = data()
    return hosts.run_script(path, hosts.new_sim(call_list, templates[category], host, families), folders)


def report_of(result):
    """the break report of one run."""
    sim, broke = result.sim, None
    unknown = [dict(n) for n in sim.notes.values()]
    if sim.breaks:
        b = sim.breaks[-1]
        hit = next((r for r in reversed(sim.refusals) if r["error"] == b["error"]), {})
        broke = report.make_break(b["step"], b["error"], b["type"], b["kind"] if b["call"] else None, b["call"] or "", made=b["made"],
                                  lines=b["lines"], why=hit.get("why", ""))
    elif result.status == "not known":
        unknown.insert(0, {"what": "the run stopped here: " + result.error.what, "settle": result.error.settle,
                           "label": "assumed", "times": 1})
    carried_on = [r for r in sim.refusals if not (broke and r["error"] == broke["error"])]
    sure = dict((k, len([v for v in sim.used.values() if v == k])) for k in standin.LABELS)
    out = result.out if isinstance(result.out, list) else [result.out] if result.out else []
    return report.make_report("simulator", os.path.basename(result.script), time.strftime("%Y-%m-%d %H:%M"),
                              {"simulator": VERSION, "Revit": "2025", "host": sim.host}, broke, carried_on, sim.made,
                              own_tests(out), unknown, sure, None, out,
                              unproven=sorted(k for k, v in sim.used.items() if v in ("seen", "assumed")))


def own_tests(out):
    """the size tests an old script prints itself, as "FLEX 3 FAIL ...: what was wrong"."""
    cases = []
    for line in "\n".join(str(o) for o in out).splitlines():
        hit = re.match(r"((?:FLEX|CHECK|TYPE)\b.*?)\b(PASS|FAIL)\b(.*)", line)
        if hit:
            cases.append({"name": hit.group(1).strip(), "numbers": {},
                          "faults": [hit.group(3).strip()] if hit.group(2) == "FAIL" else []})
    return cases


def family_name(result):
    """the Save As name the script asks for."""
    text = "\n".join(str(o) for o in (result.out if isinstance(result.out, list) else [result.out]))
    hit = re.search(r"Save As:?\s+(\S.*?)\.rfa", text)
    return hit.group(1) if hit else os.path.splitext(os.path.basename(result.script))[0]


def main(args):
    category, host, out, paths = "Generic Models", "dynamo", None, []
    while args:
        a = args.pop(0)
        if a == "--2d":
            category = "Detail Items"
        elif a == "--pyrevit":
            host = "pyrevit"
        elif a == "--out":
            out = args.pop(0)
        else:
            paths.append(a)
    if data_folder() is None:
        return "No call list found. Set POCHE_SIM_DATA to the folder that holds it (see README.md)."
    families = []
    for path in paths:
        result = run(path, category, host, families)
        r = report_of(result)
        print(report.as_text(r))
        if out:
            print("Saved: " + report.save(r, out, os.path.splitext(os.path.basename(path))[0]))
        families.append((family_name(result), result.sim.state))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
