# -*- coding: utf-8 -*-
"""Sheets > Sheet Clash > All Sheets Schedule.

Creates one native sheet list, POCHÉ - ALL SHEETS, that includes the sheets of every linked
model, sorted by sheet number so numbers used twice sit next to each other. Revit keeps it
up to date by itself; run the button again only to open it (or rebuild it).

The one Sheet Clash tool that writes to the model: a single schedule view, nothing else.

Logic in lib/poche_allsheets.py.

API, checked against Revit API 25.5 (dll2llm, 10 Dec 2026):
  ViewSchedule.CreateSheetList ................................... db-u-v.md
  ScheduleDefinition.CanIncludeLinkedFiles / IncludeLinkedFiles,
  GetSchedulableFields, AddField, AddSortGroupField, IsItemized ... db-s.md
  SchedulableField.FieldType / ParameterId / GetName,
  ScheduleFieldType.RevitLinkType, ScheduleSortGroupField ......... db-s.md
  BuiltInParameter SHEET_NUMBER, SHEET_NAME, SHEET_COLLECTION, SHEET_CURRENT_REVISION,
  SHEET_CURRENT_REVISION_DATE, RVT_LINK_FILE_NAME_WITHOUT_EXT ..... db-b-c.md
"""
__title__ = "All Sheets\nSchedule"
__doc__ = (u"Makes one sheet list with the sheets of this model AND every linked model, sorted by sheet "
           u"number, with the model each sheet comes from and its sheet collection. Numbers used twice land "
           u"next to each other.\n\n"
           u"Use when: you want the whole sheet set in one native Revit list, to read or place on a sheet.\n"
           u"Changes in the model: adds one schedule, POCHÉ - ALL SHEETS (or opens it if it exists). "
           u"Sheets with Appears In Sheet List turned off never show in sheet lists; Quick Check lists them.")

from pyrevit import revit, script
import poche_dialogs as D
import poche_allsheets as A

SEC = "sheets"
doc = revit.doc
uidoc = revit.uidoc

existing = A.find(doc)
if existing:
    what = D.choose(u"%s already exists" % A.NAME, [
        (u"open", u"Open it", u"Revit keeps it up to date by itself"),
        (u"rebuild", u"Rebuild it", u"Deletes it and makes it again with Poché's columns and sorting"),
    ], eyebrow=u"Sheet Clash", section=SEC, width=520)
    if what == u"open":
        uidoc.ActiveView = existing[0]
    if what != u"rebuild":
        script.exit()
try:
    vs, linked, missing = A.create(doc, replace=existing)
except Exception as e:
    D.notice(u"Nothing was changed", u"Revit didn't accept the schedule.", detail=u"%s" % e,
             eyebrow=u"Sheet Clash", section=SEC)
    script.exit()
uidoc.ActiveView = vs
D.notice(A.NAME, A.summary(linked, missing), eyebrow=u"Sheet Clash", section=SEC)
