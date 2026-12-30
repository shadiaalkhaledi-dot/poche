# -*- coding: utf-8 -*-
"""Adds the shared fields that a schedule reads to the open family, from the file Study Schedule saved in a project.

The names, ids and kinds come from that file, so none are kept in this code. Only fields that the family itself has to bring are added: what the
project gives to the category is left out, because a second one with the same name would only confuse. One transaction, read back before and after
Revit keeps it. No value is set, nothing is loaded and the family isn't saved.

NOT PROVEN IN REVIT YET: a shared parameter that picks a nested family ("Family type"), made by a script. The reference lets
ExternalDefinitionCreationOptions take a category's id as the kind.
Calls checked against Poch\u00e9's Revit 2025 reference: FamilyManager: GetParameters AddParameter(ExternalDefinition, group, instance) CurrentType,
FamilyType.AsElementId, FamilyParameter: IsShared GUID IsInstance StorageType, Document.OwnerFamily, Family.FamilyCategory, GroupTypeId,
LabelUtils.GetLabelForGroup, ForgeTypeId(string), and those of poche_family_shared.
"""
import io
import json
import os

from pyrevit import DB

import poche_doortypes_revit as DT
import poche_family_shared as office
from poche_family_engine import first_line, undo
from poche_fields import FORMAT
from poche_names import name_of

GROUPS = ("Construction", "Materials", "Geometry", "IdentityData", "Text", "General", "Data", "Graphics", "Visibility", "Constraints",
          "FireProtection", "Electrical", "Structural", "Phasing")


class FieldsError(Exception):
    """Revit didn't take the fields the way they should be."""


def studies(folder):
    """[(file name, what it says)]: the newest study of each schedule, newest first."""
    found = {}
    for n in os.listdir(folder) if os.path.isdir(folder) else []:
        if not n.lower().endswith(".json"):
            continue
        try:
            with io.open(os.path.join(folder, n), encoding="utf-8") as f:
                data = json.load(f)
            key = (data["schedule"], data["model"]) if data["format"] == FORMAT else None
        except Exception:                                # some other file, or one cut short
            continue
        if key and (key not in found or data["read"] >= found[key][1]["read"]):
            found[key] = (n, data)
    return sorted(found.values(), key=lambda x: x[1]["read"], reverse=True)


def category_of(doc):
    return name_of(doc.OwnerFamily.FamilyCategory)


def is_shared(doc):
    p = doc.OwnerFamily.get_Parameter(DB.BuiltInParameter.FAMILY_SHARED)
    return p is not None and p.AsInteger() == 1


def compare(doc, data):
    """(fields to add, names it has already, names that another parameter took). Only what the family has to bring."""
    ids, names = set(), set()
    for p in doc.FamilyManager.GetParameters():
        names.add(p.Definition.Name)
        if p.IsShared:
            ids.add((u"%s" % p.GUID).lower())
    add, has, taken = [], [], []
    for f in data["fields"]:
        if f["source"] != "shared" or data["category"] in f["bound"] or f["of"] not in ("Instance", "ElementType") or not f["kind_id"]:
            continue
        if f["guid"].lower() in ids:
            has.append(f["name"])
        elif f["name"] in names:
            taken.append(f["name"])
        else:
            add.append(f)
    return add, has, taken


def group_for(label):
    """the group with these words in the Properties list. Data when it isn't one of the usual ones."""
    for n in GROUPS:
        g = getattr(DB.GroupTypeId, n)
        if label and DB.LabelUtils.GetLabelForGroup(g) == label:
            return g
    return DB.GroupTypeId.Data


def _find(fm, guid):
    for p in fm.GetParameters():
        if p.IsShared and (u"%s" % p.GUID).lower() == guid.lower():
            return p
    return None


def _check(doc, fields):
    """what each one is now: [(name, what it shows, instance?)]. Stops on the first that isn't as asked."""
    fm, out = doc.FamilyManager, []
    for f in fields:
        p, instance = _find(fm, f["guid"]), f["of"] == "Instance"
        if p is None:
            raise FieldsError(u"%s isn't in the family with its own id." % f["name"])
        kind = p.Definition.GetDataType().TypeId
        if p.Definition.Name != f["name"] or kind != f["kind_id"] or bool(p.IsInstance) != instance:
            raise FieldsError(u"%s came out differently: %s, %s, %s." % (f["name"], p.Definition.Name, kind,
                                                                        u"instance" if p.IsInstance else u"type"))
        shows = u""
        if p.StorageType == DB.StorageType.ElementId and fm.CurrentType is not None:
            e = doc.GetElement(fm.CurrentType.AsElementId(p))
            shows = DT._type_name(e) or name_of(e)
        out.append({"name": f["name"], "guid": f["guid"], "kind": f["kind"], "shows": shows, "instance": instance})
    return out


def add(doc, fields):
    """{added: [...], broke: words or None, at: name, undone, kept, file: words when Revit's shared parameter file wasn't put back}"""
    out = {"added": [], "broke": None, "at": u"", "undone": True, "kept": False, "file": None}
    shared, change = office.SharedFile(doc.Application), DB.Transaction(doc, "Poche: add the schedule's fields")
    try:
        change.Start()
        for f in fields:                                 # one file for each, as the engine does
            out["at"] = f["name"]
            try:
                made = shared.open([(f["name"], f["guid"], DB.ForgeTypeId(f["kind_id"]), u"")])[f["name"]][0]
                doc.FamilyManager.AddParameter(made, group_for(f["group"]), f["of"] == "Instance")
            finally:
                out["file"] = shared.close() or out["file"]
        out["at"] = u""
        doc.Regenerate()
        _check(doc, fields)
        if change.Commit() != DB.TransactionStatus.Committed:
            raise FieldsError(u"Revit didn't keep them.")
        out["kept"] = True
        out["added"] = _check(doc, fields)
    except Exception as ex:
        out["broke"] = first_line(ex)
        if change.GetStatus() == DB.TransactionStatus.Started:
            out["undone"] = undo(change)
        elif out["kept"]:
            out["undone"] = False
    return out
