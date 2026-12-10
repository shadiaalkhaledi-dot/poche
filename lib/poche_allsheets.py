# -*- coding: utf-8 -*-
"""POCHÉ - ALL SHEETS: one native sheet list that includes the sheets of every linked model,
grouped by model, then sheet collection, sorted by number.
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
    Grouped by model (each consultant's set, header + count + blank line), then by sheet collection
    (header), sorted by sheet number. The model and collection columns are hidden: their headers say it.
    Returns (schedule, linked_included, missing_columns). Raises if Revit refuses."""
    IN = 1.0 / 12.0
    want = [  # (label, find, width in inches, hidden)
        (u"Sheet Number", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_NUMBER), 1.2, False),
        (u"Sheet Name", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_NAME), 3.8, False),
        (u"Current Revision", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_CURRENT_REVISION), 0.6, False),
        (u"Revision Date", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_CURRENT_REVISION_DATE), 1.0, False),
        (u"Model", lambda f: f.FieldType == DB.ScheduleFieldType.RevitLinkType and
            f.ParameterId == DB.ElementId(BIP.RVT_LINK_FILE_NAME_WITHOUT_EXT), 2.5, True),
        (u"Sheet Collection", lambda f: f.ParameterId == DB.ElementId(BIP.SHEET_COLLECTION), 2.0, True),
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
        for label, test, width, hidden in want:
            f = next((f for f in fields if test(f)), None)
            if f is None:
                missing.append(label)
                continue
            sf = dfn.AddField(f)
            try:
                sf.GridColumnWidth = width * IN
            except Exception:
                pass
            if hidden:
                sf.IsHidden = True
            added[label] = sf
        dfn.IsItemized = True
        # 1. model: each consultant's set together (blank header = this model), with a sheet count
        if u"Model" in added:
            g = DB.ScheduleSortGroupField(added[u"Model"].FieldId, DB.ScheduleSortOrder.Ascending)
            g.ShowHeader = True
            g.ShowFooter = True
            g.ShowFooterCount = True
            g.ShowBlankLine = True
            dfn.AddSortGroupField(g)
        # 2. sheet collection inside each model (package 1, package 2 ...)
        if u"Sheet Collection" in added:
            g = DB.ScheduleSortGroupField(added[u"Sheet Collection"].FieldId, DB.ScheduleSortOrder.Ascending)
            g.ShowHeader = True
            dfn.AddSortGroupField(g)
        # 3. number, then name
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
    msg = (u"Grouped by model (each consultant's set, with a sheet count; the blank group is this model), then by "
           u"sheet collection, sorted by number. Numbers used twice across models: Quick Check lists them.")
    if not linked:
        msg += u" Revit didn't allow linked sheets in this schedule, so it lists this model's sheets only."
    if missing:
        msg += u" Not available here: %s." % u", ".join(missing)
    return msg + (u" Sheets with Appears In Sheet List turned off never show in sheet lists: Quick Check lists "
                  u"the ones that carry a revision.")
