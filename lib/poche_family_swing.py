# -*- coding: utf-8 -*-
"""Puts a loaded plan swing of a pivot door in the open family: places it, locks it, links it, tests it, and hides the leaf in plan.

The swing is a detail item that a person has loaded. It is known by its sizes: Pivot Offset and Pivot Depth on its type, Leaf Width and Leaf Thickness on
each placed one. It is drawn with the hinge edge at its own left centre, the leaf running to its right and opening towards its own front. For a leaf
hinged at the other end it goes in mirrored.

The family's own planes say the rest. The leaf starts at the origin plane across, and its far edge is the furthest plane that a labelled dimension
measures from there: that label is the width. The thickness is found the same way, behind the origin plane that the leaf's face lies on. Nothing goes
by the name of a family or a parameter, and the button shows what was found before anything is made.

One transaction. A way of placing counts only when the swing lies right, takes both links and takes both locks. Then the width and the thickness change and
go back, and every time the swing has to follow. If any of that fails, all of it is undone. Hiding the leaf is less strict: a part that won't be
hidden stays as it was and becomes a step by hand. It never loads, saves or closes anything.

NOT PROVEN IN REVIT YET: mirroring a detail item in a 3D family, its locks after that, and hiding nested parts through the number behind their Visibility
Settings. Calls checked against Poch\u00e9's Revit 2025 reference: ElementTransformUtils: MirrorElements(doc, ids, plane, copies) MoveElement,
FamilyInstance: GetTransform GetReferences CanFlipHand flipHand Location, ItemFactoryBase.NewAlignment, Dimension: References FamilyLabel IsLocked,
FamilyManager: Set CurrentType CanElementParameterBeAssociated AssociateElementParameterToFamilyParameter GetAssociatedFamilyParameter,
FamilyParameter: Formula Definition StorageType, FamilyType.AsDouble (nothing for an empty size), GenericForm: GetVisibility SetVisibility IsSolid, FamilyElementVisibility: IsShownInTopBottom IsShownInPlanRCPCut. The ways to
place it come from poche_family_engine.ways_in.
"""
import hashlib
import io
import os
import re
import sys
import time

from pyrevit import DB
from System.Collections.Generic import List

import poche_family_report as report
import poche_family_run as run
from poche_family_engine import (ALL_ON, FRONT, MM, NEAR, BuildError, first_line, holds, is_2d, is_origin, label_of, own_mistake, put_down,
                                 undo, upright, ways_in, whole_text)
from poche_names import name_of

NAME = u"Plan swing"
ON_TYPE, WIDTH, THICKNESS = (u"Pivot Offset", u"Pivot Depth"), u"Leaf Width", u"Leaf Thickness"
START, END = u"start", u"end"                        # which end of the leaf the hinge is at: the origin plane, or the far edge
STEPS = [u"finding the swing and the planes", u"placing, linking and locking", u"testing", u"hiding the leaf in plan", u"keeping it",
         u"testing once more"]
WIDER, THICKER = (50.0, -50.0), (5.0,)               # mm: how much the sizes change in the tests
SOLIDS = (DB.Extrusion, DB.Sweep, DB.Blend, DB.Revolution, DB.SweptBlend)
PLAN = ("IsShownInTopBottom", "IsShownInPlanRCPCut")


def everything(doc, cls):
    return list(DB.FilteredElementCollector(doc).OfClass(cls))


def swings(doc):
    """the types of the loaded plan swings."""
    out = []
    for s in everything(doc, DB.FamilySymbol):
        if is_2d(s.Family) and not [n for n in ON_TYPE if s.LookupParameter(n) is None]:
            out.append(s)
    return sorted(out, key=lambda s: (name_of(s.Family), name_of(s)))


def is_offered(doc):
    """a family with a loaded swing. In the swing's own family there is none."""
    try:
        return bool(swings(doc))
    except Exception:                                # only a question for the first window
        return False


def placed(doc):
    """the swings that are in the family already."""
    ids = [s.Id.ToString() for s in swings(doc)]
    return [i for i in everything(doc, DB.FamilyInstance) if i.Symbol.Id.ToString() in ids]


def at(plane):
    """where an upright plane stands, in mm along the way it faces."""
    o = plane.GetPlane().Origin
    return (o.X if abs(plane.Normal.X) > 0.999 else o.Y) * MM


class Leaf(object):
    """what the open family says about its leaf. width and thickness are family parameters."""

    def __init__(self, doc):
        self.doc, self.fm = doc, doc.FamilyManager
        planes = everything(doc, DB.ReferencePlane)
        across = [p for p in planes if abs(p.Normal.X) > 0.999]
        along = [p for p in planes if abs(p.Normal.Y) > 0.999]
        self.near, self.face = self.origin(across, u"left and right"), self.origin(along, u"front and back")
        self.far, self.width = self.furthest(self.near, across, u"to the right of")
        self.back, self.thickness = self.furthest(self.face, along, u"behind")
        plans = [v for v in everything(doc, DB.ViewPlan) if not v.IsTemplate and v.ViewType == DB.ViewType.FloorPlan]
        if not plans:
            raise BuildError(u"The family has no floor plan.")
        levels = sorted(everything(doc, DB.Level), key=lambda l: abs(l.Elevation))
        if not levels:
            raise BuildError(u"The family has no level.")
        self.level = levels[0]
        self.plan = ([v for v in plans if name_of(v) == name_of(self.level)] or plans)[0]

    def origin(self, planes, word):
        hit = [p for p in planes if is_origin(p)]
        if len(hit) != 1:
            raise BuildError(u"There should be one plane in the middle between %s that defines the origin. There are %d." % (word, len(hit)))
        return hit[0]

    def furthest(self, start, planes, word):
        """(plane, parameter): the furthest plane on the far side that a labelled dimension measures from start."""
        by_id, hits = dict((p.Id.ToString(), p) for p in planes), []
        me = start.Id.ToString()
        for d in everything(self.doc, DB.Dimension):
            label, ends = label_of(d), holds(d)
            if label is None or me not in ends or len(ends) != 2:
                continue
            other = by_id.get([i for i in ends if i != me][0])
            if other is not None and at(other) - at(start) > NEAR:
                hits.append((at(other), other, label))
        if not hits:
            raise BuildError(u"No plane %s '%s' has a dimension with a parameter from it." % (word, name_of(start)))
        hits.sort(key=lambda h: h[0])
        return hits[-1][1], hits[-1][2]

    def hinge(self, end):
        return self.near if end == START else self.far

    def size(self, p):
        now = self.fm.CurrentType
        if now is None:
            raise BuildError(u"The family has no type yet. Make one in Family Types.")
        v = now.AsDouble(p)
        if v is None:                                # Revit gives nothing for a size that was never filled in
            raise BuildError(u"'%s' has no value." % p.Definition.Name)
        return v * MM


def guess(title):
    """the end that the hinge is at, by the last word of the family's name. Only where the window begins."""
    words = re.findall(r"[a-z]+", re.sub(r"\.rfa$", u"", title.lower()))
    return END if u"right" in words and u"left" not in words else START


def named_in(formula, parameters):
    """the parameters that a formula reads. The longest name goes first and is taken out: 'Front Thickness' doesn't read a door's own 'Thickness'."""
    out = []
    for q in sorted(parameters, key=lambda q: -len(q.Definition.Name)):
        left = re.sub(r"(?<!\w)%s(?!\w)" % re.escape(q.Definition.Name), u"|", formula, flags=re.U)
        if left != formula:
            out.append(q)
            formula = left
    return out


def lines_of(tb):
    """line numbers in this file, outermost first, for the report."""
    out = []
    while tb is not None:
        if u"poche_family_swing" in (u"%s" % tb.tb_frame.f_code.co_filename):
            out.append(tb.tb_lineno)
        tb = tb.tb_next
    return out


def this_code():
    """which tool it was. It isn't part of the code that builds families, so that one's id stays as it is."""
    with io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "poche_family_swing.py"), encoding="utf-8") as f:
        return u"" + hashlib.sha256(f.read().replace(u"\r\n", u"\n").encode("utf-8")).hexdigest()[:8]


class Work(object):
    def __init__(self, doc, symbol, end, hide, say):
        self.doc, self.symbol, self.end, self.hide, self.say = doc, symbol, end, hide, say
        self.step, self.item = 0, u""
        self.told, self.cases, self.said, self.by_hand = [], [], [], []
        self.part, self.locks, self.hidden = None, [], 0

    def start(self, k):
        self.step, self.item = k, u""
        self.say(STEPS[k])

    def tell(self, asked, answer, expected=None):
        self.say(u"%s: %s" % (asked, answer))
        self.told.append({"settles": u"placing a plan swing with a script", "asked": asked, "expected": expected, "answer": answer})

    def names(self):
        """{id: words} for Revit's own messages."""
        out = {}
        if self.part is not None and self.part.IsValidObject:
            out[self.part.Id.ToString()] = u"the swing"
        out.update((l.Id.ToString(), u"a lock of the swing") for l in self.locks if l.IsValidObject)
        return out

    # ---------------------------------------------------------- place, link, lock
    def find(self):
        self.leaf = Leaf(self.doc)
        there = placed(self.doc)
        if there:
            raise BuildError(u"A plan swing is in this family already.")
        self.side = 1 if self.end == START else -1
        l = self.leaf
        self.tell(u"the hinge is held to", name_of(l.hinge(self.end)))
        self.tell(u"the leaf's face is held to", name_of(l.face))
        for word, p in ((WIDTH, l.width), (THICKNESS, l.thickness)):
            self.tell(u"%s is linked to" % word, u"%s, now %g" % (p.Definition.Name, round(l.size(p), 2)))

    def place(self):
        l, tried = self.leaf, []
        if not self.symbol.IsActive:
            self.symbol.Activate()
            self.doc.Regenerate()
        spot = DB.XYZ(at(l.hinge(self.end)) / MM, at(l.face) / MM, l.level.Elevation)
        for how, put in ways_in(self.doc, self.symbol, spot, l.plan, l.level, l.level):
            for turn, flip in ((u"", None), (u", mirrored", self.mirror), (u", its hand flipped", self.flip)):
                trial = DB.SubTransaction(self.doc)
                trial.Start()
                self.item, lies = how + turn, None
                try:
                    self.part = put_down(self.doc, put)
                    upright(self.doc, self.part, l.plan)
                    lies = self.lies()
                    if flip is None and lies != self.side:
                        raise BuildError(u"Its leaf runs the wrong way there.")
                    if flip is not None:
                        flip()
                        if self.lies() != self.side:
                            raise BuildError(u"Its leaf still runs the wrong way.")
                    self.link()
                    self.move()
                    self.lock()
                    trial.Commit()
                except Exception as ex:
                    trial.RollBack()
                    self.part, self.locks = None, []
                    if own_mistake(ex):
                        raise
                    tried.append((self.item, first_line(ex)))
                    if lies in (None, self.side):    # it can't be put there, or it lay right and something else is wrong: a mirror doesn't help
                        break
                    continue
                for way, words in tried:
                    self.tell(u"placed " + way, words)
                self.tell(u"placed " + self.item, u"yes")
                self.item = u""
                return
        self.item = u""
        raise BuildError(u"Revit took no way to place, link and lock it. %s" % u" ".join(u"%s: %s" % t for t in tried))

    def lies(self):
        """1 when its leaf runs to the right in plan and it opens to the front, -1 when it is the mirror image of that."""
        ways = self.part.GetTransform()
        x, y = ways.BasisX.X, ways.BasisY.Y
        if y < 1 - 1e-6 or abs(x) < 1 - 1e-6:
            raise BuildError(u"It doesn't lie straight in the plan.")
        return 1 if x > 0 else -1

    def mirror(self):
        before = self.part.Id.ToString()
        across = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisX, self.part.Location.Point)
        given = DB.ElementTransformUtils.MirrorElements(self.doc, List[DB.ElementId]([self.part.Id]), across, False)
        self.doc.Regenerate()
        others = [i for i in given or [] if i.ToString() != before]
        if others:                                   # it became another element
            self.part = self.doc.GetElement(others[0])
        if self.part is None or not self.part.IsValidObject or len(placed(self.doc)) != 1:
            raise BuildError(u"Mirroring it didn't leave one swing.")

    def flip(self):
        if not self.part.CanFlipHand:
            raise BuildError(u"Its hand can't be flipped.")
        self.part.flipHand()
        self.doc.Regenerate()

    def move(self):
        l, now = self.leaf, self.part.Location.Point
        by = DB.XYZ(at(l.hinge(self.end)) / MM - now.X, at(l.face) / MM - now.Y, 0)
        if by.GetLength() * MM > 1e-6:
            DB.ElementTransformUtils.MoveElement(self.doc, self.part.Id, by)
            self.doc.Regenerate()

    def link(self):
        fm = self.doc.FamilyManager
        for inner, p in ((WIDTH, self.leaf.width), (THICKNESS, self.leaf.thickness)):
            setting = self.part.LookupParameter(inner)
            if setting is None:
                raise BuildError(u"The swing has no instance parameter '%s'." % inner)
            if not fm.CanElementParameterBeAssociated(setting):
                raise BuildError(u"Revit says '%s' of the swing can't be linked." % inner)
            fm.AssociateElementParameterToFamilyParameter(setting, p)
        self.doc.Regenerate()

    def lock(self):
        kinds = DB.FamilyInstanceReferenceType
        self.locks = [self.locked(plane, kind) for plane, kind in (
            (self.leaf.hinge(self.end), kinds.CenterLeftRight), (self.leaf.face, kinds.CenterFrontBack))]
        self.doc.Regenerate()

    def locked(self, plane, kind):
        refs = list(self.part.GetReferences(kind))
        if len(refs) != 1:
            raise BuildError(u"The swing gives %d references for its middle. It should give one." % len(refs))
        first = None
        for a, b in ((plane.GetReference(), refs[0]), (refs[0], plane.GetReference()), (DB.Reference(plane), refs[0]), (refs[0], DB.Reference(plane))):
            trial = DB.SubTransaction(self.doc)
            trial.Start()
            try:
                lock = self.doc.FamilyCreate.NewAlignment(self.leaf.plan, a, b)
                if not lock.IsLocked:
                    lock.IsLocked = True
                if not lock.IsLocked:
                    raise BuildError(u"The lock doesn't close.")
                trial.Commit()
                return lock
            except Exception as ex:
                trial.RollBack()
                if own_mistake(ex):
                    raise
                first = first or first_line(ex)
        raise BuildError(u"It can't be locked to '%s': %s" % (name_of(plane), first))

    def in_front(self):
        p = self.part.LookupParameter(FRONT)
        try:
            if p is not None and p.AsInteger() != 1:
                p.Set(1)
                self.doc.Regenerate()
            on = p is not None and p.AsInteger() == 1
        except Exception:
            on = False
        self.tell(FRONT, u"on" if on else u"not set", u"on")
        if not on:
            self.by_hand.append(u"Select the swing in the floor plan and tick '%s' in Properties, if it is there." % FRONT)

    # ---------------------------------------------------------- test
    def faults(self):
        """what is wrong with the swing as it lies now, in words."""
        l, out = self.leaf, []
        if not self.part.IsValidObject:
            return [u"The swing is gone."]
        p = self.part.Location.Point
        for word, is_at, want in ((u"hinge edge", p.X * MM, at(l.hinge(self.end))), (u"face", p.Y * MM, at(l.face))):
            if abs(is_at - want) > NEAR:
                out.append(u"The swing's %s is at %.2f. It should be at %.2f." % (word, is_at, want))
        try:
            if self.lies() != self.side:
                out.append(u"The swing turned over.")
        except BuildError as ex:
            out.append(first_line(ex))
        for inner, host in ((WIDTH, l.width), (THICKNESS, l.thickness)):
            now, want = self.part.LookupParameter(inner).AsDouble() * MM, l.size(host)
            if abs(now - want) > NEAR:
                out.append(u"%s in the swing is %.2f. %s is %.2f." % (inner, now, host.Definition.Name, want))
        wide = at(l.far) - at(l.near)
        if abs(wide - l.size(l.width)) > NEAR:
            out.append(u"The leaf's far edge is %.2f from its near edge. %s is %.2f." % (wide, l.width.Definition.Name, l.size(l.width)))
        return out

    def case(self, name, sizes, when):
        """one set of sizes, tried and undone. sizes = [(parameter, mm)]."""
        self.item, l = name, self.leaf
        change = DB.SubTransaction(self.doc)
        change.Start()
        try:
            for p, v in sizes:
                self.doc.FamilyManager.Set(p, v / MM)
            self.doc.Regenerate()
            faults = self.faults()
            numbers = {l.width.Definition.Name: round(l.size(l.width), 3), l.thickness.Definition.Name: round(l.size(l.thickness), 3)}
        except Exception as ex:
            if own_mistake(ex):
                raise
            faults, numbers = [first_line(ex)], {}
        finally:
            change.RollBack()
        self.doc.Regenerate()
        self.cases.append({"name": name + when, "numbers": numbers, "faults": faults})

    def inputs(self, p, seen=()):
        """the lengths that a person types and that p is made of, the largest first."""
        if not p.Formula:
            return [p]
        name, out, now = p.Definition.Name, [], self.doc.FamilyManager.CurrentType
        for q in named_in(p.Formula, self.doc.FamilyManager.Parameters):
            if q.Definition.Name != name and q.Definition.Name not in seen:
                have = [i.Definition.Name for i in out]
                out += [i for i in self.inputs(q, tuple(seen) + (name,)) if i.Definition.Name not in have]
        lengths = [q for q in out if u"%s" % q.StorageType == u"Double" and now.AsDouble(q) is not None]
        return sorted(lengths, key=lambda q: -self.leaf.size(q))

    def changes(self, p, by):
        """[(parameter, mm)] that makes p larger or smaller, or None. Tried, and undone."""
        if not p.Formula:
            return [(p, self.leaf.size(p) + by)]
        before = self.leaf.size(p)
        for q in self.inputs(p):
            sizes, trial = [(q, self.leaf.size(q) + by)], DB.SubTransaction(self.doc)
            trial.Start()
            try:
                self.doc.FamilyManager.Set(q, sizes[0][1] / MM)
                self.doc.Regenerate()
                moved = abs(self.leaf.size(p) - before) > NEAR
            except Exception as ex:
                if own_mistake(ex):
                    raise
                moved = False
            finally:
                trial.RollBack()
            self.doc.Regenerate()
            if moved:
                return sizes
        return None

    def test(self, when=u""):
        l = self.leaf
        self.case(u"as it is", [], when)
        for p, steps in ((l.width, WIDER), (l.thickness, THICKER)):
            for by in steps:
                self.item = u"finding what changes %s by %+g" % (p.Definition.Name, by)
                sizes = self.changes(p, by)
                if sizes is None:
                    raise BuildError(u"'%s' could not be changed, so the swing can't be tested." % p.Definition.Name)
                self.case(u"%s %+g%s" % (p.Definition.Name, by, u"" if sizes[0][0].Definition.Name == p.Definition.Name else
                                         u", through " + sizes[0][0].Definition.Name), sizes, when)
        self.case(u"back as it was", [], when)
        self.item = u""
        bad = [c for c in self.cases if c["faults"]]
        if bad:
            raise BuildError(u"%s: %s" % (bad[0]["name"], bad[0]["faults"][0]))

    def after(self, listen):
        """Revit can drop a lock when it keeps a change, so everything is tested again. Undone."""
        change = DB.Transaction(self.doc, "Poche: test the plan swing")
        change.Start()
        if listen:
            listen(change, [], self.names)
        try:
            left = len([l for l in self.locks if l.IsValidObject and l.IsLocked])
            self.tell(u"locks still there after Revit kept it", u"%d" % left, u"2")
            self.test(u", after Revit kept it")
        finally:
            undo(change)

    # ---------------------------------------------------------- hide the leaf in plan
    def hide_all(self):
        solids = [s for cls in SOLIDS for s in everything(self.doc, cls) if s.IsSolid]
        parts = [i for i in everything(self.doc, DB.FamilyInstance) if i.Id != self.part.Id and not is_2d(i.Symbol.Family)]
        off, left = 0, []
        for s in solids:
            ok, bits = self.tried(lambda: self.hide_solid(s))
            if ok:
                off |= bits or 0
                self.hidden += 1
            else:
                left.append((u"solid", s, bits))
        for i in parts:
            ok, words = self.tried(lambda: self.hide_part(i, off))
            if ok:
                self.hidden += 1
            else:
                left.append((name_of(i.Symbol.Family), i, words))
        self.tell(u"solids and parts hidden in plan", u"%d of %d" % (self.hidden, len(solids) + len(parts)), u"%d of %d" % ((len(solids) + len(parts),) * 2))
        for word, e, why in left:
            self.tell(u"%s %s, hidden in plan" % (word, e.Id.ToString()), why, u"yes")
        if left:
            names = [w for w, _, _ in left]
            self.by_hand.append(u"Hide these in plan by hand: select them in a 3D view, click Visibility Settings, untick Plan/RCP. %s." % u", ".join(
                u"%d x %s" % (names.count(n), n) for n in sorted(set(names))))

    def tried(self, work):
        """(True, what work gives) or (False, why not). What didn't work is undone."""
        change = DB.SubTransaction(self.doc)
        change.Start()
        try:
            out = work()
            change.Commit()
            return True, out
        except Exception as ex:                      # a fault of our own too: hiding never costs the swing
            change.RollBack()
            return False, first_line(ex)

    def hide_solid(self, solid):
        """untick plan. Gives the bits that went off in the number behind Visibility Settings, to use on nested parts."""
        number = solid.get_Parameter(DB.BuiltInParameter.GEOM_VISIBILITY_PARAM)
        before = None if number is None else number.AsInteger()
        shown = solid.GetVisibility()
        for n in PLAN:
            setattr(shown, n, False)
        solid.SetVisibility(shown)
        self.doc.Regenerate()
        if [n for n in PLAN if getattr(solid.GetVisibility(), n)]:
            raise BuildError(u"Revit left it visible in plan.")
        if before is None:
            return 0
        after = number.AsInteger()
        before = ALL_ON if before < 0 else before
        return before & ~after if after >= 0 else 0

    def hide_part(self, part, off):
        """a nested part has no call for it, only the number. off = the bits that Revit itself took off a solid."""
        if not off:
            raise BuildError(u"No solid showed which number hides it.")
        number = part.get_Parameter(DB.BuiltInParameter.GEOM_VISIBILITY_PARAM)
        if number is None or number.IsReadOnly:
            raise BuildError(u"It has no Visibility Settings.")
        now = number.AsInteger()
        want = (ALL_ON if now < 0 else now) & ~off
        number.Set(want)
        self.doc.Regenerate()
        if number.AsInteger() < 0 or number.AsInteger() & ~2 != want & ~2 or number.AsInteger() & off:
            raise BuildError(u"Revit made %d of %d." % (number.AsInteger(), want))


def put_in(doc, symbol, end, hide, folder, how, listen=None, where=u"revit"):
    """do all of it and save the report. Gives the same as poche_family_run.run, and "steps": what to do now."""
    when = u"" + time.strftime("%Y-%m-%d %H:%M")
    versions = dict(run.about_run(doc, how, None), swing=this_code())
    say = run.Progress(folder, u"%s in progress %s.txt" % (NAME, time.strftime("%Y-%m-%d %H%M%S")))
    w, broke, undone, kept = Work(doc, symbol, end, hide, say), None, True, False
    change = DB.Transaction(doc, "Poche: place the plan swing")
    try:
        change.Start()
        if listen:
            listen(change, w.said, w.names)
        w.start(0)
        w.find()
        w.start(1)
        w.place()
        w.in_front()
        w.start(2)
        w.test()
        if hide:
            w.start(3)
            w.hide_all()
            gone = w.faults()
            if gone:
                raise BuildError(u" ".join(gone))
        w.start(4)
        if change.Commit() != DB.TransactionStatus.Committed:
            raise BuildError(u"Revit didn't keep it. %s" % u" ".join(m["text"] for m in w.said if m["error"]))
        kept = True
        w.start(5)
        w.after(listen)
    except Exception as ex:
        lines = lines_of(sys.exc_info()[2])          # before the undo, which can put another error in its place
        if change.GetStatus() == DB.TransactionStatus.Started:
            undone = undo(change)
        broke = report.make_break(STEPS[w.step], first_line(ex), type(ex).__name__, None, u"poche_family_swing.py" if lines else u"", w.item, lines, undone=undone and not kept, words=whole_text(ex))
        broke.update(step_number=w.step + 1, steps=len(STEPS))
    title = doc.Title[:-4] if doc.Title.lower().endswith(u".rfa") else doc.Title
    r = report.make_report(where, u"%s in %s" % (NAME, title), when, versions, broke, cases=w.cases)
    r.update(learned=w.told, revit_said=w.said, by_hand_after=w.by_hand, undone=undone, kept=kept, hidden=w.hidden,
             utc=u"" + time.strftime("%Y-%m-%d %H:%M", time.gmtime()))
    out = {"report": r, "text": None, "file": None, "problems": [], "steps": steps(r)}
    try:
        out["text"] = report.save(r, folder, u"%s in %s %s %s" % (NAME, title, where, when.replace(":", "")))
        out["file"] = out["text"][:-4] + u".json"
        with io.open(out["text"], "w", encoding="utf-8") as f:
            f.write(u"\n".join(ours(report.all_lines(r))) + u"\n")
        say.done()
    except Exception as ex:
        out["problems"].append(u"The report could not be saved in %s (%s)." % (folder, ex))
    return out


def ours(lines):
    """a build's report also speaks of parameters to lock. This tool didn't look at those."""
    return [l for l in lines if l != report.NONE_TO_LOCK]


def headline(r):
    if not r["break"]:
        return u"The swing is placed, locked and linked, and it followed every test."
    if r["kept"]:
        return u"The swing is in the family, but it failed the test after Revit kept it."
    return u"The swing was not placed. Nothing in the family was changed." if r["undone"] else u"It stopped halfway and could not be undone."


def steps(r):
    if r["break"] and r["kept"]:
        return [u"Press Ctrl+Z once to take the swing out again.", u"Send the report to Claude."]
    if r["break"]:
        return [u"Send the report to Claude."] if r["undone"] else [u"Close this family without saving.", u"Send the report to Claude."]
    return [u"Open the floor plan and look: the swing opens at the hinge, to the side it should."] + r["by_hand_after"] + [
        u"If it is right, save the family. If not, press Ctrl+Z once and all of it is gone.", u"Send the report to Claude."]


def page(done):
    """the html afterwards: what to do now at the top, everything else in closed sections."""
    import poche_family_page as pages
    r, esc = done["report"], pages.ui.esc
    look = list(done["problems"]) + ([u"It stopped at %s. %s" % (r["break"]["step"], r["break"]["error"])] if r["break"] else [])
    look += [u"Revit said: " + m["text"] for m in r["revit_said"]]
    return u'<div class="dt-page">%s</div>' % u"".join([
        pages.ui.header(u"Families", r["job"], headline(r)),
        pages.ui.stats([(u"%d of %d" % (len([c for c in r["cases"] if not c["faults"]]), len(r["cases"])), u"Tests passed", None),
                        (u"%d" % r["hidden"], u"Hidden in plan", None)]),
        pages.card(u"Look at this", u"".join(pages.row(u"&bull;", esc(p)) for p in look)) if look else u"",
        pages.numbered(u"What to do now", done["steps"]),
        u'<div class="dt-label">Details &middot; click a line to open it</div><div class="dt-rows">%s</div>' % u"".join(
            pages.fold(i, title, ours(lines)) for i, (title, lines) in enumerate(report.sections(r)))])
