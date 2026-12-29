# -*- coding: utf-8 -*-
"""Families > Family Library.

All the families Poché built, and the ones in the folders you add: a picture, the version, whether it passed its tests and is
saved, and whether the open project holds an older version. It only looks. It never loads a family, because loading from a
script crashed Revit: it opens the folder, and a person loads.

What it says comes from the reports, the files and the open model every time. No list is kept, so nothing can go out of date.

API used, checked against the Revit API 2025 reference:
  FilteredElementCollector, FamilyInstanceFilter, Family.GetFamilySymbolIds ... db-f.md
  Element.LookupParameter, Parameter.AsString ................................. db-e.md, db-n-p.md
"""
__title__ = "Family\nLibrary"
__doc__ = (u"Shows all your families in one place: a picture, the version, and whether each one passed its tests and is saved. "
           u"It also shows when this project holds an older version.\n\nUse when: you want to find a family, or see whether a project "
           u"is up to date.\nChanges in the model: none. It only looks. You load a family yourself.")

import os

from pyrevit import DB, forms, revit, script
from poche_names import name_of
import poche_dialogs as D
import poche_family_library as L
import poche_family_library_window as W
import poche_family_record as record
import poche_ui as ui

SEC = "families"
CLOUD = 0x1000 | 0x400000                            # a file that is only in OneDrive: offline, or fetched when it is read
doc = revit.doc
home = os.path.join(ui.exchange_dir(__file__), "families")
built, begun, reports, kept = [os.path.join(home, n) for n in ("built", "main", "reports", "library folders.txt")]


def documents():
    """the Documents folder, wherever Windows or OneDrive keeps it."""
    from System import Environment
    return u"%s" % Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments)


def local(path):
    try:
        from System.IO import File
        return not int(File.GetAttributes(path)) & CLOUD
    except Exception:
        return True


def in_model(names):
    """{family: {"line", "placed"}} for the families of the library that are loaded in the open model."""
    out = {}
    if doc is None:
        return out
    for family in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        name = name_of(family)
        if name not in names:
            continue
        said, placed = None, 0
        for eid in family.GetFamilySymbolIds():
            p = doc.GetElement(eid).LookupParameter(L.LINE)
            said = said or (p.AsString() if p is not None and p.StorageType == DB.StorageType.String else None)
            placed += DB.FilteredElementCollector(doc).WherePasses(DB.FamilyInstanceFilter(doc, eid)).GetElementCount()
        out[name] = {"line": said, "placed": placed}
    return out


def read():
    places = [(built, True), (begun, True), (documents(), False)] + [(f, True) for f in L.folders(kept)]
    said = record.record(reports, [built, begun])    # only Poché's own two: it looks in every folder inside, and Documents can be huge
    paths = L.find(places)
    seen = set(os.path.normcase(p) for p in paths)
    paths += [r["file"] for r in said.values() if r["file"] and os.path.normcase(r["file"]) not in seen]      # a family built in a file elsewhere
    files = L.look(paths, local)
    return L.rows(said, files, in_model(set(said) | set(files)), [built])


kind = None if doc is None else u"family" if doc.IsFamilyDocument else u"project"
while True:
    answer, path = W.show(read(), kind)
    if answer != W.FOLDER:
        break
    folder = forms.pick_folder(title=u"Pick a folder with families")       # Windows' own window: Poché has none for folders
    if folder:
        L.add_folder(kept, folder)
if answer == W.OPEN:
    try:
        try:                                         # with the file picked out in the folder
            import clr
            clr.AddReference("System.Diagnostics.Process")               # .NET 8 keeps it in a file of its own
            from System.Diagnostics import Process
            Process.Start(u"explorer.exe", u'/select,"%s"' % path)
        except Exception:
            os.startfile(os.path.dirname(path))
    except Exception as ex:
        D.notice(u"The folder didn't open", u"Open it by hand. The family is there.", detail=u"%s\n%s" % (path, ex), eyebrow=u"Families",
                 section=SEC, ok=u"Close")
