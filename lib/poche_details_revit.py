# -*- coding: utf-8 -*-
"""Detail Starter and the open model: what is loaded, the sheets, the keynotes, and making the views.

sheets(doc) and the other readers only read. try_notes(doc, plan, kind) places everything on views of its own, sees
which keynotes hold, and takes it all back. make(doc, plan, ...) is one transaction: views, details, keynotes, viewports
and the keynote list, or nothing at all.

Every keynote is an element keynote: it shows the code on the type of what it points at.
  PART    the nested part itself, once its family is shared. Its type in this project gets the code when it has none.
          A type that has another code already is left alone, because other drawings may show it
  POINT   a small loaded family that marks the place, with one type per code, where there is no part to point at
IndependentTag.Create can't make an element keynote: its Key Source stays empty, so the box is blank, and Key Source is
read-only (Shadi's runs of 2026-12-31; Autodesk's forum says the same). So a keynote is first a copy of one that a person
placed with Revit's own command, moved to its part with AddReferences and RemoveReferences. When that doesn't hold, a new
one is tried with its source or its value written. Only a keynote with the source Element and the right code is kept, never
a user keynote. What each way gave is in the report.
A note that can't have either is left out, and the preview says why.

place_here(doc, plan, kind, spot) does the same for a detail that is placed already, in the view it is in.
Families are never loaded from here.

API (Revit API 25.5):
  ViewDrafting.Create, View.Scale / IsValidViewScale / DetailLevel / ViewTemplateId / SetCategoryOverrides,
  ViewSheet.GetAllViewports, Viewport.Create / SetBoxCenter / GetBoxOutline / CanAddViewToSheet,
  ViewSchedule.CreateKeynoteLegend ...................................................... db-u-v.md
  ItemFactoryBase.NewFamilyInstance(XYZ, FamilySymbol, View)
  Instance.GetTransform, Transform.OfPoint / Inverse, View.RightDirection / UpDirection .. db-g-i.md, db-t.md, db-u-v.md
  IndependentTag.GetTaggedLocalElementIds, FamilyInstance.SuperComponent, ViewSheet.GetAllPlacedViews
  FamilyInstance.GetSubComponentIds / Symbol, LocationPoint.Point, SubTransaction ........ db-f.md, db-j-l.md, db-s.md
  FamilySymbol.IsActive / Activate, Family.GetFamilySymbolIds, ElementType.Duplicate ..... db-e.md, db-f.md
  ElementTransformUtils.CopyElements(doc, ids, move) and (view, ids, view, transform, options) .... db-e.md
  IndependentTag.Create(doc, type, view, reference, leader, orientation, point), Parameter.IsReadOnly / Set
  IndependentTag.GetTaggedReferences / AddReferences / RemoveReferences / HasLeader, LeaderEndCondition,
  SetLeaderEnd, SetLeaderElbow, TagHeadPosition .......................................... db-g-i.md
  KeynoteTable.GetKeynoteTable, KeyBasedTreeEntryTable.GetKeyBasedTreeEntries ............ db-j-l.md
  ScheduleSheetInstance.Create, ScheduleDefinition.IsFilteredBySheet / CategoryId ........ db-s.md
  BuiltInParameter.KEY_VALUE / KEYNOTE_NUMBER / KEY_SOURCE_PARAM, IndependentTag.TagText . db-b-c.md, db-g-i.md
  BuiltInParameter.KEYNOTE_PARAM / VIEW_DESCRIPTION, OST_KeynoteTags ......... db-b-c.md
"""
from System.Collections.Generic import List
from pyrevit import DB

from poche_names import name_of
import poche_details as P

MM = 304.8
POINT_FAMILY = u"DET_01_Keynote Point"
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


def tag_type(doc, view=None):
    """the tag of the keynote that gets copied, else the one Revit itself would place now, else the one this project uses
    most, else any. None when there is none."""
    one = seed(doc, view)
    if one is not None:
        return doc.GetElement(one.GetTypeId())
    types = dict((s.Id.ToString(), s) for s in symbols(doc, DB.BuiltInCategory.OST_KeynoteTags))
    count = {}
    for t in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_KeynoteTags).WhereElementIsNotElementType():
        key = t.GetTypeId().ToString()
        count[key] = count.get(key, 0) + 1
    used = [k for k in sorted(count, key=lambda k: -count[k]) if k in types]
    usual = doc.GetDefaultFamilyTypeId(DB.ElementId(DB.BuiltInCategory.OST_KeynoteTags)).ToString()
    for key in [usual] + used + sorted(types):
        if key in types:
            return types[key]
    return None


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


def _view(doc, scale):
    view = DB.ViewDrafting.Create(doc, _drafting_type(doc))
    if view.ViewTemplateId != DB.ElementId.InvalidElementId:       # a template would hold the scale and the detail level
        view.ViewTemplateId = DB.ElementId.InvalidElementId
    view.Scale = int(scale)
    view.DetailLevel = DB.ViewDetailLevel.Fine
    return view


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


def _blank(tag):
    """True for a keynote that shows nothing and has no source, as Revit leaves one that a script made."""
    return not any(_shown(tag)) and not _source(tag)


def _keynotes_in(doc, view=None):
    found = DB.FilteredElementCollector(doc, view.Id) if view is not None else DB.FilteredElementCollector(doc)
    return list(found.OfCategory(DB.BuiltInCategory.OST_KeynoteTags).WhereElementIsNotElementType())


def _type_code(doc, e):
    kind = doc.GetElement(e.GetTypeId()) if e is not None else None
    return _code_on(kind) if kind is not None else u""


def seed(doc, view=None):
    """an element keynote that shows the code on its element's type, to copy: from this view if it has one. None without."""
    for where in ([view, None] if view is not None else [None]):
        for t in _keynotes_in(doc, where):
            ids = list(t.GetTaggedLocalElementIds())
            if len(ids) == 1 and _source(t).lower() not in (u"material", u"user"):
                key = _shown(t)[0]
                if key and key == _type_code(doc, doc.GetElement(ids[0])):
                    return t
    return None


def what_is_there(doc, view):
    """a line per keynote in a view, for the report: what Revit says about it."""
    out = []
    for t in _keynotes_in(doc, view):
        on = [doc.GetElement(i) for i in t.GetTaggedLocalElementIds()]
        out.append(u"In the view: code [%s], text [%s], key source [%s], on %s" % (_shown(t) + (_source(t), u", ".join(
            u"%s with keynote [%s]" % (name_of(e.Symbol.Family) if isinstance(e, DB.FamilyInstance) else u"something else",
                                       _type_code(doc, e)) for e in on) or u"nothing")))
    return out


def _copy(doc, view, on, code, kind, at):
    """a copy of the seed in this view, on this element instead of its own."""
    one = seed(doc, view)
    if one is None:
        raise Exception(u"There is no element keynote to copy. Place one by hand first.")
    ids = List[DB.ElementId]([one.Id])
    if one.OwnerViewId == view.Id:
        new = DB.ElementTransformUtils.CopyElements(doc, ids, view.RightDirection)
    else:
        new = DB.ElementTransformUtils.CopyElements(doc.GetElement(one.OwnerViewId), ids, view, None, DB.CopyPasteOptions())
    tags = [e for e in (doc.GetElement(i) for i in new) if isinstance(e, DB.IndependentTag)]
    if not tags:
        raise Exception(u"Revit didn't copy the keynote. Place one element keynote in this view by hand.")
    tag = tags[0]
    old = list(tag.GetTaggedReferences())
    if on.Id.ToString() not in [i.ToString() for i in tag.GetTaggedLocalElementIds()]:
        tag.AddReferences(List[DB.Reference]([DB.Reference(on)]))
        if old:
            tag.RemoveReferences(List[DB.Reference](old))
    return tag


def _new(doc, view, on, code, kind, at):
    return DB.IndependentTag.Create(doc, kind.Id, view.Id, DB.Reference(on), True, DB.TagOrientation.Horizontal, at)


def _write(tag, which, value):
    p = tag.get_Parameter(which)
    if p is None or p.IsReadOnly:
        raise Exception(u"Revit doesn't let it be written.")
    p.Set(value)


def _new_source(number):
    def make(doc, view, on, code, kind, at):
        tag = _new(doc, view, on, code, kind, at)
        _write(tag, DB.BuiltInParameter.KEY_SOURCE_PARAM, number)
        return tag
    return make


def _new_value(doc, view, on, code, kind, at):
    tag = _new(doc, view, on, code, kind, at)
    _write(tag, DB.BuiltInParameter.KEY_VALUE, code)
    return tag


HOW = [(u"a copy", _copy), (u"a new one, source 0", _new_source(0)), (u"a new one, source 1", _new_source(1)),
       (u"a new one, source 2", _new_source(2)), (u"a new one, value written", _new_value)]


class NoKeynote(Exception):
    """said: what every way gave, for the report."""
    said = ()


def _element_keynote(doc, view, on, code, kind, at):
    """a keynote with the source Element that shows the code. Raises with what every way gave."""
    said, one = [], seed(doc, view)
    for name, make in HOW:
        s = DB.SubTransaction(doc)
        s.Start()
        try:
            tag = make(doc, view, on, code, kind, at)
            doc.Regenerate()
            key, source = _shown(tag)[0], _source(tag)
            if key == code and (source.lower() == u"element" or make is _copy and source == _source(one)):
                s.Commit()
                return tag
            said.append(u"%s: the keynote shows %s instead of %s, source %s." % (name, key or u"nothing", code, source or u"empty")
                        if key != code else u"%s: it shows %s, but its source is %s." % (name, code, source or u"empty"))
        except Exception as ex:
            said.append(u"%s: %s" % (name, ex))
        _back(s)
    ex = NoKeynote(u"Revit gave no element keynote. With %s" % said[0])
    ex.said = [u"%s on %s, %s" % (code, name_of(on.Symbol.Family), x) for x in said]
    raise ex


def _look_at(plan, tag, code, words):
    """notes what Revit says about a new keynote."""
    key, text = _shown(tag)
    sure = key == code or code in text or P.plain(words) in P.plain(text)
    plan.unsure += 0 if sure else 1
    plan.said.append(u"%s: Revit says code [%s], text [%s], key source [%s]" % (
        code, key, text, _source(tag)))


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
        part.Symbol.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM).Set(code)
    return part


def _on_point(doc, view, note, code, place):
    if not _point_types(doc):
        raise Exception(u"%s isn't loaded." % POINT_FAMILY)
    return doc.Create.NewFamilyInstance(place.at(*note[u"at"]), _point_symbol(doc, code), view)


def _tag(doc, view, on, kind, code, place, start, corner, end, head):
    """one keynote on an element, and a check that it shows its code. start, corner, end and head in mm."""
    doc.Regenerate()
    tag = _element_keynote(doc, view, on, code, kind, place.at(*start))
    if not tag.HasLeader:
        tag.HasLeader = True
    ref = list(tag.GetTaggedReferences())[0]
    if tag.CanLeaderEndConditionBeAssigned(DB.LeaderEndCondition.Free):
        tag.LeaderEndCondition = DB.LeaderEndCondition.Free
    tag.TagHeadPosition = place.at(*head)
    if tag.LeaderEndCondition == DB.LeaderEndCondition.Free:
        tag.SetLeaderEnd(ref, place.at(*start))
    middle = corner or ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
    tag.SetLeaderElbow(ref, place.at(*middle))                            # on the line itself for a straight leader
    doc.Regenerate()
    key = _shown(tag)[0]
    if key != code:
        raise Exception(u"The keynote shows %s instead of %s (key source: %s)." % (key or u"nothing", code, _source(tag) or u"empty"))
    if _code_on(on.Symbol) != code:
        raise Exception(u"The part's type didn't keep %s." % code)
    ids = [i.ToString() for i in tag.GetTaggedLocalElementIds()]
    if on.Id.ToString() not in ids:
        landed = [doc.GetElement(i) for i in tag.GetTaggedLocalElementIds()]
        raise Exception(u"The keynote landed on %s instead of %s." % (
            u", ".join(name_of(e.Symbol.Family) if isinstance(e, DB.FamilyInstance) else u"something else" for e in landed) or u"nothing",
            name_of(on.Symbol.Family)))
    return tag


def _note(doc, view, parts, note, code, kind, way, v, place=FLAT):
    on = _on_part(parts, note, code, place) if way == PART else _on_point(doc, view, note, code, place)
    return _tag(doc, view, on, kind, code, place, *P.leader(v, note))


def _draw(doc, v):
    """a view with its detail: (view, the shared parts in it)."""
    view = _view(doc, v[u"scale"])
    detail = doc.Create.NewFamilyInstance(_at(0, 0), _ready(loaded(doc)[(v[u"family"], v[u"type"])]), view)
    doc.Regenerate()
    return view, _parts(doc, detail)


def _back(t):
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()


def _try(doc, view, parts, note, code, kind, v, place, plan):
    """(PART, POINT or None, [why not])"""
    said = []
    for way in (PART, POINT):
        s = DB.SubTransaction(doc)
        s.Start()
        try:
            tag = _note(doc, view, parts, note, code, kind, way, v, place)
            s.Commit()
            _look_at(plan, tag, code, plan.matches[note[u"note"]].text)
            return way, said
        except Exception as ex:
            said.append(u"%s" % ex)
            plan.said += list(getattr(ex, "said", ()))
            _back(s)
    return None, said


def try_notes(doc, plan, kind):
    """finds out what each keynote can sit on: plan.ways, and plan.why for the ones left out. Nothing stays in the model."""
    ways, why = {}, []
    plan.said, plan.unsure = [], 0
    plan.ways, plan.why = None, why                                  # what was said so far, also when Revit stops it half way
    t = DB.Transaction(doc, u"Poch\u00e9: try the keynotes")
    t.Start()
    try:
        for i, v in enumerate(plan.views):
            view, parts = _draw(doc, v)
            for k, note, code in plan.tags(i):
                way, said = _try(doc, view, parts, note, code, kind, v, FLAT, plan)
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
        self.views, self.tags, self.list = [], 0, None


# ---- making --------------------------------------------------------------------------------
def make(doc, plan, paper, kind):
    """everything of the plan in one undo step. Raises when Revit refuses, and then nothing was changed."""
    made = Made()
    t = DB.Transaction(doc, u"Poch\u00e9: detail starter")
    t.Start()
    try:
        for i, v in enumerate(plan.views):
            view, parts = _draw(doc, v)
            view.Name = plan.name(v)
            p = view.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION)
            if p is not None and not p.IsReadOnly:
                p.Set(v[u"title"].upper())
            for k, note, code in plan.tags(i):
                _note(doc, view, parts, note, code, kind, plan.ways[(i, k)], v)
                made.tags += 1
            look = DB.OverrideGraphicSettings()
            look.SetProjectionLineColor(DB.Color(*GREY))
            view.SetCategoryOverrides(DB.ElementId(DB.BuiltInCategory.OST_KeynoteTags), look)
            doc.Regenerate()
            if not DB.Viewport.CanAddViewToSheet(doc, paper.sheet.Id, view.Id):
                raise Exception(u"Revit won't put %s on this sheet." % plan.name(v))
            middle = paper.at(*plan.centre(i))
            port = DB.Viewport.Create(doc, paper.sheet.Id, view.Id, middle)
            doc.Regenerate()
            port.SetBoxCenter(middle)
            made.views.append(plan.name(v))
        if plan.list_spot and made.tags:
            schedule = _keynote_list(doc)
            DB.ScheduleSheetInstance.Create(doc, paper.sheet.Id, schedule.Id, paper.at(plan.list_spot[0], plan.list_spot[3]))
            made.list = name_of(schedule)
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the change.")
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
        for i in t.GetTaggedLocalElementIds():
            e = doc.GetElement(i)
            out.append((e, _shown(t)[0] or (_code_on(e.Symbol) if isinstance(e, DB.FamilyInstance) else u"")))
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


def place_here(doc, plan, kind, spot, keep=False):
    """keynotes on a placed detail, plan.views holding only that one. Without keep it is a trial: it fills plan.ways,
    plan.why and plan.there, and takes everything back. With keep: one undo step, or nothing. Returns how many."""
    v = dict(plan.views[0], scale=spot.view.Scale)
    ways, why, new = {}, [], []
    plan.said, plan.unsure = [], 0
    if not keep:
        plan.ways, plan.why, plan.there = None, why, 0
    t = DB.Transaction(doc, u"Poch\u00e9: keynotes on a detail" if keep else u"Poch\u00e9: try the keynotes")
    t.Start()
    try:
        place, parts = On(spot.detail), _parts(doc, spot.detail)
        mine = set(e.Id.ToString() for _, e in parts)
        for old in _keynotes_in(doc, spot.view):                       # blank ones on this detail's parts, from an earlier run
            if _blank(old) and mine & set(i.ToString() for i in old.GetTaggedLocalElementIds()):
                doc.Delete(old.Id)
        tagged = _tagged(doc, spot.view)
        if not place.upright(spot.view):
            raise Exception(u"This detail is turned or flipped in its view. Poch\u00e9 places keynotes on an upright one.")
        for k, note, code in plan.tags(0):
            if keep:
                new.append((_note(doc, spot.view, parts, note, code, kind, plan.ways[(0, k)], v, place), code, plan.matches[note[u"note"]].text))
                continue
            has = _there(tagged, parts, note, place)
            if has == code:
                plan.there += 1
                continue
            way, said = (None, [u"It has keynote %s already. Delete that one to place %s." % (has or u"(empty)", code)]) \
                if has is not None else _try(doc, spot.view, parts, note, code, kind, v, place, plan)
            if way:
                ways[(0, k)] = way
            else:
                why.append((v[u"title"], plan.matches[note[u"note"]].text, said))
        if keep and t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the change.")
    finally:
        _back(t)
    for x in new:                                                    # once more, now that they are really there
        _look_at(plan, *x)
    if not keep:
        plan.ways = ways
    return len(new) if keep else len(ways)
