# -*- coding: utf-8 -*-
"""The door families placed in another project, and a copy of the chosen ones in a folder, for a person to load by hand.

A script never loads a family. So a door doesn't go straight into the project: its family is saved as a file, and nothing
in either project changes. A leaf or frame picked in a door is offered too: it can be a family that the door's own file
doesn't hold.

API used, checked against RevitAPI.xml 2025.4:
  Document: EditFamily (never while a change is open), SaveAs(String), Close(Boolean), Phases
  Family: IsEditable, IsInPlace; FamilyInstance: Symbol, SuperComponent, GetSubComponentIds; Element.CreatedPhaseId
"""
import os
import re

from pyrevit import DB
from poche_names import name_of
import poche_types as T


def _instances(doc):
    return [e for e in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType()
            if isinstance(e, DB.FamilyInstance)]


def read(doc):
    """({family id: door family}, how many placed doors could not be read)
    door family: {id, name, element, in_place, types: names, doors: {phase id: placed}, inside: {phase id: doors that hold it}}"""
    rows, missed = {}, 0

    def note(e, phase, where):
        family = e.Symbol.Family
        row = rows.setdefault(family.Id.ToString(), {
            "id": family.Id.ToString(), "name": name_of(family), "element": family, "in_place": bool(family.IsInPlace),
            "types": {}, "doors": {}, "inside": {}})
        row[where][phase] = row[where].get(phase, 0) + 1
        row["types"].setdefault(phase, set()).add(name_of(e.Symbol))

    for e in _instances(doc):
        try:
            if e.SuperComponent is not None:                 # counted with the door that holds it
                continue
            phase = e.CreatedPhaseId.ToString()
            note(e, phase, "doors")
            for i in e.GetSubComponentIds():
                part = doc.GetElement(i)
                if isinstance(part, DB.FamilyInstance):
                    note(part, phase, "inside")
        except Exception:
            missed += 1
    return rows, missed


def offered(rows, phase, here):
    """(families to offer, [(name, why not)]) for one phase id, or for all when it is None. here: family names of this project"""
    count = lambda d: sum(n for p, n in d.items() if phase in (None, p))
    offer, left = [], []
    for row in rows.values():
        doors, inside = count(row["doors"]), count(row["inside"])
        if not doors and not inside:
            continue
        if row["in_place"]:
            left.append((row["name"], u"made in place, so it has no file"))
        elif row["name"] in here:
            left.append((row["name"], u"a family with this name is already here"))
        else:
            types = set(t for p, names in row["types"].items() if phase in (None, p) for t in names)
            offer.append(dict(row, count=doors, within=inside, types=sorted(types, key=T.natural)))
    return (sorted(offer, key=lambda r: (not r["count"], T.natural(r["name"]))), sorted(left))


def words(row):
    if row["count"]:
        return u"%d placed \u00b7 %s" % (row["count"], u", ".join(row["types"][:3]) + (u" \u2026" if len(row["types"]) > 3 else u""))
    return u"a part inside %d door%s" % (row["within"], u"" if row["within"] == 1 else u"s")


def names(doc):
    return set(name_of(f) for f in DB.FilteredElementCollector(doc).OfClass(DB.Family))


def save(doc, rows, folder):
    """save a copy of each family in a new folder. ([name saved], [(name, why not)]). No change may be open"""
    done, failed = [], []
    if not os.path.isdir(folder):
        os.makedirs(folder)
    for row in rows:
        inner = None
        try:
            if not row["element"].IsEditable:
                raise IOError(u"Revit says it can't be edited")
            path = os.path.join(folder, re.sub(r'[<>:"/\\|?*\x00-\x1f]', u"_", row["name"]) + u".rfa")
            inner = doc.EditFamily(row["element"])
            inner.SaveAs(path)
            if not os.path.isfile(path):
                raise IOError(u"Revit raised no error, but there is no file")
            done.append(row["name"])
        except Exception as ex:
            failed.append((row["name"], u"%s" % ex))
        finally:
            if inner is not None:
                try:
                    inner.Close(False)
                except Exception as ex:
                    failed.append((row["name"], u"its copy could not be closed: %s" % ex))
    return done, failed
