# -*- coding: utf-8 -*-
"""Rooms > Remove Boundaries.

Deletes the room separation lines Poché traced from CAD (marked "Poché boundary"
in Comments). Rooms, tags and every other line stay. One undo step.

API used, checked against Revit API 25.5 (dll2llm, 8 Dec 2026):
  OST_RoomSeparationLines, ALL_MODEL_INSTANCE_COMMENTS, Document.Delete(ICollection<ElementId>)
"""
__title__ = "Remove\nBoundaries"
__doc__ = (u"Deletes only the room separation lines Poché traced from CAD (Comments = “Poché boundary”). "
           u"Rooms, tags and all other lines stay.\n\n"
           u"Use when: the CAD lines are no longer needed, e.g. the real walls are modelled now.\n"
           u"Changes in the model: deletes those lines; rooms that relied on them may become not enclosed. One undo step.")

from pyrevit import revit, DB, script
from System.Collections.Generic import List
import poche_dialogs as D
import poche_bounds as B

SEC = "views"
doc = revit.doc
view = doc.ActiveView
lvl = view.GenLevel if isinstance(view, DB.ViewPlan) else None

opts = []
here = B.poche_lines(doc, lvl) if lvl is not None else []
everywhere = B.poche_lines(doc)
if not everywhere:
    D.notice(u"No Poché boundaries", u"There are no room separation lines from Poché in this model.",
             eyebrow=u"Rooms", section=SEC, ok=u"Close")
    script.exit()
if here:
    opts.append((u"here", u"Remove the %d on %s" % (len(here), lvl.Name), u"This level only"))
opts.append((u"all", u"Remove all %d" % len(everywhere), u"Every level"))
ans = D.choose(u"Remove Poché boundaries?", opts, eyebrow=u"Rooms", section=SEC, width=500,
               message=u"Only lines marked “Poché boundary”. Rooms that relied on them may become not enclosed.")
if not ans:
    script.exit()
gone = here if ans == u"here" else everywhere
ids = List[DB.ElementId]()
for e in gone:
    ids.Add(e.Id)
t = DB.Transaction(doc, u"Poché: remove boundaries")
t.Start()
try:
    doc.Delete(ids)
    t.Commit()
except Exception as e:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    D.notice(u"Nothing was changed", u"Revit did not delete the lines.", detail=u"%s" % e, eyebrow=u"Rooms",
             section=SEC, ok=u"Close")
    script.exit()
D.notice(u"%d boundary line%s removed" % (len(gone), u"" if len(gone) == 1 else u"s"),
         u"Run Rooms > Check Rooms to see if any room is now not enclosed. Ctrl+Z brings them back.",
         eyebrow=u"Rooms", section=SEC)
