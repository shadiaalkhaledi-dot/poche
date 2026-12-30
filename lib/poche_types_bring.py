# -*- coding: utf-8 -*-
"""Copies chosen wall, ceiling, floor and roof types from one open project into another, in one undo step.

Only new names are ever copied. A type this project already has is never touched: Revit's own copy can't overwrite one
either (DuplicateTypeAction has Abort and UseDestinationTypes, nothing else). A family never comes along: types that
need one are not offered, and if one shows up all the same, everything is undone.

API used, checked against the Revit API 2025 reference:
  ElementTransformUtils.CopyElements(Document, ICollection<ElementId>, Document, Transform, CopyPasteOptions)
  CopyPasteOptions.SetDuplicateTypeNamesHandler, IDuplicateTypeNamesHandler, DuplicateTypeAction
  CompoundStructure: GetWallSweepsInfo, HasStructuralDeck; WallSweepType; WallSweepInfo.ProfileId
  Element.CreatedPhaseId; Application.Documents, Document: IsLinked, IsFamilyDocument, IsReadOnly; Transaction
"""
from System.Collections.Generic import List

from pyrevit import DB
import poche_types_revit as R


class KeepOurs(DB.IDuplicateTypeNamesHandler):
    """a name that is already here: this project's own type stays"""
    def OnDuplicateTypeNamesFound(self, args):
        return DB.DuplicateTypeAction.UseDestinationTypes


def sources(doc):
    """the other projects open in this Revit, loaded links too: [(document, name, is a link)]"""
    mine, rows, seen = R.RV.model_path(doc), [], set()
    for other in doc.Application.Documents:
        path = R.RV.model_path(other)
        if other.IsFamilyDocument or path == mine or path in seen:
            continue
        seen.add(path)
        rows.append((other, R.model_name(other), other.IsLinked))
    return sorted(rows, key=lambda r: (r[2], r[1].lower()))


def by_hand(group, t):
    """why a type can't come by this button, or None"""
    if group == u"Walls" and t.Kind != DB.WallKind.Basic:
        return u"curtain or stacked wall"
    cs = t.GetCompoundStructure()
    if cs is None:
        return u"no layers of its own"
    if cs.HasStructuralDeck:
        return u"has a deck profile, which is a family"
    if group == u"Walls" and cs.IsVerticallyCompound:
        for kind in (DB.WallSweepType.Sweep, DB.WallSweepType.Reveal):
            for info in cs.GetWallSweepsInfo(kind):
                if info.ProfileId != DB.ElementId.InvalidElementId:
                    return u"has a sweep or reveal profile, which is a family"
    return None


def read(doc):
    """(types this button can bring, [the others, each with why not])"""
    rows, left = [], []
    for group, cls, _ in R.KINDS:
        for t in DB.FilteredElementCollector(doc).OfClass(getattr(DB, cls)):
            try:
                why = by_hand(group, t)
            except Exception as ex:
                why = u"could not be read: %s" % ex
            if why:
                left.append({"group": group, "id": t.Id.ToString(), "name": R.name_of(t), "why": why, "used": {"count": 0}})
                continue
            row = R._read_type(doc, group, t, {})
            row["element"] = t.Id
            rows.append(row)
    return rows, left


def used(doc, rows):
    """how often each of these types is placed in its own project, in all and by the phase it is built in"""
    here = dict((r["id"], r) for r in rows)
    for _, _, categories in R.KINDS:
        for category in categories:
            for e in R._placed(doc, category):
                row = here.get(e.GetTypeId().ToString())
                if row is not None:
                    row["used"]["count"] += 1
                    R._bump(row["used"].setdefault("built", {}), e.CreatedPhaseId.ToString())


def of_phase(rows, phase):
    """only the types with something built in this phase, counted for this phase alone"""
    return [dict(r, used={"count": r["used"]["built"][phase]}) for r in rows if phase in r["used"].get("built", {})]


def families(doc):
    return set(f.Id.ToString() for f in DB.FilteredElementCollector(doc).OfClass(DB.Family))


def bring(source, doc, rows):
    """copy these types. None when it worked, else why nothing was changed"""
    ids = List[DB.ElementId]()
    for r in rows:
        ids.Add(r["element"])
    options = DB.CopyPasteOptions()
    options.SetDuplicateTypeNamesHandler(KeepOurs())
    before = families(doc)
    change = DB.Transaction(doc, u"Poch\u00e9: bring in types")
    change.Start()
    try:
        DB.ElementTransformUtils.CopyElements(source, ids, doc, DB.Transform.Identity, options)
        if families(doc) - before:
            change.RollBack()
            return u"A family came along with these types, and Poch\u00e9 never loads families."
        if change.Commit() != DB.TransactionStatus.Committed:
            return u"Revit did not keep the change."
    except Exception as ex:
        if change.HasStarted() and not change.HasEnded():
            change.RollBack()
        return u"%s" % ex
    return None
