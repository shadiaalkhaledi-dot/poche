# -*- coding: utf-8 -*-
"""Detail Starter and the open model: what is loaded, the sheets, the keynotes, and making the views.

look(doc, set) and sheets(doc) only read. way_of_notes(doc, ...) tries out a keynote and takes it back. make(doc, plan)
is one transaction: views, details, keynotes, viewports and the keynote list, or nothing at all.

How a keynote gets its code. Revit lets a person choose a code for one tag (a user keynote); its reference doesn't say
that a script can. So Poche tries two tags with two codes and looks if both keep theirs:
  OWN    the code is written on the tag itself
  POINT  a small loaded family marks each place, with one type per code, and an ordinary element keynote reads it
  None   neither works: everything but the keynotes is made
Families are never loaded from here.

API (Revit API 25.5):
  ViewDrafting.Create, View.Scale / IsValidViewScale / DetailLevel / ViewTemplateId / SetCategoryOverrides,
  ViewSheet.GetAllViewports, Viewport.Create / SetBoxCenter / GetBoxOutline / CanAddViewToSheet,
  ViewSchedule.CreateKeynoteLegend ...................................................... db-u-v.md
  ItemFactoryBase.NewFamilyInstance(XYZ, FamilySymbol, View)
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
OWN, POINT = u"own", u"point"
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


def _tag(doc, view, detail, kind, way, code, start, corner, end, head):
    """one keynote. start, corner, end and head in mm. Returns the tag."""
    on = detail
    if way == POINT:
        on = doc.Create.NewFamilyInstance(_at(*start), _point_symbol(doc, code), view)
        doc.Regenerate()
    ref = DB.Reference(on)
    tag = DB.IndependentTag.Create(doc, kind.Id, view.Id, ref, True, DB.TagOrientation.Horizontal, _at(*start))
    if way == OWN:
        p = tag.get_Parameter(DB.BuiltInParameter.KEY_VALUE)
        if p is None or p.IsReadOnly:
            raise Exception(u"Revit doesn't let a script write the code on a keynote.")
        p.Set(code)
    if tag.CanLeaderEndConditionBeAssigned(DB.LeaderEndCondition.Free):
        tag.LeaderEndCondition = DB.LeaderEndCondition.Free
    tag.TagHeadPosition = _at(*head)
    if tag.LeaderEndCondition == DB.LeaderEndCondition.Free:
        tag.SetLeaderEnd(ref, _at(*start))
    middle = corner or ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
    tag.SetLeaderElbow(ref, _at(*middle))                            # on the line itself for a straight leader
    return tag


def _code_on(tag):
    p = tag.get_Parameter(DB.BuiltInParameter.KEY_VALUE)
    return (p.AsString() or u"") if p is not None else u""


def _type_code(symbol):
    p = symbol.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM)
    return (p.AsString() or u"") if p is not None else u""


def way_of_notes(doc, symbol, kind, codes):
    """(OWN | POINT | None, [why not]). Tries both on a view that is taken back, so nothing stays in the model."""
    said, tries = [], [OWN] + ([POINT] if _point_types(doc) else [])
    codes = list(codes[:2])
    for way in tries:
        t = DB.Transaction(doc, u"Poch\u00e9: try a keynote")
        t.Start()
        try:
            view, before = _view(doc, 5), _type_code(symbol)
            detail = doc.Create.NewFamilyInstance(_at(0, 0), _ready(symbol), view)
            doc.Regenerate()
            tags = [_tag(doc, view, detail, kind, way, c, (0, 40.0 * i), None, (100, 40.0 * i), (130, 40.0 * i))
                    for i, c in enumerate(codes)]
            doc.Regenerate()
            got = [_code_on(x) for x in tags]
            if got != codes:
                raise Exception(u"The keynotes show %s instead of %s." % (u", ".join(got) or u"nothing", u", ".join(codes)))
            if way == OWN and _type_code(symbol) != before:         # the code went to the family, not to the one keynote
                raise Exception(u"The code changed the detail family instead of the one keynote.")
            return way, said
        except Exception as ex:
            said.append(u"%s: %s" % (u"On the keynote itself" if way == OWN else u"With the keynote point", ex))
        finally:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
    if POINT not in tries:
        said.append(u"With the keynote point: %s isn't loaded." % POINT_FAMILY)
    return None, said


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
        self.views, self.tags, self.wrong, self.list = [], 0, [], None


# ---- making --------------------------------------------------------------------------------
def make(doc, plan, paper, way, kind):
    """everything of the plan in one undo step. Raises when Revit refuses, and then nothing was changed."""
    made, have, checks = Made(), loaded(doc), []
    t = DB.Transaction(doc, u"Poch\u00e9: detail starter")
    t.Start()
    try:
        for i, v in enumerate(plan.views):
            view = _view(doc, v[u"scale"])
            view.Name = plan.name(v)
            p = view.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION)
            if p is not None and not p.IsReadOnly:
                p.Set(v[u"title"].upper())
            detail = doc.Create.NewFamilyInstance(_at(0, 0), _ready(have[(v[u"family"], v[u"type"])]), view)
            doc.Regenerate()
            for note, code in plan.tags(v) if way else []:
                checks.append((_tag(doc, view, detail, kind, way, code, *P.leader(v, note)), code))
            if way:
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
        for tag, code in checks:
            made.tags += 1
            if _code_on(tag) != code:
                raise Exception(u"A keynote shows %s instead of %s." % (_code_on(tag) or u"nothing", code))
        if way and plan.list_spot:
            schedule = _keynote_list(doc)
            DB.ScheduleSheetInstance.Create(doc, paper.sheet.Id, schedule.Id, paper.at(plan.list_spot[0], plan.list_spot[3]))
            made.list = name_of(schedule)
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the change.")
        return made
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
