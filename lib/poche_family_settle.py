# -*- coding: utf-8 -*-
"""Small questions that only Revit can answer. Asked before a build, in the empty family, answered in its report.

ask() tries a few formulas. hollow() builds a small tube with the family engine, tests it and undoes it.
circles() draws a round part with a round hole, locks the hole's centre to a plane and moves the plane.
flat_part() places a loaded detail item in two views of a 3D family, locks it to planes, moves them and changes its type.
Everything is rolled back, so the family stays as it was. Only two_to_look_at() leaves something, for a person to look at. A question that fails is an answer too.

Calls checked against Poché's Revit 2025 reference: FamilyManager: AddParameter SetFormula NewType CurrentType,
FamilyType: AsInteger, Transaction, SubTransaction, Arc.Create Center, FamilyItemFactory: NewExtrusion NewAlignment
NewReferencePlane, Extrusion.Sketch, Sketch.GetAllElements, CurveElement: GeometryCurve CenterPointReference,
BuiltInParameter.ARC_CENTER_MARK, CylindricalFace.Origin, ElementTransformUtils.MoveElement, ItemFactoryBase.NewFamilyInstance
in a view, FamilyInstance: GetReferences Symbol Location GetTransform get_BoundingBox, Family.FamilyPlacementType, FamilySymbol: Activate Duplicate,
Element: LookupParameter Parameters, View: ViewDirection RightDirection UpDirection, FamilyManager.CanElementParameterBeAssociated. "Draw in Foreground" of a placed
part is only in Revit's Properties, not in the reference, so it is looked for by that name.
"""
import math

from pyrevit import DB

from poche_family_engine import LEVELS, switch_levels, undo
from poche_names import name_of

STEP = u"which way roundup( ) and rounddown( ) go when the value lands exactly on a step"
SKIP = u"whether if( ) skips an unused answer that can't be worked out"
QUESTIONS = (                                        # (what it settles, first size, second size, formula, expected)
    (STEP, 600.0, 300.0, u"roundup(Poche Test A / Poche Test B)", 2),
    (STEP, 600.0, 300.0, u"rounddown(Poche Test A / Poche Test B)", 2),
    (STEP, 840.0, 60.0, u"roundup(Poche Test A / Poche Test B)", 14),
    (STEP, 840.0, 60.0, u"rounddown(Poche Test A / Poche Test B)", 14),
    (SKIP, 600.0, 0.0, u"if(Poche Test B > 0 mm, roundup(Poche Test A / Poche Test B), 5)", 5),
)


def ask(doc, say):
    """([{"settles", "asked", "expected", "answer"}], undone). The answer is a number, or Revit's own words."""
    out, undone = [], True
    whole = DB.Transaction(doc, "Poche: test questions")
    try:
        whole.Start()
        for settles, a, b, formula, expected in QUESTIONS:
            asked = u"%s with A = %g mm, B = %g mm" % (formula.replace(u"Poche Test ", u""), a, b)
            say(u"question: " + asked)
            out.append({"settles": settles, "asked": asked, "expected": expected, "answer": one(doc, a, b, formula)})
    except Exception as ex:
        out.append({"settles": u"the test questions", "asked": u"all of them", "expected": None, "answer": first_line(ex)})
    finally:
        if whole.GetStatus() == DB.TransactionStatus.Started:
            undone = undo(whole)
    return out, undone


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


# ------------------------------------------------------------------ can a round hole follow a plane?
MM = 304.8
ROUND = u"whether a script can draw a round hole and lock its centre to a plane"
OUTER, HOLE, LONG, AT, BY = 40.0, 8.0, 20.0, 15.0, 5.0             # mm: two radii, the length, where the hole is, how far it goes


def circles(doc, say):
    """the same as ask(). Two ways to draw a circle, each tried by itself and undone."""
    out, undone = [], True
    whole = DB.Transaction(doc, "Poche: round hole")
    try:
        whole.Start()
        for way, parts in ((u"one full circle", 1), (u"two half circles", 2)):
            trial = DB.SubTransaction(doc)
            trial.Start()
            try:
                round_hole(doc, way, parts, out, say)
            except Exception as ex:
                out.append({"settles": ROUND, "asked": u"the rest, with " + way, "expected": u"no error", "answer": first_line(ex)})
            finally:
                trial.RollBack()
    except Exception as ex:
        out.append({"settles": ROUND, "asked": u"all of it", "expected": u"no error", "answer": first_line(ex)})
    finally:
        if whole.GetStatus() == DB.TransactionStatus.Started:
            undone = undo(whole)
    return out, undone


def round_hole(doc, way, parts, out, say):
    def told(asked, expected, answer):
        say(u"round hole, %s: %s: %s" % (way, asked, answer))
        out.append({"settles": ROUND, "asked": u"%s, drawn as %s" % (asked, way), "expected": expected, "answer": answer})
    say(u"round hole, " + way)
    make = doc.FamilyCreate
    view = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.View)
            if v.ViewType == DB.ViewType.FloorPlan and not v.IsTemplate][0]
    plane = make.NewReferencePlane(DB.XYZ(AT / MM, -100 / MM, 0), DB.XYZ(AT / MM, 100 / MM, 0), DB.XYZ.BasisZ, view)
    loops = DB.CurveArrArray()
    for radius, x in ((OUTER, 0.0), (HOLE, AT)):
        loop, turn = DB.CurveArray(), 2 * math.pi / parts
        for i in range(parts):
            loop.Append(DB.Arc.Create(DB.XYZ(x / MM, 0, 0), radius / MM, i * turn, (i + 1) * turn, DB.XYZ.BasisX, DB.XYZ.BasisY))
        loops.Append(loop)
    sketch = DB.SketchPlane.Create(doc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ.Zero))
    solid = make.NewExtrusion(True, loops, sketch, LONG / MM)
    doc.Regenerate()
    volume, before = measure(solid)
    want = math.pi * (OUTER ** 2 - HOLE ** 2) * LONG
    told(u"a round part with a round hole", u"a hole",
         u"a hole" if abs(volume - want) < 0.005 * want else u"no hole: its volume is %.0f mm3, not %.0f" % (volume, want))

    arcs = [doc.GetElement(i) for i in solid.Sketch.GetAllElements()]
    arcs = [a for a in arcs if isinstance(a, DB.CurveElement) and isinstance(a.GeometryCurve, DB.Arc)
            and abs(a.GeometryCurve.Center.X * MM - AT) < 0.01]
    centres, answer = [a.CenterPointReference for a in arcs], u"yes"
    if not arcs or None in centres:
        for a in arcs:
            a.get_Parameter(DB.BuiltInParameter.ARC_CENTER_MARK).Set(1)
        doc.Regenerate()
        centres = [a.CenterPointReference for a in arcs]
        answer = u"only with Center Mark Visible on" if arcs and None not in centres else u"no"
    told(u"does the hole's centre have a reference", u"yes", u"%s (%d arcs in the sketch)" % (answer, len(arcs)) if answer == u"no" else answer)
    if answer == u"no":
        return

    refused, locked = [], 0
    for c in centres:
        try:
            say(u"round hole, %s: locking the centre" % way)
            lock = make.NewAlignment(view, plane.GetReference(), c)
            if not lock.IsLocked:
                lock.IsLocked = True
            locked += 1
        except Exception as ex:
            refused.append(first_line(ex))
    told(u"locks on the hole's centre", len(centres), u"%d. %s" % (locked, refused[0]) if refused else locked)
    if not locked:
        return
    doc.Regenerate()
    say(u"round hole, %s: moving the plane" % way)
    DB.ElementTransformUtils.MoveElement(doc, plane.Id, DB.XYZ(BY / MM, 0, 0))
    doc.Regenerate()
    after = measure(solid)[1]
    told(u"the plane moved %g mm. The outside and the hole moved" % BY, u"0 and %g mm" % BY,
         u"%g and %g mm" % (round(min(after) - min(before), 2) + 0.0, round(max(after) - max(before), 2) + 0.0))


def measure(solid):
    """(volume in mm3, where on X the centre of each round face is, in mm)."""
    volume, centres = 0.0, []
    for body in solid.get_Geometry(DB.Options()):
        if isinstance(body, DB.Solid) and body.Volume > 0:
            volume += body.Volume * MM ** 3
            centres += [f.Origin.X * MM for f in body.Faces if isinstance(f, DB.CylindricalFace)]
    return volume, centres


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


def hollow(doc, standards, family, where, when, versions, listen=None, say=None):
    """build, test and undo the tube in the empty family. Returns {"question", "answer", "worked", "undone", "report"}."""
    import poche_family_engine as engine
    styles = standards["object_styles"]["categories"][family["category"]]["subcategories"]
    recipe = tube(family["category"], family["template"], sorted(styles)[0])
    for axis, name in standards["templates"][family["template"]]["origin_planes"].items():
        rename(recipe["families"][0], {u"X": u"Center (Left/Right)", u"Y": u"Center (Front/Back)", u"Z": u"Ref. Level"}[axis], name)
    r = engine.build(doc, recipe, standards, TUBE, where, when, versions, listen, trial=True,
                     say=say and (lambda text: say(u"hollow tube, " + text)))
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


# ------------------------------------------------------------------ does a 2D family hold inside a 3D one?
DETAIL = u"Detail Items"
FLAT = u"whether a script can place a 2D family in a view of a 3D family and lock it to planes there"
FLAT_TRIAL = u"Poche 2D Trial"
SPOT, GO = (60.0, 40.0), (7.0, 5.0)                  # mm along the view's right and up: where the part goes, how far its planes move
FRONT = u"Draw in Foreground"


def everything(doc, cls):
    return list(DB.FilteredElementCollector(doc).OfClass(cls))


def flat_symbols(doc):
    """one type of each loaded detail item that is placed with one click, for the trial below. Empty in a 2D family."""
    if not side_view(doc):
        return []
    out = {}
    for s in sorted(everything(doc, DB.FamilySymbol), key=name_of):
        if s.Category is not None and name_of(s.Category) == DETAIL and s.Family.FamilyPlacementType == DB.FamilyPlacementType.ViewBased:
            out.setdefault(name_of(s.Family), s)
    return [out[k] for k in sorted(out)]


def side_view(doc):
    """the view from the left, or the one from the right."""
    sides = [v for v in everything(doc, DB.View) if v.ViewType == DB.ViewType.Elevation and not v.IsTemplate and abs(v.ViewDirection.X) > 0.999]
    return sorted(sides, key=lambda v: v.ViewDirection.X)[0] if sides else None


def flat_part(doc, symbol, say):
    """the same as ask(). The part goes in the side view, then in the plan. Each is tried by itself and undone."""
    out, undone = [], True
    plan = [v for v in everything(doc, DB.View) if v.ViewType == DB.ViewType.FloorPlan and not v.IsTemplate]
    whole = DB.Transaction(doc, "Poche: a 2D part in a 3D family")
    try:
        whole.Start()
        for view in [side_view(doc)] + plan[:1]:
            trial = DB.SubTransaction(doc)
            trial.Start()

            def told(asked, expected, answer):
                say(u"2D part, %s: %s: %s" % (name_of(view), asked, answer))
                out.append({"settles": FLAT, "asked": u"In the view %s, %s" % (name_of(view), asked), "expected": expected, "answer": answer})
            try:
                in_view(doc, symbol, view, told)
            except Exception as ex:
                told(u"the rest", u"no error", first_line(ex))
            finally:
                trial.RollBack()
    except Exception as ex:
        out.append({"settles": FLAT, "asked": u"all of it", "expected": u"no error", "answer": first_line(ex)})
    finally:
        if whole.GetStatus() == DB.TransactionStatus.Started:
            undone = undo(whole)
    return out, undone


def in_view(doc, symbol, view, told):
    make, out, right, up = doc.FamilyCreate, view.ViewDirection, view.RightDirection, view.UpDirection
    spot = right.Multiply(SPOT[0] / MM).Add(up.Multiply(SPOT[1] / MM))
    planes = [make.NewReferencePlane(spot.Subtract(along.Multiply(2)), spot.Add(along.Multiply(2)), out, view) for along in (up, right)]
    if not symbol.IsActive:
        symbol.Activate()
    doc.Regenerate()
    try:
        part = make.NewFamilyInstance(spot, symbol, view)
        doc.Regenerate()
    except Exception as ex:
        told(u"placing it", u"placed", first_line(ex))
        return
    told(u"placing it", u"placed", u"placed")
    at = lambda: part.Location.Point.Subtract(spot)
    seen = lambda p: u"%g and %g mm" % (round(p.DotProduct(right) * MM, 2) + 0.0, round(p.DotProduct(up) * MM, 2) + 0.0)
    with asking(told, u"reading where it is"):
        ways = part.GetTransform()
        told(u"its own X and Y run along", u"%s and %s" % (way(right), way(up)), u"%s and %s" % (way(ways.BasisX), way(ways.BasisY)))
        told(u"how far it is from where it was asked, right and up", u"0 and 0 mm", seen(at()))

    locks = []
    for word, plane in zip((u"CenterLeftRight", u"CenterFrontBack"), planes):
        with asking(told, u"a lock on " + word):
            refs = list(part.GetReferences(getattr(DB.FamilyInstanceReferenceType, word)))
            told(u"references called " + word, 1, len(refs))
            lock = make.NewAlignment(view, plane.GetReference(), refs[0])
            if not lock.IsLocked:
                lock.IsLocked = True
            locks.append(lock)
            told(u"a lock on " + word, u"locked", u"locked" if lock.IsLocked else u"not locked")
    with asking(told, u"moving both planes"):
        doc.Regenerate()
        if locks:
            told(u"both planes moved %g and %g mm. It moved" % GO, u"%g and %g mm" % GO, moved(doc, planes, (right, up), 1, at, seen))

    # another type of the same family, as a bolt of another size would be
    with asking(told, u"changing its type"):
        before = part.Symbol
        others = [doc.GetElement(i) for i in before.Family.GetFamilySymbolIds()]
        others = [s for s in others if name_of(s) != name_of(before)]
        other = others[0] if others else before.Duplicate("Poche Test")
        if not other.IsActive:
            other.Activate()
        part.Symbol = other
        doc.Regenerate()
        told(u"changed to %s, its type is" % (u"another type" if others else u"a copy of its type"), name_of(other), name_of(part.Symbol))
        told(u"locks still there after that", len(locks), len([l for l in locks if l.IsValidObject and l.IsLocked]))
        if locks:
            told(u"both planes moved back after that. It moved", u"%g and %g mm" % (-GO[0], -GO[1]), moved(doc, planes, (right, up), -1, at, seen))
    settings(doc, part, told)


class asking(object):
    """one question of the trial. If Revit refuses, its own words are the answer, and the next question is still asked."""
    def __init__(self, told, what):
        self.told, self.what = told, what

    def __enter__(self):
        return self

    def __exit__(self, kind, ex, trace):
        if ex is not None:
            self.told(self.what, u"no error", first_line(ex))
        return True


def way(v):
    """a direction of the family, such as -Y."""
    for sign in (1, -1):
        for axis, n in ((u"X", v.X), (u"Y", v.Y), (u"Z", v.Z)):
            if abs(n - sign) < 0.001:
                return (u"" if sign > 0 else u"-") + axis
    return u"(%.3f, %.3f, %.3f)" % (v.X, v.Y, v.Z)


THICK, OUTSIDE, LEAST = 40.0, 10.0, 60.0             # mm: the box from left to right, how far in front of it the lower part lies, the least room for a part


def two_to_look_at(doc, symbol, say, listen=None):
    """leave a box with two of the parts in the family: the upper one inside the box and drawn in front, the lower one just outside
    its left face. Only a project shows whether a 2D part inside a solid is hidden. Gives (rows, kept). kept = "yes", "another depth" when they
    aren't where that needs them, or None. listen: see poche_family_engine.build."""
    out, kept, view, heard = [], None, side_view(doc), []

    def told(asked, expected, answer):
        say(u"to look at: %s: %s" % (asked, answer))
        out.append({"settles": FLAT, "asked": u"To look at, " + asked, "expected": expected, "answer": answer})
    change = DB.Transaction(doc, "Poche: a box with two 2D parts")
    try:
        change.Start()
        if listen:
            listen(change, heard, dict)
        make, front, right, up = doc.FamilyCreate, view.ViewDirection, view.RightDirection, view.UpDirection
        if not symbol.IsActive:
            symbol.Activate()
            doc.Regenerate()
        first = make.NewFamilyInstance(DB.XYZ.Zero, symbol, view)
        doc.Regenerate()
        wide, high = room(first, view, right, up)
        spots = [up.Multiply(1.5 * high / MM), up.Multiply(0.5 * high / MM).Add(front.Multiply((THICK / 2 + OUTSIDE) / MM))]
        DB.ElementTransformUtils.MoveElement(doc, first.Id, spots[0])
        parts = [first, make.NewFamilyInstance(spots[1], symbol, view)]
        doc.Regenerate()
        depth = lambda part: round(part.Location.Point.DotProduct(front) * MM, 2) + 0.0
        wants = (0.0, THICK / 2 + OUTSIDE)
        for part, want, which in zip(parts, wants, (u"upper", u"lower")):
            told(u"the %s one, placed %g mm in front of the family's centre, is at" % (which, want), u"%g mm" % want, u"%g mm" % depth(part))
            if abs(depth(part) - want) > 0.01:       # placing it ignored the depth, so it is moved
                try:
                    DB.ElementTransformUtils.MoveElement(doc, part.Id, front.Multiply((want - depth(part)) / MM))
                    doc.Regenerate()
                    told(u"the %s one, moved to that depth, is at" % which, u"%g mm" % want, u"%g mm" % depth(part))
                except Exception as ex:
                    told(u"moving the %s one to that depth" % which, u"no error", first_line(ex))
        box(doc, wide, 2 * high)
        for part, on in zip(parts, (1, 0)):
            p = part.LookupParameter(FRONT)
            if p is not None:
                told(u"%s of the %s one, set to %d, reads" % (FRONT, u"upper" if on else u"lower", on), u"%d" % on, switched(doc, p, [on]))
        locks = []
        for word, along in zip((u"CenterLeftRight", u"CenterFrontBack"), (up, right)):
            try:
                plane = make.NewReferencePlane(spots[0].Subtract(along.Multiply(2)), spots[0].Add(along.Multiply(2)), front, view)
                doc.Regenerate()
                lock = make.NewAlignment(view, plane.GetReference(), list(parts[0].GetReferences(getattr(DB.FamilyInstanceReferenceType, word)))[0])
                if not lock.IsLocked:
                    lock.IsLocked = True
                locks.append(lock)
            except Exception as ex:
                told(u"a lock on " + word, u"locked", first_line(ex))
        if change.Commit() == DB.TransactionStatus.Committed:
            kept = u"another depth"                  # until both are read back where they belong
            if not [p for p, want in zip(parts, wants) if abs(depth(p) - want) > 0.01]:
                kept = u"yes"
            told(u"locks still there after Revit kept it", 2, len([l for l in locks if l.IsValidObject and l.IsLocked]))
        else:
            told(u"did Revit keep it", u"yes", u"no")
    except Exception as ex:
        told(u"the box with two parts" if kept is None else u"reading it back", u"no error", first_line(ex))
    finally:
        if change.GetStatus() == DB.TransactionStatus.Started:
            undo(change)
    for m in heard:
        told(u"Revit said", u"nothing", m["text"])
    return out, kept


def room(part, view, right, up):
    """(wide, high) in mm that a part needs around its own point, twice its size."""
    around = part.get_BoundingBox(view)
    if around is None:
        return 2 * LEAST, 2 * LEAST
    far = lambda along: max(abs(p.Subtract(part.Location.Point).DotProduct(along)) for p in (around.Min, around.Max)) * MM
    return max(LEAST, 4 * far(right)), max(LEAST, 4 * far(up))


def box(doc, wide, high):
    x, y = THICK / 2 / MM, wide / 2 / MM
    corners = [DB.XYZ(-x, -y, 0), DB.XYZ(x, -y, 0), DB.XYZ(x, y, 0), DB.XYZ(-x, y, 0)]
    loop, loops = DB.CurveArray(), DB.CurveArrArray()
    for i in range(4):
        loop.Append(DB.Line.CreateBound(corners[i], corners[(i + 1) % 4]))
    loops.Append(loop)
    doc.FamilyCreate.NewExtrusion(True, loops, DB.SketchPlane.Create(doc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ.Zero)), high / MM)
    doc.Regenerate()


def moved(doc, planes, ways, sign, at, seen):
    start = at()
    for plane, way, by in zip(planes, ways, GO):
        DB.ElementTransformUtils.MoveElement(doc, plane.Id, way.Multiply(sign * by / MM))
    doc.Regenerate()
    return seen(at().Subtract(start))


def settings(doc, part, told):
    """can a script draw the part in front of the solids, show it at Fine only, and tie its Visible setting to a parameter?"""
    with asking(told, FRONT):
        front = part.LookupParameter(FRONT)
        if front is None:
            names = sorted(p.Definition.Name for p in part.Parameters if p.StorageType == DB.StorageType.Integer)
            told(FRONT, u"a setting", u"it has no setting with that name. It has: " + (u", ".join(names) or u"none"))
        else:
            now = front.AsInteger()
            told(u"%s (Revit's number for it is %s) to begin with" % (FRONT, front.Id.ToString()), 1, now)       # the number is for the engine
            told(u"%s, turned to %d and back to 1, reads" % (FRONT, 1 - now), u"%d, then 1" % (1 - now), switched(doc, front, [1 - now, 1]))
    with asking(told, u"its detail levels"):
        levels = part.get_Parameter(DB.BuiltInParameter.GEOM_VISIBILITY_PARAM)
        if levels is None:
            told(u"its detail levels", u"a setting", u"it has none")
        else:
            now, every = levels.AsInteger(), sum(LEVELS.values())
            told(u"its detail levels to begin with (Revit's number is %d)" % now, u"all three on", u"all three on" if now & every == every else now)
            for number, reads in switch_levels(doc, levels, LEVELS[u"fine"]):
                told(u"its detail levels, set to %d for Fine only, read" % number, number, reads)
    with asking(told, u"can its Visible setting follow a parameter"):
        shown = part.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM)
        told(u"can its Visible setting follow a parameter", u"yes", u"it has none" if shown is None else
             u"yes" if doc.FamilyManager.CanElementParameterBeAssociated(shown) else u"no")


def switched(doc, p, values):
    """what a setting reads after each value, or Revit's own words."""
    out = []
    try:
        for v in values:
            p.Set(v)
            doc.Regenerate()
            out.append(u"%d" % p.AsInteger())
    except Exception as ex:
        out.append(first_line(ex))
    return u", then ".join(out)
