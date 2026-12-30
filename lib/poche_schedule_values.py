# -*- coding: utf-8 -*-
"""Changes what a schedule prints for the selected things of a project, or what a new one starts with in the open family. Only the shared texts and
materials that the studied schedule shows. Which fields, and their ids, come from the file Study Schedule saved: none are kept in this code.

A material column prints the material's name. So a name that no material has yet is given to the material in use now: it keeps its look, and everything
else with that material prints the new name too. The button says so first. One transaction, read back before and after Revit keeps it.

NOT RUN IN REVIT YET. Calls checked against Poch\u00e9's Revit 2025 reference: Element: Parameters Name, Parameter: IsShared GUID IsReadOnly StorageType
HasValue AsString AsElementId Set, FamilyInstance.SuperComponent, FamilyManager: GetParameters Types CurrentType Set,
FamilyParameter.IsDeterminedByFormula, FamilyType: AsString AsElementId, ElementId.InvalidElementId.
"""
from pyrevit import DB

from poche_family_engine import first_line, undo
from poche_names import name_of

TEXT, MATERIAL = u"autodesk.spec:spec.string", u"autodesk.spec.aec:material"
BAD = u'\\/:{}[]|;<>?*"`~'


class ValuesError(Exception):
    """a value that can't be set, in words for the person."""


def is_material(field):
    return field["kind_id"].startswith(MATERIAL)


class Placed(object):
    """the selected things of a project"""
    def __init__(self, doc, elements):
        self.doc, self.things = doc, elements

    def find(self, thing, field):
        for p in thing.Parameters:
            if p.IsShared and (u"%s" % p.GUID).lower() == field["guid"].lower():
                return None if p.IsReadOnly else p
        return None

    def text(self, thing, p):
        return p.AsString()

    def material(self, thing, p):
        return p.AsElementId()

    def put(self, thing, p, value):
        if not p.Set(value):
            raise ValuesError(u"Revit didn't take the value.")

    def done(self):
        pass


class Family(object):
    """every type of the open family"""
    def __init__(self, doc):
        self.doc, self.fm = doc, doc.FamilyManager
        self.things, self.now = list(self.fm.Types), self.fm.CurrentType

    def find(self, thing, field):
        for p in self.fm.GetParameters():
            if p.IsShared and (u"%s" % p.GUID).lower() == field["guid"].lower():
                return None if p.IsDeterminedByFormula else p
        return None

    def text(self, thing, p):
        return thing.AsString(p)

    def material(self, thing, p):
        return thing.AsElementId(p)

    def put(self, thing, p, value):
        self.fm.CurrentType = thing
        self.fm.Set(p, value)

    def done(self):
        self.fm.CurrentType = self.now


def _one(place, thing, field):
    """what one of them has now, as words. "" for nothing."""
    p = place.find(thing, field)
    if p is None:
        raise ValuesError(u"%s can't be changed here." % field["name"])
    return name_of(place.doc.GetElement(place.material(thing, p))) if is_material(field) else place.text(thing, p) or u""


def read(place, fields):
    """[(field, [what they have now])] for the fields that the schedule shows and that every one of them can change."""
    out = []
    for f in fields:
        if f["source"] != "shared" or f["hidden"] or f["of"] != "Instance" or not f["kind_id"].startswith((TEXT, MATERIAL)):
            continue
        if place.things and all(place.find(t, f) is not None for t in place.things):
            out.append((f, sorted(set(_one(place, t, f) for t in place.things))))
    return out


def plan(place, wants):
    """wants = [(field, words)]. (values to set: [(field, words)], materials to rename: {id text: (material, old name, new name)})"""
    materials, renames = {}, {}
    for m in DB.FilteredElementCollector(place.doc).OfClass(DB.Material):
        materials[name_of(m)] = m
    for f, words in wants:
        if not is_material(f) or not words or words in materials:
            continue
        if [c for c in words if c in BAD]:
            raise ValuesError(u"A material can't be called %s. Leave out these signs: %s" % (words, BAD))
        used = sorted(set(_one(place, t, f) for t in place.things))
        if len(used) != 1 or used[0] not in materials:
            raise ValuesError(u"No material is called %s, and %s has %s now, so there is nothing to rename. Make the material first." %
                              (words, f["name"], u"several materials" if len(used) > 1 else u"no material"))
        m = materials[used[0]]
        key = u"%s" % m.Id
        if key in renames and renames[key][2] != words:
            raise ValuesError(u"%s can't be called both %s and %s." % (used[0], renames[key][2], words))
        if used[0] in [w for g, w in wants if is_material(g)]:
            raise ValuesError(u"%s can't be renamed to %s, because another field asks for it by its name." % (used[0], words))
        renames[key] = (m, used[0], words)
    return wants, renames


def _check(place, wants):
    for f, words in wants:
        for t in place.things:
            now = _one(place, t, f)
            if now != words:
                raise ValuesError(u"%s shows %s, not %s." % (f["name"], now or u"nothing", words or u"nothing"))


def change(place, wants, renames):
    """{broke: words or None, at: field, undone, kept}"""
    out, doc = {"broke": None, "at": u"", "undone": True, "kept": False}, place.doc
    move = DB.Transaction(doc, "Poche: set what the schedule shows")
    try:
        move.Start()
        for m, old, new in renames.values():
            out["at"] = old
            m.Name = new
        ids = dict((name_of(m), m.Id) for m in DB.FilteredElementCollector(doc).OfClass(DB.Material))
        for f, words in wants:
            out["at"] = f["name"]
            value = words if not is_material(f) else ids[words] if words else DB.ElementId.InvalidElementId
            for t in place.things:
                place.put(t, place.find(t, f), value)
        place.done()
        doc.Regenerate()
        out["at"] = u""
        _check(place, wants)
        if move.Commit() != DB.TransactionStatus.Committed:
            raise ValuesError(u"Revit didn't keep it.")
        out["kept"], out["undone"] = True, False
        _check(place, wants)
    except Exception as ex:
        out["broke"] = first_line(ex)
        if move.GetStatus() == DB.TransactionStatus.Started:
            out["undone"] = undo(move)
    return out
