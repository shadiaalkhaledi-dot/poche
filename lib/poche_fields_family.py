# -*- coding: utf-8 -*-
"""Adds the shared fields that a schedule reads to the open family, from the file Study Schedule saved in a project.

The names, ids and kinds come from that file, so none are kept in this code. Only fields that the family itself has to bring are added: what the
project gives to the category is left out, because a second one with the same name would only confuse. One transaction, read back before and after
Revit keeps it. The family isn't saved.

A "Family type" field prints "Family : Type" in a schedule, and one name when both are the same (seen in Revit, 2026-12-29). So a code is shown by an
empty family with the code as both names, made here in the background. A person loads it: scripts never load families. An empty code leaves the field
empty. Whether Revit takes that is tried first and undone. If it doesn't, a dash is used, as a code of its own.

NOT PROVEN IN REVIT YET: an empty family that is loaded but never placed, picked in such a field, and an empty field. Nor a shared parameter that picks a nested family ("Family type"), made by a script. The reference lets
ExternalDefinitionCreationOptions take a category's id as the kind.
Calls checked against Poch\u00e9's Revit 2025 reference: FamilyManager: GetParameters AddParameter(ExternalDefinition, group, instance) CurrentType,
FamilyType.AsElementId, FamilyParameter: IsShared GUID IsInstance StorageType, Document.OwnerFamily, Family.FamilyCategory, GroupTypeId,
LabelUtils.GetLabelForGroup, ForgeTypeId(string), FamilyManager: Set(parameter, ElementId) "either a valid element in the document or
InvalidElementId" Types NewType RenameCurrentType, FamilySymbol.FamilyName, Application.NewFamilyDocument, Settings.Categories, Document: SaveAs
Close(bool), and those of poche_family_shared.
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
PICKS = u"autodesk.revit.category.family:"               # the kind of a field that picks a family
TEMPLATE = u"Metric Generic Model.rft"
DASH = u"-"
BAD = u'\\/:{}[]|;<>?*"`~'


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
    """(fields to add, fields it has already, names that another parameter took). Only what the family has to bring."""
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
            has.append(f)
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


def picks_a_part(field):
    return field["kind_id"].startswith(PICKS)


def code_type(doc, code):
    """the loaded type that shows this code: its family and itself are both called that."""
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FamilySymbol):
        if name_of(t) == code and u"%s" % t.FamilyName == code:
            return t
    return None


def shown(doc, field):
    """what a field of the open family shows now: a code, "" for empty, or None when it isn't one name."""
    fm = doc.FamilyManager
    p = _find(fm, field["guid"])
    if p is None or fm.CurrentType is None:
        return None
    e = doc.GetElement(fm.CurrentType.AsElementId(p))
    if e is None:
        return u""
    said = DT._type_name(e) or name_of(e)
    return None if u" : " in said else said


def make_code(app, template, category, code, folder):
    """an empty family with the code as its own name and its type's, saved in the folder. One that is there already is left as it is."""
    path = os.path.join(folder, code + u".rfa")
    if os.path.isfile(path):
        return path
    if not os.path.isdir(folder):
        os.makedirs(folder)
    new = app.NewFamilyDocument(template)
    try:
        change = DB.Transaction(new, "Poche: a code for the schedule")
        change.Start()
        try:
            to = [c for c in new.Settings.Categories if name_of(c) == category]
            if not to:
                raise FieldsError(u"The template has no category called %s." % category)
            new.OwnerFamily.FamilyCategory = to[0]
            fm = new.FamilyManager
            if fm.CurrentType is None:
                fm.NewType(code)
            elif name_of(fm.CurrentType) != code:
                fm.RenameCurrentType(code)
            if change.Commit() != DB.TransactionStatus.Committed:
                raise FieldsError(u"Revit didn't keep the new family %s." % code)
        finally:
            if change.GetStatus() == DB.TransactionStatus.Started:
                undo(change)
        new.SaveAs(path)
    finally:
        new.Close(False)
    if not os.path.isfile(path):
        raise FieldsError(u"Revit raised no error, but there is no file at %s." % path)
    return path


def _put_in(doc, shared, fields, out):
    for f in fields:                                     # one file for each, as the engine does
        out["at"] = f["name"]
        try:
            made = shared.open([(f["name"], f["guid"], DB.ForgeTypeId(f["kind_id"]), u"")])[f["name"]][0]
            doc.FamilyManager.AddParameter(made, group_for(f["group"]), f["of"] == "Instance")
        finally:
            out["file"] = shared.close() or out["file"]
    out["at"] = u""


def _show_codes(doc, codes, out):
    """in every type of the family. codes = [(field, code)], an empty code for an empty field."""
    fm = doc.FamilyManager
    types, now = list(fm.Types), fm.CurrentType
    if now is None:
        raise FieldsError(u"This family has no type yet, so no code can be picked.")
    for f, code in codes:
        out["at"] = f["name"]
        want = DB.ElementId.InvalidElementId
        if code:
            t = code_type(doc, code)
            if t is None:
                raise FieldsError(u"The family %s isn't loaded." % code)
            want = t.Id
        for t in types:
            fm.CurrentType = t
            fm.Set(_find(fm, f["guid"]), want)
    fm.CurrentType = now
    out["at"] = u""


def _check_codes(doc, codes):
    for f, code in codes:
        if shown(doc, f) != code:
            raise FieldsError(u"%s doesn't show %s." % (f["name"], code or u"an empty field"))


def takes_empty(doc, fields, field):
    """does Revit leave this field empty? Tried and undone. fields = those the family lacks. An error of the adding itself is raised."""
    shared, change, out = office.SharedFile(doc.Application), DB.Transaction(doc, "Poche: try an empty field"), {"file": None}
    change.Start()
    try:
        _put_in(doc, shared, [f for f in fields if f["guid"] == field["guid"]], out)
        try:
            _show_codes(doc, [(field, u"")], out)
            doc.Regenerate()
            return shown(doc, field) == u""
        except Exception:                                # Revit said no: that is the answer
            return False
    finally:
        if not undo(change):
            raise FieldsError(u"Revit couldn't undo the trial. Close this family without saving.")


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


def add(doc, fields, codes=()):
    """adds the fields and picks the codes: [(field, code)].
    {added: [...], broke: words or None, at: name, undone, kept, file: words when Revit's shared parameter file wasn't put back}"""
    out = {"added": [], "broke": None, "at": u"", "undone": True, "kept": False, "file": None}
    touched = fields + [f for f, _ in codes if f["guid"] not in [x["guid"] for x in fields]]
    change = DB.Transaction(doc, "Poche: add the schedule's fields")
    try:
        change.Start()
        _put_in(doc, office.SharedFile(doc.Application), fields, out)
        doc.Regenerate()
        if codes:
            _show_codes(doc, codes, out)
            doc.Regenerate()
        _check(doc, touched)
        _check_codes(doc, codes)
        if change.Commit() != DB.TransactionStatus.Committed:
            raise FieldsError(u"Revit didn't keep them.")
        out["kept"], out["undone"] = True, False
        out["added"] = _check(doc, touched)
        _check_codes(doc, codes)
    except Exception as ex:
        out["broke"] = first_line(ex)
        if change.GetStatus() == DB.TransactionStatus.Started:
            out["undone"] = undo(change)
    return out
