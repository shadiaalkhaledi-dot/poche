# -*- coding: utf-8 -*-
"""Makes wall and ceiling types from a list (poche_types_library), in one undo step.

Each one starts as a duplicate of a type this project has, because Revit can't make one from nothing. Its layers are then
replaced and the text it inherited is emptied, so no rating, keynote or mark of the other type stays behind.

API used, checked against the Revit API 2025 reference:
  ElementType.Duplicate(String); HostObjAttributes.GetCompoundStructure, SetCompoundStructure
  CompoundStructure: CreateSimpleCompoundStructure(IList<CompoundStructureLayer>), SetNumberOfShellLayers, OpeningWrapping,
                     EndCap; CompoundStructureLayer(Double, MaterialFunctionAssignment, ElementId)
  WallType: Kind, Function; Parameter: IsReadOnly, StorageType, HasValue, Set; Transaction
"""
from System.Collections.Generic import List

from pyrevit import DB
from poche_names import name_of
import poche_types_revit as R

TEXT = (("fire_rating", "FIRE_RATING"), ("type_mark", "ALL_MODEL_TYPE_MARK"))
MORE = ((u"Description", "ALL_MODEL_DESCRIPTION"), (u"Type Comments", "ALL_MODEL_TYPE_COMMENTS"))


def base(doc, group):
    """a plain type of this project to start from, the first by name, or None"""
    rows = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.WallType if group == u"Walls" else DB.CeilingType):
        if group == u"Walls" and t.Kind != DB.WallKind.Basic:
            continue
        if t.GetCompoundStructure() is not None:
            rows.append((name_of(t), t))
    return sorted(rows, key=lambda r: r[0])[0][1] if rows else None


def _structure(t, ids):
    layers = List[DB.CompoundStructureLayer]()
    for x in t["layers"]:
        layers.Add(DB.CompoundStructureLayer(x["mm"] / R.MM, getattr(DB.MaterialFunctionAssignment, x["function"]),
                                             ids.get(x["material"], DB.ElementId.InvalidElementId)))
    cs = DB.CompoundStructure.CreateSimpleCompoundStructure(layers)
    core = [i for i, x in enumerate(t["layers"]) if x["core"]]
    cs.SetNumberOfShellLayers(DB.ShellLayerType.Exterior, core[0])
    cs.SetNumberOfShellLayers(DB.ShellLayerType.Interior, len(t["layers"]) - 1 - core[-1])
    if t["group"] == u"Walls":                         # "None" is a word Python keeps for itself, so by getattr
        cs.OpeningWrapping = getattr(DB.OpeningWrappingCondition, "None")
        cs.EndCap = getattr(DB.EndCapCondition, "None")
    return cs


def _empty(new):
    """take out the text and the picture that came with the duplicate. Returns [(parameter, its text)] for what Revit kept"""
    b = DB.BuiltInParameter                            # its own name is a text too, and Revit takes no empty name
    names = (b.SYMBOL_NAME_PARAM, b.SYMBOL_FAMILY_NAME_PARAM, b.ALL_MODEL_FAMILY_NAME)
    kept, skip = [], R.not_settings() | set(DB.ElementId(x).ToString() for x in names)
    for p in new.Parameters:
        if p.IsReadOnly or not p.HasValue or p.StorageType != DB.StorageType.String or p.Id.ToString() in skip:
            continue
        old = p.AsString()
        if old:
            try:
                p.Set(u"")
            except Exception:                          # some text can't be empty: it is read again just below, and named
                pass
            if p.AsString():
                kept.append((p, old))
    p = new.get_Parameter(DB.BuiltInParameter.ALL_MODEL_TYPE_IMAGE)
    if p is not None and not p.IsReadOnly:
        p.Set(DB.ElementId.InvalidElementId)
    return kept


def _write(new, built_in, value):
    p = new.get_Parameter(getattr(DB.BuiltInParameter, built_in))
    if value and p is not None and not p.IsReadOnly:
        p.Set(value)


def make(doc, types):
    """make these types. None when it worked, else why nothing was changed. Each type gets its "family" filled in,
    and "stayed": the names of inherited texts that Revit kept, with "start", the type they came from"""
    ids = dict((name_of(m), m.Id) for m in DB.FilteredElementCollector(doc).OfClass(DB.Material))
    change = DB.Transaction(doc, u"Poch\u00e9: make types")
    change.Start()
    doing = u""
    try:
        starts = {}
        for t in types:
            doing = t["name"]
            if t["group"] not in starts:
                starts[t["group"]] = base(doc, t["group"])
            start = starts[t["group"]]
            if start is None:
                raise ValueError(u"this project has no plain type to start from")
            new = start.Duplicate(t["name"])
            kept = _empty(new)
            new.SetCompoundStructure(_structure(t, ids))
            if t["group"] == u"Walls":
                new.Function = getattr(DB.WallFunction, t["function"])
            for key, built_in in TEXT:
                _write(new, built_in, t[key])
            for key, built_in in MORE:
                _write(new, built_in, t["params"].get(key))
            t["family"], t["start"] = u"%s" % new.FamilyName, name_of(start)
            t["stayed"] = [p.Definition.Name for p, old in kept if p.AsString() == old]
        if change.Commit() != DB.TransactionStatus.Committed:
            return u"Revit did not keep the change."
    except Exception as ex:
        if change.HasStarted() and not change.HasEnded():
            change.RollBack()
        return u"%s: %s" % (doing, ex)
    return None
