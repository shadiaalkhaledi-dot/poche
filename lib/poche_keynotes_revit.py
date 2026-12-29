# -*- coding: utf-8 -*-
"""Keynotes and the open model: the file it is linked to, where every keynote is used, and the reload.

API (Revit API 25.5):
  KeynoteTable.GetKeynoteTable, KeyBasedTreeEntryTable.Reload / LoadFrom (both need a transaction),
  KeyBasedTreeEntriesLoadResults.GetFailureMessages / GetFileReadErrors / GetFileSyntaxErrors ... db-j-l.md
  Element.IsExternalFileReference, GetExternalFileReference, GetExternalResourceReferences, OwnerViewId,
  ExternalFileReference.GetAbsolutePath, ExternalResourceReference.InSessionPath / CreateLocalResource,
  ExternalResourceTypes.BuiltInExternalResourceTypes.KeynoteTable, ExternalResourceLoadStatus ... db-e.md
  ModelPathUtils.ConvertModelPathToUserVisiblePath / ConvertUserVisiblePathToModelPath ............ db-m.md
  BuiltInParameter.KEY_VALUE / KEYNOTE_PARAM, BuiltInCategory.OST_KeynoteTags ..................... db-b-c.md
  UIDocument.ActiveView, Selection.SetElementIds, UIDocument.ShowElements .......................... ui.md
  IndependentTag.TagText .......................................................................... db-g-i.md
  Viewport.SheetId / ViewId, View.ViewType / GetPrimaryViewId, ViewSheet.SheetNumber .............. db-u-v.md
"""
import os

from pyrevit import DB

import poche_keynotes as K

KINDS = {"FloorPlan": u"Plan", "EngineeringPlan": u"Plan", "AreaPlan": u"Plan", "CeilingPlan": u"Ceiling plan",
         "Elevation": u"Elevation", "Section": u"Section", "Detail": u"Detail", "DraftingView": u"Detail",
         "Legend": u"Legend", "ThreeD": u"3D view", "DrawingSheet": u"Sheet"}


def linked_file(doc):
    """the path of the keynote text file this model is linked to, or None. The file may be out of reach."""
    table = DB.KeynoteTable.GetKeynoteTable(doc)
    if table is None:
        return None
    try:
        if table.IsExternalFileReference():
            path = table.GetExternalFileReference().GetAbsolutePath()
            path = DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(path) if path is not None else u""
            if path:
                return path
    except Exception:
        pass                                                         # then ask the other way
    try:
        for pair in table.GetExternalResourceReferences():
            path = pair.Value.InSessionPath
            if path and os.path.splitext(path)[1].lower() == u".txt":
                return path
    except Exception:
        pass                                                         # not linked to any file
    return None


class Found(object):
    """where this model uses the keynotes. Reading it changes nothing."""
    def __init__(self):
        self.uses = {}              # {code: [tag]}, a tag is [(kind of view, sheet number or empty)]. u"": tags without a code
        self.ids = {}               # {code: [the tags' ids]}
        self.types = {}             # {code: how many types and materials hold it}
        self.unread = 0             # tags whose code could not be read


def used(doc, notes):
    """Found for every keynote tag, type and material in the model. notes: {code: note} of the project's list."""
    out, sheets, known, by_text = Found(), {}, {}, {}
    for code in notes:
        by_text.setdefault(K.plain(notes[code]), []).append(code)
    for port in DB.FilteredElementCollector(doc).OfClass(DB.Viewport):
        sheet, view = doc.GetElement(port.SheetId), doc.GetElement(port.ViewId)
        if sheet is None or view is None:
            continue
        sheets.setdefault(port.ViewId.ToString(), set()).add(sheet.SheetNumber)
        first = view.GetPrimaryViewId()                              # a dependent view shows its first view's tags
        if first is not None and first != DB.ElementId.InvalidElementId:
            sheets.setdefault(first.ToString(), set()).add(sheet.SheetNumber)
    for tag in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_KeynoteTags) \
            .WhereElementIsNotElementType():
        code = _code(tag, notes, by_text)
        if code is None:
            out.unread += 1
            continue
        key = tag.OwnerViewId.ToString()
        if key not in known:
            view = doc.GetElement(tag.OwnerViewId)
            kind = KINDS.get(view.ViewType.ToString(), u"Other view") if view is not None else u"Other view"
            on = set([view.SheetNumber]) if isinstance(view, DB.ViewSheet) else sheets.get(key, set())
            known[key] = [(kind, s) for s in sorted(on)] or [(kind, u"")]
        out.uses.setdefault(code, []).append(known[key])
        out.ids.setdefault(code, []).append(tag.Id)
    for holders in (DB.FilteredElementCollector(doc).WhereElementIsElementType(),
                    DB.FilteredElementCollector(doc).OfClass(DB.Material)):
        for one in holders:
            p = one.get_Parameter(DB.BuiltInParameter.KEYNOTE_PARAM)
            code = (p.AsString() or u"").strip() if p is not None else u""
            if code:
                out.types[code] = out.types.get(code, 0) + 1
    return out


def _code(tag, notes, by_text):
    """the code of a tag, empty when it has none, None when this can't be told."""
    p = tag.get_Parameter(DB.BuiltInParameter.KEY_VALUE)
    value = (p.AsString() or u"").strip() if p is not None else u""
    try:
        text = (tag.TagText or u"").strip()                          # its number, or its note
    except Exception:
        text = None
    said = value or text                                             # what it shows may be older than its code
    if said and said in notes:
        return said
    alike = by_text.get(K.plain(said), ()) if said else ()
    if len(alike) == 1:
        return alike[0]
    if value:
        return value                                                 # a code the list doesn't have
    return u"" if p is not None and text is not None and text in (u"", u"?") else None


def select(uidoc, ids):
    """selects these tags, and opens the view the first one is in. Changes nothing in the model."""
    from System.Collections.Generic import List
    view = uidoc.Document.GetElement(uidoc.Document.GetElement(ids[0]).OwnerViewId)
    if view is not None:
        uidoc.ActiveView = view
    some, first = List[DB.ElementId](), List[DB.ElementId]()
    for i in ids:
        some.Add(i)
    first.Add(ids[0])
    uidoc.ShowElements(first)
    uidoc.Selection.SetElementIds(some)


def reload_keynotes(doc, path, linked):
    """reads the text file into the model again, or links it. One undo step. Returns [what Revit complained about]."""
    table, results = DB.KeynoteTable.GetKeynoteTable(doc), DB.KeyBasedTreeEntriesLoadResults()
    t = DB.Transaction(doc, u"Poch\u00e9: reload keynotes")
    t.Start()
    try:
        if linked:
            status = table.Reload(results)
        else:
            kind = DB.ExternalResourceTypes.BuiltInExternalResourceTypes.KeynoteTable
            place = DB.ExternalResourceReference.CreateLocalResource(
                doc, kind, DB.ModelPathUtils.ConvertUserVisiblePathToModelPath(path), DB.PathType.Absolute)
            status = table.LoadFrom(place, results)
        said = [u"%s" % x for x in list(results.GetFileReadErrors()) + list(results.GetFileSyntaxErrors())]
        said += [m.GetDescriptionText() for m in results.GetFailureMessages()]
        if status.ToString() not in ("Success", "ResourceAlreadyCurrent"):
            raise Exception(u"; ".join(said) or u"Revit answered %s" % status)
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the change")
        return said
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
