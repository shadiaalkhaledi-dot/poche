# -*- coding: utf-8 -*-
"""POCHÉ - ALL SHEETS: one native sheet list that includes the sheets of every linked model,
sorted by sheet number so a number used twice sits on two rows side by side.
Used by Sheet Clash > All Sheets Schedule and offered at the end of Quick Check.

API, checked against Revit API 25.5 (dll2llm, 10 Dec 2026):
  ViewSchedule.CreateSheetList ................................... db-u-v.md
  ScheduleDefinition.CanIncludeLinkedFiles / IncludeLinkedFiles,
  GetSchedulableFields, AddField, AddSortGroupField, IsItemized ... db-s.md
  SchedulableField.FieldType / ParameterId, ScheduleFieldType.RevitLinkType,
  ScheduleSortGroupField ......................................... db-s.md
  BuiltInParameter SHEET_NUMBER, SHEET_NAME, SHEET_COLLECTION, SHEET_CURRENT_REVISION,
  SHEET_CURRENT_REVISION_DATE, RVT_LINK_FILE_NAME_WITHOUT_EXT ..... db-b-c.md
"""
from poche_names import name_of
from pyrevit import DB

NAME = u"POCHÉ - ALL SHEETS"
BIP = DB.BuiltInParameter


def find(doc):
    return [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule) if name_of(v) == NAME]


def create(doc, replace=()):
    """Make the schedule in one transaction (deleting the ones in replace first).
    Returns (schedule, linked_included, missing_columns). Raises if Revit refuses."""
    want = [
        (u"Sheet Number", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_NUMBER)),
        (u"Sheet Name", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_NAME)),
        (u"Model", lambda f: f.FieldType == DB.ScheduleFieldType.RevitLinkType and
            f.ParameterId == DB.ElementId(BIP.RVT_LINK_FILE_NAME_WITHOUT_EXT)),
        (u"Sheet Collection", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_COLLECTION)),
        (u"Current Revision", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_CURRENT_REVISION)),
        (u"Revision Date", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_CURRENT_REVISION_DATE)),
    ]
    missing, linked = [], False
    t = DB.Transaction(doc, u"Poché: all sheets schedule")
    t.Start()
    try:
        for v in replace:
            doc.Delete(v.Id)
        vs = DB.ViewSchedule.CreateSheetList(doc)
        vs.Name = NAME
        dfn = vs.Definition
        if dfn.CanIncludeLinkedFiles():
            dfn.IncludeLinkedFiles = True
            linked = True
        fields = list(dfn.GetSchedulableFields())
        added = {}
        for label, test in want:
            f = next((f for f in fields if test(f)), None)
            if f is None:
                missing.append(label)
                continue
            sf = dfn.AddField(f)
            if label == u"Model":
                sf.ColumnHeading = u"Model (blank = this model)"
            added[label] = sf
        dfn.IsItemized = True
        # sorted by number (then name), not grouped by collection: grouping would pull duplicates apart
        for label in (u"Sheet Number", u"Sheet Name"):
            if label in added:
                dfn.AddSortGroupField(DB.ScheduleSortGroupField(added[label].FieldId, DB.ScheduleSortOrder.Ascending))
        t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    return vs, linked, missing


def summary(linked, missing):
    msg = u"Sorted by sheet number, so a number used twice shows as two rows next to each other."
    if not linked:
        msg += u" Revit didn't allow linked sheets in this schedule, so it lists this model's sheets only."
    if missing:
        msg += u" Not available here: %s." % u", ".join(missing)
    return msg + (u" Sheets with Appears In Sheet List turned off never show in sheet lists: Quick Check lists "
                  u"the ones that carry a revision.")
