# -*- coding: utf-8 -*-
"""Reads every wall, ceiling, floor and roof type of a model into plain data (poche_types). READ ONLY.

Nothing here opens a transaction or sets a value. One type that can't be read never stops the rest: what went wrong is
kept with that type.

API used, checked against the Revit API 2025 reference:
  WallType: Kind, Function, Width; CeilingType, FloorType, RoofType; ElementType.FamilyName
  HostObjAttributes.GetCompoundStructure
  CompoundStructure: GetLayers, IsCoreLayer, VariableLayerIndex, StructuralMaterialIndex, OpeningWrapping, EndCap,
                     IsVerticallyCompound, GetWidth
  CompoundStructureLayer: Function, MaterialId, Width, LayerCapFlag
  Wall: IsStackedWall, IsStackedWallMember, GetStackedWallMemberIds
  Element: GetTypeId, CreatedPhaseId, DemolishedPhaseId, DesignOption, get_Parameter, Parameters
  Parameter: Id, AsString, AsValueString, AsDouble, HasValue, StorageType
  RevitLinkInstance.GetLinkDocument
"""
import datetime
import os

from pyrevit import DB
from poche_names import name_of
import poche_sheetcheck_revit as RV
import poche_types as T

MM, M2 = 304.8, 0.09290304                             # one foot in mm, one square foot in square metres

KINDS = [(u"Walls", "WallType", ["OST_Walls"]), (u"Ceilings", "CeilingType", ["OST_Ceilings"]),
         (u"Floors", "FloorType", ["OST_Floors", "OST_StructuralFoundation"]), (u"Roofs", "RoofType", ["OST_Roofs"])]


def _key(eid):
    return eid.ToString()


def model_name(doc):
    """the central model's file name, never the local copy's title (which ends in the user's name)"""
    path = RV.model_path(doc)
    if path.startswith(u"cloud:"):
        return doc.Title
    return os.path.splitext(os.path.basename(path.replace(u"\\", u"/")))[0] or doc.Title


def _text(p):
    if p is None or not p.HasValue:
        return u""
    v = p.AsString() if p.StorageType == DB.StorageType.String else p.AsValueString()
    return v or u""


def _built_in(e, name):
    return _text(e.get_Parameter(getattr(DB.BuiltInParameter, name)))


def not_settings():
    """ids of what Revit keeps for itself on every type: who edits it (a person's name), its workset, its IFC number"""
    b = DB.BuiltInParameter
    return set(_key(DB.ElementId(x)) for x in (b.EDITED_BY, b.ELEM_PARTITION_PARAM, b.IFC_TYPE_GUID))


def _params(e, problems, texts=None):
    """every setting that holds something, by the name Revit shows. The names of the typed ones also go into texts"""
    out, skip = {}, not_settings()
    for p in e.Parameters:
        name = None
        try:
            if _key(p.Id) in skip:
                continue
            name = p.Definition.Name
            v = _text(p)
            if v:
                if out.get(name, v) != v:              # two parameters can show the same name
                    name += u" (2)"
                out[name] = v
                if texts is not None and p.StorageType == DB.StorageType.String:
                    texts.append(name)
        except Exception as ex:
            problems.append(u"parameter %s: %s" % (name or u"?", ex))
    return out


def _number(e, built_in):
    p = e.get_Parameter(getattr(DB.BuiltInParameter, built_in))
    return p.AsDouble() if p is not None and p.HasValue else 0.0


def _layers(doc, cs, materials):
    rows = []
    for i, layer in enumerate(cs.GetLayers()):
        m = doc.GetElement(layer.MaterialId)
        name = name_of(m) if m is not None else None
        if name and name not in materials:
            materials[name] = m
        rows.append({"function": layer.Function.ToString(), "material": name, "mm": round(layer.Width * MM, 2),
                     "core": bool(cs.IsCoreLayer(i)), "wraps": bool(layer.LayerCapFlag),
                     "variable": cs.VariableLayerIndex == i, "structural": cs.StructuralMaterialIndex == i})
    return rows


def _read_type(doc, group, t, materials):
    problems = []
    row = {"group": group, "id": _key(t.Id), "uid": t.UniqueId, "name": name_of(t), "family": u"", "layers": [],
           "params": {}, "texts": [], "used": {"count": 0}, "problems": problems}

    def part(what, read):
        try:
            read()
        except Exception as ex:
            problems.append(u"%s: %s" % (what, ex))

    def wall():
        row["kind"] = t.Kind.ToString()
        row["function"] = t.Function.ToString()
        row["width"] = round(t.Width * MM, 2)

    def structure():
        cs = t.GetCompoundStructure()
        if cs is None:                                 # curtain and stacked walls, basic ceilings
            return
        row["layers"] = _layers(doc, cs, materials)
        row["width"] = round(cs.GetWidth() * MM, 2)
        if group == u"Walls":
            row["wraps_at_openings"] = cs.OpeningWrapping.ToString()
            row["wraps_at_ends"] = cs.EndCap.ToString()
            row["split_regions"] = bool(cs.IsVerticallyCompound)

    part(u"family", lambda: row.update(family=u"%s" % t.FamilyName))
    if group == u"Walls":
        part(u"wall", wall)
    part(u"layers", structure)
    part(u"rating", lambda: row.update(fire_rating=_built_in(t, "FIRE_RATING")))
    part(u"type mark", lambda: row.update(type_mark=_built_in(t, "ALL_MODEL_TYPE_MARK")))
    part(u"parameters", lambda: row.update(params=_params(t, problems, row["texts"])))
    return row


def _bump(d, key, by=1):
    d[key] = d.get(key, 0) + by


def _use(doc, e, row, phases):
    """count one placed element on its type"""
    used = row["used"]
    if row["group"] == u"Walls" and e.IsStackedWallMember:   # its stacked wall is counted, not this piece of it
        _bump(used, "in_stacked")
        return
    used["count"] += 1
    _bump(used, "area_m2", _number(e, "HOST_AREA_COMPUTED") * M2)
    if row["group"] == u"Walls":
        _bump(used, "length_m", _number(e, "CURVE_ELEM_LENGTH") * MM / 1000.0)
        if e.IsStackedWall and "stack" not in row:
            row["stack"] = [{"type": name_of(doc.GetElement(x.GetTypeId())),
                             "height": round(_number(x, "WALL_USER_HEIGHT_PARAM") * MM, 1)}
                            for x in [doc.GetElement(i) for i in e.GetStackedWallMemberIds()]]
    _bump(used.setdefault("phases", {}), phases.get(_key(e.CreatedPhaseId), u"(none)"))
    if _key(e.DemolishedPhaseId) in phases:
        _bump(used, "demolished")
    if e.DesignOption is not None:
        _bump(used, "in_options")


def _placed(doc, category):
    return (DB.FilteredElementCollector(doc).OfCategory(getattr(DB.BuiltInCategory, category))
            .WhereElementIsNotElementType())


def _links(doc):
    """the loaded links that hold types of their own, so the person knows where else to run this"""
    rows, seen = [], set()
    for inst in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        other = inst.GetLinkDocument()
        if other is None:
            name = name_of(doc.GetElement(inst.GetTypeId()))
            if name not in seen:
                seen.add(name)
                rows.append({"name": name, "loaded": False})
            continue
        path = RV.model_path(other)
        if path in seen:
            continue
        seen.add(path)
        row = {"name": model_name(other), "loaded": True}
        for group, _, categories in KINDS[:2]:
            row[group] = _placed(other, categories[0]).GetElementCount()
        rows.append(row)
    return rows


def read(doc):
    now = datetime.datetime.now()
    data = {"format": T.FORMAT, "version": T.VERSION, "model": model_name(doc), "units": u"mm",
            "revit": u"%s" % doc.Application.VersionNumber, "exported": now.strftime("%Y-%m-%d %H:%M"),
            "types": [], "materials": {}, "in_place": {}, "links": [], "problems": []}
    materials, rows = {}, {}
    for group, cls, _ in KINDS:
        for t in DB.FilteredElementCollector(doc).OfClass(getattr(DB, cls)):
            row = _read_type(doc, group, t, materials)
            rows[_key(t.Id)] = row
            data["types"].append(row)

    phases = dict((_key(p.Id), name_of(p)) for p in doc.Phases)
    for group, _, categories in KINDS:
        for category in categories:
            for e in _placed(doc, category):
                row = rows.get(_key(e.GetTypeId()))
                try:
                    if row is not None:
                        _use(doc, e, row, phases)
                    elif isinstance(e, DB.FamilyInstance) and e.Symbol.Family.IsInPlace:
                        _bump(data["in_place"], group)
                except Exception as ex:
                    text = u"a placed one: %s" % ex
                    where = row["problems"] if row is not None else data["problems"]
                    if text not in where:
                        where.append(text)
    for row in data["types"]:
        for k in ("area_m2", "length_m"):
            if k in row["used"]:
                row["used"][k] = round(row["used"][k], 1)

    for name, m in materials.items():
        data["materials"][name] = _params(m, data["problems"])
    try:
        data["links"] = _links(doc)
    except Exception as ex:
        data["problems"].append(u"links: %s" % ex)
    return data
