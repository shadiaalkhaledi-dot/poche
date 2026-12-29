# -*- coding: utf-8 -*-
"""Issue Check: read revisions, clouds and views on sheets. READ ONLY: no transaction, no value is set.
Sheets, print sets and links come from poche_sheetcheck_revit.read_run, the reader Sheet Clash uses.

API used, checked against the Revit API 2025 reference (RevitAPI.xml, 2025.4, 29 Dec 2026):
  Revision.GetAllRevisionIds, SequenceNumber, RevisionNumber, RevisionDate, Description, Issued, Visibility
  RevisionCloud.RevisionId, OwnerViewId, GetSheetIds ("drawn directly on the ViewSheet or because its owner
    view is placed on the ViewSheet", dependent views included)
  IndependentTag.GetTaggedLocalElementIds; BuiltInCategory.OST_RevisionCloudTags
  ViewSheet.GetAllViewports; Viewport.ViewId; BuiltInParameter.VIEW_DESCRIPTION ("Title on Sheet"),
    VIEWPORT_ATTR_SHOW_LABEL ("Show Title")
Not proven in Revit yet: what Show Title reads as (0, or the word "No", is taken as: the title is off).
"""
from poche_names import name_of

from pyrevit import DB


def _t(v):
    return u"%s" % v if v is not None else u""


def _k(eid):
    return eid.ToString()


def read_extra(doc):
    revs, seq_of = [], {}
    for rid in DB.Revision.GetAllRevisionIds(doc):
        r = doc.GetElement(rid)
        if r is None:
            continue
        seq_of[_k(rid)] = r.SequenceNumber
        try:
            number = _t(r.RevisionNumber)
        except Exception:              # numbering per sheet: a revision has no number of its own
            number = u""
        revs.append({u"seq": r.SequenceNumber, u"number": number, u"date": _t(r.RevisionDate),
                     u"description": _t(r.Description), u"issued": bool(r.Issued),
                     u"visibility": r.Visibility.ToString()})

    tagged = set()
    for tag in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_RevisionCloudTags) \
            .WhereElementIsNotElementType():
        try:
            for eid in tag.GetTaggedLocalElementIds():
                tagged.add(_k(eid))
        except Exception:
            pass                       # an orphaned tag points at nothing

    uid_of, views = {}, []
    shows = {}                         # viewport type id -> does it print a title
    for sh in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        uid_of[_k(sh.Id)] = sh.UniqueId
        if sh.IsPlaceholder:
            continue
        for vid in sh.GetAllViewports():
            vp = doc.GetElement(vid)
            v = doc.GetElement(vp.ViewId) if vp is not None else None
            if v is None or v.ViewType == DB.ViewType.Legend:
                continue               # legends are read by their own heading, not by a view title
            tid = vp.GetTypeId()
            tk = _k(tid)
            if tk not in shows:
                vt = doc.GetElement(tid)
                p = vt.get_Parameter(DB.BuiltInParameter.VIEWPORT_ATTR_SHOW_LABEL) if vt is not None else None
                shows[tk] = p is None or not (
                    p.StorageType == DB.StorageType.Integer and p.AsInteger() == 0 or _t(p.AsValueString()).strip().lower() == u"no")
            d = v.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION)
            views.append({u"id": _k(v.Id), u"name": name_of(v), u"title": _t(d.AsString()) if d is not None else u"",
                          u"sheet": sh.UniqueId, u"shown": shows[tk]})

    clouds = []
    for c in DB.FilteredElementCollector(doc).OfClass(DB.RevisionCloud):
        owner = doc.GetElement(c.OwnerViewId)
        if owner is None or owner.ViewType == DB.ViewType.Legend:
            continue                   # legend samples are not changes (same rule as Combine Clouds)
        clouds.append({u"id": _k(c.Id), u"seq": seq_of.get(_k(c.RevisionId)), u"view": name_of(owner),
                       u"view_id": _k(c.OwnerViewId), u"tagged": _k(c.Id) in tagged,
                       u"sheets": [uid_of[_k(s)] for s in c.GetSheetIds() if _k(s) in uid_of]})
    return {u"revisions": revs, u"clouds": clouds, u"views": views}
