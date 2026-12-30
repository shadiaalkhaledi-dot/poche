# -*- coding: utf-8 -*-
"""Reads the wall types for the Walls tab of the library, and brings the ticked ones into this project.

Reading changes nothing. Bringing is one undo step, also from two projects at once, and the copying itself is
poche_types_bring.bring: only new names, never a family, and everything undone when something is wrong.

API used, checked against the Revit API 2025 reference:
  FilteredElementCollector, WallType: Kind, GetCompoundStructure (poche_types_revit.py, poche_types_bring.py)
  Element: Parameters, GetTypeId, CreatedPhaseId; Document.Phases
  TransactionGroup: Start, Assimilate, RollBack, HasStarted, HasEnded
"""
from pyrevit import DB
from poche_names import name_of
import poche_types as T
import poche_types_bring as B
import poche_types_revit as R


def _empty(t):
    """the names of the fields that hold nothing"""
    out, skip = [], R.not_settings()
    for p in t.Parameters:
        try:
            if p.Id.ToString() not in skip and not R._text(p):
                out.append(p.Definition.Name)
        except Exception:                            # one odd field never stops the rest. The filled ones say what went wrong
            continue
    return sorted(set(out))


def _built(doc, rows):
    """in which phases walls of each type are built: used.phases = {phase: how many}, as Survey Types has it"""
    names = dict((p.Id.ToString(), name_of(p)) for p in doc.Phases)
    here = dict((r["id"], r["used"]) for r in rows)
    for e in R._placed(doc, "OST_Walls"):
        used = here.get(e.GetTypeId().ToString())
        phase = names.get(e.CreatedPhaseId.ToString())
        if used is not None and phase:
            used["count"] += 1
            R._bump(used.setdefault("phases", {}), phase)


def phases(doc, rows):
    """[(phase, how many of these types are built in it)], the last phase first, only phases that have some"""
    out = [(name_of(p), len([r for r in rows if name_of(p) in r["used"].get("phases", {})])) for p in doc.Phases]
    return [x for x in reversed(out) if x[1]]


def walls(doc):
    """([the wall types that have layers], how many others there are: curtain, stacked, or with a profile that is a family)"""
    rows, left = [], 0
    for t in DB.FilteredElementCollector(doc).OfClass(DB.WallType):
        try:
            why = B.by_hand(u"Walls", t)
        except Exception as ex:
            why = u"%s" % ex
        if why:
            left += 1
            continue
        rows.append(dict(R._read_type(doc, u"Walls", t, {}), element=t.Id, empty=_empty(t)))
    _built(doc, rows)
    return rows, left


def materials(doc):
    return set(name_of(m) for m in DB.FilteredElementCollector(doc).OfClass(DB.Material))


def bring(doc, picked):
    """picked = [Row]. None when all of them came in, else why nothing was changed."""
    sources = []
    for r in picked:
        if r.source not in sources:
            sources.append(r.source)
    several = DB.TransactionGroup(doc, u"Poch\u00e9: bring in walls")
    several.Start()
    try:
        for source in sources:
            error = B.bring(source, doc, [r.t for r in picked if r.source == source])
            if error:
                several.RollBack()
                return error
        several.Assimilate()
    except Exception as ex:
        if several.HasStarted() and not several.HasEnded():
            several.RollBack()
        return u"%s" % ex
    return None


def checked(doc, picked):
    """[(name, [what is wrong])], after reading this project's walls again"""
    return T.checked([r.t for r in picked], walls(doc)[0])
