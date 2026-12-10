# -*- coding: utf-8 -*-
"""Sheets > Sheet Check > All Sheets Schedule.

Creates one native sheet list, POCHÉ - ALL SHEETS, that includes the sheets of every linked
model, sorted by sheet number so numbers used twice sit next to each other. Revit keeps it
up to date by itself; run the button again only to open it (or rebuild it).

The one Sheet Check tool that writes to the model: a single schedule view, nothing else.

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

from pyrevit import revit, DB, script
import poche_dialogs as D

SEC = "sheets"
NAME = u"POCHÉ - ALL SHEETS"
doc = revit.doc
uidoc = revit.uidoc


def note(title, msg, detail=None):
    D.notice(title, msg, detail=detail, eyebrow=u"Sheet Check", section=SEC)


existing = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule) if v.Name == NAME]
if existing:
    what = D.choose(u"%s already exists" % NAME, [
        (u"open", u"Open it", u"Revit keeps it up to date by itself"),
        (u"rebuild", u"Rebuild it", u"Deletes it and makes it again with Poché's columns and sorting"),
    ], eyebrow=u"Sheet Check", section=SEC, width=520)
    if what == u"open":
        uidoc.ActiveView = existing[0]
        script.exit()
    if what != u"rebuild":
        script.exit()

BIP = DB.BuiltInParameter
WANT = [  # (label, how to find the field)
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
    for v in existing:
        doc.Delete(v.Id)
    vs = DB.ViewSchedule.CreateSheetList(doc)
    vs.Name = NAME
    dfn = vs.Definition
    if dfn.CanIncludeLinkedFiles():
        dfn.IncludeLinkedFiles = True
        linked = True
    fields = list(dfn.GetSchedulableFields())
    added = {}
    for label, test in WANT:
        f = next((f for f in fields if test(f)), None)
        if f is None:
            missing.append(label)
            continue
        sf = dfn.AddField(f)
        if label == u"Model":
            sf.ColumnHeading = u"Model (blank = this model)"
        added[label] = sf
    dfn.IsItemized = True
    # sort by number (then name): the same number in two models ends up on two rows side by side.
    # Not grouped by collection on purpose: that would pull those two rows apart.
    for label in (u"Sheet Number", u"Sheet Name"):
        if label in added:
            dfn.AddSortGroupField(DB.ScheduleSortGroupField(added[label].FieldId, DB.ScheduleSortOrder.Ascending))
    t.Commit()
except Exception as e:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    note(u"Nothing was changed", u"Revit didn't accept the schedule.", detail=u"%s" % e)
    script.exit()

uidoc.ActiveView = vs
msg = u"Sorted by sheet number, so a number used twice shows as two rows next to each other."
if not linked:
    msg += u" Revit didn't allow linked sheets in this schedule, so it lists this model's sheets only."
if missing:
    msg += u" Not available here: %s." % u", ".join(missing)
note(NAME, msg + u" Sheets with Appears In Sheet List turned off never show in sheet lists: Quick Check lists the "
     u"ones that carry a revision.")
