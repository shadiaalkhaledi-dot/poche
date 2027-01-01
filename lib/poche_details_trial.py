# -*- coding: utf-8 -*-
"""A trial: can a script put keynotes on parts that sit in a linked model?

It starts from keynotes that a person placed by hand, because one that a script makes stays blank (see poche_details_revit).
  write     another code is written on a user keynote placed by hand
  bring     a user keynote is copied here with the detail it sits on, goes to the linked part, and gets another code
  picked    the same, with the reference that Revit gave for the click instead of one made from the part's id
  element   an element keynote is copied here and goes to the linked part: does it show the link's own code?
  alone     a user keynote that sits on a linked part in this view is copied by itself, and gets another code
  onward    the same copy goes to the linked part that was clicked, and gets another code
It is safe in a project that others work in: keynotes that someone else holds are never written on, only copied.
Every step is committed before it is read, because a value read inside a transaction proves nothing: the text decides. Each
way runs in its own transaction group that is rolled back, so nothing stays in the model. Links are only read.

API (Revit API 25.5):
  TransactionGroup.Start / RollBack, Transaction.Commit
  FilteredElementCollector(doc, view, link): what shows of a link in a view
  ExternalFileUtils.GetExternalFileReference(doc, id).GetAbsolutePath, ModelPathUtils.ConvertModelPathToUserVisiblePath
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
        self.on_detail = self.on_link = None
        used = {}
        for t in R._keynotes_in(doc):
            k = t.GetTypeId().ToString()
            used[k] = (used.get(k, (0,))[0] + 1, t.GetTypeId())
            try:
                self._seen(t)
            except Exception:                                        # one that Revit can't read is passed over
                continue
        self.tag = max(used.values(), key=lambda x: x[0])[1] if used else None     # the tag type this project uses most
        self.notes = P.open_notes(R.keynotes(doc))

    def _seen(self, t):
        """keeps the first user keynote on a linked part in this view, and the first on a detail item."""
        if R._source(t).lower() != u"user" or R._grouped(t) or not R._shown(t)[1]:
            return
        ids = list(t.GetTaggedElementIds())
        if len(ids) != 1:
            return
        if ids[0].LinkedElementId != NONE:
            if t.OwnerViewId == self.view.Id:
                self.on_link = self.on_link or t
            return
        on = self.doc.GetElement(ids[0].HostElementId)
        if isinstance(on, DB.FamilyInstance) and R._whole(on).OwnerViewId == t.OwnerViewId and not R._grouped(R._whole(on)):
            self.on_detail = self.on_detail or t

    def links(self):
        """names of the links that show a model part in this view. None when Revit can't say."""
        out = []
        try:
            for link in DB.FilteredElementCollector(self.doc, self.view.Id).OfClass(DB.RevitLinkInstance):
                if link.GetLinkDocument() is None:
                    continue
                for e in DB.FilteredElementCollector(self.doc, self.view.Id, link.Id).WhereElementIsNotElementType():
                    if e.Category is not None and e.Category.CategoryType == DB.CategoryType.Model:
                        out.append(R.name_of(link))
                        break
        except Exception:
            return None
        return out

    def missing(self):
        """what has to be there first: (title, words), or None."""
        first = u"One thing first"
        if self.view.ViewType in (DB.ViewType.DraftingView, DB.ViewType.DrawingSheet, DB.ViewType.Legend, DB.ViewType.ThreeD):
            return first, u"Open the section or the elevation that shows the linked parts, then try again."
        if self.links() == []:
            return u"No linked parts in this view", u"Everything that shows here is in this model, or its link is unloaded. Parts in this model take " \
                                                    u"normal element keynotes, so this trial isn't needed here."
        if self.on_link is None and self.on_detail is None:
            return first, u"Place one keynote by hand on a linked part in this view: Annotate > Keynote > User Keynote. Any code will do."
        if len(self.notes) < 2:
            return first, u"The keynote file needs two notes or more."
        return None

    def aim(self, picked):
        """the linked part that was clicked. False when Revit doesn't give it."""
        self.picked = picked
        self.link = self.doc.GetElement(picked.ElementId)
        home = self.link.GetLinkDocument() if isinstance(self.link, DB.RevitLinkInstance) else None
        self.part = home.GetElement(picked.LinkedElementId) if home is not None else None
        return self.part is not None

    def about(self):
        """the clicked part in words: its link, category, type and the keynote on its type."""
        home = self.link.GetLinkDocument()
        kind, type_ = self.part.Category, home.GetElement(self.part.GetTypeId())
        return [u"The linked part: %s, type %s" % (R.name_of(kind) if kind is not None else u"no category",
                                                   R.name_of(type_) if type_ is not None else u"none"),
                u"Its link: %s" % R.name_of(self.link),
                u"Its type's keynote: %s" % (R._type_code(home, self.part) or u"none"),
                u"Same keynote file as this model: %s" % self._same_file(home)]

    def _same_file(self, home):
        """an element keynote on a linked part only shows its code when both models point at the same file."""
        def path(doc):
            ref = DB.ExternalFileUtils.GetExternalFileReference(doc, DB.KeynoteTable.GetKeynoteTable(doc).Id)
            return DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(ref.GetAbsolutePath()).lower()
        try:
            return u"yes" if path(home) == path(self.doc) else u"no"
        except Exception:
            return u"Revit didn't say"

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
        code, words = next(((c, t) for c, t in self.notes if c != old and c not in shown and t not in shown), (None, None))
        if code is None:
            self.lines.append(u"  not tried: the keynote file has no other note to write.")
            raise Stop()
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
        """level, in the project's own tag, with its leader and its box at the click. The way counts without it."""
        self._do(u"make it level", lambda: R._level(tag), must=False)
        if self.tag is not None and tag.GetTypeId() != self.tag:
            self._do(u"give it the tag this project uses most", lambda: tag.ChangeTypeId(self.tag), must=False)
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
        mine = [t for t in (self.on_link, self.on_detail) if t is not None and not self._held_by_others(t)]
        if not mine:
            self.lines.append(u"  not tried: the keynote placed by hand isn't yours to change yet.")
            return False
        return self._write(mine[0])

    def _held_by_others(self, tag):
        """in a shared project: writing on one that isn't ours already would borrow it, and that stays after an undo."""
        return self.doc.IsWorkshared and DB.WorksharingUtils.GetCheckoutStatus(self.doc, tag.Id) != DB.CheckoutStatus.OwnedByCurrentUser

    def _user(self, ref):
        if self.on_detail is None:
            self.lines.append(u"  not tried: no user keynote sits on a detail item in this model.")
            return False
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
        return self._write(self._copied())

    def onward(self):
        ids = list(self.on_link.GetTaggedElementIds()) if self.on_link is not None else []
        if ids and ids[0].LinkedElementId == self.picked.LinkedElementId and ids[0].LinkInstanceId == self.picked.ElementId:
            self.lines.append(u"  not tried: you clicked the part that has the keynote already. Click another linked part to know.")
            return False
        tag = self._copied()
        old = list(tag.GetTaggedReferences())
        self._do(u"add the clicked part", lambda: tag.AddReferences(_refs(self.picked)))
        self._do(u"take the first part off", lambda: tag.RemoveReferences(_refs(*old)))
        shows = self._write(tag)
        self._place(tag)
        return self._read(u"at the end", tag)[3] and shows

    def _copied(self):
        """a copy of the keynote that sits on a linked part."""
        if self.on_link is None:
            self.lines.append(u"  not tried: no user keynote sits on a linked part in this view.")
            raise Stop()
        right = self.view.RightDirection
        move = DB.Transform.CreateTranslation(DB.XYZ(right.X * AWAY, right.Y * AWAY, right.Z * AWAY))
        new = self._do(u"copy the keynote by itself", lambda: list(DB.ElementTransformUtils.CopyElements(
            self.view, List[DB.ElementId]([self.on_link.Id]), self.view, move, DB.CopyPasteOptions())))
        tag = next((e for e in [self.doc.GetElement(i) for i in new] if isinstance(e, DB.IndependentTag)), None)
        self._read(u"the copy", tag)
        return tag

    def run(self):
        before = len(R._keynotes_in(self.doc))
        self.lines = self.about() + [u"Links with parts in this view: %s" % (u", ".join(self.links() or []) or u"Revit didn't say"),
                                     u"User keynote by hand:"]
        for t in (self.on_detail, self.on_link):
            if t is not None:
                self._read(u"on a detail" if t is self.on_detail else u"on a linked part", t)
                self.lines.append(u"    %s, %s" % (u"stands at an angle or upright" if R._upright(t) else u"level",
                                                   u"the tag this project uses most" if t.GetTypeId() == self.tag else u"not the tag this project uses most"))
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
        left = len(R._keynotes_in(self.doc)) - before
        self.lines += [u"", u"Left in the model: %s" % (u"nothing" if not left else u"%d keynotes, press Ctrl+Z" % left)]
        return self.good


WAYS = [(u"1. Write another code on a user keynote", "write"),
        (u"2. Copy a user keynote onto the linked part", "bring"),
        (u"3. The same, from your click", "by_click"),
        (u"4. Copy an element keynote onto the linked part", "element"),
        (u"5. Copy a user keynote that is on a linked part", "alone"),
        (u"6. Copy that one onto the part you clicked", "onward")]
