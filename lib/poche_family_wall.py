# -*- coding: utf-8 -*-
"""A trial in an empty family from a wall based template: what is in it, and can a script cut an opening that follows its planes?

It lists the planes, views, walls, wall faces, parameters and the rest, switches the family to Doors and lists what that added. Then it makes planes,
cuts one opening, locks its sides in two ways, and each time moves the planes and makes the wall thicker. Every question is asked by itself, so Revit's refusal of one is its answer and the
rest is still asked. All of it happens in one transaction that is rolled back.

NOT PROVEN IN REVIT YET. Calls checked against Poché's Revit 2025 reference: FamilyItemFactory.NewOpening(host, CurveArray), Opening: SketchId BoundaryCurves
IsRectBoundary, Sketch.GetAllElements, CurveElement.GeometryCurve, Curve.Reference, HostObjectUtils.GetSideFaces, ShellLayerType,
Element.GetGeometryObjectFromReference, PlanarFace: Origin FaceNormal, Wall: Width WallType Orientation, HostObjAttributes: GetCompoundStructure SetCompoundStructure,
CompoundStructure: SetLayerWidth LayerCount, ElementType.Duplicate, Family.FamilyCategory, FamilyManager: Parameters Set CurrentType NewType.
"""
import hashlib
import io
import os
import time

from pyrevit import DB

import poche_family_report as report
import poche_family_run as run
from poche_family_engine import MM, first_line, undo
from poche_names import name_of

NAME = u"Wall opening trial"
WHAT, SWITCH = u"what is in the wall based template", u"what changes when a wall based family becomes a door"
CUT, FACE = u"whether a script can cut an opening in the wall and hold it to planes", u"whether a plane can follow a face of the wall"
HALF, TOP, THICK = 500.0, 2000.0, 300.0             # mm: half as wide, how high, and the thicker wall. In a small wall the opening is smaller
SIDES = ((u"exterior", DB.ShellLayerType.Exterior), (u"interior", DB.ShellLayerType.Interior))
GO = (30.0, 50.0, 80.0)                              # mm: how far the left, right and top planes go


def everything(doc, cls):
    return list(DB.FilteredElementCollector(doc).OfClass(cls))


def spot(p):
    return u"(%s)" % u", ".join(u"%g" % (round(v * MM, 2) + 0.0) for v in (p.X, p.Y, p.Z))


def way(v):
    return u"(%s)" % u", ".join(u"%g" % (round(n, 3) + 0.0) for n in (v.X, v.Y, v.Z))


def is_wall_based(doc):
    """an empty family with a wall of its own that isn't a door yet: the only place where the trial is offered."""
    if name_of(doc.OwnerFamily.FamilyCategory) != u"Generic Models" or not everything(doc, DB.Wall):
        return False
    return not [c for c in (DB.Extrusion, DB.Sweep, DB.Blend, DB.Revolution, DB.FamilyInstance) if everything(doc, c)]


def this_code():
    """which trial it was. It isn't part of the code that builds families, so that one's id stays as it is."""
    with io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "poche_family_wall.py"), encoding="utf-8") as f:
        return u"" + hashlib.sha256(f.read().replace(u"\r\n", u"\n").encode("utf-8")).hexdigest()[:8]


def ask_revit(doc, folder, how, where=u"revit"):
    """run the trial and save its report. Gives the same as poche_family_run.run."""
    when = u"" + time.strftime("%Y-%m-%d %H:%M")
    versions = dict(run.about_run(doc, how, None), trial=this_code())
    say = run.Progress(folder, u"%s in progress %s.txt" % (NAME, time.strftime("%Y-%m-%d %H%M%S")))
    say(u"%s, %s, code %s" % (NAME, how, versions["trial"]))
    rows, undone = trial(doc, say)
    r = report.make_report(where, NAME, when, versions, recipe={"id": u"trial", "version": 1, "fingerprint": None, "family": NAME})
    r.update(learned=rows, undone=undone, utc=u"" + time.strftime("%Y-%m-%d %H:%M", time.gmtime()))
    out = {"report": r, "text": None, "file": None, "catalog": None, "problems": [] if undone else [u"The trial could not be undone. Close this family without saving."]}
    try:
        out["text"] = report.save(r, folder, u"%s %s %s" % (NAME, where, when.replace(":", "")))
        out["file"] = out["text"][:-4] + u".json"
        say.done()
    except Exception as ex:
        out["problems"].append(u"The report could not be saved in %s (%s)." % (folder, ex))
    return out


def page(done):
    """the html after the trial: what to do now, and every answer in one closed section."""
    import poche_family_page as pages
    rows = done["report"]["learned"]
    hoped = [q for q in rows if q["expected"] is not None]
    good = [q for q in hoped if q["answer"] == q["expected"]]
    lines = [u"%s: %s%s" % (q["asked"], q["answer"], u"" if q["expected"] is None or q in good else u" (hoped for: %s)" % q["expected"]) for q in rows]
    steps = [u"Send the report's .json file to Claude. The window in front opens its folder.", u"Close this family without saving. The trial left nothing in it."]
    return u'<div class="dt-page">%s</div>' % u"".join([
        pages.ui.header(u"Families", NAME, u"Revit answered. A no is an answer too."),
        pages.ui.stats([(u"%d of %d" % (len(good), len(hoped)), u"Answers as we hoped", None)]),
        pages.card(u"Look at this", u"".join(pages.row(u"&bull;", pages.ui.esc(p)) for p in done["problems"])) if done["problems"] else u"",
        pages.card(u"What to do now", u"".join(pages.row(u"%d." % (i + 1), pages.ui.esc(s)) for i, s in enumerate(steps))),
        u'<div class="dt-label">Details &middot; click the line to open it</div><div class="dt-rows">%s</div>' % pages.fold(0, u"What Revit answered", lines)])


class Asking(object):
    """the rows of the trial. Used with "with", a refusal becomes the answer and the next question is still asked."""
    def __init__(self, say):
        self.rows, self.say, self.now = [], say, None

    def told(self, settles, asked, answer, expected=None):
        self.say(u"%s: %s" % (asked, answer))
        self.rows.append({"settles": settles, "asked": asked, "expected": expected, "answer": answer})

    def __call__(self, settles, asked):
        self.now = settles, asked
        return self

    def __enter__(self):
        return self

    def __exit__(self, kind, ex, trace):
        if ex is not None:
            self.told(self.now[0], self.now[1], first_line(ex), u"no error")
        return True


def trial(doc, say):
    """(rows, undone). rows are like those of poche_family_settle.ask."""
    ask, undone, whole = Asking(say), True, DB.Transaction(doc, "Poche: opening in a wall")
    try:
        whole.Start()
        with ask(WHAT, u"a type to read the sizes in"):
            if doc.FamilyManager.CurrentType is None:
                doc.FamilyManager.NewType("Poche Test")
        with ask(WHAT, u"the list"):
            contents(doc, ask, WHAT, u"")
        before = parameters(doc, ask)
        with ask(SWITCH, u"switching it to Doors"):
            doc.OwnerFamily.FamilyCategory = DB.Category.GetCategory(doc, DB.BuiltInCategory.OST_Doors)
            doc.Regenerate()
            ask.told(SWITCH, u"switched to Doors, its category is", name_of(doc.OwnerFamily.FamilyCategory), u"Doors")
            contents(doc, ask, SWITCH, u"as a door, ")
            after = parameters(doc, ask)
            for name in sorted(set(after) - set(before)):
                ask.told(SWITCH, u"a new parameter, " + name, after[name])
            ask.told(SWITCH, u"parameters that went away", u", ".join(sorted(set(before) - set(after))) or u"none", u"none")
            for name in (u"Width", u"Height", u"Sill Height", u"Default Sill Height", u"Wall Closure"):
                ask.told(SWITCH, u"as a door, does it have " + name, u"yes, %s" % after[name] if name in after else u"no")
            zero(doc, ask, sorted(set(after) - set(before)))
        cut(doc, ask)
    except Exception as ex:
        ask.told(CUT, u"the rest of the trial", first_line(ex), u"no error")
    finally:
        if whole.GetStatus() == DB.TransactionStatus.Started:
            undone = undo(whole)
    return ask.rows, undone


def contents(doc, ask, settles, when):
    for p in sorted(everything(doc, DB.ReferencePlane), key=name_of):
        with ask(settles, u"%splane %s" % (when, name_of(p))):
            has = [p.get_Parameter(k) for k in (DB.BuiltInParameter.ELEM_REFERENCE_NAME, DB.BuiltInParameter.DATUM_PLANE_DEFINES_ORIGIN, DB.BuiltInParameter.DATUM_PLANE_DEFINES_WALL_CLOSURE)]
            ask.told(settles, u"%splane %s" % (when, name_of(p)), u"at %s, faces %s, Is Reference %s, defines origin %s, wall closure %s, pinned %s" % (
                (spot(p.GetPlane().Origin), way(p.Normal)) + tuple(u"unknown" if h is None else h.AsInteger() for h in has) + (p.Pinned,)))
    for l in everything(doc, DB.Level):
        ask.told(settles, u"%slevel %s" % (when, name_of(l)), u"at %g" % round(l.Elevation * MM, 2))
    for wall in everything(doc, DB.Wall):
        with ask(settles, u"%sthe wall" % when):
            box = wall.get_BoundingBox(None)
            ask.told(settles, u"%sthe wall" % when, u"type %s, %g thick, faces %s, from %s to %s" % (
                name_of(wall.WallType), round(wall.Width * MM, 2), way(wall.Orientation), spot(box.Min), spot(box.Max)))
        for word, face in faces(doc, wall, ask, settles, when):
            ask.told(settles, u"%sthe wall's %s face" % (when, word), u"at %s, faces %s" % (spot(face.Origin), way(face.FaceNormal)))
    with ask(settles, u"%swhat it can be placed on" % when):
        host = doc.OwnerFamily.get_Parameter(DB.BuiltInParameter.FAMILY_HOSTING_BEHAVIOR)
        ask.told(settles, u"%swhat it can be placed on" % when, u"%s, host %s" % (doc.OwnerFamily.FamilyPlacementType, u"unknown" if host is None else host.AsValueString() or host.AsInteger()))
    there = everything(doc, DB.Opening)
    ask.told(settles, u"%sopenings that are there already" % when, u"%d" % len(there))
    for o in there:
        with ask(settles, u"%san opening that is there already" % when):
            ask.told(settles, u"%san opening that is there already" % when, words_for(spread(o)))
    if when:
        return
    for v in sorted(everything(doc, DB.View), key=name_of):
        if not v.IsTemplate:
            with ask(settles, u"view %s" % name_of(v)):
                ask.told(settles, u"view %s" % name_of(v), u"%s, looks from %s" % (v.ViewType, way(v.ViewDirection)))
    for note in everything(doc, DB.TextNote):
        with ask(settles, u"a text in it"):
            y, text = note.Coord.Y * MM, u" ".join(note.Text.split())
            near = sorted((abs(face_at(everything(doc, DB.Wall)[0], side) - y), word) for word, side in SIDES)[0][1]
            ask.told(settles, u"the text %s" % text, u"at %s, nearest to the wall's %s face" % (spot(note.Coord), near))
    with ask(settles, u"dimensions"):
        ask.told(settles, u"dimensions", u", ".join(u"%s" % d.ValueString for d in everything(doc, DB.Dimension)) or u"none")
    with ask(settles, u"everything else in it"):
        count = {}
        for e in DB.FilteredElementCollector(doc).WhereElementIsNotElementType():
            if e.Category is not None and not isinstance(e, (DB.View, DB.ReferencePlane, DB.Level)):
                key = u"%s %s" % (name_of(e.Category), name_of(e))
                count[key] = count.get(key, 0) + 1
        ask.told(settles, u"everything else in it", u", ".join(u"%s x%d" % (k.strip(), count[k]) for k in sorted(count)) or u"nothing")


def faces(doc, wall, ask, settles, when):
    out = []
    for word, side in SIDES:
        with ask(settles, u"%sthe wall's %s face" % (when, word)):
            out += [(word, wall.GetGeometryObjectFromReference(r)) for r in DB.HostObjectUtils.GetSideFaces(wall, side)]
    return out


def parameters(doc, ask):
    """{name: what it is} of the family's own parameters."""
    out = {}
    with ask(WHAT, u"the parameters"):
        fm = doc.FamilyManager
        for p in list(fm.Parameters):
            name = p.Definition.Name
            out[name] = u"not read"                  # it is there, whatever goes wrong with reading it
            with ask(WHAT, u"the parameter " + name):
                value = u"no type to read it in" if fm.CurrentType is None else u"%s" % (fm.CurrentType.AsValueString(p) or fm.CurrentType.AsString(p) or u"empty")
                out[name] = u"%s, %s, number %s%s" % (u"instance" if p.IsInstance else u"type", value, p.Id.ToString(), u", formula " + p.Formula if p.Formula else u"")
        ask.told(WHAT, u"the parameters", u", ".join(sorted(out)) or u"none")
    return out


def zero(doc, ask, names):
    """can the door's own Width and Height be left at 0?"""
    fm, change = doc.FamilyManager, DB.SubTransaction(doc)
    change.Start()
    try:
        for p in [p for p in fm.Parameters if p.Definition.Name in names and p.Definition.Name in (u"Width", u"Height")]:
            with ask(SWITCH, u"%s set to 0" % p.Definition.Name):
                fm.Set(p, 0.0)
                doc.Regenerate()
                ask.told(SWITCH, u"%s set to 0, reads" % p.Definition.Name, u"%g" % round(fm.CurrentType.AsDouble(p) * MM, 2), u"0")
    finally:
        change.RollBack()


def cut(doc, ask):
    make, wall = doc.FamilyCreate, everything(doc, DB.Wall)[0]
    level = everything(doc, DB.Level)[0]
    views = [v for v in everything(doc, DB.View) if not v.IsTemplate]
    plan = [v for v in views if v.ViewType == DB.ViewType.FloorPlan][0]
    front = sorted([v for v in views if v.ViewType == DB.ViewType.Elevation and abs(v.ViewDirection.Y) > 0.999], key=lambda v: v.ViewDirection.Y)[0]
    at = lambda x, y, z: DB.XYZ(x / MM, y / MM, z / MM)
    middle, there = middle_of(doc, wall), everything(doc, DB.Opening)
    ends_at = box_of(wall)
    opening, sides = (there[0], spread(there[0])) if there else (None, room(ends_at))
    left, right, bottom, top = sides
    if there:
        ask.told(CUT, u"the template brings its own opening, so that one is tried. It runs", words_for(sides))
    ups = [make.NewReferencePlane(at(x, -900, 0), at(x, 900, 0), DB.XYZ.BasisZ, plan) for x in (left, right)]
    planes = ups + [make.NewReferencePlane(at(-900, 0, top), at(900, 0, top), DB.XYZ.BasisY, front)]
    doc.Regenerate()
    follow(doc, ask, wall, plan)
    with ask(FACE, u"the wall made thicker, before anything is cut"):
        change = DB.SubTransaction(doc)              # asked by itself, so that a wall that can't be cut still answers it
        change.Start()
        try:
            in_a_thicker_wall(doc, ask, wall, u", before anything is cut")
        finally:
            change.RollBack()
            doc.Regenerate()
    for where, y in ((u"the middle of the wall", middle), (u"the wall's exterior face", face_at(wall, DB.ShellLayerType.Exterior))):
        if opening is None:
            with ask(CUT, u"cutting the opening, drawn in %s" % where):
                opening = tried(doc, lambda: make.NewOpening(wall, rectangle(left, right, bottom, top, y)))
                ask.told(CUT, u"cutting the opening, drawn in %s. It runs" % where, words_for(spread(opening)), words_for(sides))
    if opening is None:                              # is it any opening, or only one that reaches the floor?
        bottom = sides[2] + (top - sides[2]) / 4.0
        sides = (left, right, bottom, top)
        with ask(CUT, u"cutting it once more, lifted off the floor"):
            opening = tried(doc, lambda: make.NewOpening(wall, rectangle(left, right, bottom, top, middle)))
            ask.told(CUT, u"cutting it once more, lifted off the floor. It runs", words_for(spread(opening)), words_for(sides))
    if opening is None:
        return
    with ask(CUT, u"what Revit says of the opening"):
        ask.told(CUT, u"what Revit says of the opening", u"a rectangle: %s, cut in the wall: %s" % (opening.IsRectBoundary, opening.Host is not None and opening.Host.Id == wall.Id))
    goals = [(u"left", planes[0], 0, left), (u"right", planes[1], 0, right), (u"top", planes[2], 2, top)]
    if abs(bottom - level.Elevation * MM) < 0.1:
        goals.insert(2, (u"bottom", level, 2, bottom))
    for how, find in ((u"the lines of its sketch", lambda axis, v: sketch_line(doc, opening, axis, v)), (u"the faces it leaves in the wall", lambda axis, v: wall_face(wall, axis, v))):
        if u"faces" in how and abs(bottom - ends_at[2]) < 0.1:       # an opening down to the wall's foot leaves no face there, only the wall's own
            goals = [g for g in goals if g[0] != u"bottom"]
        change = DB.SubTransaction(doc)
        change.Start()
        try:
            hold(doc, ask, wall, opening, front, goals, planes, how, find, sides)
        finally:
            change.RollBack()
            doc.Regenerate()


def box_of(wall):
    """(from, to, foot, head) of the wall in mm, or None where Revit doesn't say."""
    try:
        box = wall.get_BoundingBox(None)
        return box.Min.X * MM, box.Max.X * MM, box.Min.Z * MM, box.Max.Z * MM
    except Exception:
        return -HALF * 4, HALF * 4, 0.0, TOP * 2


def room(ends_at):
    """(left, right, bottom, top) of an opening that fits in the wall, also after the planes have moved."""
    a, b, foot, head = ends_at
    half, middle = min(HALF, round((b - a) * 0.3)), round((a + b) / 2.0)
    return middle - half, middle + half, foot, foot + min(TOP, round((head - foot) * 0.7))


def tried(doc, work):
    """what work makes, or nothing at all of it."""
    change = DB.SubTransaction(doc)
    change.Start()
    try:
        out = work()
        doc.Regenerate()
    except Exception:
        change.RollBack()
        raise
    change.Commit()
    return out


def hold(doc, ask, wall, opening, front, goals, planes, how, find, sides):
    """lock the four sides in one way, then see what moves with the planes and with the wall."""
    by, held = u", held by " + how, []
    for word, plane, axis, v in goals:
        with ask(CUT, u"%s side%s" % (word, by)):
            ref = find(axis, v)
            if ref is None:
                ask.told(CUT, u"%s side%s" % (word, by), u"nothing there to lock", u"locked")
                continue
            held.append(tried(doc, lambda: locked(doc, front, plane.GetPlaneReference() if isinstance(plane, DB.Level) else plane.GetReference(), ref)))
            ask.told(CUT, u"%s side%s" % (word, by), u"locked" if held[-1].IsLocked else u"not locked", u"locked")
    if not held:
        return
    goal = words_for((sides[0] - GO[0], sides[1] + GO[1], sides[2], sides[3] + GO[2]))
    with ask(CUT, u"the planes moved" + by):
        for plane, (x, z) in zip(planes, ((-GO[0], 0), (GO[1], 0), (0, GO[2]))):
            DB.ElementTransformUtils.MoveElement(doc, plane.Id, DB.XYZ(x / MM, 0, z / MM))
        doc.Regenerate()
        ask.told(CUT, u"the planes moved %g left, %g right and %g up%s. The opening runs" % (GO + (by,)), words_for(spread(opening)), goal)
    with ask(CUT, u"locks still there" + by):
        ask.told(CUT, u"locks still there" + by, u"%d" % len([l for l in held if l.IsValidObject and l.IsLocked]), u"%d" % len(goals))
    with ask(FACE, u"the wall made thicker" + by):
        in_a_thicker_wall(doc, ask, wall, by)
        ask.told(CUT, u"after that, the opening%s runs" % by, words_for(spread(opening)), goal)


def in_a_thicker_wall(doc, ask, wall, by):
    """make it thicker, then say where its faces went and whether the planes on them went too."""
    thicker(doc, wall)
    ask.told(FACE, u"the wall made %g thick%s. It is" % (THICK, by), u"%g" % round(wall.Width * MM, 2), u"%g" % THICK)
    for word, side in SIDES:
        y = u"at %g" % round(face_at(wall, side) + 0.0, 2)
        ask.told(FACE, u"after that, the wall's %s face%s" % (word, by), y)
        for p in [p for p in everything(doc, DB.ReferencePlane) if name_of(p) == u"Poche " + word]:
            ask.told(FACE, u"after that, the plane held to its %s face%s" % (word, by), u"at %g" % round(p.GetPlane().Origin.Y * MM + 0.0, 2), y)


def locked(doc, view, a, b):
    lock = doc.FamilyCreate.NewAlignment(view, a, b)
    if not lock.IsLocked:
        lock.IsLocked = True
    return lock


def rectangle(left, right, bottom, top, y):
    at = [DB.XYZ(x / MM, y / MM, z / MM) for x, z in ((left, bottom), (right, bottom), (right, top), (left, top))]
    loop = DB.CurveArray()
    for a, b in zip(at, at[1:] + at[:1]):
        loop.Append(DB.Line.CreateBound(a, b))
    return loop


def face_at(wall, side):
    """where a face of the wall lies, in mm along Y."""
    return wall.GetGeometryObjectFromReference(list(DB.HostObjectUtils.GetSideFaces(wall, side))[0]).Origin.Y * MM


def middle_of(doc, wall):
    return sum(face_at(wall, side) for _, side in SIDES) / 2.0


def follow(doc, ask, wall, plan):
    """a plane on each face of the wall, locked to it."""
    for word, side in SIDES:
        with ask(FACE, u"a plane locked to the %s face" % word):
            y = face_at(wall, side) / MM

            def work():
                plane = doc.FamilyCreate.NewReferencePlane(DB.XYZ(-3, y, 0), DB.XYZ(3, y, 0), DB.XYZ.BasisZ, plan)
                plane.Name = u"Poche " + word
                doc.Regenerate()
                return locked(doc, plan, plane.GetReference(), list(DB.HostObjectUtils.GetSideFaces(wall, side))[0])
            ask.told(FACE, u"a plane locked to the %s face" % word, u"locked" if tried(doc, work).IsLocked else u"not locked", u"locked")


def ends(curve):
    a, b = curve.GetEndPoint(0), curve.GetEndPoint(1)
    return (a.X * MM, a.Y * MM, a.Z * MM), (b.X * MM, b.Y * MM, b.Z * MM)


def sketch_line(doc, opening, axis, v):
    """the reference of the side of the opening that lies at v mm on that axis."""
    for i in doc.GetElement(opening.SketchId).GetAllElements():
        e = doc.GetElement(i)
        if isinstance(e, DB.CurveElement):
            a, b = ends(e.GeometryCurve)
            if abs(a[axis] - v) < 0.1 and abs(b[axis] - v) < 0.1:
                return e.GeometryCurve.Reference
    return None


def wall_face(wall, axis, v):
    """the reference of the face that the opening left in the wall."""
    options = DB.Options()
    options.ComputeReferences = True
    for solid in [g for g in wall.get_Geometry(options) if isinstance(g, DB.Solid)]:
        for face in [f for f in solid.Faces if isinstance(f, DB.PlanarFace)]:
            n, o = face.FaceNormal, face.Origin
            if abs((n.X, n.Y, n.Z)[axis]) > 0.999 and abs((o.X, o.Y, o.Z)[axis] * MM - v) < 0.1:
                return face.Reference
    return None


def spread(opening):
    """(left, right, bottom, top) of the opening in mm."""
    points = [p for c in opening.BoundaryCurves for p in ends(c)]
    x, z = [p[0] for p in points], [p[2] for p in points]
    return min(x), max(x), min(z), max(z)


def words_for(sides):
    return u"from %g to %g and up from %g to %g" % tuple(round(v, 1) + 0.0 for v in sides)


def thicker(doc, wall):
    """the wall gets a copy of its type with one thicker layer, as a wall in a project can be thicker than the template's."""
    other = wall.WallType.Duplicate("Poche Test")
    layers = other.GetCompoundStructure()
    layers.SetLayerWidth(0, (THICK - wall.Width * MM) / MM + layers.GetLayerWidth(0))
    other.SetCompoundStructure(layers)
    wall.WallType = other
    doc.Regenerate()
