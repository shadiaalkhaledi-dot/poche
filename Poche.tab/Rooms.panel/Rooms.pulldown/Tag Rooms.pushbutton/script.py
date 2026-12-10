# -*- coding: utf-8 -*-
"""Rooms from CAD > Tag Rooms.

Tags the rooms in the current plan view that have no tag yet, with the tag type you pick.
One undo step.

API used, checked against Revit API 25.5 (dll2llm, 8 Dec 2026):
  Document.Create.NewRoomTag(LinkElementId, UV, ElementId) ... creation.md
  RoomTag.TaggedLocalRoomId, Element.ChangeTypeId ............ db-architecture-b-s.md, db-e.md
"""
__title__ = "Tag\nRooms"
__doc__ = (u"Tags the rooms in this plan view that have no tag yet, with the tag type you pick.\n\n"
           u"Use when: after placing rooms (e.g. Place Rooms).\n"
           u"Changes in the model: adds room tags in this view. One undo step.")

from poche_names import name_of
from pyrevit import revit, DB, script
import poche_dialogs as D
import poche_tags as TG

SEC = "views"
doc = revit.doc
view = doc.ActiveView


def note(title, msg):
    D.notice(title, msg, eyebrow=u"Rooms", section=SEC, ok=u"Close")


if not isinstance(view, DB.ViewPlan):
    note(u"Open a floor plan", u"Tag Rooms tags the rooms in the plan view you are in.")
    script.exit()
have = TG.tagged_room_ids(doc, view)
rooms = [r for r in DB.FilteredElementCollector(doc, view.Id).OfCategory(DB.BuiltInCategory.OST_Rooms)
         if r.Location is not None and r.Id.ToString() not in have]
if not rooms:
    note(u"Every room is tagged", u"All rooms visible in %s already have a tag." % name_of(view))
    script.exit()


def rname(r):
    p = r.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
    return (p.AsString() if p else u"") or u""


rooms.sort(key=lambda r: r.Number or u"")
picked = D.pick([(r.Id.ToString(), None, u"%s  %s" % (r.Number, rname(r)),
                  u"not enclosed" if r.Area <= 0 else None) for r in rooms],
                u"Which rooms get a tag?", message=u"Rooms in %s without a tag." % name_of(view),
                multiselect=True, preselect=[r.Id.ToString() for r in rooms], button=u"Tag these",
                noun=u"rooms", eyebrow=u"Rooms", section=SEC)
if not picked:
    script.exit()
types = TG.tag_types(doc)
if not types:
    note(u"No room tag loaded", u"Load a room tag family first (Insert > Load Family).")
    script.exit()
default = TG.default_tag_type(doc)
tid = D.pick([(t.ToString(), None, name, u"default" if default is not None and t == default else None)
              for t, name in types], u"Which tag type?", button=u"Use this tag", noun=u"tag types",
             eyebrow=u"Rooms", section=SEC)
if not tid:
    script.exit()
type_id = [t for t, n in types if t.ToString() == tid][0]
chosen = [r for r in rooms if r.Id.ToString() in set(picked)]
t = DB.Transaction(doc, u"Poché: tag rooms")
t.Start()
try:
    made, skipped = TG.tag(doc, view, chosen, type_id)
    t.Commit()
except Exception as e:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    D.notice(u"Nothing was changed", u"Revit did not accept the tags.", detail=u"%s" % e, eyebrow=u"Rooms",
             section=SEC, ok=u"Close")
    script.exit()
D.notice(u"%d room%s tagged" % (made, u"" if made == 1 else u"s"),
         u"In %s. Ctrl+Z undoes them all." % name_of(view), eyebrow=u"Rooms", section=SEC)
