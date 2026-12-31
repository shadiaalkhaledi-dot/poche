# -*- coding: utf-8 -*-
"""Detail Starter and the open model: what is loaded, the sheets, the keynotes, and making the views.

sheets(doc) and the other readers only read. try_notes(doc, plan, one) places everything on views of its own, sees
which keynotes hold, and takes it all back. make(doc, plan, ...) is one transaction: views, details, keynotes, viewports
and the keynote list, or nothing at all.

Every keynote is an element keynote: it shows the code on the type of what it points at.
  PART    the nested part itself, once its family is shared. Its type in this project gets the code when it has none.
          A type that has another code already is left alone, because other drawings may show it
  POINT   a small loaded family that marks the place, with one type per code, where there is no part to point at
A keynote that a script makes from nothing has no Key Source and stays blank, and writing its value changes nothing in the
picture. What holds (Keynote Trial in Shadi's Revit, 2026-12-31): copy a real element keynote together with the detail it
sits on, add the wanted part to the copy, take its first part off, delete the copied detail. The copy is a real element
keynote: it follows its part and counts for a keynote legend. So a model needs one keynote placed by hand on a detail item,
once: seed(doc) finds it, and it is never changed.
A note that can't have either is left out, and the preview says why.

OnSheet(doc, sheet, set) reads which details a sheet holds and where, and make() with a Placed plan moves those and makes
the others.
place_here(doc, plan, one, spot) does the same for a detail that is placed already, in the view it is in.
Families are never loaded from here.

API (Revit API 25.5):
  ViewDrafting.Create, View.Scale / DetailLevel / ViewTemplateId / IsCategoryOverridable / SetCategoryOverrides,
  View.Outline / Origin (paper size, for drafting views: Revit has no transforms for those), Viewport.GetLabelOutline / LabelOffset /
  LabelLineLength,
  ViewSheet.GetAllViewports, Viewport.Create / SetBoxCenter / GetBoxOutline / CanAddViewToSheet,
  ViewSchedule.CreateKeynoteLegend ...................................................... db-u-v.md
  ItemFactoryBase.NewFamilyInstance(XYZ, FamilySymbol, View)
  Instance.GetTransform, Transform.OfPoint / Inverse, View.RightDirection / UpDirection .. db-g-i.md, db-t.md, db-u-v.md
  IndependentTag.GetTaggedLocalElementIds, FamilyInstance.SuperComponent, ViewSheet.GetAllPlacedViews
  FamilyInstance.GetSubComponentIds / Symbol, LocationPoint.Point, SubTransaction ........ db-f.md, db-j-l.md, db-s.md
  FamilySymbol.IsActive / Activate, Family.GetFamilySymbolIds, ElementType.Duplicate ..... db-e.md, db-f.md
  ElementTransformUtils.CopyElements(view, ids, view, transform, options), Transform.CreateTranslation . db-e.md, db-t.md
  IndependentTag.GetTaggedReferences / AddReferences / RemoveReferences / HasLeader, LeaderEndCondition,
  SetLeaderEnd, SetLeaderElbow, TagHeadPosition .......................................... db-g-i.md
  KeynoteTable.GetKeynoteTable, KeyBasedTreeEntryTable.GetKeyBasedTreeEntries ............ db-j-l.md
  Viewport.GetLabelOutline / GetProjectionToSheetTransform / GetBoxCenter, View.GetModelToProjectionTransforms,
  TransformWithBoundary.GetModelToProjectionTransform, ScheduleSheetInstance.Point ........ db-u-v.md, db-t.md, db-s.md
  Element.Geometry(Options with View), GeometryInstance.GetInstanceGeometry, Line ......... db-e.md, db-g-i.md
  ScheduleSheetInstance.Create, ScheduleDefinition.IsFilteredBySheet / CategoryId ........ db-s.md
  BuiltInParameter.KEY_VALUE / KEYNOTE_NUMBER / KEY_SOURCE_PARAM, IndependentTag.TagText . db-b-c.md, db-g-i.md
  BuiltInParameter.KEYNOTE_PARAM / VIEW_DESCRIPTION, OST_KeynoteTags ......... db-b-c.md
  WorksharingUtils.GetCheckoutStatus, CheckoutStatus.OwnedByOtherUser, Element.DesignOption db-u-v.md, db-b-c.md, db-e.md
  IndependentTag.TagOrientation / RotationAngle, Element.BoundingBox(View) .............................. db-g-i.md, db-e.md
  Element.IsValidType / ChangeTypeId, TransactionGroup.Assimilate ........................ db-e.md, db-t.md
"""
from System.Collections.Generic import List
from pyrevit import DB

from poche_names import name_of
import poche_details as P

MM = 304.8
AWAY = 10.0                                                          # feet, so a copied detail doesn't lie on the first
POINT_FAMILY = u"DET_01_Keynote Point"
NO_SEED = u"Place one keynote by hand first: Annotate > Keynote > Element Keynote, on any part of a detail. Poch\u00e9 copies it, so once per model is enough."
PART, POINT = P.PART, P.POINT
LIST_NAME = u"Keynotes by sheet"
GREY = (107, 111, 118)
A1 = (841.0, 594.0)


def _at(x, y):
    """mm to Revit's feet."""
    return DB.XYZ(x / MM, y / MM, 0)


# ---- reading -------------------------------------------------------------------------------
def symbols(doc, category):
    return list(DB.FilteredElementCollector(doc).OfClass(DB.FamilySymbol).OfCategory(category))


def loaded(doc):
    """{(family, type): FamilySymbol} of the detail items in the model."""
    return dict(((name_of(s.Family), name_of(s)), s) for s in symbols(doc, DB.BuiltInCategory.OST_DetailComponents))


def is_break(family):
    """does a family's name read as a break line?"""
    return u"break" in family.lower() and u"breaker" not in family.lower()


def break_lines(doc):
    """[(FamilySymbol, how many times it is placed)] of the loaded detail items that read as a break line, the most used first."""
    mine = dict((s.Id.ToString(), [s, 0]) for (f, t), s in loaded(doc).items()
                if is_break(f))
    if mine:
        for e in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_DetailComponents).WhereElementIsNotElementType():
            k = e.GetTypeId().ToString()
            if k in mine:
                mine[k][1] += 1
    return sorted([tuple(x) for x in mine.values()], key=lambda x: (-x[1], name_of(x[0].Family), name_of(x[0])))


def view_names(doc):
    return set(name_of(v) for v in DB.FilteredElementCollector(doc).OfClass(DB.View))


def sheets(doc):
    """[(id text, number, name, how many views)], by number."""
    out = []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        if not s.IsPlaceholder:
            out.append((s.Id.ToString(), s.SheetNumber, name_of(s), len(list(s.GetAllViewports()))))
    return sorted(out, key=lambda s: s[1])


def sheet_by(doc, key):
    return next((s for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet) if s.Id.ToString() == key), None)


def keynotes(doc):
    """[(code, text, code of its title)]"""
    table = DB.KeynoteTable.GetKeynoteTable(doc)
    if table is None:
        return []
    return [(e.Key or u"", e.KeynoteText or u"", e.ParentKey or u"") for e in table.GetKeyBasedTreeEntries()]


def _box(low, high):
    return low.X * MM, low.Y * MM, high.X * MM, high.Y * MM


def _legend(doc, schedule):
    """is it a keynote list that shows only what is on its sheet?"""
    try:
        d = schedule.Definition
        return d.CategoryId == DB.ElementId(DB.BuiltInCategory.OST_KeynoteTags) and d.IsFilteredBySheet \
            and not schedule.IsTemplate and not schedule.IsInternalKeynoteSchedule
    except Exception:
        return False


class Paper(object):
    """a sheet as it is: corner and size in mm, what is on it (from that corner), and whether it has a keynote list."""
    def __init__(self, doc, sheet):
        self.sheet, self.list_there = sheet, False
        frames = [b.get_BoundingBox(sheet) for b in DB.FilteredElementCollector(doc, sheet.Id)
                  .OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType()]
        frames = [_box(f.Min, f.Max) for f in frames if f is not None]
        x0, y0, x1, y1 = max(frames, key=lambda f: (f[2] - f[0]) * (f[3] - f[1])) if frames else (0.0, 0.0) + A1
        self.corner, self.size, self.taken = (x0, y0), (x1 - x0, y1 - y0), []
        for vid in sheet.GetAllViewports():
            o = doc.GetElement(vid).GetBoxOutline()
            self._take(_box(o.MinimumPoint, o.MaximumPoint))
        for s in DB.FilteredElementCollector(doc, sheet.Id).OfClass(DB.ScheduleSheetInstance):
            if s.IsTitleblockRevisionSchedule:
                continue
            b = s.get_BoundingBox(sheet)
            if b is not None:
                self._take(_box(b.Min, b.Max))
            if _legend(doc, doc.GetElement(s.ScheduleId)):
                self.list_there = True

    def _take(self, b):
        x, y = self.corner
        self.taken.append((b[0] - x, b[1] - y, b[2] - x, b[3] - y))

    def at(self, x, y):
        return _at(x + self.corner[0], y + self.corner[1])


# ---- small steps, all inside a transaction ----------------------------------------------------
def _ready(symbol):
    if not symbol.IsActive:
        symbol.Activate()
        symbol.Document.Regenerate()                                 # its geometry is empty until then
    return symbol


def _drafting_type(doc):
    for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType):
        if t.ViewFamily == DB.ViewFamily.Drafting:
            return t.Id
    raise Exception(u"This model has no drafting view type.")


def _soft(doc, said, what, work):
    """a step that a detail can do without. When Revit refuses, it is taken back and noted, and the rest goes on."""
    s = DB.SubTransaction(doc)
    s.Start()
    try:
        out = work()
        s.Commit()
        return out
    except Exception as ex:
        _back(s)
        said.append(u"Skipped: %s. %s" % (what, u" ".join((u"%s" % ex).split())))
        return None


def _set(e, name, value):
    setattr(e, name, value)
    return True


def _view(doc, scale, said):
    view = DB.ViewDrafting.Create(doc, _drafting_type(doc))
    if view.ViewTemplateId != DB.ElementId.InvalidElementId:       # a template would hold the scale and the detail level
        _soft(doc, said, u"no view template", lambda: _set(view, "ViewTemplateId", DB.ElementId.InvalidElementId))
    _soft(doc, said, u"scale 1 : %d" % scale, lambda: _set(view, "Scale", int(scale)))
    _soft(doc, said, u"detail level Fine", lambda: _set(view, "DetailLevel", DB.ViewDetailLevel.Fine))
    return view


def _grey(view):
    """keynotes in grey, where the view lets a category have its own look."""
    c = DB.ElementId(DB.BuiltInCategory.OST_KeynoteTags)
    if not view.IsCategoryOverridable(c):
        raise Exception(u"This view doesn't take a colour for keynotes.")
    look = DB.OverrideGraphicSettings()
    look.SetProjectionLineColor(DB.Color(*GREY))
    view.SetCategoryOverrides(c, look)


def _point_types(doc):
    """{type name: FamilySymbol} of the keynote point family, empty when it isn't loaded."""
    return dict((t, s) for (f, t), s in loaded(doc).items() if f == POINT_FAMILY)


def _point_symbol(doc, code):
    """the keynote point's type for a code, made when it isn't there."""
    types = _point_types(doc)
    symbol = types.get(code) or types[sorted(types)[0]].Duplicate(code)
    p = symbol.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM)
    if p.AsString() != code:
        p.Set(code)
    return _ready(symbol)


def _parts(doc, detail):
    """[((family, type), instance)] of the shared parts inside a placed detail, however deep."""
    out, ids = [], list(detail.GetSubComponentIds())
    while ids:
        e = doc.GetElement(ids.pop(0))
        if isinstance(e, DB.FamilyInstance):
            out.append(((name_of(e.Symbol.Family), name_of(e.Symbol)), e))
            ids += list(e.GetSubComponentIds())
    return out


class Flat(object):
    """a detail that sits at zero in its own view: its mm are the view's."""
    def at(self, x, y):
        return _at(x, y)

    def back(self, point):
        return point.X * MM, point.Y * MM


class On(Flat):
    """a detail as someone placed it, anywhere in a view."""
    def __init__(self, detail):
        self.way = detail.GetTransform()

    def at(self, x, y):
        return self.way.OfPoint(_at(x, y))

    def back(self, point):
        return Flat.back(self, self.way.Inverse.OfPoint(point))

    def upright(self, view):
        """does it stand as it was drawn, not turned or flipped?"""
        return self.way.BasisX.DotProduct(view.RightDirection) > 0.999 and self.way.BasisY.DotProduct(view.UpDirection) > 0.999


FLAT = Flat()


def _nearest(parts, note, place):
    """the part a note is about. When the detail has it more than once: the one nearest to where the note points."""
    mine = [e for key, e in parts if key == tuple(note[u"part"])]

    def far(e):
        p = getattr(e.Location, "Point", None)
        if p is None:
            return 1e12
        x, y = place.back(p)
        return (x - note[u"at"][0]) ** 2 + (y - note[u"at"][1]) ** 2
    return min(mine, key=far) if mine else None


def _read(e, which):
    """a parameter as text, empty when Revit has none."""
    p = e.get_Parameter(which)
    return ((p.AsString() or p.AsValueString() or u"") if p is not None else u"").strip()


def _code_on(symbol):
    """the code on a family's type."""
    return _read(symbol, DB.BuiltInParameter.KEYNOTE_PARAM)


def _shown(tag):
    """(code, text) as Revit gives them for a keynote. Both may be empty."""
    try:
        text = (tag.TagText or u"").strip()
    except Exception:                                                # Revit raises when it has no text to give
        text = u""
    return _read(tag, DB.BuiltInParameter.KEY_VALUE) or _read(tag, DB.BuiltInParameter.KEYNOTE_NUMBER), text


def _source(tag):
    return _read(tag, DB.BuiltInParameter.KEY_SOURCE_PARAM)


def _real(tag, code):
    """True for an element keynote that shows this code. Only sure after a commit."""
    value, text = _shown(tag)
    return bool(code) and value == code and bool(text) and _source(tag).lower() == u"element"


def _keynotes_in(doc, view=None):
    """the keynote tags. A project can have other things in that category too, such as family instances: those don't count."""
    found = DB.FilteredElementCollector(doc, view.Id) if view is not None else DB.FilteredElementCollector(doc)
    return [t for t in found.OfClass(DB.IndependentTag).OfCategory(DB.BuiltInCategory.OST_KeynoteTags).WhereElementIsNotElementType()
            if isinstance(t, DB.IndependentTag)]


def _on_ids(tag):
    """ids of what a tag sits on in this model. None for a tag on a link, or one that Revit can't read."""
    try:
        return list(tag.GetTaggedLocalElementIds())
    except Exception:
        return []


def _theirs(doc, e):
    """does another person hold it, as far as this computer knows? Those are left alone."""
    try:
        return doc.IsWorkshared and DB.WorksharingUtils.GetCheckoutStatus(doc, e.Id) == DB.CheckoutStatus.OwnedByOtherUser
    except Exception:
        return False


def _type_code(doc, e):
    kind = doc.GetElement(e.GetTypeId()) if e is not None else None
    return _code_on(kind) if kind is not None else u""


def _whole(e):
    """the detail that a nested part belongs to, or the element itself."""
    while isinstance(e, DB.FamilyInstance) and e.SuperComponent is not None:
        e = e.SuperComponent
    return e


def _grouped(e):
    """in a group or a design option: a copy of it would bring trouble."""
    return e.GroupId is not None and e.GroupId != DB.ElementId.InvalidElementId or e.DesignOption is not None


def _can_copy(doc, t):
    """(the code on the part it sits on) for an element keynote on a detail item in its own view, else None. The quick checks
    come first: a big model has thousands of keynotes."""
    if _source(t).lower() != u"element" or _grouped(t):
        return None
    ids = _on_ids(t)
    on = doc.GetElement(ids[0]) if len(ids) == 1 else None
    if not isinstance(on, DB.FamilyInstance) or _whole(on).OwnerViewId != t.OwnerViewId or _grouped(_whole(on)):
        return None
    return _type_code(doc, on)


LOOK = {}                                                            # "tag": the tag type that the copies get, when it isn't the seed's own. "size": its box


def seed(doc, view=None, homes=()):
    """a real element keynote on a detail item, to copy: from this view if it has one, else from any. None without.
    One whose part has lost its code, because its family was loaded again, still does when there is no other.
    From the whole model it is one with the tag that the project uses most, and then one in a drafting view.
    homes: ids of the views with our own details. Their tags may come from another project, so they don't count for the most used.
    When the project's own tag sits on no detail item, another is copied, and the copies get the project's type (LOOK).
    It only reads. A keynote that can't be read is passed over."""
    spare = None
    LOOK.clear()
    for where in ([view, None] if view is not None else [None]):
        tags, used, best = _keynotes_in(doc, where), {}, None
        for t in [t for t in tags if t.OwnerViewId.ToString() not in homes] or tags:
            k = t.GetTypeId().ToString()
            used[k] = used.get(k, 0) + 1
            if best is None or used[k] > used[best.ToString()]:
                best = t.GetTypeId()

        def found(t):
            if where is None and used.get(t.GetTypeId().ToString(), 0) < used[best.ToString()]:
                LOOK["tag"] = best
            return t
        drafting = set(v.Id.ToString() for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewDrafting))
        for t in sorted(tags, key=lambda t: (-used.get(t.GetTypeId().ToString(), 0), t.OwnerViewId.ToString() not in drafting)):
            try:
                code = _can_copy(doc, t)
                if code is not None and _real(t, code):
                    return found(t)
            except Exception:
                continue
            if spare is None and code is not None:
                spare = found(t)
    return spare


def where(doc, one):
    """the seed in words, for the report."""
    kind = doc.GetElement(one.GetTypeId())
    line = u"%s in %s, %s" % (_shown(one)[0], name_of(doc.GetElement(one.OwnerViewId)), name_of(kind.Family))
    if LOOK.get("tag") is not None:
        kind = doc.GetElement(LOOK["tag"])
        line += u". The copies get the tag this project uses most: %s, %s" % (name_of(kind.Family), name_of(kind))
    return line


def what_is_there(doc, view):
    """a line per keynote in a view, for the report: what Revit says about it."""
    out = []
    for t in _keynotes_in(doc, view):
        on = [doc.GetElement(i) for i in _on_ids(t)]
        out.append(u"code [%s], text [%s], key source [%s], on %s" % (_shown(t) + (_source(t), u", ".join(
            u"%s with keynote [%s]" % (name_of(e.Symbol.Family) if isinstance(e, DB.FamilyInstance) else u"something else",
                                       _type_code(doc, e)) for e in on) or u"nothing")))
    return out


def _clear(doc, view, parts):
    """takes the blank keynotes that earlier runs left on these parts away. Returns how many."""
    mine, gone = set(e.Id.ToString() for _, e in parts), 0
    for tag in _keynotes_in(doc, view):
        if not _source(tag) and not _shown(tag)[1] and mine & set(i.ToString() for i in _on_ids(tag)) and not _theirs(doc, tag):
            doc.Delete(tag.Id)
            gone += 1
    return gone


def _copy(doc, one, view, on):
    """a real element keynote on this element: a copy of the seed, which stays as it is. Nothing else of the copy stays."""
    home = doc.GetElement(one.OwnerViewId)
    ids = List[DB.ElementId]([_whole(doc.GetElement(list(one.GetTaggedLocalElementIds())[0])).Id, one.Id])
    right, move = view.RightDirection, None
    if home.Id == view.Id:
        move = DB.Transform.CreateTranslation(DB.XYZ(right.X * AWAY, right.Y * AWAY, right.Z * AWAY))
    new = [doc.GetElement(i) for i in DB.ElementTransformUtils.CopyElements(home, ids, view, move, DB.CopyPasteOptions())]
    tags = [e for e in new if isinstance(e, DB.IndependentTag)]
    if len(tags) != 1:
        raise Exception(u"Revit didn't copy the keynote.")
    tag, rest = tags[0], [e.Id for e in new if not isinstance(e, DB.IndependentTag)]
    doc.Regenerate()
    old = list(tag.GetTaggedReferences())
    tag.AddReferences(List[DB.Reference]([DB.Reference(on)]))
    doc.Regenerate()
    tag.RemoveReferences(List[DB.Reference](old))
    doc.Regenerate()
    for i in rest:
        if doc.GetElement(i) is not None:                             # a part goes with its detail
            doc.Delete(i)
    if [i for i in rest if doc.GetElement(i) is not None] or not tag.IsValidObject:
        raise Exception(u"Revit didn't take the copied detail away.")
    if LOOK.get("tag") is not None and tag.IsValidType(LOOK["tag"]):
        tag.ChangeTypeId(LOOK["tag"])
        doc.Regenerate()
    return tag


class Swap(object):
    """a part's type that holds a code which says something else here. old, new: codes. now: what the old one says in this project,
    empty when it isn't there. other: how many times the type is used outside our details."""
    def __init__(self, symbol, part, old, new, now, other):
        self.symbol, self.part, self.old, self.new, self.now, self.other = symbol, part, old, new, now, other


def wrong_codes(doc, s, views, matches, table, ours):
    """codes from another project on the parts of these details: ([Swap], [in words, where the note has no code here to put instead]).
    ours: the families of our details. A code whose text is one of our wordings for the note is right. It only reads."""
    have, says, held, stale = loaded(doc), dict(table), {}, {}
    for v in views:
        for n in v[u"notes"]:
            part, m = tuple(n.get(u"part") or ()), matches.get(n[u"note"])
            symbol = have.get(part) if part else None
            old = _code_on(symbol) if symbol is not None else u""
            if not old or m is None or m.state == P.OFF or m.code == old:
                continue
            note, now = s[u"notes"][n[u"note"]], says.get(old, u"")
            if now and P.plain(now) in [P.plain(x) for x in [m.text, note[u"text"]] + list(note.get(u"also") or [])]:
                continue
            if not m.code:
                stale[part] = u"%s, %s still holds %s, %s. Its note isn't in the keynote file, so there is no code to put instead." % (
                    part + (old, u"which says %s here" % now if now else u"which isn't in this project"))
            elif _theirs(doc, symbol):
                stale[part] = u"%s, %s holds %s instead of %s, and another person is working on it." % (part + (old, m.code))
            elif part not in held:
                held[part] = Swap(symbol, part, old, m.code, now, 0)
    if held:
        kinds = dict((x.symbol.Id.ToString(), x) for x in held.values())
        for e in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_DetailComponents).WhereElementIsNotElementType():
            swap = kinds.get(e.GetTypeId().ToString())
            if swap is not None and (not isinstance(e, DB.FamilyInstance) or name_of(_whole(e).Symbol.Family) not in ours):
                swap.other += 1
    return [held[k] for k in sorted(held)], [stale[k] for k in sorted(stale) if k not in held]


def with_codes(doc, swaps, work, keep=False):
    """does work() with these codes replaced. Without keep, all of it is taken back after. With keep it is one undo step, or nothing."""
    if not swaps:
        return work()
    group = DB.TransactionGroup(doc, u"Poch\u00e9: keynotes on a detail")
    group.Start()
    try:
        put_codes(doc, swaps)
        out = work()
        if keep:
            group.Assimilate()
        return out
    finally:
        _back(group)


def put_codes(doc, swaps):
    """the new codes on the parts' types, in a step of its own."""
    if not swaps:
        return
    t = DB.Transaction(doc, u"Poch\u00e9: this project's codes on the parts")
    t.Start()
    try:
        for x in swaps:
            x.symbol.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM).Set(x.new)
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the new codes.")
    finally:
        _back(t)


def _on_part(parts, note, code, place):
    """the part to tag, its type holding the code. Raises in words when it can't be."""
    if not note.get(u"part"):
        raise Exception(u"It has no part of its own.")
    part = _nearest(parts, note, place)
    if part is None:
        raise Exception(u"%s isn't a shared family yet." % note[u"part"][0])
    has = _code_on(part.Symbol)
    if has and has != code:
        raise Exception(u"%s, %s has keynote %s already." % (tuple(note[u"part"]) + (has,)))
    if not has:
        if _theirs(part.Symbol.Document, part.Symbol):
            raise Exception(u"Another person is working on %s, %s." % tuple(note[u"part"]))
        part.Symbol.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM).Set(code)
    return part


def _on_point(doc, view, note, code, place):
    if not _point_types(doc):
        raise Exception(u"%s isn't loaded." % POINT_FAMILY)
    return doc.Create.NewFamilyInstance(place.at(*note[u"at"]), _point_symbol(doc, code), view)


def _upright(tag):
    """does its text stand on its side, or at an angle?"""
    way = tag.TagOrientation
    return way == DB.TagOrientation.Vertical or way == DB.TagOrientation.AnyModelDirection and abs(tag.RotationAngle) > 0.001


def _level(tag):
    """a copy keeps the direction and the angle of the keynote it comes from: both go. The angle can only be set while the
    direction is free, and a level tag has none."""
    if tag.TagOrientation == DB.TagOrientation.AnyModelDirection:
        tag.RotationAngle = 0.0
    if tag.TagOrientation != DB.TagOrientation.Horizontal:
        tag.TagOrientation = DB.TagOrientation.Horizontal
    return True


def _tag_size(doc, view, tag):
    """(wide, high) of this keynote's box in paper mm, measured once without its leader. What the plan expects when Revit gives none."""
    if "size" not in LOOK:
        LOOK["size"] = P.TAG, P.ROW
        s = DB.SubTransaction(doc)
        s.Start()
        try:
            tag.HasLeader = False
            doc.Regenerate()
            b = tag.get_BoundingBox(view)
            d, k = b.Max.Subtract(b.Min), MM / float(view.Scale)
            wide, high = abs(d.DotProduct(view.RightDirection)) * k, abs(d.DotProduct(view.UpDirection)) * k
            if 1 < wide < 60 and 1 < high < 30:
                LOOK["size"] = wide, high
        except Exception:
            pass
        _back(s)
    return LOOK["size"]


def turn(doc, tags, said):
    """upright keynotes made level, each where it is. Returns how many."""
    t, n = DB.Transaction(doc, u"Poch\u00e9: level keynotes"), 0
    t.Start()
    try:
        for tag in tags:
            n += 1 if _soft(doc, said, u"turning keynote %s" % _shown(tag)[0],
                            lambda: _level(tag)) else 0
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the level keynotes.")
        return n
    finally:
        _back(t)


def _tag(doc, view, on, one, code, place, start, corner, end, head):
    """one keynote on an element, and a check of its source and place. start, corner, end and head in mm."""
    doc.Regenerate()
    tag = _copy(doc, one, view, on)
    _level(tag)
    half = _tag_size(doc, view, tag)[0] / 2.0 * view.Scale
    head = end[0] + (half if head[0] > end[0] else -half), head[1]
    if not tag.HasLeader:
        tag.HasLeader = True
    ref = DB.Reference(on)
    if tag.CanLeaderEndConditionBeAssigned(DB.LeaderEndCondition.Free):
        tag.LeaderEndCondition = DB.LeaderEndCondition.Free
    tag.TagHeadPosition = place.at(*head)
    if tag.LeaderEndCondition == DB.LeaderEndCondition.Free:
        tag.SetLeaderEnd(ref, place.at(*start))
    middle = corner or ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
    tag.SetLeaderElbow(ref, place.at(*middle))                            # on the line itself for a straight leader
    doc.Regenerate()
    if _source(tag).lower() != u"element":
        raise Exception(u"Revit made a keynote with the source %s." % (_source(tag) or u"empty"))
    if _code_on(on.Symbol) != code:
        raise Exception(u"The part's type didn't keep %s." % code)
    ids = [i.ToString() for i in tag.GetTaggedLocalElementIds()]
    if ids != [on.Id.ToString()]:
        landed = [doc.GetElement(i) for i in tag.GetTaggedLocalElementIds()]
        raise Exception(u"The keynote landed on %s instead of %s." % (
            u", ".join(name_of(e.Symbol.Family) if isinstance(e, DB.FamilyInstance) else u"something else" for e in landed) or u"nothing",
            name_of(on.Symbol.Family)))
    return tag


def _note(doc, view, parts, note, code, one, way, v, place=FLAT):
    on = _on_part(parts, note, code, place) if way == PART else _on_point(doc, view, note, code, place)
    return _tag(doc, view, on, one, code, place, *P.leader(v, note))


def _draw(doc, v, said):
    """a view with its detail: (view, the shared parts in it)."""
    view = _view(doc, v[u"scale"], said)
    detail = doc.Create.NewFamilyInstance(_at(0, 0), _ready(loaded(doc)[(v[u"family"], v[u"type"])]), view)
    doc.Regenerate()
    return view, _parts(doc, detail)


def _back(t):
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()


def _try(doc, view, parts, note, code, one, v, place):
    """(PART, POINT or None, [why not])"""
    said = []
    for way in (PART, POINT):
        s = DB.SubTransaction(doc)
        s.Start()
        try:
            _note(doc, view, parts, note, code, one, way, v, place)
            s.Commit()
            return way, said
        except Exception as ex:
            said.append(u"%s" % ex)
            _back(s)
    return None, said


def try_notes(doc, plan, one):
    """finds out what each keynote can sit on: plan.ways, and plan.why for the ones left out. Nothing stays in the model."""
    ways, why = {}, []
    plan.ways, plan.why = None, why                                  # what was said so far, also when Revit stops it half way
    t = DB.Transaction(doc, u"Poch\u00e9: try the keynotes")
    t.Start()
    try:
        for i, v in plan.fresh():
            if i in plan.loose:
                continue
            try:
                view, parts = _draw(doc, v, [])
            except Exception as ex:                                  # make() leaves this one out, and says so
                why.append((v[u"title"], u"Every note", [u"%s" % ex]))
                continue
            for k, note, code in plan.tags(i):
                way, said = _try(doc, view, parts, note, code, one, v, FLAT)
                if way:
                    ways[(i, k)] = way
                else:
                    why.append((v[u"title"], plan.matches[note[u"note"]].text, said))
    finally:
        _back(t)
    plan.ways = ways


def _keynote_list(doc):
    """a keynote list that shows only its own sheet: the project's, or a new one."""
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule):
        if _legend(doc, s):
            return s
    names, name, n = view_names(doc), LIST_NAME, 2
    new = DB.ViewSchedule.CreateKeynoteLegend(doc)
    new.Definition.IsFilteredBySheet = True
    while name in names:
        name, n = u"%s %d" % (LIST_NAME, n), n + 1
    new.Name = name
    return new


class Made(object):
    def __init__(self):
        self.views, self.tags, self.blank, self.list, self.said = [], 0, 0, None, []
        self.left = []                                               # details that Revit refused, with the reason


# ---- making --------------------------------------------------------------------------------
def _on_sheet(port, view, point):
    """where a point of a view lands on its sheet, in mm. Revit has no transforms for a drafting view: there the middle of the
    view's own outline, in paper size, is the middle of its box on the sheet."""
    try:
        first = list(view.GetModelToProjectionTransforms())[0].GetModelToProjectionTransform()
        p = port.GetProjectionToSheetTransform().OfPoint(first.OfPoint(point))
        return p.X * MM, p.Y * MM
    except Exception:
        o, zero, middle, s = view.Outline, view.Origin, port.GetBoxCenter(), float(view.Scale)
        d = DB.XYZ(point.X - zero.X, point.Y - zero.Y, point.Z - zero.Z)
        x, y = d.DotProduct(view.RightDirection) / s, d.DotProduct(view.UpDirection) / s
        return (middle.X + x - (o.Min.U + o.Max.U) / 2.0) * MM, (middle.Y + y - (o.Min.V + o.Max.V) / 2.0) * MM


def _port_box(port):
    """a view on its sheet with its title: (left, bottom, right, top) in mm."""
    o = port.GetBoxOutline()
    box = _box(o.MinimumPoint, o.MaximumPoint)
    try:
        o = port.GetLabelOutline()
        low = _box(o.MinimumPoint, o.MaximumPoint)
        if low[2] > low[0]:
            box = (min(box[0], low[0]), min(box[1], low[1]), max(box[2], low[2]), max(box[3], low[3]))
    except Exception:                                                # a view without a title
        pass
    return box


def _shift(port, dx, dy):
    c = port.GetBoxCenter()
    port.SetBoxCenter(DB.XYZ(c.X + dx / MM, c.Y + dy / MM, 0))


def _settle(paper, port, view, point, to):
    """moves a view on its sheet until this point of it is where the plan has it."""
    x, y = _on_sheet(port, view, point)
    _shift(port, to[0] + paper.corner[0] - x, to[1] + paper.corner[1] - y)


def _on_number(view):
    """" It is on sheet A-1." when Revit says so, else nothing."""
    number = _read(view, DB.BuiltInParameter.VIEWER_SHEET_NUMBER)
    return u" It is on sheet %s." % number if any(c.isdigit() for c in number) else u""


def _about(doc, sheet, view, title, how):
    """a view in a line for the report: how many elements it has, its sheet, and whether Revit says it can go on this one."""
    try:
        count = len(list(DB.FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType()))
        yes = DB.Viewport.CanAddViewToSheet(doc, sheet.Id, view.Id)
        return u"%s: %s %s (%s), %d elements.%s Revit says it %s go on this sheet." % (
            title, how, name_of(view), view.ViewType, count, _on_number(view) or u" It is on no sheet.", u"can" if yes else u"can't")
    except Exception as ex:
        return u"%s: %s %s. %s" % (title, how, name_of(view), ex)


def _title(doc, port, left, bottom, wide):
    """a view's title on its sheet: where its lower left corner sits and how wide it is with its circle, in mm."""
    o = port.GetLabelOutline()
    if o.MaximumPoint.X - o.MinimumPoint.X <= 0:                     # this kind of viewport shows no title
        return
    port.LabelLineLength = wide / MM
    doc.Regenerate()
    o = port.GetLabelOutline()
    more = o.MaximumPoint.X - o.MinimumPoint.X - wide / MM           # the circle beside the line
    if 0 < more < wide / MM / 2:
        port.LabelLineLength = wide / MM - more
        doc.Regenerate()
    o, now = port.GetLabelOutline(), port.LabelOffset
    port.LabelOffset = DB.XYZ(now.X + left / MM - o.MinimumPoint.X, now.Y + bottom / MM - o.MinimumPoint.Y, 0)
    doc.Regenerate()


def _off_sheet(doc, sheet, s, homes):
    """where the details of a set are, besides this sheet: ({title: (view, detail)} that Poché made and is on no sheet, [in words, on another sheet],
    titles of both that still need their keynotes, [a line for the report on each view]). homes gets the id of every view that holds one. One keynote is the one to copy; two or more are someone's choice.
    A view that a person made is left as it is: it may hold the keynote to copy, or other work."""
    titles, on = dict((v[u"family"], v[u"title"]) for v in s[u"views"]), {}
    for x in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        for i in x.GetAllPlacedViews():
            on[i.ToString()] = x
    loose, other, bare, here, no, seen = {}, [], [], set(), {}, []
    kinds = set(k.Id.ToString() for (f, _), k in loaded(doc).items() if f in titles)
    for e in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_DetailComponents).WhereElementIsNotElementType():
        if e.GetTypeId().ToString() not in kinds or not isinstance(e, DB.FamilyInstance) or e.SuperComponent is not None:
            continue
        title, view = titles[name_of(e.Symbol.Family)], doc.GetElement(e.OwnerViewId)
        home = on.get(view.Id.ToString()) if view is not None else None
        homes.add(e.OwnerViewId.ToString())
        if view is None or view.IsTemplate or isinstance(view, DB.ViewSheet):
            continue
        seen.append(_about(doc, sheet, view, title, u"found in"))
        few = sum(1 for t in _keynotes_in(doc, view) if _shown(t)[1]) < 2
        if home is None:
            if not name_of(view).startswith(u"%s - %s" % (s[u"name"], title)):
                continue
            if DB.Viewport.CanAddViewToSheet(doc, sheet.Id, view.Id):
                if title not in loose:
                    loose[title] = (view, e)
                    if few:
                        bare.append(title)
            else:                                                    # Revit doesn't say why, so a new view is made
                no[title] = u"%s is also in the view %s. Revit won't put that one on this sheet.%s" % (title, name_of(view), _on_number(view))
        elif home.Id == sheet.Id:
            here.add(title)
            if few:
                bare.append(title)
        else:
            other.append((title, u"%s is also on sheet %s, in %s." % (title, home.SheetNumber, name_of(view))))
    other += [(t, w) for t, w in sorted(no.items()) if t not in loose]
    return dict((t, x) for t, x in loose.items() if t not in here), [w for t, w in other if t not in here], bare, seen


class OnSheet(Paper):
    """a sheet for a Placed plan: its cells, the details of a set that are on it, and what else is there."""
    def __init__(self, doc, sheet, s):
        if _theirs(doc, sheet):
            raise Exception(u"Another person is working on this sheet.")
        Paper.__init__(self, doc, sheet)
        self.taken, self.old, self.ports, self.start = [], {}, {}, None
        self.cells = self.border = None                              # filled in by poche_details_frame
        self.homes = set()
        self.loose, self.elsewhere, self.bare, self.seen = _off_sheet(doc, sheet, s, self.homes)
        titles, found = dict((v[u"family"], v[u"title"]) for v in s[u"views"]), {}
        for x in spots(doc, sheet):
            if x.family in titles:
                found.setdefault(x.view.Id.ToString(), []).append(x)
        tops = []
        for pid in sheet.GetAllViewports():
            port = doc.GetElement(pid)
            box = _port_box(port)
            here = [x for x in found.get(port.ViewId.ToString(), []) if titles[x.family] not in self.old]
            if not here:
                self._take(box)
                continue
            view, point = here[0].view, On(here[0].detail).at(0, 0)
            x, y = _on_sheet(port, view, point)
            title = titles[here[0].family]
            if _theirs(doc, port):
                raise Exception(u"Another person is working on %s on this sheet." % title)
            o = port.GetBoxOutline()                                 # without its title: that gets a place of its own
            d = _box(o.MinimumPoint, o.MaximumPoint)
            self.old[title] = ((d[0] - x, d[1] - y - P.TITLE, d[2] - x, d[3] - y), view.Scale)
            self.ports[title] = (port, view, point)
            tops.append((box[0] - self.corner[0], box[3] - self.corner[1]))
        for i in DB.FilteredElementCollector(doc, sheet.Id).OfClass(DB.ScheduleSheetInstance):
            b = i.get_BoundingBox(sheet)
            if i.IsTitleblockRevisionSchedule or b is None:
                continue
            self._take(_box(b.Min, b.Max))                           # a keynote list too: it is placed by hand and stays
        self.upright = []                                            # keynotes on their side, only in views that Poché made
        for title, view in [(t, p[1]) for t, p in self.ports.items()] + [(t, x[0]) for t, x in self.loose.items()]:
            if name_of(view).startswith(u"%s - %s" % (s[u"name"], title)):
                self.upright += [t for t in _keynotes_in(doc, view) if _upright(t) and not _theirs(doc, t)]
        if tops:
            self.start = min(t[0] for t in tops), max(t[1] for t in tops)

    def inside(self, doc, plan, ports, said):
        """measures what Revit made of it, and moves each view until it is in its room. The views above each other move
        sideways together, so they stay lined up. ports: {which view: its viewport}"""
        order = [v[u"title"] for v in plan.set[u"views"]]
        columns, need = {}, {}
        for i, port in ports.items():
            b, room = _port_box(port), plan.rooms.get(i)
            if room is None:
                continue
            x, y = self.corner
            l, low, r, up = room[0] + x + P.PAD, room[1] + y + P.PAD, room[2] + x - P.PAD, room[3] + y - P.PAD
            title = plan.views[i][u"title"]
            if b[2] - b[0] > r - l + 0.5 or b[3] - b[1] > up - low + 0.5:
                said.append(u"%s takes %d x %d mm with its title and notes, more than its room of %d x %d." % (
                    title, b[2] - b[0], b[3] - b[1], r - l, up - low))
            need[i] = (l - b[0], r - b[2], up - b[3] if b[3] > up or b[3] - b[1] > up - low else max(0.0, low - b[1]))
            columns.setdefault(order.index(title) // 2, []).append(i)
        for column in columns.values():
            right, left = max(need[i][0] for i in column), min(need[i][1] for i in column)
            dx = right if right > 0 else min(0.0, left)              # the left border counts most
            for i in column:
                if abs(dx) > 0.05 or abs(need[i][2]) > 0.05:
                    _soft(doc, said, u"moving %s into its box" % plan.views[i][u"title"], lambda: _shift(ports[i], dx, need[i][2]) or True)

    def centre(self, doc, plan, ports, said):
        """measures what Revit made of it, and centres each drawing with its keynotes in its room, what is lined up as one.
        Its title goes to the bottom of the room, as wide as the drawing with its keynotes. No leader stays on a box line."""
        x, y = self.corner
        for unit in plan.units:
            unit = [i for i in unit if i in ports]
            boxes = {}
            for i in unit:
                o = ports[i].GetBoxOutline()
                boxes[i] = _box(o.MinimumPoint, o.MaximumPoint)
            if not unit:
                continue
            left, right = min(b[0] for b in boxes.values()), max(b[2] for b in boxes.values())
            room = plan.rooms[unit[0]]
            to = P.middle(room, right - left)
            leaders = [plan.origins[i][0] + to + x - left + k for i in unit for k in P.upright(plan.views[i])]
            lines = [self.cells[0] + n * self.cells[2] for n in range(self.cells[4] + 1)]
            to += P.aside(leaders, lines, room[0] + P.PAD / 2 - to)
            for i in unit:
                b, room, title = boxes[i], plan.rooms[i], plan.views[i][u"title"]
                dx, dy = to + x - left, P.level(room) + y - (b[1] + b[3]) / 2.0
                if b[3] - b[1] > room[3] - room[1] - P.PAD - P.HEAD + 0.5:
                    said.append(u"%s is %d mm high with its keynotes, more than its room." % (title, b[3] - b[1]))
                _soft(doc, said, u"centring %s" % title, lambda: _shift(ports[i], dx, dy))
                _soft(doc, said, u"the title's place of %s" % title, lambda: _title(
                    doc, ports[i], b[0] + dx, room[1] + P.PAD + y, b[2] - b[0]))

    def move(self, doc, plan, said):
        """what was there already, to its place in the plan."""
        for i, title in plan.old.items():
            port, view, point = self.ports[title]
            _soft(doc, said, u"moving %s" % title, lambda: _settle(self, port, view, point, plan.origins[i]))


def make(doc, plan, paper, one):
    """everything of the plan in one undo step. Raises when Revit refuses, and then nothing was changed."""
    made, new, ports = Made(), [], {}
    said = made.said
    t = DB.Transaction(doc, u"Poch\u00e9: detail starter")
    t.Start()
    try:
        names = view_names(doc)
        def one_view(i, v):
            """a view with its detail and keynotes, on the sheet: (its name, its viewport, [(keynote, code)])."""
            mine = []
            zero, own = _at(0, 0), i in plan.loose
            if own:                                                  # from an earlier run: it is only put on the sheet
                view, detail = paper.loose[v[u"title"]]
                name, zero = name_of(view), On(detail).at(0, 0)
            else:
                view, parts = _draw(doc, v, said)
                name, n = plan.name(v), 2
                while name in names:
                    name, n = u"%s %d" % (plan.name(v), n), n + 1
                if not _soft(doc, said, u"the name %s" % name, lambda: _set(view, "Name", name)):
                    name = name_of(view)
            p = view.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION)
            if not own and p is not None and not p.IsReadOnly:
                _soft(doc, said, u"the title of %s" % name, lambda: p.Set(v[u"title"].upper()))
            for k, note, code in plan.tags(i):
                tag = _soft(doc, said, u"keynote %s in %s" % (code, name),
                            lambda: _note(doc, view, parts, note, code, one, plan.ways[(i, k)], v))
                if tag is not None:
                    mine.append((tag, code))
            if mine and not own:
                _soft(doc, [], u"grey keynotes", lambda: _grey(view))           # a drafting view says no: not worth a line
            doc.Regenerate()
            plan.said.append(_about(doc, paper.sheet, view, v[u"title"], u"uses" if own else u"made"))
            middle = paper.at(*plan.centre(i))
            try:                                                     # the placing itself decides, not Revit's check
                port = DB.Viewport.Create(doc, paper.sheet.Id, view.Id, middle)
            except Exception as ex:
                raise Exception(u"Revit won't put its view, %s, on this sheet.%s %s" % (name, _on_number(view), ex))
            doc.Regenerate()
            _soft(doc, said, u"the place of %s" % name, lambda: port.SetBoxCenter(middle))
            if i in plan.origins:
                doc.Regenerate()
                _soft(doc, said, u"lining up %s" % name, lambda: _settle(paper, port, view, zero, plan.origins[i]))
            return name, port, mine

        for i, v in plan.fresh():
            s = DB.SubTransaction(doc)                               # one detail that Revit refuses doesn't stop the others
            s.Start()
            count = len(said)
            try:
                name, port, mine = one_view(i, v)
                s.Commit()
            except Exception as ex:
                _back(s)
                del said[count:]
                made.left.append(u"Left out: %s. %s" % (v[u"title"], ex))
                continue
            new += mine
            made.views.append(name)
            if i in plan.origins:
                ports[i] = port
        said += made.left
        if made.left and not made.views and not plan.old:
            raise Exception(u"\n".join(made.left))
        if plan.old or plan.origins:
            paper.move(doc, plan, said)
            ports.update((i, paper.ports[title][0]) for i, title in plan.old.items())
            doc.Regenerate()
            (paper.centre if plan.in_cells else paper.inside)(doc, plan, ports, said)
        if plan.list_spot and plan.list_new and (new or plan.old):
            def put():
                schedule = _keynote_list(doc)
                DB.ScheduleSheetInstance.Create(doc, paper.sheet.Id, schedule.Id, paper.at(plan.list_spot[0], plan.list_spot[3]))
                return name_of(schedule)
            made.list = _soft(doc, said, u"the keynote list", put)
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the change.")
        if new and "size" in LOOK:
            plan.said.append(u"A keynote's box is %.1f x %.1f mm on paper." % LOOK["size"])
            for i, v in plan.fresh():
                said += [u"%s: %s" % (v[u"title"], x) for x in P.clashes(v, *LOOK["size"])]
        made.tags = sum(1 for tag, code in new if _real(tag, code))
        made.blank = len(new) - made.tags
        return made
    except Exception:
        _back(t)
        raise


# ---- a detail that is placed already -----------------------------------------------------------
class Spot(object):
    """a placed detail: its view, the element, and its family and type."""
    def __init__(self, view, detail):
        self.view, self.detail = view, detail
        self.family, self.type = name_of(detail.Symbol.Family), name_of(detail.Symbol)


def spots(doc, view):
    """[Spot] of the details in the open view, or in the views of the open sheet. Parts inside a detail don't count."""
    views = [view]
    if isinstance(view, DB.ViewSheet):
        views += [doc.GetElement(i) for i in view.GetAllPlacedViews()]
    out = []
    for v in views:
        for e in DB.FilteredElementCollector(doc, v.Id).OfCategory(DB.BuiltInCategory.OST_DetailComponents).WhereElementIsNotElementType():
            if isinstance(e, DB.FamilyInstance) and e.SuperComponent is None and name_of(e.Symbol.Family) != POINT_FAMILY:
                out.append(Spot(v, e))
    return out


def _tagged(doc, view):
    """[(element, code)] of the keynotes in a view. When Revit doesn't give a keynote's code, it is the one on the type."""
    out = []
    for t in _keynotes_in(doc, view):
        for i in _on_ids(t):
            e = doc.GetElement(i)
            out.append((e, _shown(t)[0].strip(u"?") or (_code_on(e.Symbol) if isinstance(e, DB.FamilyInstance) else u"")))
    return out


def _there(tagged, parts, note, place):
    """the code a note's place shows already, or None: on its part, or on a keynote point where the note points."""
    part = _nearest(parts, note, place) if note.get(u"part") else None
    for e, code in tagged:
        if part is not None and e is not None and e.Id == part.Id:
            return code
        if isinstance(e, DB.FamilyInstance) and name_of(e.Symbol.Family) == POINT_FAMILY:
            x, y = place.back(e.Location.Point)
            if abs(x - note[u"at"][0]) < 1 and abs(y - note[u"at"][1]) < 1:
                return code
    return None


def _restore(plan, tagged, parts, place):
    """codes back on parts whose keynote is there but shows nothing."""
    for n in plan.views[0][u"notes"]:
        code = plan.matches[n[u"note"]].code
        if code and n.get(u"part") and _there(tagged, parts, n, place) == u"":
            try:
                _on_part(parts, n, code, place)
            except Exception:                                        # the preview has said why
                pass


def place_here(doc, plan, one, spot, keep=False):
    """keynotes on a placed detail, plan.views holding only that one. Without keep it is a trial: it fills plan.ways,
    plan.why and plan.there, and takes everything back. With keep: one undo step, or nothing. Returns how many."""
    v = dict(plan.views[0], scale=spot.view.Scale)
    ways, why, new = {}, [], []
    plan.said, plan.unsure = [], 0
    if keep:
        plan.said = [u"Before: " + x for x in what_is_there(doc, spot.view)]
    if not keep:
        plan.ways, plan.why, plan.there, plan.again = None, why, 0, 0
    t = DB.Transaction(doc, u"Poch\u00e9: keynotes on a detail" if keep else u"Poch\u00e9: try the keynotes")
    t.Start()
    try:
        place, parts = On(spot.detail), _parts(doc, spot.detail)
        plan.updated = _clear(doc, spot.view, parts)
        tagged = _tagged(doc, spot.view)
        if not place.upright(spot.view):
            raise Exception(u"This detail is turned or flipped in its view. Poch\u00e9 places keynotes on an upright one.")
        if keep:
            _restore(plan, tagged, parts, place)
        for k, note, code in plan.tags(0):
            if keep:
                new.append((_note(doc, spot.view, parts, note, code, one, plan.ways[(0, k)], v, place), code))
                continue
            has = _there(tagged, parts, note, place)
            if has == u"" and note.get(u"part"):                      # its family was loaded again, and the type lost its code
                try:
                    _on_part(parts, note, code, place)
                    has, plan.again = code, plan.again + 1
                except Exception:
                    pass
            if has == code:
                plan.there += 1
                continue
            way, said = (None, [u"It has keynote %s already. Delete that one to place %s." % (has or u"(empty)", code)]) \
                if has is not None else _try(doc, spot.view, parts, note, code, one, v, place)
            if way:
                ways[(0, k)] = way
            else:
                why.append((v[u"title"], plan.matches[note[u"note"]].text, said))
        if keep and t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the change.")
    finally:
        _back(t)
    if keep:                                                         # once more, now that they are really there
        plan.unsure = sum(1 for tag, code in new if not _real(tag, code))
        plan.said += [u"After: " + x for x in what_is_there(doc, spot.view)]
    if not keep:
        plan.ways = ways
    return len(new) if keep else len(ways)
