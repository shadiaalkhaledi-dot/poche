# -*- coding: utf-8 -*-
"""Room tags in a plan view (shared by Rooms from CAD and Tag Rooms).

API (Revit API 25.5): Document.Create.NewRoomTag(LinkElementId, UV, ElementId) (creation.md),
RoomTag.TaggedLocalRoomId, Element.ChangeTypeId, Document.GetDefaultFamilyTypeId (db-d.md).
"""
from pyrevit import DB


def tag_types(doc):
    out = []
    for t in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_RoomTags).WhereElementIsElementType():
        try:
            fam = t.FamilyName
        except Exception:
            fam = u""
        p = t.get_Parameter(DB.BuiltInParameter.ALL_MODEL_TYPE_NAME)
        out.append((t.Id, u"%s : %s" % (fam, p.AsString() if p else u"")))
    return sorted(out, key=lambda x: x[1].lower())


def default_tag_type(doc):
    cat = DB.Category.GetCategory(doc, DB.BuiltInCategory.OST_RoomTags)
    tid = doc.GetDefaultFamilyTypeId(cat.Id) if cat is not None else DB.ElementId.InvalidElementId
    return tid if tid != DB.ElementId.InvalidElementId else None


def tagged_room_ids(doc, view):
    ids = set()
    for t in DB.FilteredElementCollector(doc, view.Id).OfCategory(DB.BuiltInCategory.OST_RoomTags):
        try:
            ids.add(t.TaggedLocalRoomId.ToString())
        except Exception:
            pass
    return ids


def tag(doc, view, rooms, type_id=None):
    """Tag each room at its location point in `view` (inside the caller's transaction).
    Skips rooms already tagged in the view. Returns (tagged, skipped)."""
    have = tagged_room_ids(doc, view)
    made, skipped = 0, 0
    for r in rooms:
        loc = r.Location
        if loc is None or r.Id.ToString() in have:
            skipped += 1
            continue
        t = doc.Create.NewRoomTag(DB.LinkElementId(r.Id), DB.UV(loc.Point.X, loc.Point.Y), view.Id)
        if t is None:
            skipped += 1
            continue
        if type_id is not None and t.GetTypeId() != type_id:
            t.ChangeTypeId(type_id)
        made += 1
    return made, skipped
