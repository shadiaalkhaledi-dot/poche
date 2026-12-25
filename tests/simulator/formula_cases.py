# -*- coding: utf-8 -*-
"""The formula cases the family page and the simulator share. Both must give the same answers.
The files belong to the page: frm02-cases.json (from the Revit report) and extra-cases.json."""
import io
import json
import math
import os

import formula as F

UNIT = {"length": F.MM, "angle": math.pi / 180, "area": F.MM ** 2, "volume": F.MM ** 3}


def answer(case, params, changes=None):
    """(value in mm and degrees, notes) of one case."""
    kinds = dict((p["name"], p["kind"]) for p in params)
    instances = set(p["name"] for p in params if p["instance"])
    values, trees, notes = {}, {}, []
    for p in params:
        if p.get("formula"):
            trees[p["name"]] = F.check(p["formula"], p["kind"], kinds, p["instance"], instances)
        else:
            v = (changes or {}).get(p["name"], p.get("value"))
            values[p["name"]] = v * UNIT.get(p["kind"], 1) if isinstance(v, (int, float)) else v
    for n in F.order(trees):
        values[n] = F.work_out(trees[n], kinds[n], values)
    tree = F.check(case["formula"], case["kind"], kinds, case.get("instance", True), instances)
    v = F.work_out(tree, case["kind"], values, lambda what, settle="": notes.append(what))
    return (v if case["kind"] == "text" else v / UNIT.get(case["kind"], 1)), notes


def right(case, params):
    want = case.get("expect", {})
    try:
        if "row" in want:
            return [answer(case, params, c)[0] for c in case["changes"]] == want["row"]
        value, notes = answer(case, params)
    except F.FormulaError as ex:
        return ("refused" in want and want["refused"] == str(ex)) or ("code" in case and case.get("verdict") != "unknown")
    except F.NotKnown:
        return case.get("verdict") == "unknown"
    target = want.get("value", case.get("value"))
    if target is None or "assumed" in case and bool(notes) != case["assumed"]:
        return False
    return value == target or not isinstance(value, str) and abs(value - target) < 0.00006


def check(folder):
    count = 0
    for name in ("frm02-cases.json", "extra-cases.json"):
        with io.open(os.path.join(folder, name), encoding="utf-8") as f:
            data = json.load(f)
        for case in data["cases"]:
            if case.get("test") == "name":
                assert any(c in case["name"] for c in F.NAME_REFUSED), case["name"]
            elif case.get("test") == "list":
                have = F.REVIT_FUNCTIONS if case["which"] == "functions" else F.REVIT_OPERATORS
                assert case["items"] == have, case["which"]
            elif case.get("test") != "outside":
                assert right(case, case.get("params") or data["params"]), (name, case["kind"], case["formula"])
            count += 1
    return count
