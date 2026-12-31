# -*- coding: utf-8 -*-
"""A trial for the test project: which way gives a script a real element keynote (source Element, its code shown)?

A keynote that a script makes stays blank (see poche_details_revit). These ways start from one that a person placed by hand:
  move      a second part is added to that keynote, and the first one is taken off
  copy      the detail is copied with its keynote, the copied keynote goes to a part of the first detail, the copy goes
  bring     the detail is copied with its keynote to a new drafting view
  wake      a blank keynote after a reload of the keynote file, another tag type, and another part and back
Every step is committed before it is read, because a value read inside a transaction proves nothing. Each way runs in its
own transaction group that is rolled back, so nothing stays in the model.

API (Revit API 25.5):
  TransactionGroup.Start / RollBack, Transaction.Commit ................................... db-t.md
  ElementTransformUtils.CopyElements(view, ids, view, transform, options), CopyPasteOptions, Transform.CreateTranslation
  IndependentTag.GetTaggedReferences / AddReferences / RemoveReferences / Create, Element.ChangeTypeId, Document.Delete
  KeynoteTable.GetKeynoteTable, KeyBasedTreeEntryTable.Reload ............................. db-j-l.md
"""
from System.Collections.Generic import List
from pyrevit import DB

import poche_details_revit as R

AWAY = 10.0                                                          # feet, so a copy doesn't lie on the detail


class Stop(Exception):
    pass


class Trial(object):
    """lines: the report. good: the ways that ended with a real element keynote on the asked part."""
    def __init__(self, doc, spot):
        self.doc, self.spot, self.lines, self.good = doc, spot, [], []
        parts = [e for _, e in R._parts(doc, spot.detail)]
        mine = set(e.Id.ToString() for e in parts)
        self.hand = self.first = self.target = None
        for t in R._keynotes_in(doc, spot.view):
            ids = list(t.GetTaggedLocalElementIds())
            if len(ids) == 1 and ids[0].ToString() in mine and R._shown(t)[1] and R._source(t).lower() == u"element":
                self.hand, self.first = t, doc.GetElement(ids[0])
                break
        if self.hand is None:
            return
        code = R._code_on(self.first.Symbol)
        for e in parts:
            if R._code_on(e.Symbol) not in (u"", code):
                self.target = e
                break

    def missing(self):
        """what has to be there first, or None."""
        if self.hand is None:
            return u"Place one keynote by hand on a part of this detail: Annotate > Keynote > Element Keynote. It has to show its code."
        if self.target is None:
            return u"Another part of this detail needs a code too. Press Place Keynotes once, then try again."
        return None

    # ---- steps --------------------------------------------------------------------------------
    def _do(self, what, work):
        """one committed step. Stops this way when Revit refuses."""
        t = DB.Transaction(self.doc, u"Poch\u00e9 trial: %s" % what)
        t.Start()
        try:
            out = work()
            if t.Commit() != DB.TransactionStatus.Committed:
                raise Exception(u"Revit didn't keep it.")
            return out
        except Exception as ex:
            self.lines.append(u"  %s: refused. %s" % (what, ex))
            raise Stop()
        finally:
            R._back(t)

    def _read(self, what, tag, on=None):
        """writes down what a keynote shows. True when it is a real one, on this element alone (or on any, without one)."""
        if tag is None or not tag.IsValidObject:
            self.lines.append(u"  %s: the keynote is gone." % what)
            return False
        value, text = R._shown(tag)
        held = [self.doc.GetElement(i) for i in tag.GetTaggedLocalElementIds()]
        self.lines.append(u"  %s: source [%s], value [%s], text [%s], on %s" % (what, R._source(tag), value, text, u", ".join(
            u"%s [%s]" % (R.name_of(e.Symbol.Family), R._code_on(e.Symbol)) if isinstance(e, DB.FamilyInstance) else u"something else"
            for e in held) or u"nothing"))
        if len(held) != 1 or not isinstance(held[0], DB.FamilyInstance) or on is not None and held[0].Id != on.Id:
            return False
        code = R._code_on(held[0].Symbol)
        return bool(code) and code in text and R._source(tag).lower() == u"element"

    def _move(self, tag, on):
        old = list(tag.GetTaggedReferences())
        self._do(u"add the part", lambda: tag.AddReferences(List[DB.Reference]([DB.Reference(on)])))
        self._read(u"after adding the part", tag)
        self._do(u"take the first part off", lambda: tag.RemoveReferences(List[DB.Reference](old)))
        return self._read(u"after taking the first part off", tag, on)

    def _copied(self, view, move):
        """a copy of the detail and its keynote: (detail, keynote or None)."""
        ids = List[DB.ElementId]([self.spot.detail.Id, self.hand.Id])
        new = self._do(u"copy the detail with its keynote", lambda: list(DB.ElementTransformUtils.CopyElements(
            self.spot.view, ids, view, move, DB.CopyPasteOptions())))
        found = [self.doc.GetElement(i) for i in new]
        tags = [e for e in found if isinstance(e, DB.IndependentTag)]
        self.lines.append(u"  Revit made %d elements, %d of them keynotes" % (len(found), len(tags)))
        details = [e for e in found if isinstance(e, DB.FamilyInstance) and e.SuperComponent is None]
        return (details[0] if details else None), (tags[0] if tags else None)

    # ---- the ways -----------------------------------------------------------------------------
    def move(self):
        return self._move(self.hand, self.target)

    def copy(self):
        right = self.spot.view.RightDirection
        detail, tag = self._copied(self.spot.view, DB.Transform.CreateTranslation(DB.XYZ(right.X * AWAY, right.Y * AWAY, right.Z * AWAY)))
        self._read(u"the copied keynote", tag)
        if tag is None or not self._move(tag, self.target) or detail is None:
            return False
        self._do(u"delete the copied detail", lambda: self.doc.Delete(detail.Id))
        return self._read(u"after deleting the copied detail", tag, self.target)

    def bring(self):
        view = self._do(u"make a drafting view", lambda: R._view(self.doc, self.spot.view.Scale))
        return self._read(u"the keynote in the new view", self._copied(view, None)[1])

    def wake(self):
        doc, view, kind = self.doc, self.spot.view, self.hand.GetTypeId()
        p = self.hand.TagHeadPosition
        tag = self._do(u"make a new keynote", lambda: DB.IndependentTag.Create(
            doc, kind, view.Id, DB.Reference(self.target), True, DB.TagOrientation.Horizontal, p))
        if self._read(u"the new keynote", tag, self.target):
            return True
        others = [s for s in R.symbols(doc, DB.BuiltInCategory.OST_KeynoteTags) if s.Id != kind]

        def reload_():
            DB.KeynoteTable.GetKeynoteTable(doc).Reload(None)

        def retype():
            R._ready(others[0])
            tag.ChangeTypeId(others[0].Id)

        def away_and_back():
            mine, other = [List[DB.Reference]([DB.Reference(e)]) for e in (self.target, self.first)]
            tag.AddReferences(other)
            tag.RemoveReferences(mine)
            doc.Regenerate()
            tag.AddReferences(mine)
            tag.RemoveReferences(other)
        for what, work in [(u"reload the keynote file", reload_)] + ([(u"another tag type", retype)] if others else []) + \
                [(u"to another part and back", away_and_back)]:
            try:
                self._do(what, work)
            except Stop:
                continue
            if self._read(u"after: " + what, tag, self.target):
                return True
        return False

    def run(self):
        self.lines = [u"By hand:"]
        self._read(u"the keynote placed by hand", self.hand)
        self.lines.append(u"The part to reach: %s [%s]" % (R.name_of(self.target.Symbol.Family), R._code_on(self.target.Symbol)))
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
            self.lines.append(u"  RESULT: %s" % (u"a real element keynote" if good else u"no"))
            if good:
                self.good.append(name)
        return self.good


WAYS = [(u"1. Copy the detail with its keynote, then move the copied keynote", "copy"),
        (u"2. Move the keynote placed by hand to another part", "move"),
        (u"3. Bring the detail with its keynote to another view", "bring"),
        (u"4. Wake up a blank keynote", "wake")]
