# -*- coding: utf-8 -*-
"""Detail Starter and the open model: what is loaded, the sheets, the keynotes, and making the views.

sheets(doc) and the other readers only read. try_notes(doc, plan, kind) places everything on views of its own, sees
which keynotes hold, and takes it all back. make(doc, plan, ...) is one transaction: views, details, keynotes, viewports
and the keynote list, or nothing at all.

Every keynote is an element keynote: it shows the code on the type of what it points at.
  PART    the nested part itself, once its family is shared. Its type in this project gets the code when it has none.
          A type that has another code already is left alone, because other drawings may show it
  POINT   a small loaded family that marks the place, with one type per code, where there is no part to point at
A note that can't have either is left out, and the preview says why.
Families are never loaded from here.

API (Revit API 25.5):
  ViewDrafting.Create, View.Scale / IsValidViewScale / DetailLevel / ViewTemplateId / SetCategoryOverrides,
  ViewSheet.GetAllViewports, Viewport.Create / SetBoxCenter / GetBoxOutline / CanAddViewToSheet,
  ViewSchedule.CreateKeynoteLegend ...................................................... db-u-v.md
  ItemFactoryBase.NewFamilyInstance(XYZ, FamilySymbol, View)
  FamilyInstance.GetSubComponentIds / Symbol, LocationPoint.Point, SubTransaction ........ db-f.md, db-j-l.md, db-s.md
  FamilySymbol.IsActive / Activate, Family.GetFamilySymbolIds, ElementType.Duplicate ..... db-e.md, db-f.md
  IndependentTag.Create(doc, type, view, reference, leader, orientation, point), LeaderEndCondition,
  SetLeaderEnd, SetLeaderElbow, TagHeadPosition .......................................... db-g-i.md
  KeynoteTable.GetKeynoteTable, KeyBasedTreeEntryTable.GetKeyBasedTreeEntries ............ db-j-l.md
  ScheduleSheetInstance.Create, ScheduleDefinition.IsFilteredBySheet / CategoryId ........ db-s.md
  BuiltInParameter.KEY_VALUE / KEYNOTE_PARAM / VIEW_DESCRIPTION, OST_KeynoteTags ......... db-b-c.md
"""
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


def tag_type(doc):
    """the keynote tag this project uses most, else its default, else any. None when there is none."""
    types = dict((s.Id.ToString(), s) for s in symbols(doc, DB.BuiltInCategory.OST_KeynoteTags))
    count = {}
    for t in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_KeynoteTags).WhereElementIsNotElementType():
        key = t.GetTypeId().ToString()
        count[key] = count.get(key, 0) + 1
    used = [k for k in sorted(count, key=lambda k: -count[k]) if k in types]
    usual = doc.GetDefaultFamilyTypeId(DB.ElementId(DB.BuiltInCategory.OST_KeynoteTags)).ToString()
    for key in used + [usual] + sorted(types):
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


def _nearest(parts, note):
    """the part a note is about. When the detail has it more than once: the one nearest to where the note points."""
    mine = [e for key, e in parts if key == tuple(note[u"part"])]

    def far(e):
        p = getattr(e.Location, "Point", None)
        return (p.X * MM - note[u"at"][0]) ** 2 + (p.Y * MM - note[u"at"][1]) ** 2 if p is not None else 1e12
    return min(mine, key=far) if mine else None


def _code_on(e):
    """the code a tag shows, or the one on a family's type."""
    p = e.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM if isinstance(e, DB.FamilySymbol) else DB.BuiltInParameter.KEY_VALUE)
    return (p.AsString() or u"") if p is not None else u""


def _on_part(doc, parts, note, code):
    """the part to tag, its type holding the code. Raises in words when it can't be."""
    if not note.get(u"part"):
        raise Exception(u"It has no part of its own.")
    part = _nearest(parts, note)
    if part is None:
        raise Exception(u"%s isn't a shared family yet." % note[u"part"][0])
    has = _code_on(part.Symbol)
    if has and has != code:
        raise Exception(u"%s, %s has keynote %s already." % (tuple(note[u"part"]) + (has,)))
    if not has:
        part.Symbol.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM).Set(code)
    return part


def _on_point(doc, view, note, code):
    if not _point_types(doc):
        raise Exception(u"%s isn't loaded." % POINT_FAMILY)
    return doc.Create.NewFamilyInstance(_at(*note[u"at"]), _point_symbol(doc, code), view)


def _tag(doc, view, on, kind, code, start, corner, end, head):
    """one keynote on an element, and a check that it shows its code. start, corner, end and head in mm."""
    doc.Regenerate()
    ref = DB.Reference(on)
    tag = DB.IndependentTag.Create(doc, kind.Id, view.Id, ref, True, DB.TagOrientation.Horizontal, _at(*start))
    if tag.CanLeaderEndConditionBeAssigned(DB.LeaderEndCondition.Free):
        tag.LeaderEndCondition = DB.LeaderEndCondition.Free
    tag.TagHeadPosition = _at(*head)
    if tag.LeaderEndCondition == DB.LeaderEndCondition.Free:
        tag.SetLeaderEnd(ref, _at(*start))
    middle = corner or ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
    tag.SetLeaderElbow(ref, _at(*middle))                            # on the line itself for a straight leader
    doc.Regenerate()
    if _code_on(tag) != code:
        raise Exception(u"The keynote shows %s instead of %s." % (_code_on(tag) or u"nothing", code))


def _note(doc, view, parts, note, code, kind, way, v):
    on = _on_part(doc, parts, note, code) if way == PART else _on_point(doc, view, note, code)
    _tag(doc, view, on, kind, code, *P.leader(v, note))


def _draw(doc, v):
    """a view with its detail: (view, the shared parts in it)."""
    view = _view(doc, v[u"scale"])
    detail = doc.Create.NewFamilyInstance(_at(0, 0), _ready(loaded(doc)[(v[u"family"], v[u"type"])]), view)
    doc.Regenerate()
    return view, _parts(doc, detail)


def _back(t):
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()


def try_notes(doc, plan, kind):
    """finds out what each keynote can sit on: plan.ways, and plan.why for the ones left out. Nothing stays in the model."""
    ways, why = {}, []
    plan.ways, plan.why = None, why                                  # what was said so far, also when Revit stops it half way
    t = DB.Transaction(doc, u"Poch\u00e9: try the keynotes")
    t.Start()
    try:
        for i, v in enumerate(plan.views):
            view, parts = _draw(doc, v)
            for k, note, code in plan.tags(i):
                said = []
                for way in (PART, POINT):
                    s = DB.SubTransaction(doc)
                    s.Start()
                    try:
                        _note(doc, view, parts, note, code, kind, way, v)
                        s.Commit()
                        ways[(i, k)] = way
                        break
                    except Exception as ex:
                        said.append(u"%s" % ex)
                        _back(s)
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
