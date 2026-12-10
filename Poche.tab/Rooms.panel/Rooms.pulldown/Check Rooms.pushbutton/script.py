# -*- coding: utf-8 -*-
"""Rooms from CAD > Check Rooms.

Lists every room that is not enclosed or not placed, and says why, so it can be fixed:
  - the architecture is in a linked model whose Room Bounding is off
  - walls near the room exist but are not room bounding
  - no walls or room separation lines near the room at all (never modelled)
Each room links to itself in the model (click to select and zoom).
Read only.

API used, checked against Revit API 25.5 (dll2llm, 8 Dec 2026):
  SpatialElement.Area / Location / Level / Number ...... db-s.md
  BoundingBoxIntersectsFilter(Outline) ................. db-b-c.md, db-n-p.md
  RevitLinkInstance / RevitLinkType, BuiltInParameter.WALL_ATTR_ROOM_BOUNDING  db-r.md, db-b-c.md
"""
__title__ = "Check\nRooms"
__doc__ = (u"Lists rooms that are not enclosed or not placed, and says why (linked model not room bounding, "
           u"walls not room bounding, or no walls there). Click a room to jump to it.\n\n"
           u"Use when: after placing rooms, or when Revit warns about unenclosed rooms.\n"
           u"Changes in the model: nothing (read only).")

from poche_names import name_of
from pyrevit import revit, DB, script
import poche_ui as ui
import poche_dialogs as D

SEC = "views"
RADIUS_FT = 15.0          # look for walls within ~4.5 m of the room point
doc = revit.doc
out = script.get_output()
accent = ui.setup(out, u"Poché · Check Rooms", SEC)

rooms = [r for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms)
         .WhereElementIsNotElementType()]


def room_bounding(el):
    p = el.get_Parameter(DB.BuiltInParameter.WALL_ATTR_ROOM_BOUNDING) or el.LookupParameter(u"Room Bounding")
    return None if p is None else bool(p.AsInteger())


# linked models and whether they bound rooms
links = []
for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
    lt = doc.GetElement(li.GetTypeId())
    links.append((li, lt, room_bounding(lt) if lt is not None else None))
links_off = [(li, lt) for li, lt, rb in links if rb is False]


def link_name(li):
    """'Model.rvt' from an instance name like 'Model.rvt : 1 : location <Not Shared>'."""
    try:
        return (name_of(li) or u"link").split(u" : ")[0]
    except Exception:
        return u"link"


def near(cls_or_cat, pt, z0):
    o = DB.Outline(DB.XYZ(pt.X - RADIUS_FT, pt.Y - RADIUS_FT, z0 - 1), DB.XYZ(pt.X + RADIUS_FT, pt.Y + RADIUS_FT, z0 + 12))
    c = DB.FilteredElementCollector(doc).WherePasses(DB.BoundingBoxIntersectsFilter(o)).WhereElementIsNotElementType()
    return list(c.OfClass(cls_or_cat) if isinstance(cls_or_cat, type) else c.OfCategory(cls_or_cat))


problems, unplaced, ok = [], [], 0
for r in rooms:
    loc = r.Location
    num, name = r.Number or u"", (r.get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString() or u"")
    if loc is None:
        unplaced.append(r)
        continue
    if r.Area > 0:
        ok += 1
        continue
    pt, z0 = loc.Point, (r.Level.Elevation if r.Level else loc.Point.Z)
    walls = near(DB.Wall, pt, z0)
    seps = near(DB.BuiltInCategory.OST_RoomSeparationLines, pt, z0)
    not_rb = [w for w in walls if room_bounding(w) is False]
    why = []
    if links_off:
        why.append(u"Linked model%s not Room Bounding: %s" % (u"" if len(links_off) == 1 else u"s",
                   u", ".join(link_name(li) for li, lt in links_off)))
    if not walls and not seps:
        why.append(u"No walls or room separation lines within %.0f m in this model" % (RADIUS_FT * 0.3048))
    elif not_rb:
        why.append(u"%d nearby wall%s not Room Bounding" % (len(not_rb), u"" if len(not_rb) == 1 else u"s"))
    else:
        why.append(u"%d walls and %d separation lines nearby, but there is a gap somewhere" % (len(walls), len(seps)))
    problems.append((r, num, name, why))

problems.sort(key=lambda x: (name_of(x[0].Level) if x[0].Level else u"", x[1]))
rows = []
for r, num, name, why in problems:
    rows.append(u'<div class="dt-row"><div class="dt-ico">%s</div><div class="dt-main">'
                u'<div class="dt-title">%s  %s</div><div class="dt-meta">%s · %s</div></div>'
                u'<div class="dt-right">%s%s</div></div>'
                % (ui.glyph("sheet", accent), ui.esc(num), ui.esc(name),
                   ui.esc(name_of(r.Level) if r.Level else u""), ui.esc(u"; ".join(why)),
                   ui.dot("attention"), out.linkify(r.Id)))
fix = []
if links_off:
    fix.append(u"Linked model: select it > Edit Type > tick Room Bounding. The rooms enclose themselves.")
fix.append(u"Gaps or no walls: Architecture > Room Separator > Pick Lines, then click the linked CAD's wall lines.")
fix.append(u"Walls not Room Bounding: select them > Properties > tick Room Bounding.")
out.print_html(u'<div class="dt-page">%s%s%s<div class="dt-label">How to fix</div><div class="dt-card"><div class="dt-pre">%s'
               u'</div></div>%s%s</div>'
               % (ui.header(u"Rooms", u"Check rooms", u"Rooms that are not enclosed or not placed, and why. Click a room to jump to it."),
                  ui.stats([(len(problems), u"Not enclosed", "attention" if problems else None),
                            (len(unplaced), u"Not placed", "attention" if unplaced else None), (ok, u"Fine", None)]),
                  (u'<div class="dt-label">Not enclosed</div><div class="dt-rows">%s</div>' % u"".join(rows)) if rows else u"",
                  ui.esc(u"\n".join(fix)),
                  (u'<div class="dt-label">Not placed (in the schedule only)</div><div class="dt-card"><div class="dt-pre">%s</div></div>'
                   % ui.esc(u", ".join(sorted((r.Number or u"?") for r in unplaced)))) if unplaced else u"",
                  ui.footer([u"SpatialElement.Area", u"BoundingBoxIntersectsFilter", u"WALL_ATTR_ROOM_BOUNDING"])))
if not problems and not unplaced:
    D.notice(u"All rooms are enclosed", u"%d rooms checked." % ok, eyebrow=u"Rooms", section=SEC)
