# -*- coding: utf-8 -*-
"""A trial for the test project: can a script put keynotes on parts that sit in a linked model?

It starts from keynotes that a person placed by hand, because one that a script makes stays blank (see poche_details_revit).
  write     another code is written on a user keynote placed by hand
  bring     a user keynote is copied here with the detail it sits on, goes to the linked part, and gets another code
  picked    the same, with the reference that Revit gave for the click instead of one made from the part's id
  element   an element keynote is copied here and goes to the linked part: does it show the link's own code?
  alone     a user keynote that sits on a linked part in this view is copied by itself, and gets another code
Every step is committed before it is read, because a value read inside a transaction proves nothing: the text decides. Each
way runs in its own transaction group that is rolled back, so nothing stays in the model. Links are only read.

API (Revit API 25.5):
  TransactionGroup.Start / RollBack, Transaction.Commit
  RevitLinkInstance.GetLinkDocument, Reference(element), Reference.CreateLinkReference(link), Reference.LinkedElementId / GlobalPoint
  IndependentTag.GetTaggedReferences / GetTaggedElementIds / AddReferences / RemoveReferences / SetLeaderEnd / TagHeadPosition
  ElementTransformUtils.CopyElements(view, ids, view, transform, options), CopyPasteOptions, Transform.CreateTranslation
"""
from System.Collections.Generic import List
from pyrevit import DB

import poche_details as P
import poche_details_revit as R

AWAY = 10.0                                                          # feet, so a copy doesn't lie on what it was copied from
NONE = DB.ElementId.InvalidElementId


class Stop(Exception):
    pass


def _refs(*refs):
    return List[DB.Reference](list(refs))


class Trial(object):
    """lines: the report. good: the ways that ended with a keynote on the linked part (or the asked code)."""
    def __init__(self, doc, view):
        self.doc, self.view, self.lines, self.good, self.picked = doc, view, [], [], None
        self.user = self.on_detail = self.on_link = None
        for t in R._keynotes_in(doc):
            if R._source(t).lower() != u"user" or not R._shown(t)[1]:
                continue
            self.user = self.user or t
            ids = list(t.GetTaggedElementIds())
            if len(ids) != 1:
                continue
            if ids[0].LinkedElementId != NONE:
                if t.OwnerViewId == view.Id:
                    self.on_link = self.on_link or t
            else:
                on = doc.GetElement(ids[0].HostElementId)
                if isinstance(on, DB.FamilyInstance) and R._whole(on).OwnerViewId == t.OwnerViewId:
                    self.on_detail = self.on_detail or t
        self.notes = P.open_notes(R.keynotes(doc))

    def missing(self):
        """what has to be there first, or None."""
        if self.view.ViewType in (DB.ViewType.DraftingView, DB.ViewType.DrawingSheet, DB.ViewType.Legend, DB.ViewType.ThreeD):
            return u"Open the section or the elevation that shows the linked parts, then try again."
        if self.on_detail is None:
            return u"Place one keynote by hand on a detail, such as the base: Annotate > Keynote > User Keynote. Any code will do."
        if len(self.notes) < 2:
            return u"The keynote file needs two notes or more."
        return None

    def aim(self, picked):
        """the linked part that was clicked."""
        self.picked = picked
        self.link = self.doc.GetElement(picked.ElementId)
        self.part = self.link.GetLinkDocument().GetElement(picked.LinkedElementId)

    # ---- steps --------------------------------------------------------------------------------
    def _do(self, what, work, must=True):
        """one committed step. Stops this way when Revit refuses, unless the way can go on without it."""
        t = DB.Transaction(self.doc, u"Poch\u00e9 trial: %s" % what)
        t.Start()
        try:
            out = work()
            if t.Commit() != DB.TransactionStatus.Committed:
                raise Exception(u"Revit didn't keep it.")
            return out
        except Exception as ex:
            self.lines.append(u"  %s: refused. %s" % (what, ex))
            if must:
                raise Stop()
        finally:
            R._back(t)

    def _held(self, tag):
        """what a keynote sits on, in words, and whether that is the clicked part alone."""
        said, ids = [], list(tag.GetTaggedElementIds())
        for i in ids:
            linked = i.LinkedElementId != NONE
            home = self.doc.GetElement(i.LinkInstanceId).GetLinkDocument() if linked else self.doc
            e = home.GetElement(i.LinkedElementId if linked else i.HostElementId) if home is not None else None
            said.append(u"%s with keynote [%s]" % (u"a linked part" if linked else u"a part here", R._type_code(home, e)))
        mine = self.picked is not None and len(ids) == 1 and ids[0].LinkedElementId == self.picked.LinkedElementId \
            and ids[0].LinkInstanceId == self.picked.ElementId
        return u", ".join(said) or u"nothing", mine

    def _read(self, what, tag):
        """writes down what a keynote shows: (source, value, text, is it on the clicked part)."""
        if tag is None or not tag.IsValidObject:
            self.lines.append(u"  %s: the keynote is gone." % what)
            raise Stop()
        (value, text), (on, mine) = R._shown(tag), self._held(tag)
        self.lines.append(u"  %s: source [%s], value [%s], text [%s], on %s" % (what, R._source(tag), value, text, on))
        return R._source(tag).lower(), value, text, mine

    def _write(self, tag):
        """another code on a user keynote. True when its box shows it."""
        old, shown = R._shown(tag)
        code, words = next((c, t) for c, t in self.notes if c != old and c not in shown and t not in shown)
        self.lines.append(u"  the code to write: %s" % code)

        def work():
            p = tag.get_Parameter(DB.BuiltInParameter.KEY_VALUE)
            if p is None or p.IsReadOnly:
                raise Exception(u"Its value can't be written.")
            p.Set(code)
        self._do(u"write the code", work)
        source, _, text, _ = self._read(u"after writing the code", tag)
        return source == u"user" and (code in text or words in text)

    def _brought(self, one, ref):
        """a copy of a keynote with its detail, in this view, on the linked part alone. The copied detail is gone."""
        home = self.doc.GetElement(one.OwnerViewId)
        on = R._whole(self.doc.GetElement(list(one.GetTaggedLocalElementIds())[0]))
        right, move = self.view.RightDirection, None
        if home.Id == self.view.Id:
            move = DB.Transform.CreateTranslation(DB.XYZ(right.X * AWAY, right.Y * AWAY, right.Z * AWAY))
        new = [self.doc.GetElement(i) for i in self._do(u"copy it here with its detail", lambda: list(
            DB.ElementTransformUtils.CopyElements(home, List[DB.ElementId]([on.Id, one.Id]), self.view, move, DB.CopyPasteOptions())))]
        tags = [e for e in new if isinstance(e, DB.IndependentTag)]
        rest = [e.Id for e in new if not isinstance(e, DB.IndependentTag)]
        self.lines.append(u"  Revit made %d elements, %d of them keynotes" % (len(new), len(tags)))
        tag = tags[0] if tags else None
        self._read(u"the copy", tag)
        old = list(tag.GetTaggedReferences())
        self._do(u"add the linked part", lambda: tag.AddReferences(_refs(ref)))
        self._do(u"take the detail off", lambda: tag.RemoveReferences(_refs(*old)))

        def clear():
            for i in rest:
                if self.doc.GetElement(i) is not None:                 # a part goes with its detail
                    self.doc.Delete(i)
        self._do(u"delete the copied detail", clear)
        return tag

    def _place(self, tag):
        """its leader and its box, at the click. The way counts without it."""
        at = self.picked.GlobalPoint
        if at is None:
            self.lines.append(u"  Revit gave no point for the click.")
            return
        up, right = self.view.UpDirection, self.view.RightDirection

        def off(u, r):
            return DB.XYZ(at.X + up.X * u + right.X * r, at.Y + up.Y * u + right.Y * r, at.Z + up.Z * u + right.Z * r)

        def work():
            tag.HasLeader = True
            tag.LeaderEndCondition = DB.LeaderEndCondition.Free
            ref = list(tag.GetTaggedReferences())[0]
            tag.SetLeaderEnd(ref, at)
            tag.SetLeaderElbow(ref, off(0, 1.0))
            tag.TagHeadPosition = off(0, 2.0)
            return True
        if self._do(u"set its leader and its box", work, must=False):
            self.lines.append(u"  its leader and its box can be set")

    # ---- the ways -----------------------------------------------------------------------------
    def write(self):
        return self._write(self.user)

    def _user(self, ref):
        tag = self._brought(self.on_detail, ref)
        mine = self._read(u"on the linked part", tag)[3]
        shows = self._write(tag)
        self._place(tag)
        return self._read(u"at the end", tag)[3] and mine and shows

    def bring(self):
        try:
            ref = DB.Reference(self.part).CreateLinkReference(self.link)
        except Exception as ex:
            self.lines.append(u"  a reference from the part's id: refused. %s" % ex)
            return False
        return self._user(ref)

    def by_click(self):
        return self._user(self.picked)

    def element(self):
        one = R.seed(self.doc)
        if one is None:
            self.lines.append(u"  not tried: no element keynote sits on a detail in this model.")
            return False
        tag = self._brought(one, self.picked)
        source, _, text, mine = self._read(u"on the linked part", tag)
        code = R._type_code(self.link.GetLinkDocument(), self.part)
        if not code:
            self.lines.append(u"  the linked part's type has no keynote, so this can't be judged. Click a part that has one to know.")
        return bool(code) and mine and source == u"element" and code in text

    def alone(self):
        if self.on_link is None:
            self.lines.append(u"  not tried: no user keynote sits on a linked part in this view.")
            return False
        right = self.view.RightDirection
        move = DB.Transform.CreateTranslation(DB.XYZ(right.X * AWAY, right.Y * AWAY, right.Z * AWAY))
        new = self._do(u"copy the keynote by itself", lambda: list(DB.ElementTransformUtils.CopyElements(
            self.view, List[DB.ElementId]([self.on_link.Id]), self.view, move, DB.CopyPasteOptions())))
        tag = next((e for e in [self.doc.GetElement(i) for i in new] if isinstance(e, DB.IndependentTag)), None)
        self._read(u"the copy", tag)
        return self._write(tag)

    def run(self):
        kind = self.part.Category
        self.lines = [u"The linked part: %s, its type's keynote [%s]" % (
            R.name_of(kind) if kind is not None else u"no category", R._type_code(self.link.GetLinkDocument(), self.part)),
            u"User keynote by hand:"]
        for t in (self.on_detail, self.on_link):
            if t is not None:
                self._read(u"on a detail" if t is self.on_detail else u"on a linked part", t)
        for name, way in WAYS:
            self.lines += [u"", name]
            good, group = False, DB.TransactionGroup(self.doc, u"Poch\u00e9: keynote trial")
            group.Start()
            try:
                good = getattr(self, way)()
            except Stop:
                pass
            except Exception as ex:
                self.lines.append(u"  stopped: %s" % ex)
            finally:
                group.RollBack()
            self.lines.append(u"  RESULT: %s" % (u"it works" if good else u"no"))
            if good:
                self.good.append(name)
        return self.good


WAYS = [(u"1. Write another code on a user keynote", "write"),
        (u"2. Copy a user keynote onto the linked part", "bring"),
        (u"3. The same, from your click", "by_click"),
        (u"4. Copy an element keynote onto the linked part", "element"),
        (u"5. Copy a user keynote that is on a linked part", "alone")]
