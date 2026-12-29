# -*- coding: utf-8 -*-
"""The doors of the open model and its door schedule, read for the Door Check button. Read only: no transaction.

API (Revit API 25.4, RevitAPI.xml and RevitAPIUI.xml):
  ViewSchedule.Definition, ScheduleDefinition.CategoryId / IsKeySchedule / IsMaterialTakeoff / GetFieldOrder / GetField
  ScheduleField.ParameterId / FieldType / ColumnHeading / IsHidden / GetName, ScheduleFieldType
  FilteredElementCollector(document, view id) .... the doors the schedule lists
  Element.get_Parameter(BuiltInParameter | Definition), Parameter.StorageType / AsString / AsValueString / AsElementId
  ParameterElement.GetDefinition, Definition.GetDataType, SpecTypeId.Length
  FamilyInstance.Symbol / SuperComponent / Host / ToRoom / FromRoom, Element.LevelId / DesignOption / Category
  Document.Phases, Element.GetPhaseStatus, PhaseFilter.GetPhaseStatusPresentation, Element.DemolishedPhaseId
  BuiltInParameter.DOOR_FIRE_RATING / FIRE_RATING / ALL_MODEL_MARK / VIEW_PHASE / VIEW_PHASE_FILTER
"""
import re

from pyrevit import DB
from poche_names import name_of

# a door always has these, and the mark has its own line in the window
KNOWN = ("ALL_MODEL_MARK", "ELEM_FAMILY_PARAM", "ELEM_TYPE_PARAM", "ELEM_FAMILY_AND_TYPE_PARAM", "ALL_MODEL_TYPE_NAME",
         "ALL_MODEL_FAMILY_NAME")
OF_DOOR = ("Instance", "ElementType")                # the other kinds of column are counted or worked out by Revit
OF_ROOM = ("ToRoom", "FromRoom")
RATING = re.compile(u"fire.*rating|fire.*resist|\\bfrr\\b", re.I | re.U)


def none(eid):
    return eid is None or eid == DB.ElementId.InvalidElementId


def built_in(eid):
    """the built-in parameter with this id, or None when the id is a project or shared parameter's."""
    if eid.Value >= 0:
        return None
    from System import Enum
    return Enum.ToObject(DB.BuiltInParameter, eid.Value)


def inside_door(el, doors):
    """is this a leaf or a frame inside another door? A door inside a storefront is a door of its own."""
    above = el.SuperComponent
    while above is not None:
        if above.Category is not None and above.Category.Id == doors:
            return True
        above = getattr(above, "SuperComponent", None)
    return False


def schedules(doc):
    """[(id that stays, name, ViewSchedule)] of the door schedules, by name."""
    doors, out = DB.ElementId(DB.BuiltInCategory.OST_Doors), []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule):
        d = s.Definition if not s.IsTemplate else None
        if d is not None and d.CategoryId == doors and not d.IsKeySchedule and not d.IsMaterialTakeoff:
            out.append((s.UniqueId, name_of(s), s))
    return sorted(out, key=lambda x: x[1].lower())


class Column(object):
    """one column of the schedule: how to find its value on a door."""
    def __init__(self, doc, field):
        self.kind = field.FieldType.ToString()
        self.heading = (field.ColumnHeading or u"").strip() or field.GetName()
        self.long = u"%s (%s)" % (self.heading, field.GetName())
        self.typed, self.key, self.known, self.rating = False, None, False, False
        if self.kind not in OF_DOOR + OF_ROOM or none(field.ParameterId):
            return
        self.key = built_in(field.ParameterId)
        if self.key is None:
            try:
                self.key = doc.GetElement(field.ParameterId).GetDefinition()
            except AttributeError:                   # not a parameter's element: this column can't be checked
                pass
        elif self.kind in OF_DOOR:
            self.known = self.key in [getattr(DB.BuiltInParameter, k) for k in KNOWN]
            self.rating = self.key in (DB.BuiltInParameter.DOOR_FIRE_RATING, DB.BuiltInParameter.FIRE_RATING)


def columns(doc, schedule):
    """(columns that can be checked, how many can't). Each has a name of its own."""
    d, out, left = schedule.Definition, [], 0
    for fid in d.GetFieldOrder():
        field = d.GetField(fid)
        if field.IsHidden:
            continue
        c = Column(doc, field)
        if c.key is None:
            left += 1
        elif not c.known:
            out.append(c)
    heads, names = [c.heading for c in out], set()
    for c in out:                                    # Width twice, once under Door and once under Frame
        c.name, i = c.heading if heads.count(c.heading) == 1 else c.long, 2
        base = c.name
        while c.name in names:
            c.name, i = u"%s %d" % (base, i), i + 1
        names.add(c.name)
    if not any(c.rating for c in out):               # an office's own parameter for it
        for c in out:
            if c.kind in OF_DOOR and (RATING.search(c.heading) or RATING.search(c.long)):
                c.rating = True
                break
    return out, left


def text_of(p):
    """(what a parameter says, did somebody type it). A length of 0 and a material that isn't picked are empty."""
    if p is None:
        return u"", False
    kind = p.StorageType.ToString()
    if kind == "String":
        return p.AsString() or u"", True
    if kind == "ElementId" and none(p.AsElementId()):
        return u"", False
    if kind == "Double" and abs(p.AsDouble()) < 1e-9:
        try:
            if p.Definition.GetDataType() == DB.SpecTypeId.Length:
                return u"", False
        except Exception:
            pass
    return p.AsValueString() or u"", False


def ask(key, *elements):
    """the first of these elements that has the parameter, asked."""
    for el in elements:
        p = el.get_Parameter(key) if el is not None else None
        if p is not None:
            return text_of(p)
    return u"", False


def room(door, side, phase):
    """the room on the "ToRoom" or "FromRoom" side, in this phase. None when there is none."""
    return getattr(door, "get_" + side)(phase)       # door.ToRoom[phase] asks IronPython for a part of the last phase's room


def room_name(door, phase):
    for side in OF_ROOM:
        r = room(door, side, phase)
        if r is not None:
            said = [ask(k, r)[0] for k in (DB.BuiltInParameter.ROOM_NAME, DB.BuiltInParameter.ROOM_NUMBER)]
            return u" ".join(x for x in said if x)
    return u""


class Phases(object):
    """which doors the schedule's phase and phase filter show. Without a schedule: those not demolished."""
    def __init__(self, doc, schedule):
        self.phase = self.filter = None
        if schedule is not None:
            for name in ("phase", "filter"):
                p = schedule.get_Parameter(DB.BuiltInParameter.VIEW_PHASE if name == "phase" else DB.BuiltInParameter.VIEW_PHASE_FILTER)
                if p is not None and not none(p.AsElementId()):
                    setattr(self, name, doc.GetElement(p.AsElementId()))
        self.rooms = self.phase or list(doc.Phases)[-1]     # Document.Phases are in order, the last one is now
        self.known = {}

    def show(self, el):
        if self.phase is None:
            return none(el.DemolishedPhaseId)
        status = el.GetPhaseStatus(self.phase.Id)
        key = status.ToString()
        if key not in self.known:
            if key in ("Future", "Past"):            # not there yet, or gone: a phase filter has no say in them
                self.known[key] = False
            elif self.filter is None or key == "None":
                self.known[key] = True
            else:
                self.known[key] = self.filter.GetPhaseStatusPresentation(status) != DB.PhaseStatusPresentation.DontShow
        return self.known[key]


def wall_rating(wall, column):
    """the wall type's own Fire Rating, or the office's parameter that the doors use."""
    kind = wall.Document.GetElement(wall.GetTypeId())
    said = ask(DB.BuiltInParameter.FIRE_RATING, kind, wall)[0]
    if not said.strip() and column is not None and not isinstance(column.key, DB.BuiltInParameter):
        said = ask(column.key, wall)[0].strip() or ask(column.key, kind)[0]
    return said


class Read(object):
    """doors: what lib/poche_doors.py checks. columns, spelled: names. rating: the rating column's name, or None."""


def read(doc, schedule=None):
    out, phases, listed = Read(), Phases(doc, schedule), None
    cols, left = columns(doc, schedule) if schedule is not None else ([], 0)
    if schedule is not None:
        listed = set(e.Id.ToString() for e in DB.FilteredElementCollector(doc, schedule.Id)
                     .OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType())
    rating = ([c for c in cols if c.rating] or [None])[0]
    category = DB.ElementId(DB.BuiltInCategory.OST_Doors)
    out.doors, out.ids, out.notes, hidden, walls, levels = [], {}, [], 0, {}, {}
    for el in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType():
        if not isinstance(el, DB.FamilyInstance) or inside_door(el, category):
            continue
        option = el.DesignOption
        if option is not None and not option.IsPrimary:
            continue
        if not phases.show(el):
            hidden += 1
            continue
        kind, values = el.Symbol, {}
        for c in cols:
            if c.kind in OF_ROOM:
                r = room(el, c.kind, phases.rooms)
                values[c.name] = ask(c.key, r)[0]
            else:
                values[c.name], typed = ask(c.key, *((kind, el) if c.kind == "ElementType" else (el, kind)))
                c.typed = c.typed or typed
        if rating is not None:
            says = values[rating.name]
        else:
            says = ask(DB.BuiltInParameter.DOOR_FIRE_RATING, el, kind)[0] or ask(DB.BuiltInParameter.FIRE_RATING, el, kind)[0]
        host, wall, wall_says = el.Host, u"", u""
        walled = isinstance(host, DB.Wall)
        if walled:
            key = host.Id.ToString()
            if key not in walls:
                walls[key] = (name_of(doc.GetElement(host.GetTypeId())), wall_rating(host, rating))
            wall, wall_says = walls[key]
        lid = el.LevelId
        if none(lid):
            p = el.get_Parameter(DB.BuiltInParameter.INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM)
            lid = p.AsElementId() if p is not None else None
        key = u"" if none(lid) else lid.ToString()
        if key not in levels:
            levels[key] = name_of(doc.GetElement(lid)) if key else u""
        uid = el.UniqueId
        out.ids[uid] = el.Id
        out.doors.append({"id": uid, "mark": ask(DB.BuiltInParameter.ALL_MODEL_MARK, el)[0], "level": levels[key],
                          "room": room_name(el, phases.rooms), "type": name_of(kind), "values": values, "rating": says,
                          "walled": walled, "wall": wall, "wall_rating": wall_says,
                          "scheduled": listed is None or el.Id.ToString() in listed})
    out.columns, out.rating = [c.name for c in cols], rating.name if rating is not None else None
    out.spelled = [c.name for c in cols if c.typed]
    if hidden:
        out.notes.append(u"%d door%s left out: the %s." % (hidden, u" is" if hidden == 1 else u"s are",
                         u"schedule's phase doesn't show them" if phases.phase is not None else u"model says they are demolished"))
    if left:
        out.notes.append(u"%d column%s not checked, because Revit works %s out." % (
            left, u" is" if left == 1 else u"s are", u"it" if left == 1 else u"them"))
    return out


def show(uidoc, eid):
    """selects one element and zooms to it. The model doesn't change."""
    from System.Collections.Generic import List
    uidoc.Selection.SetElementIds(List[DB.ElementId]([eid]))
    uidoc.ShowElements(eid)
