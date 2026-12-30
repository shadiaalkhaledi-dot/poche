# -*- coding: utf-8 -*-
"""Families > Family Library. Two halves: Families and Walls.

All the families Poché built, and the ones in the folders you add: a picture, the version, whether it passed its tests and is
saved, and whether the open project holds an older version. It only looks. It never loads a family, because loading from a
script crashed Revit: it opens the folder, and a person loads.

The Walls half (lib/poche_wall_library*.py) shows wall types drawn to scale, and copies the ticked ones from another open project
into this one: a preview first, one undo, and a type that is already here never changes. It can also make partitions that no
project has, one or several at once, from the ones that are here (lib/poche_wall_new.py): never with a fire rating, and with an STC only from the building code's own table.

What it says comes from the reports, the files and the open model every time. No list is kept, so nothing can go out of date.

API used, checked against the Revit API 2025 reference:
  FilteredElementCollector, FamilyInstanceFilter, Family.GetFamilySymbolIds ... db-f.md
  Element.LookupParameter, Parameter.AsString ................................. db-e.md, db-n-p.md
"""
__title__ = "Family\nLibrary"
__doc__ = (u"Shows all your families in one place: a picture, the version, and whether each one passed its tests and is saved. "
           u"It also shows when this project holds an older version.\n\nUse when: you want to find a family, or see whether a project "
           u"is up to date. Its Walls tab shows wall types with their layers, materials and ratings.\nChanges in the model: Families only looks, and "
           u"you load a family yourself. Walls adds the wall types you tick, with their materials, or makes missing ones from the others, after a preview. One undo step.")

import io
import json
import os
import time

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


# ---- the Walls half -------------------------------------------------------------------------------
def which_phase(WL, WR, others, again):
    """{project: phase}. Asked once for every open project with walls in more than one phase, and kept in a file. None = stopped"""
    path = os.path.join(ui.exchange_dir(__file__), "types", "library phases.txt")
    known, new = WL.phases(path), {}
    for name, _, types, there in others:
        if len(there) < 2 or (not again and known.get(name) in [u""] + [p for p, _ in there]):
            continue
        phase = D.pick([(p, None, p, WL.many(n, u"wall type")) for p, n in there] + [(u"", None, u"Any phase", u"also what is not placed")],
                       u"New in which phase?", message=u"The library offers the walls of %s that are built in that phase, and the older partitions that complete the set. Poch\u00e9 remembers it." % name,
                       button=u"Next", noun=u"phases", eyebrow=u"Library", section=SEC)
        if phase is None:
            return None
        new[name] = phase
    return WL.phases(path, new) if new else known


def read_walls():
    """(this project's walls, [(name, the open project, its walls, its phases)], its name or None, how many can't be shown).
    Projects that are only linked are left out: a link brings the walls of every consultant."""
    import poche_types_revit as R                    # here, so the Families half opens without them
    import poche_wall_library_revit as WR
    ours, others, left, project = [], [], 0, None
    if kind == u"project":
        project = R.model_name(doc)
        ours, left = WR.walls(doc)
        for other, name, linked in WR.B.sources(doc):
            if not linked:
                types, more = WR.walls(other)
                others.append((name, None if doc.IsReadOnly else other, types, WR.phases(other, types)))
                left += more
    return ours, others, project, left


def report(picked, checked, fresh):
    """the same file Bring In Types saves, so one reader is enough. Its path, or None"""
    import poche_types as T
    folder = os.path.join(ui.exchange_dir(__file__), "types")
    path = os.path.join(folder, T.file_name(u"brought into " + picked[0].into, time.strftime("%Y-%m-%d %H%M%S")))
    try:
        if not os.path.isdir(folder):
            os.makedirs(folder)
        with io.open(path, "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps({"format": u"poche-types-brought", "version": 1, "from": u", ".join(sorted(set(r.of for r in picked))),
                                      "types": [{"name": n, "wrong": w} for n, w in checked], "new_materials": fresh,
                                      "notes": [u"%s: %s" % (r.name, c) for r in picked for c in r.checks]},
                                     indent=1, sort_keys=True, ensure_ascii=False))
        return path
    except (IOError, OSError):
        return None


def make(rows, project):
    """walls that no project has, after one preview. True = back to the window, nothing was changed"""
    import poche_wall_new as WN
    import poche_wall_library_revit as WR
    ask, words, detail = WN.preview(rows)
    if not D.confirm(ask, words, yes=u"Make it", detail=detail, eyebrow=u"Library", section=SEC, width=640):
        return True
    error = WR.make(doc, rows)
    if error:
        D.notice(u"Nothing was changed", u"The wall was not made. Everything was undone." if len(rows) == 1 else u"None of the walls was made. Everything was undone.", detail=error, eyebrow=u"Library", section=SEC, ok=u"Close")
        return False
    try:
        checked = WR.checked(doc, rows)
        title, words, detail = WN.after(rows, checked)
        for r in rows:
            r.into, r.of = project, u"%s, made from %s" % (project, r.start.name)
        path = report(rows, checked, [])
        detail += u"\n\n" + (u"Report: %s" % path if path else u"The report could not be saved.")
    except Exception as ex:                          # it is in by now, so say it whatever happens here
        title, words, detail = u"Made, but not checked", u"The check stopped, so look yourself. One undo takes it all back.", u"%s" % ex
    D.notice(title, words, detail=detail, eyebrow=u"Library", section=SEC, ok=u"Close", width=640)
    return False


def walls(families):
    """the Walls window until it is left: True = back to the families. Never script.exit() here: after a change pyRevit would
    answer Cancelled, and Revit would take the walls out again."""
    import poche_wall_library as WL
    import poche_wall_library_window as WW
    import poche_wall_library_revit as WR
    global many_walls
    ours, others, project, curtain = read_walls()
    again, phases, ticked, rows, one = False, {}, [], None, None
    while True:
        if rows is None:
            picked = which_phase(WL, WR, others, again)
            if picked is None and not again:
                return True
            phases = picked if picked is not None else phases
            files = WL.kept(os.path.join(ui.exchange_dir(__file__), "types"), [project or u""] + [x[0] for x in others], phases)
            rows, left = WL.rows(ours, [(n, d, WL.of_phase(t, phases.get(n))) for n, d, t, _ in others], files, project)
            many_walls, ticked = len(rows), []
        used = sorted(set(phases[x[0]] for x in others if phases.get(x[0])))
        answer, ticked = WW.show(rows, project, families, left + curtain, [] if one else ticked or [], u" or ".join(used), bool([x for x in others if len(x[3]) > 1]), one, not (doc and doc.IsReadOnly))
        one = ticked[0] if answer == WW.ONE else [WW.M.place(r) for r in ticked] if answer == WW.MAKE else None
        if answer == WW.PHASE:
            again, rows = True, None
            continue
        if answer == WW.MAKE:
            if make(ticked, project):
                continue
            return False
        if answer not in (WW.BRING, WW.ONE):
            return answer == WW.FAMILIES
        have = WR.materials(doc)
        ask, words, detail = WL.preview(ticked, have)
        if not D.confirm(ask, words, yes=u"Bring them in", detail=detail, eyebrow=u"Library", section=SEC, width=640):
            continue
        error = WR.bring(doc, ticked)
        if error:
            D.notice(u"Nothing was changed", u"The walls were not brought in. Everything was undone.", detail=error, eyebrow=u"Library", section=SEC, ok=u"Close")
            return False
        try:
            checked, fresh = WR.checked(doc, ticked), sorted(WR.materials(doc) - have)
            title, words, detail = WL.after(checked, fresh)
            for r in ticked:
                r.into = project
            path = report(ticked, checked, fresh)
            detail += u"\n\n" + (u"Report: %s" % path if path else u"The report could not be saved.")
        except Exception as ex:                      # they are in by now, so say it whatever happens here
            title, words, detail = u"The walls are in, but not checked", u"The check stopped, so look at them yourself. One undo takes them back.", u"%s" % ex
        D.notice(title, words, detail=detail, eyebrow=u"Library", section=SEC, ok=u"Close", width=640)
        return False


kind = None if doc is None else u"family" if doc.IsFamilyDocument else u"project"
many_walls = None
while True:
    found = read()
    answer, path = W.show(found, kind, many_walls)
    if answer == W.WALLS:
        if walls(len(found)):
            continue
        break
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
