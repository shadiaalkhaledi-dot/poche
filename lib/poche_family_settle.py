# -*- coding: utf-8 -*-
"""Small questions that only Revit can answer. Asked before a build, in the empty family, answered in its report.

ask() tries a few formulas. hollow() builds a small tube with the family engine, tests it and undoes it.
Everything is rolled back, so the family stays as it was. A question that fails is an answer too.

Calls checked against Poché's Revit 2025 reference: FamilyManager: AddParameter SetFormula NewType CurrentType,
FamilyType: AsInteger, Transaction, SubTransaction
"""
from pyrevit import DB

STEP = u"which way roundup( ) and rounddown( ) go when the value lands exactly on a step"
SKIP = u"whether if( ) skips an unused answer that can't be worked out"
QUESTIONS = (                                        # (what it settles, first size, second size, formula, expected)
    (STEP, 600.0, 300.0, u"roundup(Poche Test A / Poche Test B)", 2),
    (STEP, 600.0, 300.0, u"rounddown(Poche Test A / Poche Test B)", 2),
    (STEP, 840.0, 60.0, u"roundup(Poche Test A / Poche Test B)", 14),
    (STEP, 840.0, 60.0, u"rounddown(Poche Test A / Poche Test B)", 14),
    (SKIP, 600.0, 0.0, u"if(Poche Test B > 0 mm, roundup(Poche Test A / Poche Test B), 5)", 5),
)


def ask(doc):
    """[{"settles", "asked", "expected", "answer"}]. The answer is a number, or Revit's own words."""
    out = []
    whole = DB.Transaction(doc, "Poche: test questions")
    try:
        whole.Start()
        for settles, a, b, formula, expected in QUESTIONS:
            asked = u"%s with A = %g mm, B = %g mm" % (formula.replace(u"Poche Test ", u""), a, b)
            out.append({"settles": settles, "asked": asked, "expected": expected, "answer": one(doc, a, b, formula)})
    except Exception as ex:
        out.append({"settles": u"the test questions", "asked": u"all of them", "expected": None, "answer": first_line(ex)})
    finally:
        if whole.GetStatus() == DB.TransactionStatus.Started:
            whole.RollBack()
    return out


def one(doc, a, b, formula):
    fm = doc.FamilyManager
    trial = DB.SubTransaction(doc)
    trial.Start()
    try:
        if fm.CurrentType is None:
            fm.NewType("Poche Test")
        for name, v in (("Poche Test A", a), ("Poche Test B", b)):
            size = fm.AddParameter(name, DB.GroupTypeId.Geometry, DB.SpecTypeId.Length, False)
            fm.SetFormula(size, u"%g mm" % v)        # as a formula it has this size in every type, not only this one
        answer = fm.AddParameter("Poche Test Answer", DB.GroupTypeId.Geometry, DB.SpecTypeId.Int.Integer, False)
        fm.SetFormula(answer, formula)
        return fm.CurrentType.AsInteger(answer)
    except Exception as ex:
        return first_line(ex)
    finally:
        trial.RollBack()


def first_line(ex):
    lines = (u"%s" % ex).splitlines()
    return lines[0] if lines else type(ex).__name__


# ------------------------------------------------------------------ does an inner outline make a hole?
TUBE = u"Poche Test Tube"
HOLLOW = u"Does a hollow part come out hollow, and does its wall hold?"


def tube(category, template, subcategory):
    """a made-up recipe: a square tube with a wall that can be changed."""
    size = lambda value, low, high: {"kind": "length", "value": value, "min": low, "max": high}
    sizes = {u"Tube Width": size(60, 40, 90), u"Tube Depth": size(40, 30, 60), u"Tube Length": size(100, 60, 200),
             u"Tube Wall": size(3, 2, 6)}
    plane = lambda name, axis, start, way, by: {"name": name, "axis": axis, "from": start, "direction": way, "distance": by}
    around = lambda x0, x1, y0, y1: [{"x": x0, "y": y0}, {"x": x1, "y": y0}, {"x": x1, "y": y1}, {"x": x0, "y": y1}]
    left, right, front, back = u"Tube_Left", u"Tube_Right", u"Tube_Front", u"Tube_Back"
    family = {
        "name": TUBE, "kind": "3d", "category": category, "template": template,
        "parameters": [{"name": n, "kind": "length", "instance": False, "group": "Dimensions", "size": n, "tooltip": n}
                       for n in sorted(sizes)] + [{"name": u"Tube Finish", "kind": "material", "instance": False,
                                                   "group": "Materials and Finishes", "tooltip": u"Tube Finish"}],
        "planes": [
            {"pair": [left, right], "axis": "X", "centred_on": u"Center (Left/Right)", "size": u"Tube Width"},
            {"pair": [front, back], "axis": "Y", "centred_on": u"Center (Front/Back)", "size": u"Tube Depth"},
            plane(u"Tube_Top", "Z", u"Ref. Level", 1, u"Tube Length"),
            plane(u"Tube Inner_Left", "X", left, 1, u"Tube Wall"), plane(u"Tube Inner_Right", "X", right, -1, u"Tube Wall"),
            plane(u"Tube Inner_Front", "Y", front, 1, u"Tube Wall"), plane(u"Tube Inner_Back", "Y", back, -1, u"Tube Wall")],
        "solids": [{"name": u"Tube", "kind": "extrusion", "along": "Z", "between": [u"Ref. Level", u"Tube_Top"],
                    "profile": around(left, right, front, back),
                    "holes": [around(u"Tube Inner_Left", u"Tube Inner_Right", u"Tube Inner_Front", u"Tube Inner_Back")],
                    "subcategory": subcategory, "material": u"Tube Finish"}],
        "types": [{"name": u"Tube", "set": {}}]}
    return {"format": u"dlg-recipe/1", "id": u"trial", "version": 1, "standards": 1, "sizes": sizes, "families": [family]}


def hollow(doc, standards, family, where, when, versions, listen=None):
    """build, test and undo the tube in the empty family. Returns {"question", "answer", "worked", "undone", "report"}."""
    import poche_family_engine as engine
    styles = standards["object_styles"]["categories"][family["category"]]["subcategories"]
    recipe = tube(family["category"], family["template"], sorted(styles)[0])
    for axis, name in standards["templates"][family["template"]]["origin_planes"].items():
        rename(recipe["families"][0], {u"X": u"Center (Left/Right)", u"Y": u"Center (Front/Back)", u"Z": u"Ref. Level"}[axis], name)
    r = engine.build(doc, recipe, standards, TUBE, where, when, versions, listen, trial=True)
    made = [m for m in r["log"] if m["what"] == u"Hollow"]
    bad = [c for c in r["cases"] if c.get("faults")]
    tested = len([c for c in r["cases"] if c["numbers"]])
    if not made:
        answer = u"no answer: " + r["break"]["error"] if r["break"] else u"no answer"
    elif r["break"] or bad:
        first = r["break"]["error"] if r["break"] else bad[0]["faults"][0]
        answer = u"the inner outline makes a hole, but not everything held. %s" % first
    else:
        answer = u"the inner outline makes a hole, and the wall kept its thickness in all %d test sizes" % tested
    return {"question": HOLLOW, "answer": answer,
            "worked": bool(made and not bad and not r["break"]), "undone": r["break"]["undone"] if r["break"] else True,
            "report": r}


def rename(thing, old, new):
    """put the template's own plane name wherever the made-up recipe has the usual one."""
    if old == new:
        return
    for k, v in thing.items() if isinstance(thing, dict) else enumerate(thing):
        if isinstance(v, (dict, list)):
            rename(v, old, new)
        elif v == old:
            thing[k] = new
