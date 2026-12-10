# -*- coding: utf-8 -*-
"""Sheet facts used for naming: Stage values and Sheet Collections.

Sheet Collections arrived in Revit 2025 (ViewSheet.SheetCollectionId, SheetCollection
element). Where a project uses them they are the clearest grouping, so they are
matched before Stage. Where it doesn't (or on older Revit), everything still works
from poche_names import name_of
from Stage alone.

API (Revit API 25.5): ViewSheet.SheetCollectionId, SheetCollection, ElementId.InvalidElementId
"""
import collections

from pyrevit import DB


def collection_name(doc, sheet):
    try:
        cid = sheet.SheetCollectionId
    except Exception:          # Revit before 2025
        return None
    if cid is None or cid == DB.ElementId.InvalidElementId:
        return None
    el = doc.GetElement(cid)
    return name_of(el) if el is not None else None


def text_param(sheet, name):
    p = sheet.LookupParameter(name)
    v = p.AsString() if p is not None else None
    return v or None


def counts(doc, sheets, stage_param=u"Stage"):
    """(stage_counts, collection_counts) for a set of sheets."""
    stages, cols = collections.Counter(), collections.Counter()
    for sh in sheets:
        v = text_param(sh, stage_param)
        if v:
            stages[v] += 1
        c = collection_name(doc, sh)
        if c:
            cols[c] += 1
    return stages, cols
