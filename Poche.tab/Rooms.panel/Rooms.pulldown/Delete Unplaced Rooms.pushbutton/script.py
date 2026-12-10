# -*- coding: utf-8 -*-
"""Rooms from CAD > Delete Unplaced Rooms.

Deletes rooms that exist in the project but are not placed anywhere (they show
"Not Placed" in room schedules), across the whole project. You see the list first;
untick any to keep. One undo step.

API used, checked against Revit API 25.5 (dll2llm, 8 Dec 2026):
  OST_Rooms, Element.Location (None = not placed), Document.Delete(ICollection<ElementId>)
"""
__title__ = "Delete\nUnplaced"
__doc__ = (u"Deletes every room in the project that is not placed (“Not Placed” in schedules). "
           u"You see the list first and can untick any to keep.\n\n"
           u"Use when: cleaning up after deleting or re-placing rooms.\n"
           u"Changes in the model: deletes those rooms. One undo step.")

from poche_names import name_of
from pyrevit import revit, DB, script
from System.Collections.Generic import List
import poche_dialogs as D

SEC = "views"
doc = revit.doc


def rname(r):
    p = r.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
    return (p.AsString() if p else u"") or u""


def phase(r):
    p = r.get_Parameter(DB.BuiltInParameter.ROOM_PHASE)
    try:
        return name_of(doc.GetElement(p.AsElementId())) if p else u""
    except Exception:
        return u""


unplaced = sorted([r for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms)
                   .WhereElementIsNotElementType() if r.Location is None],
                  key=lambda r: r.Number or u"")
if not unplaced:
    D.notice(u"No unplaced rooms", u"Every room in this project is placed.", eyebrow=u"Rooms", section=SEC)
    script.exit()

picked = D.pick([(r.Id.ToString(), None, u"%s  %s" % (r.Number or u"", rname(r)), phase(r) or None) for r in unplaced],
                u"Delete unplaced rooms", multiselect=True, preselect=[r.Id.ToString() for r in unplaced],
                message=u"%d rooms in this project are not placed. Untick any to keep." % len(unplaced),
                button=u"Delete these", noun=u"rooms", eyebrow=u"Rooms", section=SEC)
if not picked:
    script.exit()
if not D.confirm(u"Delete %d unplaced room%s?" % (len(picked), u"" if len(picked) == 1 else u"s"),
                 u"Their numbers, names and data go with them. Ctrl+Z brings them back.",
                 yes=u"Delete", danger=True, eyebrow=u"Rooms", section=SEC):
    script.exit()
ids = List[DB.ElementId]()
for r in unplaced:
    if r.Id.ToString() in set(picked):
        ids.Add(r.Id)
t = DB.Transaction(doc, u"Poché: delete unplaced rooms")
t.Start()
try:
    doc.Delete(ids)
    t.Commit()
except Exception as e:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    D.notice(u"Nothing was changed", u"Revit did not delete the rooms.", detail=u"%s" % e, eyebrow=u"Rooms",
             section=SEC, ok=u"Close")
    script.exit()
D.notice(u"%d room%s deleted" % (ids.Count, u"" if ids.Count == 1 else u"s"), u"Ctrl+Z brings them back.",
         eyebrow=u"Rooms", section=SEC)
