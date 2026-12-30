# -*- coding: utf-8 -*-
"""Reads one schedule: where every field comes from, the filters, the sorting, and what each family has of it. READ ONLY.

Nothing here opens a transaction or sets a value. One element that can't be read never stops the rest: it is counted.

API used, checked against the Revit API 2025 reference:
  ViewSchedule.Definition; ScheduleDefinition: CategoryId, GetFieldOrder, GetField, GetFilters, GetSortGroupFields, IsItemized,
    IsKeySchedule, IsMaterialTakeoff, IncludeLinkedFiles, IsFilteredBySheet
  ScheduleField: FieldId, FieldType, ParameterId, GetName, ColumnHeading, IsHidden, GetSpecTypeId, IsCalculatedField,
    IsCombinedParameterField, GetCombinedParameters; TableCellCombinedParameterData: ParamId, Prefix, Suffix, Separator
  ScheduleFilter: FieldId, FilterType, Is...Value, Get...Value; ScheduleSortGroupField: FieldId, SortOrder, ShowHeader, ShowFooter
  SharedParameterElement.GuidValue, ParameterElement.GetDefinition; InternalDefinition: GetDataType, GetGroupTypeId
  Document.ParameterBindings, DefinitionBindingMapIterator: MoveNext, Key, Current; ElementBinding.Categories, InstanceBinding
  LabelUtils: GetLabelForSpec, GetLabelForGroup; UnitFormatUtils.Format; Element: get_Parameter, GetParameters, DesignOption
  FilteredElementCollector(document, view id): what the schedule lists; FamilyInstance.SuperComponent, ElementType.FamilyName
"""
import datetime

from pyrevit import DB
from poche_names import name_of
import poche_doors_revit as DR
import poche_doortypes_revit as DT
import poche_fields as F
import poche_types_revit as TR

OF_ELEMENT = ("Instance", "ElementType")                 # the fields that the element itself or its type answers
YES_NO = u"autodesk.spec:spec.bool"


def _key(x):
    return x.ToString()


def schedules(doc):
    """[(id that stays, name, category)] by name. Without view templates and the revision tables of title blocks."""
    out = []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule):
        if not s.IsTemplate and not s.IsTitleblockRevisionSchedule:
            out.append((s.UniqueId, name_of(s), category_name(doc, s.Definition.CategoryId)))
    return sorted(out, key=lambda x: x[1].lower())


def category_name(doc, cid):
    if DR.none(cid):
        return u"More than one category"
    return name_of(DB.Category.GetCategory(doc, cid))


def _label(how, tid):
    """Revit's own words for a kind or a group, or its id when it has none"""
    if tid is None or not tid.TypeId:
        return u""
    try:
        return u"%s" % how(tid)
    except Exception:
        return u"%s" % tid.TypeId


def _bindings(doc):
    """{parameter id: (instance, [category])} of the parameters that the project itself gives to categories"""
    out, it = {}, doc.ParameterBindings.ForwardIterator()
    while it.MoveNext():
        b = it.Current
        out[_key(it.Key.Id)] = (isinstance(b, DB.InstanceBinding), sorted(name_of(c) for c in b.Categories))
    return out


def _parameter(doc, pid, bound):
    """({source, guid, built_in, kind, group, bound, bound_to}, what get_Parameter needs)"""
    row = {"source": "unknown", "guid": None, "built_in": None, "kind": u"", "kind_id": u"", "group": u"", "bound": [],
           "bound_to": None}
    if DR.none(pid):
        return row, None
    key = DR.built_in(pid)
    if key is not None:
        row.update(source="built-in", built_in=key.ToString())
        return row, key
    e = doc.GetElement(pid)
    if not isinstance(e, DB.ParameterElement):
        return row, None
    d = e.GetDefinition()
    row["source"] = "project"
    if isinstance(e, DB.SharedParameterElement):
        row.update(source="shared", guid=e.GuidValue.ToString())
    kind = d.GetDataType()
    row.update(kind=_label(DB.LabelUtils.GetLabelForSpec, kind), kind_id=u"%s" % (kind.TypeId or u""),
               group=_label(DB.LabelUtils.GetLabelForGroup, d.GetGroupTypeId()))
    if _key(pid) in bound:
        instance, row["bound"] = bound[_key(pid)]
        row["bound_to"] = u"instance" if instance else u"type"
    return row, d


def _field(doc, field, order, bound):
    row, key = _parameter(doc, field.ParameterId, bound)
    row.update(key=_key(field.FieldId), order=order, name=u"%s" % field.GetName(), heading=field.ColumnHeading or u"",
               hidden=bool(field.IsHidden), of=field.FieldType.ToString(), filtered=False, sorted=False, parts=[])
    if field.IsCombinedParameterField:
        row["source"], key = "combined", None
        for part in field.GetCombinedParameters():
            what = _parameter(doc, part.ParamId, bound)[0]
            e = doc.GetElement(part.ParamId) if what["built_in"] is None else None
            row["parts"].append({"name": what["built_in"] or name_of(e), "source": what["source"], "guid": what["guid"],
                                 "prefix": part.Prefix or u"", "suffix": part.Suffix or u"", "separator": part.Separator or u""})
    elif field.IsCalculatedField or row["of"] in ("Count", "Percentage", "Formula"):
        row["source"], key = "calculated", None
    if not row["kind"]:
        kind = field.GetSpecTypeId()
        row["kind"] = _label(DB.LabelUtils.GetLabelForSpec, kind)
        row["kind_id"] = u"%s" % (kind.TypeId or u"") if kind is not None else u""
    return row, key if row["of"] in OF_ELEMENT else None


def _filter(doc, f, row):
    """(the row for the file, the value to compare with)"""
    said, wants = u"", None
    if f.IsStringValue:
        said = wants = u"%s" % (f.GetStringValue() or u"")
    elif f.IsIntegerValue:
        wants = f.GetIntegerValue()
        said = (u"Yes" if wants else u"No") if row["kind_id"].startswith(YES_NO) else u"%d" % wants
    elif f.IsDoubleValue:
        wants = f.GetDoubleValue()
        try:
            said = DB.UnitFormatUtils.Format(doc.GetUnits(), DB.ForgeTypeId(row["kind_id"]), wants, False)
        except Exception:                                # a plain number has no unit
            said = u"%s" % wants
    elif f.IsElementIdValue:
        eid = f.GetElementIdValue()
        said, wants = name_of(doc.GetElement(eid)), ("id", _key(eid))
    return {"field": row["name"], "key": row["key"], "ask": f.FilterType.ToString(), "value": said}, wants


def _raw(p):
    """a parameter's value the way passes() compares it"""
    kind = p.StorageType
    if kind == DB.StorageType.String:
        v = p.AsString()
        return None if v is None else u"%s" % v
    if not p.HasValue:
        return None
    if kind == DB.StorageType.ElementId:
        return ("id", _key(p.AsElementId()))
    return p.AsInteger() if kind == DB.StorageType.Integer else p.AsDouble() if kind == DB.StorageType.Double else None


def _find(key, el, kind):
    """(the parameter, where it is). The element is asked first, then its type."""
    for e, where in ((el, u"instance"), (kind, u"type")):
        p = e.get_Parameter(key) if e is not None else None
        if p is not None:
            return p, where
    return None, None


def _namesakes(name, el, kind):
    """other parameters that only look the same: the schedule doesn't read those"""
    out = []
    for e, where in ((el, u"instance"), (kind, u"type")):
        for p in (e.GetParameters(name) if e is not None else []):
            out.append(u"%s, %s" % (u"shared " + p.GUID.ToString() if p.IsShared else u"not shared", where))
    return out


def _text(doc, p):
    if p.StorageType == DB.StorageType.ElementId:
        eid = p.AsElementId()
        if DR.none(eid):
            return u""
        picked = DT._type_name(doc.GetElement(eid))      # a leaf or a frame picked in the door
        if picked:
            return picked
    return TR._text(p)


def _state(doc, g, row, key, el, kind, private):
    """counts one element's value for one field. Returns (has it, its value)."""
    s = g["fields"].setdefault(row["key"], {"filled": 0, "empty": 0, "lacks": 0, "where": [], "namesake": [], "values": {}})
    p, where = _find(key, el, kind)
    if p is None:
        s["lacks"] += 1
        for n in _namesakes(row["name"], el, kind):
            if n not in s["namesake"]:
                s["namesake"].append(n)
        return False, None
    if where not in s["where"]:
        s["where"].append(where)
    text = _text(doc, p)
    s["filled" if text else "empty"] += 1
    if text:
        text = u"(a name, not kept)" if private else text
        s["values"][text] = s["values"].get(text, 0) + 1
    return True, _raw(p)


def read(doc, schedule):
    d = schedule.Definition
    phases, bound = DR.Phases(doc, schedule), _bindings(doc)
    data = {"format": F.FORMAT, "version": F.VERSION, "model": TR.model_name(doc), "schedule": name_of(schedule),
            "revit": u"%s" % doc.Application.VersionNumber, "read": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "category": category_name(doc, d.CategoryId), "phase": name_of(phases.phase), "phase_filter": name_of(phases.filter),
            "settings": {"every_instance": bool(d.IsItemized), "key_schedule": bool(d.IsKeySchedule),
                         "material_takeoff": bool(d.IsMaterialTakeoff), "linked_files": bool(d.IncludeLinkedFiles),
                         "by_sheet": bool(d.IsFilteredBySheet)},
            "fields": [], "filters": [], "sorting": [], "families": [], "disagree": 0, "not_read": 0, "problems": []}

    def note(what, ex):
        said = u"%s: %s" % (what, ex)
        if said not in data["problems"]:
            data["problems"].append(said)

    by, keys = {}, {}
    for i, fid in enumerate(d.GetFieldOrder()):
        try:
            row, key = _field(doc, d.GetField(fid), i + 1, bound)
            data["fields"].append(row)
            by[row["key"]] = row
            if key is not None:
                keys[row["key"]] = key
        except Exception as ex:
            note(u"field %d" % (i + 1), ex)
    wants = []
    for f in d.GetFilters():
        row = by.get(_key(f.FieldId))
        if row is None:
            note(u"a filter", u"its field couldn't be read")
            continue
        row["filtered"] = True
        said, want = _filter(doc, f, row)
        data["filters"].append(said)
        wants.append(want)
    for s in d.GetSortGroupFields():
        row = by.get(_key(s.FieldId))
        if row is not None:
            row["sorted"] = True
            data["sorting"].append({"field": row["name"], "order": s.SortOrder.ToString(), "header": bool(s.ShowHeader),
                                    "footer": bool(s.ShowFooter), "blank_line": bool(s.ShowBlankLine)})
    if DR.none(d.CategoryId) or d.IsKeySchedule:         # nothing placed to compare with
        return data

    listed = set(_key(e.Id) for e in DB.FilteredElementCollector(doc, schedule.Id))
    groups, edited = {}, DB.BuiltInParameter.EDITED_BY
    for el in DB.FilteredElementCollector(doc).OfCategoryId(d.CategoryId).WhereElementIsNotElementType():
        try:
            kind = doc.GetElement(el.GetTypeId())
            inside = getattr(el, "SuperComponent", None) is not None
            family = u"%s" % (getattr(kind, "FamilyName", None) or name_of(kind) or u"(no family)")
            g = groups.setdefault((family, inside), {
                "family": family, "inside": inside, "placed": 0, "shown": 0, "other_phase": 0, "other_option": 0, "types": {},
                "stopped": [0] * len(wants), "unsure": [0] * len(wants), "fields": {}})
            shown, option = _key(el.Id) in listed, el.DesignOption
            off_phase, off_option = not phases.show(el), option is not None and not option.IsPrimary
            got = dict((k, _state(doc, g, by[k], key, el, kind, key == edited)) for k, key in keys.items())
            g["placed"] += 1
            g["types"][name_of(kind)] = g["types"].get(name_of(kind), 0) + 1
            g["shown"] += shown
            g["other_phase"] += off_phase
            g["other_option"] += off_option
            stopped = False
            for i, f in enumerate(data["filters"]):
                has = got.get(f["key"])
                says = F.passes(f["ask"], has[0], has[1], wants[i]) if has is not None else None
                g["stopped"][i] += says is False
                g["unsure"][i] += says is None
                stopped = stopped or says is False
            data["disagree"] += shown and stopped        # Revit lists it, though we read that a filter keeps it out
        except Exception as ex:
            data["not_read"] += 1
            note(u"a placed element", ex)
    for g in groups.values():
        for s in g["fields"].values():
            s["values"] = [[v, n] for v, n in sorted(s["values"].items(), key=lambda x: (-x[1], x[0]))[:12]]
        data["families"].append(g)
    data["families"].sort(key=lambda g: (g["inside"], g["family"].lower()))
    return data
