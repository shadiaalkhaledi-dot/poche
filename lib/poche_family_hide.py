# -*- coding: utf-8 -*-
"""Hides a whole door in plan, so that only the plan swings show there. For a door family whose panels hold their own plan swing.

Every nested 3D part is hidden with the number behind its Visibility Settings, and every solid of the door itself with Revit's own call. A part whose
family holds a placed plan swing is left alone: hiding it here would most likely hide its swing too. To know which those are, each nested family is
opened in the background, read and closed without saving. One that can't be read is left alone as well, and becomes a step by hand.

Which part of the number stands for the plan is learned from Revit: a small solid is made, unticked and undone. Then one transaction hides the parts and reads
them back, and they are read once more after Revit kept it. Nothing is loaded or saved. 3D views and elevations stay as they are.

NOT PROVEN IN REVIT YET: that a part hidden this way is gone from a project's plan. The number itself was taken by nested parts on 2026-12-29.
Calls checked against Poch\u00e9's Revit 2025 reference: Document: EditFamily (never while a change is open) Close(bool), Family: IsEditable, FamilyItemFactory.NewExtrusion(solid,
profile, sketch plane, end), SketchPlane.Create, Line.CreateBound, CurveArrArray, CurveArray, FamilyInstance: Symbol SuperComponent, FamilySymbol.Family, and those of poche_family_swing.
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
from poche_family_engine import ALL_ON, MM, BuildError, first_line, is_2d, own_mistake, undo, whole_text
from poche_names import name_of

NAME = u"Hide in plan"
STEPS = [u"learning what hides a part", u"hiding the parts in plan", u"keeping it", u"reading it once more"]


def nested(doc):
    """the 3D parts placed in the open family itself. A shared part inside another one shows up too, and isn't one of them."""
    return [i for i in swing.everything(doc, DB.FamilyInstance) if i.SuperComponent is None and not is_2d(i.Symbol.Family)]


def is_offered(doc):
    """a 3D family with two or more parts in it, and no swing of its own. A leaf that holds its swing itself is no door."""
    try:
        return not is_2d(doc.OwnerFamily) and len(nested(doc)) > 1 and not [i for i in swing.placed(doc) if i.SuperComponent is None]
    except Exception:                                # only a question for the first window
        return False


def look_inside(doc):
    """({family name: True, False or why it can't be read}). True = it holds a placed plan swing. No change may be open."""
    out, seen = {}, set()
    for part in nested(doc):
        family = part.Symbol.Family
        if family.Id.ToString() in seen:
            continue
        seen.add(family.Id.ToString())
        name, inner = name_of(family), None
        try:
            if not family.IsEditable:
                raise BuildError(u"Revit says it can't be edited.")
            inner = doc.EditFamily(family)
            out[name] = bool(swing.placed(inner))
        except Exception as ex:
            if own_mistake(ex):
                raise
            out[name] = first_line(ex)
        finally:
            if inner is not None:
                inner.Close(False)
    return out


def counted(names):
    return [u"%d x %s" % (names.count(n), n) if names.count(n) > 1 else n for n in sorted(set(names))]


def sort(doc, inside):
    """(names to hide, names that keep their swing, names that can't be read), one for each placed part."""
    names = [name_of(p.Symbol.Family) for p in nested(doc)]
    return [n for n in names if inside[n] is False], [n for n in names if inside[n] is True], [n for n in names if inside[n] not in (True, False)]


def this_code():
    text = u""
    for n in ("poche_family_hide.py", "poche_family_swing.py"):
        with io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), n), encoding="utf-8") as f:
            text += f.read().replace(u"\r\n", u"\n")
    return u"" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


class Door(swing.Work):
    """hides the parts. How one solid and one part are hidden comes from the swing tool."""

    def __init__(self, doc, inside, say):
        swing.Work.__init__(self, doc, None, swing.START, True, say)
        self.inside, self.off = inside, 0
        self.done, self.kept_as = [], []

    def start(self, k):
        self.step, self.item = k, u""
        self.say(STEPS[k])

    def tell(self, asked, answer, expected=None):
        self.say(u"%s: %s" % (asked, answer))
        self.told.append({"settles": u"hiding nested parts in plan with a script", "asked": asked, "expected": expected, "answer": answer})

    def names(self):
        return dict((p.Id.ToString(), name_of(p.Symbol.Family)) for p in nested(self.doc))

    @staticmethod
    def number(part):
        return part.get_Parameter(DB.BuiltInParameter.GEOM_VISIBILITY_PARAM)

    def learn(self):
        """the bits that Revit takes off a solid whose plan is unticked. The solid is undone."""
        trial = DB.SubTransaction(self.doc)
        trial.Start()
        try:
            corners = [DB.XYZ(x / MM, y / MM, 0) for x, y in ((0, 0), (100, 0), (100, 100), (0, 100))]
            loop, loops = DB.CurveArray(), DB.CurveArrArray()
            for i in range(4):
                loop.Append(DB.Line.CreateBound(corners[i], corners[(i + 1) % 4]))
            loops.Append(loop)
            sketch = DB.SketchPlane.Create(self.doc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ.Zero))
            solid = self.doc.FamilyCreate.NewExtrusion(True, loops, sketch, 100 / MM)
            self.doc.Regenerate()
            self.off = self.hide_solid(solid)
        finally:
            trial.RollBack()
        self.doc.Regenerate()
        self.tell(u"unticking the plan takes this off the number behind Visibility Settings", u"%d" % self.off)
        if not self.off:
            raise BuildError(u"A solid didn't show which number hides a part in plan.")

    def hide_door(self):
        left = []
        for s in [s for cls in swing.SOLIDS for s in swing.everything(self.doc, cls) if s.IsSolid]:
            ok, why = self.tried(lambda: self.hide_solid(s))
            self.hidden += 1 if ok else 0
            if not ok:
                left.append((u"solid", why))
        for p in nested(self.doc):
            name = name_of(p.Symbol.Family)
            self.item = name
            if self.inside[name] is not False:       # it holds a swing, or nobody knows
                n = self.number(p)
                self.kept_as.append((p.Id, name, None if n is None else n.AsInteger()))
                if self.inside[name] is not True:
                    left.append((name, u"Poch\u00e9 couldn't look inside: %s" % self.inside[name]))
                continue
            ok, why = self.tried(lambda: self.hide_part(p, self.off))
            if ok:
                self.hidden += 1
                self.done.append((p.Id, name))
            else:
                left.append((name, why))
        self.item = u""
        self.tell(u"solids and parts hidden in plan", u"%d of %d" % (self.hidden, self.hidden + len(left)), u"%d of %d" % ((self.hidden + len(left),) * 2))
        self.tell(u"hidden", u", ".join(counted([n for _, n in self.done])) or u"nothing")
        self.tell(u"left alone, for the swing inside", u", ".join(counted([n for _, n, _ in self.kept_as if self.inside[n] is True])))
        for name, why in left:
            self.tell(u"%s, hidden in plan" % name, why, u"yes")
        if left:
            self.by_hand.append(u"Hide these by hand, unless it is a panel with a swing: select them in a 3D view, click Visibility Settings, untick "
                                u"Plan/RCP and When cut in Plan/RCP. %s." % u", ".join(counted([n for n, _ in left])))
        if not self.hidden:
            raise BuildError(u"Nothing could be hidden. %s" % (left[0][1] if left else u""))

    def read(self, when):
        """are the parts still hidden, and the panels as they were?"""
        faults = []
        for i, name in self.done:
            p = self.doc.GetElement(i)
            now = None if p is None else self.number(p).AsInteger()
            if now is None or now < 0 or now & self.off:
                faults.append(u"%s is visible in plan again." % name if p is not None else u"%s is gone." % name)
        for i, name, before in self.kept_as:
            p = self.doc.GetElement(i)
            now = None if p is None or self.number(p) is None else self.number(p).AsInteger()
            if now != before:
                faults.append(u"%s was changed, and it should be left alone." % name)
        self.cases.append({"name": when, "numbers": {}, "faults": faults})
        if faults:
            raise BuildError(faults[0])


def hide(doc, inside, folder, how, listen=None, where=u"revit"):
    """do all of it and save the report. Gives the same as poche_family_swing.put_in."""
    when = u"" + time.strftime("%Y-%m-%d %H:%M")
    versions = dict(run.about_run(doc, how, None), hide=this_code())
    say = run.Progress(folder, u"%s in progress %s.txt" % (NAME, time.strftime("%Y-%m-%d %H%M%S")))
    w, broke, undone, kept = Door(doc, inside, say), None, True, False
    change = DB.Transaction(doc, "Poche: hide the door in plan")
    try:
        change.Start()
        if listen:
            listen(change, w.said, w.names)
        w.start(0)
        w.learn()
        w.start(1)
        w.hide_door()
        w.read(u"as it is")
        w.start(2)
        if change.Commit() != DB.TransactionStatus.Committed:
            raise BuildError(u"Revit didn't keep it. %s" % u" ".join(m["text"] for m in w.said if m["error"]))
        kept = True
        w.start(3)
        w.read(u"after Revit kept it")
    except Exception as ex:
        lines = swing.lines_of(sys.exc_info()[2], (u"poche_family_hide", u"poche_family_swing"))
        if change.GetStatus() == DB.TransactionStatus.Started:
            undone = undo(change)
        broke = report.make_break(STEPS[w.step], first_line(ex), type(ex).__name__, None, u"poche_family_hide.py" if lines else u"", w.item, lines, undone=undone and not kept, words=whole_text(ex))
        broke.update(step_number=w.step + 1, steps=len(STEPS))
    w.shown = True                                   # there is no swing of its own to look for
    done = swing.saved(doc, w, NAME, where, when, versions, folder, say, broke, undone, kept)
    done["steps"] = steps(done["report"])
    return done


def headline(r):
    if not r["break"]:
        return u"%d parts are hidden in plan. The panels with a swing are as they were." % r["hidden"]
    if r["kept"]:
        return u"The parts were hidden, but something was wrong after Revit kept it."
    return u"Nothing was hidden. The family was not changed." if r["undone"] else u"It stopped halfway and could not be undone."


def steps(r):
    if r["break"] and r["kept"]:
        return [u"Press Ctrl+Z once to take it back.", u"Send the report to Claude."]
    if r["break"]:
        return [u"Send the report to Claude."] if r["undone"] else [u"Close this family without saving.", u"Send the report to Claude."]
    return r["by_hand_after"] + [u"Save the door. The family editor may keep drawing the hidden parts.",
                                 u"Load it into a test project, place it, and look at the floor plan: only the swings should show. In 3D the whole door should show.",
                                 u"If it is wrong, press Ctrl+Z once in the door family and all of it is back.", u"Send a picture of that plan and the report to Claude."]


def page(done):
    return swing.page(done, headline)
