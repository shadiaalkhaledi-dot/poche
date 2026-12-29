# -*- coding: utf-8 -*-
"""Reads every door family, and how each placed door is put together, into plain data (poche_doortypes). READ ONLY.

Nothing here opens a transaction, sets a value, or opens or loads a family. One door that can't be read never stops the
rest: what went wrong is kept. Every value goes by the name Revit shows, so no office's parameter names are in here.

API used, checked against RevitAPI.xml 2025.4:
  Family: FamilyCategory, FamilyPlacementType, IsInPlace, GetFamilySymbolIds
  FamilyInstance: Symbol, SuperComponent, GetSubComponentIds, Host
  NestedFamilyTypeReference: FamilyName, TypeName (a drop-down's value when the part isn't shared)
  Parameter: Id, Definition, IsShared, GUID, StorageType, AsElementId; BuiltInParameter.EDITED_BY, FAMILY_SHARED
  Element: CreatedPhaseId, DemolishedPhaseId, DesignOption, GetTypeId
  ViewSchedule.Definition; ScheduleDefinition: CategoryId, IsKeySchedule, GetFieldOrder, GetField
  ScheduleField: ColumnHeading, GetName, FieldType; RevitLinkInstance.GetLinkDocument
"""
import datetime

from pyrevit import DB
from poche_names import name_of
import poche_doortypes as T
import poche_sheetcheck_revit as RV
import poche_types_revit as TR


def _key(eid):
    return eid.ToString()


def _doors(doc):
    return (DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Doors)
            .WhereElementIsNotElementType())


def _type_name(e):
    """Family : Type of a family type, or None for anything else"""
    if isinstance(e, DB.FamilySymbol):
        return T.one_name(u"%s" % e.FamilyName, name_of(e))
    if isinstance(e, DB.NestedFamilyTypeReference):
        return T.one_name(u"%s" % e.FamilyName, u"%s" % e.TypeName)
    return None


def _values(doc, e, instance, known, problems):
    """({name: text}, {name: Family : Type}). Leaves out who last edited it: a survey holds no people's names."""
    params, picks, skip = {}, {}, _key(DB.ElementId(DB.BuiltInParameter.EDITED_BY))
    for p in e.Parameters:
        name = None
        try:
            if _key(p.Id) == skip:
                continue
            name = p.Definition.Name
            own = not _key(p.Id).startswith("-")            # built-in ids are negative
            if own and p.StorageType == DB.StorageType.ElementId:
                picked = _type_name(doc.GetElement(p.AsElementId()))
                if picked:
                    picks[name] = picked
            text = picks.get(name) or TR._text(p)
            if text:
                params[name if params.get(name, text) == text else name + u" (2)"] = text   # two can show the same name
            if own and name not in known:
                known[name] = {"instance": instance, "shared": p.GUID.ToString() if p.IsShared else None}
        except Exception as ex:
            said = u"parameter %s: %s" % (name or u"?", ex)
            if said not in problems:
                problems.append(said)
    return params, picks


def _family(doc, f, known, types):
    row = {"name": name_of(f), "placement": u"", "shared": False, "in_place": False, "types": [], "problems": []}
    try:
        row["in_place"] = bool(f.IsInPlace)
        row["placement"] = f.FamilyPlacementType.ToString()
        p = f.get_Parameter(DB.BuiltInParameter.FAMILY_SHARED)
        row["shared"] = p is not None and p.AsInteger() == 1
    except Exception as ex:
        row["problems"].append(u"%s" % ex)
    for i in f.GetFamilySymbolIds():
        t = doc.GetElement(i)
        params, _ = _values(doc, t, False, known, row["problems"])
        kind = {"name": name_of(t), "uid": t.UniqueId, "params": params, "count": 0, "inside": 0}
        types[_key(i)] = kind
        row["types"].append(kind)
    return row


def _door(doc, e, phases, known, problems):
    host = e.Host
    row = {"uid": e.UniqueId, "family": u"%s" % e.Symbol.FamilyName, "type": name_of(e.Symbol),
           "wall": name_of(doc.GetElement(host.GetTypeId())) if isinstance(host, DB.Wall) else u"",
           "phase": phases.get(_key(e.CreatedPhaseId), u""), "demolished": _key(e.DemolishedPhaseId) in phases,
           "option": e.DesignOption is not None, "parts": []}
    row["params"], row["picks"] = _values(doc, e, True, known, problems)
    for i in e.GetSubComponentIds():
        name = _type_name(doc.GetElement(doc.GetElement(i).GetTypeId()))
        if name:
            row["parts"].append(name)
    return row


def _schedules(doc, note):
    rows, doors = [], _key(DB.ElementId(DB.BuiltInCategory.OST_Doors))
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule):
        try:
            d = s.Definition if not s.IsTemplate else None
            if d is None or _key(d.CategoryId) != doors or d.IsKeySchedule:
                continue
            fields = [d.GetField(i) for i in d.GetFieldOrder()]
            rows.append({"name": name_of(s),
                         "columns": [[f.ColumnHeading or u"", f.GetName(), f.FieldType.ToString()] for f in fields]})
        except Exception as ex:
            note(u"schedule %s" % name_of(s), ex)
    return rows


def _links(doc, note):
    """the links that hold doors of their own, so the person knows where else to run this"""
    rows, seen = [], set()
    for inst in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        other = inst.GetLinkDocument()
        key = RV.model_path(other) if other is not None else name_of(doc.GetElement(inst.GetTypeId()))
        if key in seen:
            continue
        seen.add(key)
        rows.append({"name": TR.model_name(other) if other is not None else key, "loaded": other is not None,
                     "doors": _doors(other).GetElementCount() if other is not None else 0})
    return rows


def read(doc):
    data = {"format": T.FORMAT, "version": T.VERSION, "model": TR.model_name(doc), "units": u"mm",
            "revit": u"%s" % doc.Application.VersionNumber, "exported": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "families": [], "doors": [], "not_read": 0, "parameters": {}, "schedules": [], "links": [], "problems": []}
    known, types, wrong = data["parameters"], {}, data["problems"]
    doors = _key(DB.ElementId(DB.BuiltInCategory.OST_Doors))

    def note(what, ex):
        said = u"%s: %s" % (what, ex)
        if said not in wrong:
            wrong.append(said)

    for f in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        try:
            if f.FamilyCategory is not None and _key(f.FamilyCategory.Id) == doors:
                data["families"].append(_family(doc, f, known, types))
        except Exception as ex:
            note(u"a door family", ex)
    phases = dict((_key(p.Id), name_of(p)) for p in doc.Phases)
    for e in _doors(doc):
        try:
            if not isinstance(e, DB.FamilyInstance):
                continue
            inside = e.SuperComponent is not None            # a leaf or a frame that belongs to another door
            kind = types.get(_key(e.GetTypeId()))
            if kind is not None:
                kind["inside" if inside else "count"] += 1
            if not inside:
                data["doors"].append(_door(doc, e, phases, known, wrong))
        except Exception as ex:
            data["not_read"] += 1
            note(u"a placed door", ex)
    for what, reader in (("schedules", _schedules), ("links", _links)):
        try:
            data[what] = reader(doc, note)
        except Exception as ex:
            note(what, ex)
    return data
