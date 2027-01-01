# -*- coding: utf-8 -*-
"""Puts a loaded detail item with a pivot door's elevation lines in the open door: places it, locks it, links it and tests it.

The item shows how a pair of pivot leaves opens, the pivot axes, and the steel behind the face. A person has loaded it. It is known by the words
"Elevation Lines" in its name, and the door by the names of its planes (PLANES) and sizes (LINKS). Nothing is guessed: what isn't there is named.

Revit hides a detail item that lies inside a door behind the door's own solids. Autodesk says so in its article on nested detail families that don't show
in elevation. So the item gets a plane of its own, a little in front of the leaves' face, and stays that far in front of it when the door moves.

It is locked to the first leaf's hinge edge and to the bottom of the leaves. Sizes that the door has are linked. Sizes that only the door's nested
frames have can't be linked from the door, so the item takes over their value once, and the page lists them.

One transaction. A way of placing counts only when the item lies right, takes its links and both locks, and follows every test. In each test the ends of its
lines are compared with the door's own planes. If nothing works, all of it is undone. It never loads, saves or closes anything.

Built on poche_family_swing, which did the same with a plan swing in Revit. NOT PROVEN IN REVIT YET: whether a person sees the lines in a project's elevation, and
whether Revit gives the lines of a placed detail item to a script. Calls beyond those of poche_family_swing, checked against Poch\u00e9's Revit 2025 reference:
ItemFactoryBase: NewReferencePlane NewDimension, FamilyManager: AddParameter SetDescription get_Parameter Types, Definition.GetGroupTypeId,
Element.get_Geometry, Options.View, GeometryInstance.GetInstanceGeometry, Curve: IsBound GetEndPoint, PolyLine.GetCoordinates.
"""
import hashlib
import io
import os
import sys
import time

from pyrevit import DB

import poche_family_report as report
import poche_family_run as run
import poche_family_swing as swing
from poche_family_engine import MM, NEAR, BuildError, first_line, is_2d, own_mistake, put_down, undo, upright, ways_in, whole_text
from poche_names import name_of

NAME = u"Elevation lines"
WORDS = u"elevation lines"                           # in the item's name
OWN = u"Elevation Lines_Front"                       # the plane that it lies on
IN_FRONT = 5.0                                       # mm between that plane and the leaves' face
HINGE, MEET, MEET2, PIVOT, PIVOT2, FACE, BOTTOM, TOP, KEY = PLANES = (
    u"Leaf 1_Hinge", u"Leaf 1_Meeting", u"Leaf 2_Meeting", u"Pivot 1_Centre", u"Pivot 2_Centre", u"Leaf_Face", u"Leaf_Bottom", u"Leaf_Top", u"Key_Height")
INSET = u"Steel Inset"                               # the item's name for how far the steel lies inside the edge. A door without that size can do without the link
WIDE, WIDE2, STEEL = u"Panel_1_Width", u"Panel_2_Width", u"Show Steel Behind"
LINKS = [(u"Leaf Width", WIDE), (u"Leaf Height", u"Panel_Height"), (u"Meeting Gap", u"Meeting Gap"), (u"Pivot Offset", u"Pivot Offset"),
         (u"Key Height", u"Key Height"), (INSET, u"Backer Back Formula"), (u"Show Steel", STEEL)]
TICKS = [(u"Show Opening Lines", u"Shows in elevation how the leaves open"), (u"Show Pivot Axis", u"Shows the pivot axes in elevation")]
IN_FRAME = (u"Steel Size", u"Edge Tube Size", u"Post Clearance", u"Bottom Pocket Height", u"Top Pocket Height", u"Lock Rail Offset", u"Lock Box Clear")
STEPS = [u"finding the item, the planes and the sizes", u"placing, linking, locking and testing", u"keeping it", u"testing once more"]
# what changes in the tests: [(words, [(parameter, mm)])]. A size that the door doesn't have is left out
TESTS = [(u"door moved out", [(u"Door Offset", 50.0)]), (u"door moved in", [(u"Door Offset", -50.0)]),
         (u"leaves wider", [(WIDE, 50.0), (WIDE2, 50.0)]), (u"leaves narrower", [(WIDE, -50.0), (WIDE2, -50.0)]),
         (u"leaves taller", [(u"Panel_Height", 50.0)]), (u"leaves shorter", [(u"Panel_Height", -50.0)]), (u"gap between the leaves", [(u"Meeting Gap", 2.0)]),
         (u"gap below the leaves", [(u"Bottom Gap", 5.0)]), (u"lock higher", [(u"Key Height", 10.0)]), (u"lock lower", [(u"Key Height", -10.0)]),
         (u"pivots further in", [(u"Pivot Offset", 5.0)]), (u"thicker backer", [(u"Backer Thickness", 2.0)]),
         (u"wider, taller, lock higher, moved out", [(WIDE, 30.0), (WIDE2, 30.0), (u"Panel_Height", 40.0), (u"Key Height", 5.0), (u"Door Offset", 20.0)])]
BEHIND = u"They don't move with %s. After you change it, delete the lines in the door and run this again." % u"Door Offset"


def items(doc):
    """the types of the loaded elevation lines."""
    return sorted([s for s in swing.everything(doc, DB.FamilySymbol) if is_2d(s.Family) and WORDS in name_of(s.Family).lower()],
                  key=lambda s: (name_of(s.Family), name_of(s)))


def is_offered(doc):
    try:
        return bool(items(doc))
    except Exception:                                # only a question for the first window
        return False


def placed(doc):
    ids = [s.Id.ToString() for s in items(doc)]
    return [i for i in swing.everything(doc, DB.FamilyInstance) if i.Symbol.Id.ToString() in ids]


def at(plane):
    """where a plane stands, in mm along the way it faces."""
    o, n = plane.GetPlane().Origin, plane.Normal
    return (o.X if abs(n.X) > 0.999 else o.Y if abs(n.Y) > 0.999 else o.Z) * MM


class Door(object):
    """what the open door says about itself. plan = the elevation that looks at the leaves' face: the swing tool's word for the view it works in."""

    def __init__(self, doc):
        self.doc, self.fm = doc, doc.FamilyManager
        self.planes = dict((name_of(p), p) for p in swing.everything(doc, DB.ReferencePlane))
        self.params = dict((p.Definition.Name, p) for p in self.fm.Parameters)
        missing = [n for n in PLANES if n not in self.planes] + [n for _, n in LINKS + [(u"", WIDE2)] if n not in self.params and n != dict(LINKS)[INSET]]
        if missing:
            raise BuildError(u"This door doesn't have: %s." % u", ".join(missing))
        fronts = [v for v in swing.everything(doc, DB.ViewSection) if not v.IsTemplate and v.ViewType == DB.ViewType.Elevation and v.ViewDirection.Y < -0.999]
        if not fronts:
            raise BuildError(u"The family has no elevation that looks at the face of the leaves.")
        self.plan = fronts[0]
        self.floor = [v for v in swing.everything(doc, DB.ViewPlan) if not v.IsTemplate][0]
        if self.fm.CurrentType is None:
            raise BuildError(u"The family has no type yet. Make one in Family Types.")
        if abs(self.value(WIDE) - self.value(WIDE2)) > NEAR:
            raise BuildError(u"The leaves are %g and %g wide. The elevation lines have one width for both, so they fit only leaves of the same width." % (
                self.value(WIDE), self.value(WIDE2)))
        self.nested = self.in_frames()

    def value(self, name):
        """a size in mm, or a tick as 1 or 0."""
        p, now = self.params[name], self.fm.CurrentType
        v = now.AsInteger(p) if u"%s" % p.StorageType == u"Integer" else now.AsDouble(p)
        if v is None:
            raise BuildError(u"'%s' has no value." % name)
        return v if u"%s" % p.StorageType == u"Integer" else v * MM

    def in_frames(self):
        """{size: {mm: [parts]}} for the sizes that only nested parts have."""
        out = {}
        for part in swing.everything(self.doc, DB.FamilyInstance):
            if is_2d(part.Symbol.Family):
                continue
            for n in IN_FRAME:
                p = part.Symbol.LookupParameter(n) or part.LookupParameter(n)
                if p is not None:
                    out.setdefault(n, {}).setdefault(round(p.AsDouble() * MM, 3), []).append(name_of(part.Symbol.Family))
        return out

    def links(self):
        """[(size of the item, parameter of the door)]. A door with a size of the frame's own name is linked to that too."""
        return [(a, b) for a, b in LINKS + [(n, n) for n in IN_FRAME] + [(n, n) for n, _ in TICKS] if b in self.params]


def this_code():
    text = u""
    for n in ("poche_family_lines.py", "poche_family_swing.py"):
        with io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), n), encoding="utf-8") as f:
            text += f.read().replace(u"\r\n", u"\n")
    return u"" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def ends_of(shapes):
    """the ends of every line in what get_Geometry gives, in mm seen from the front: (left to right, up)."""
    out = []
    for g in shapes or []:
        if isinstance(g, DB.GeometryInstance):
            out += ends_of(g.GetInstanceGeometry())
        elif isinstance(g, DB.PolyLine):
            out += [(p.X * MM, p.Z * MM) for p in g.GetCoordinates()]
        elif isinstance(g, DB.Curve) and g.IsBound:
            out += [(p.X * MM, p.Z * MM) for p in (g.GetEndPoint(0), g.GetEndPoint(1))]
    return out


class Lines(swing.Work):
    """how one thing is locked, and how the work is told and kept, comes from the swing tool."""

    def __init__(self, doc, symbol, say):
        swing.Work.__init__(self, doc, symbol, swing.START, False, say)
        self.own, self.hold, self.compared, self.hidden, self.strict = None, None, None, None, True
        self.fixed, self.follows = [], []

    def start(self, k):
        self.step, self.item = k, u""
        self.say(STEPS[k])

    def tell(self, asked, answer, expected=None):
        self.say(u"%s: %s" % (asked, answer))
        self.told.append({"settles": u"placing elevation lines with a script", "asked": asked, "expected": expected, "answer": answer})

    def names(self):
        out = swing.Work.names(self)
        out.update((k, v.replace(u"the swing", u"the elevation lines")) for k, v in list(out.items()))
        for e, word in ((self.own, u"the plane '%s'" % OWN), (self.hold, u"the dimension of '%s'" % OWN)):
            if e is not None and e.IsValidObject:
                out[e.Id.ToString()] = word
        return out

    # ---------------------------------------------------------- find
    def find(self):
        self.leaf = d = Door(self.doc)
        if placed(self.doc):
            raise BuildError(u"The elevation lines are in this door already.")
        if OWN in d.planes:
            raise BuildError(u"There is a plane '%s' already. Delete it first." % OWN)
        self.tell(u"the elevation that it goes in", name_of(d.plan))
        for name, words in TICKS:
            if name not in d.params:
                d.params[name] = d.fm.AddParameter(name, d.params[STEEL].Definition.GetGroupTypeId(), DB.SpecTypeId.Boolean.YesNo, True)
                d.fm.SetDescription(d.params[name], words)
                self.tell(u"new tick", name)
        now = d.fm.CurrentType
        for t in list(d.fm.Types):                   # a new tick starts off. All three go on, or there is nothing to see
            d.fm.CurrentType = t
            for name in [n for n, _ in TICKS] + [STEEL]:
                d.fm.Set(d.params[name], 1)
        d.fm.CurrentType = now
        self.doc.Regenerate()
        self.follows = [u"%s: %s" % (a, b) for a, b in d.links()]
        for a, b in d.links():
            self.tell(u"%s is linked to" % a, u"%s, now %g" % (b, round(d.value(b), 2)))

    # ---------------------------------------------------------- place, link, lock, test
    def place(self):
        d, tried = self.leaf, []
        if not self.symbol.IsActive:
            self.symbol.Activate()
            self.doc.Regenerate()
        # a way that stays behind when the door moves in or out is taken only when there is no better one
        for self.strict, word, way in ((True, u"", 1), (True, u", the plane turned round", -1), (False, u", staying behind", 1), (False, u", turned round and staying behind", -1)):
            outer = DB.SubTransaction(self.doc)
            outer.Start()
            try:
                self.make_plane(way)
            except Exception as ex:
                outer.RollBack()
                self.own = self.hold = None
                if own_mistake(ex):
                    raise
                tried.append((u"its own plane" + word, first_line(ex)))
                continue
            spot = DB.XYZ(at(d.planes[HINGE]) / MM, at(self.own) / MM, at(d.planes[BOTTOM]) / MM)
            # the ways that lie on the plane itself first: only those can follow the door when it moves in or out
            for how, put in sorted(ways_in(self.doc, self.symbol, spot, d.plan, self.own, None), key=lambda w: not w[0].startswith(u"on the plane")):
                self.item, had = how + word, len(self.told)
                trial = DB.SubTransaction(self.doc)
                trial.Start()
                try:
                    self.part = put_down(self.doc, put)
                    upright(self.doc, self.part, d.plan)
                    if self.part.GetTransform().BasisX.X < 0:
                        raise BuildError(u"It lies mirrored there.")
                    self.move()
                    self.link()
                    self.lock()
                    self.in_front()
                    self.test()
                    trial.Commit()
                except Exception as ex:
                    trial.RollBack()
                    self.part, self.locks, self.cases, self.by_hand, self.compared = None, [], [], [], None
                    del self.told[had:]
                    if own_mistake(ex):
                        outer.RollBack()
                        raise
                    tried.append((how + word, first_line(ex)))
                    continue
                outer.Commit()
                if not self.strict:
                    self.fixed.insert(0, BEHIND)
                for t in tried:
                    self.tell(u"placed " + t[0], t[1])
                self.tell(u"placed " + how + word, u"yes")
                self.item = u""
                return
            outer.RollBack()
            self.own = self.hold = None
        self.item = u""
        raise BuildError(u"Revit took no way to place, link and lock it. %s" % u" ".join(u"%s: %s" % t for t in tried))

    def make_plane(self, way):
        """its own plane in front of the face, held there by a locked dimension."""
        d, face = self.leaf, self.leaf.planes[FACE]
        y, left, right = (at(face) - IN_FRONT) / MM, -1000 / MM * way, 1000 / MM * way
        self.own = self.doc.FamilyCreate.NewReferencePlane(DB.XYZ(left, y, 0), DB.XYZ(right, y, 0), DB.XYZ.BasisZ, d.floor)
        self.own.Name = OWN
        look = DB.BuiltInParameter.CLINE_SUBCATEGORY  # it looks as the other planes do. If not, it still works
        self.tried(lambda: self.own.get_Parameter(look).Set(face.get_Parameter(look).AsElementId()))
        self.doc.Regenerate()
        refs = DB.ReferenceArray()
        refs.Append(face.GetReference())
        refs.Append(self.own.GetReference())
        line = DB.Line.CreateBound(DB.XYZ(300 / MM, at(face) / MM, 0), DB.XYZ(300 / MM, y, 0))
        self.hold = self.doc.FamilyCreate.NewDimension(d.floor, line, refs)
        self.doc.Regenerate()
        self.hold.IsLocked = True
        if not self.hold.IsLocked:
            raise BuildError(u"The dimension to the face doesn't lock.")
        self.doc.Regenerate()

    def move(self):
        d, now = self.leaf, self.part.Location.Point
        by = DB.XYZ(at(d.planes[HINGE]) / MM - now.X, at(self.own) / MM - now.Y, at(d.planes[BOTTOM]) / MM - now.Z)
        if by.GetLength() * MM > 1e-6:
            DB.ElementTransformUtils.MoveElement(self.doc, self.part.Id, by)
            self.doc.Regenerate()

    def link(self):
        d, self.fixed = self.leaf, []
        linked = [a for a, _ in d.links()]
        for inner, host in d.links():
            setting = self.part.LookupParameter(inner)
            if setting is None:
                raise BuildError(u"The elevation lines have no size '%s'." % inner)
            if not d.fm.CanElementParameterBeAssociated(setting):
                raise BuildError(u"Revit says '%s' of the elevation lines can't be linked." % inner)
            d.fm.AssociateElementParameterToFamilyParameter(setting, d.params[host])
        for n in [n for n in IN_FRAME + (INSET,) if n not in linked]:
            setting, seen = self.part.LookupParameter(n), d.nested.get(n, {})
            if setting is None:
                continue
            now = round(setting.AsDouble() * MM, 3)
            if len(seen) == 1 and abs(list(seen)[0] - now) > NEAR:
                setting.Set(list(seen)[0] / MM)
                self.tell(n, u"was %g, now %g as in %s" % (now, list(seen)[0], list(seen.values())[0][0]))
                now = list(seen)[0]
            self.fixed.append(u"%s, %g, %s" % (n, now, u"the same as in the door's frame" if len(seen) == 1 else
                                               u"no part of the door shows this size" if not seen else
                                               u"the door's parts don't agree: %s" % u" and ".join(u"%g" % v for v in sorted(seen))))
        self.doc.Regenerate()

    def lock(self):
        kinds, planes = DB.FamilyInstanceReferenceType, self.leaf.planes
        self.locks = [self.locked(planes[HINGE], kinds.CenterLeftRight), self.locked(planes[BOTTOM], kinds.CenterFrontBack)]
        self.doc.Regenerate()

    def in_front(self):
        swing.Work.in_front(self)
        self.by_hand = [s.replace(u"the swing in the floor plan", u"the lines in the elevation") for s in self.by_hand]

    # ---------------------------------------------------------- test
    def wanted(self):
        """[(words, left to right, up)]: where ends of its lines have to be, by the door's own planes."""
        p = dict((n, at(self.leaf.planes[n])) for n in PLANES)
        mm = lambda n: self.part.LookupParameter(n).AsDouble() * MM
        middle, hinge2, inset, half = (p[BOTTOM] + p[TOP]) / 2, p[MEET2] + p[MEET] - p[HINGE], mm(u"Steel Inset"), mm(u"Lock Box Clear") / 2
        return [(u"opening line, left leaf, top", p[MEET], p[TOP]), (u"opening line, left leaf, bottom", p[MEET], p[BOTTOM]), (u"opening line, left leaf, at the pivot", p[PIVOT], middle),
                (u"opening line, right leaf, top", p[MEET2], p[TOP]), (u"opening line, right leaf, bottom", p[MEET2], p[BOTTOM]), (u"opening line, right leaf, at the pivot", p[PIVOT2], middle),
                (u"pivot axis, left leaf", p[PIVOT], p[TOP] + mm(u"Axis Overrun")), (u"pivot axis, right leaf", p[PIVOT2], p[BOTTOM] - mm(u"Axis Overrun")),
                (u"steel, left leaf, hinge edge", p[HINGE] + inset, p[TOP]), (u"steel, right leaf, hinge edge", hinge2 - inset, p[TOP]),
                (u"steel below the lock", p[MEET2] + mm(u"Lock Rail Offset"), p[KEY] - half), (u"steel above the lock", p[MEET2] + mm(u"Lock Rail Offset"), p[KEY] + half)]

    def missing(self):
        """the ends that aren't where the door's planes say, in words. None = Revit gives no lines."""
        o = DB.Options()
        o.View = self.leaf.plan
        ends = ends_of(self.part.get_Geometry(o))
        if not ends:
            return None
        return [u"%s, should be at %.2f, %.2f" % (word, x, z) for word, x, z in self.wanted() if not [1 for a, b in ends if abs(a - x) < 0.05 and abs(b - z) < 0.05]]

    def faults(self):
        d, out = self.leaf, []
        if not self.part.IsValidObject:
            return [u"The elevation lines are gone."]
        p = self.part.Location.Point
        for word, is_at, want in ((u"hinge edge", p.X, at(d.planes[HINGE])), (u"depth", p.Y, at(d.planes[FACE]) - IN_FRONT), (u"bottom", p.Z, at(d.planes[BOTTOM]))):
            if abs(is_at * MM - want) > NEAR and (self.strict or word != u"depth"):
                out.append(u"Their %s is at %.2f. It should be at %.2f." % (word, is_at * MM, want))
        for inner, host in d.links():
            q = self.part.LookupParameter(inner)
            now = q.AsInteger() if u"%s" % q.StorageType == u"Integer" else q.AsDouble() * MM
            if abs(now - d.value(host)) > NEAR:
                out.append(u"%s in the lines is %.2f. %s is %.2f." % (inner, now, host, d.value(host)))
        if self.compared is not False:
            off = self.missing()
            if off:
                out.append(u"Lines that don't meet the door: %s." % u"; ".join(off))
        return out

    def first_look(self):
        """can the ends of the lines be read? Then every test compares them. If not, the report says so, and the tests go by place and sizes."""
        try:
            off = self.missing()
            self.compared = off is not None and len(off) < len(self.wanted())
            self.tell(u"the ends of its lines can be compared with the door's planes", u"yes" if self.compared else u"no, Revit gives no lines" if off is None else u"no, none was found", u"yes")
        except Exception as ex:
            if own_mistake(ex):
                raise
            self.compared = False
            self.tell(u"the ends of its lines can be compared with the door's planes", u"no answer: " + first_line(ex), u"yes")

    def case(self, name, sizes, when):
        """one set of sizes, tried and undone. sizes = [(parameter, what it becomes)], in mm, or 1 or 0."""
        self.item, d, change = name, self.leaf, DB.SubTransaction(self.doc)
        change.Start()
        try:
            for n, v in sizes:
                d.fm.Set(d.params[n], v if isinstance(v, int) else v / MM)
            self.doc.Regenerate()
            faults, numbers = self.faults(), dict((n, round(d.value(n), 3)) for n, _ in sizes)
        except Exception as ex:
            if own_mistake(ex):
                raise
            faults, numbers = [first_line(ex)], {}
        finally:
            change.RollBack()
        self.doc.Regenerate()
        self.cases.append({"name": name + when, "numbers": numbers, "faults": faults})
        if faults:
            raise BuildError(u"%s: %s" % (name, faults[0]))

    def test(self, when=u""):
        d = self.leaf
        if self.compared is None:
            self.first_look()
        self.case(u"as it is", [], when)
        for word, change in TESTS:
            change = [(n, d.value(n) + by) for n, by in change if n in d.params]
            if change:
                self.case(u"%s: %s" % (word, u", ".join(u"%s %g" % (n, round(v, 2)) for n, v in change)), change, when)
        compared, self.compared = self.compared, False           # with the ticks off there are no lines to compare
        try:
            self.case(u"all three ticks off", [(n, 0) for n in [n for n, _ in TICKS] + [STEEL]], when)
        finally:
            self.compared = compared
        self.case(u"back as it was", [], when)
        self.item = u""

    # ---------------------------------------------------------- does the elevation show it?
    def look(self, when, more=False):
        doc, view, part = self.doc, self.leaf.plan, self.part
        ask = lambda words, work: self.answered(u"%s, %s" % (when, words), work)
        if part is None or not part.IsValidObject:
            self.shown = False
            self.tell(u"%s, the lines are in the door" % when, u"no", u"yes")
            return
        me = part.Id.ToString()
        self.shown = ask(u"the elevation '%s' shows them" % name_of(view), lambda: me in [i.ToString() for i in DB.FilteredElementCollector(doc, view.Id).ToElementIds()])
        if more:
            ask(u"their box", lambda: self.box(view))
            ask(u"their category hidden there", lambda: view.GetCategoryHidden(part.Category.Id))
            ask(u"their line styles hidden there", lambda: u", ".join(name_of(c) for c in part.Category.SubCategories if view.GetCategoryHidden(c.Id)) or u"none")
            ask(u"the detail level", lambda: view.DetailLevel)
            ask(u"the visual style", lambda: view.DisplayStyle)


def put_in(doc, symbol, folder, how, listen=None, where=u"revit"):
    """do all of it and save the report. Gives the same as poche_family_swing.put_in."""
    when = u"" + time.strftime("%Y-%m-%d %H:%M")
    versions = dict(run.about_run(doc, how, None), lines=this_code())
    say = run.Progress(folder, u"%s in progress %s.txt" % (NAME, time.strftime("%Y-%m-%d %H%M%S")))
    w, broke, undone, kept = Lines(doc, symbol, say), None, True, False
    change = DB.Transaction(doc, "Poche: place the elevation lines")
    try:
        change.Start()
        if listen:
            listen(change, w.said, w.names)
        w.start(0)
        w.find()
        w.start(1)
        w.place()
        w.start(2)
        if change.Commit() != DB.TransactionStatus.Committed:
            raise BuildError(u"Revit didn't keep it. %s" % u" ".join(m["text"] for m in w.said if m["error"]))
        kept = True
        w.start(3)
        w.after(listen)
        w.look(u"at the end", True)
    except Exception as ex:
        lines = swing.lines_of(sys.exc_info()[2], (u"poche_family_lines", u"poche_family_swing"))
        if change.GetStatus() == DB.TransactionStatus.Started:
            undone = undo(change)
        broke = report.make_break(STEPS[w.step], first_line(ex), type(ex).__name__, None, u"poche_family_lines.py" if lines else u"", w.item, lines, undone=undone and not kept, words=whole_text(ex))
        broke.update(step_number=w.step + 1, steps=len(STEPS))
    done = swing.saved(doc, w, NAME, where, when, versions, folder, say, broke, undone, kept, more={"follows": w.follows, "fixed": w.fixed, "compared": w.compared})
    done["steps"] = steps(done["report"])
    return done


def headline(r):
    if not r["break"] and not r["shown"]:
        return u"The elevation lines are placed and followed every test, but Revit " + (u"says that the elevation doesn't show them." if r["shown"] is False else u"didn't say whether the elevation shows them.")
    if not r["break"]:
        return u"The elevation lines are placed, locked and linked, and they followed every test."
    if r["kept"]:
        return u"The elevation lines are in the door, but they failed the test after Revit kept them."
    return u"The elevation lines were not placed. Nothing in the door was changed." if r["undone"] else u"It stopped halfway and could not be undone."


def steps(r):
    if r["break"] and r["kept"]:
        return [u"Press Ctrl+Z once to take the lines out again.", u"Send the report to Claude."]
    if r["break"]:
        return [u"Send the report to Claude."] if r["undone"] else [u"Close this family without saving.", u"Send the report to Claude."]
    return r["by_hand_after"] + [u"Look at the elevation that is open now: the opening lines, the pivot axes and the dotted steel lie over the door.",
                                 u"If it is right, save the door. If not, press Ctrl+Z once and all of it is gone.",
                                 u"Load the door into the project, choose to overwrite it, and open an elevation there. A door that is placed already keeps its old ticks: turn on %s in Properties." % STEEL,
                                 u"Send the report and a picture of that elevation to Claude."]


def page(done):
    how = [] if done["report"]["compared"] else [u"Revit gave no lines to compare, so the tests went by where the item stands and by its sizes. Look at the lines yourself."]
    return swing.page(done, headline, [] if done["report"]["break"] else [(u"These follow the door", done["report"]["follows"] + how), (
        u"These stay as they are", [u"They are sizes inside the nested frame, and the door can't pass them on. If you change one in the frame, delete the lines and run this again."] + done["report"]["fixed"] + [
            u"Both leaves take their width from %s. Leaves of two widths don't fit these lines." % WIDE])])
