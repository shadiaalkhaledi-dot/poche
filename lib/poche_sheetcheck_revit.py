# -*- coding: utf-8 -*-
"""Sheet Clash: read sheets from the host model and every loaded Revit link. READ ONLY.

Nothing here opens a transaction or sets a value. Link documents are read-only anyway.

API used, checked against Revit API 25.5 (dll2llm):
  RevitLinkType.GetLinkedFileStatus, GetExternalFileReference, ExternalFileReference.GetAbsolutePath,
  ModelPathUtils.ConvertModelPathToUserVisiblePath ........................ db-e.md, db-r.md, db-m.md
  RevitLinkInstance.GetLinkDocument, RevitLinkType.IsNestedLink.................... db-r.md
  Document.IsModelInCloud, GetCloudModelPath, ModelPath.GetModelGUID ...... db-d.md, db-m.md
  ViewSheet: SheetCollectionId, IsPlaceholder, GetAllRevisionIds, GetCurrentRevision,
             GetRevisionNumberOnSheet, GetAllPlacedViews ................. db-u-v.md
  Revision: Description, RevisionDate, SequenceNumber ..................... db-r.md
  ScheduleSheetInstance.IsTitleblockRevisionSchedule, OwnerViewId ......... db-s.md
  ViewSheetSet.Views; BuiltInParameter.SHEET_SCHEDULED ................... db-u-v.md, db-b-c.md
"""
import datetime
import os
import time

from pyrevit import DB


def _s(v):
    return u"%s" % v if v is not None else u""


def type_name(el):
    """Name of an element TYPE (RevitLinkType, FamilySymbol...). IronPython can't always read .Name on types
    ("AttributeError: Name"): try it, then the type-name parameter, then the Element.Name property itself."""
    for get in (lambda: el.Name,
                lambda: el.get_Parameter(DB.BuiltInParameter.ALL_MODEL_TYPE_NAME).AsString(),
                lambda: el.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString(),
                lambda: DB.Element.Name.__get__(el)):
        try:
            v = get()
            if v:
                return u"%s" % v
        except Exception:
            pass
    return u""


def model_path(doc):
    """A stable identity for a model: its cloud GUID, else its central (or file) path."""
    try:
        if doc.IsModelInCloud:
            return u"cloud:" + _s(doc.GetCloudModelPath().GetModelGUID())
    except Exception:
        pass
    try:
        if doc.IsWorkshared:
            cp = doc.GetWorksharingCentralModelPath()
            if cp is not None:
                return DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(cp)
    except Exception:
        pass
    return doc.PathName or doc.Title


def model_key(path):
    return (path or u"").replace(u"\\", u"/").lower()


def _modified(path):
    try:
        if path and os.path.exists(path):
            return datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime(u"%Y-%m-%d %H:%M")
    except Exception:
        pass
    return u""


def read_doc(doc, model):
    """Sheets of one document as plain dicts. model: the model's dict (key filled in)."""
    key = model[u"key"]
    tb = {}
    for t in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks) \
            .WhereElementIsNotElementType():
        k = t.OwnerViewId.ToString()
        tb[k] = tb.get(k, 0) + 1
    sch = {}
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ScheduleSheetInstance):
        if not s.IsTitleblockRevisionSchedule:
            k = s.OwnerViewId.ToString()
            sch[k] = sch.get(k, 0) + 1
    cols = dict((c.Id.ToString(), c.Name) for c in DB.FilteredElementCollector(doc).OfClass(DB.SheetCollection))
    model[u"has_collections"] = bool(cols)
    model[u"collections"] = sorted(cols.values())
    revs = dict((r.Id.ToString(), r) for r in DB.FilteredElementCollector(doc).OfClass(DB.Revision))
    sheets = []
    for sh in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        sid = sh.Id.ToString()
        try:
            cid = sh.SheetCollectionId
            col = cols.get(cid.ToString()) if cid is not None and cid != DB.ElementId.InvalidElementId else None
        except Exception:
            col = None
        rlist = []
        for rid in sh.GetAllRevisionIds():
            r = revs.get(rid.ToString())
            if r is not None:
                rlist.append({u"seq": r.SequenceNumber, u"number": _s(sh.GetRevisionNumberOnSheet(rid)),
                              u"date": _s(r.RevisionDate), u"description": _s(r.Description)})
        cur = {}
        crid = sh.GetCurrentRevision()
        if crid is not None and crid != DB.ElementId.InvalidElementId and crid.ToString() in revs:
            r = revs[crid.ToString()]
            cur = {u"seq": r.SequenceNumber, u"number": _s(sh.GetRevisionNumberOnSheet(crid)),
                   u"date": _s(r.RevisionDate), u"description": _s(r.Description)}
        p = sh.get_Parameter(DB.BuiltInParameter.SHEET_SCHEDULED)
        sheets.append({
            u"model": key, u"uid": sh.UniqueId, u"eid": sid,
            u"number": _s(sh.SheetNumber), u"name": _s(sh.Name),
            u"placeholder": bool(sh.IsPlaceholder),
            u"in_list": (p.AsInteger() == 1) if p is not None else True,
            u"collection": col,
            u"revisions": [r[u"description"] for r in rlist], u"revision_list": rlist, u"current": cur,
            u"titleblocks": tb.get(sid, 0),
            u"views": 0 if sh.IsPlaceholder else len(list(sh.GetAllPlacedViews())),
            u"schedules": sch.get(sid, 0),
        })
    psets = {}
    for vss in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheetSet):
        uids = []
        for v in vss.Views:
            if isinstance(v, DB.ViewSheet):
                uids.append(v.UniqueId)
        psets[vss.Name] = uids
    model[u"print_sets"] = psets
    return sheets


def read_run(doc, label=u"", revit_version=u""):
    """The whole run: host + every loaded link (each model once), unloaded links listed too."""
    now = datetime.datetime.now()
    utc = datetime.datetime.utcnow()
    off = int(round((now - utc).total_seconds() / 60.0))
    run = {u"run_id": utc.strftime(u"%Y-%m-%dT%H%MZ"),
           u"utc": utc.strftime(u"%Y-%m-%dT%H:%M:%SZ"),
           u"local": now.strftime(u"%Y-%m-%dT%H:%M:%S") + u"%s%02d:%02d" % (u"-" if off < 0 else u"+",
                                                                         abs(off) // 60, abs(off) % 60),
           u"label": label or u"", u"revit": revit_version, u"models": [], u"sheets": []}
    started = time.time()
    hp = model_path(doc)
    # the central model's file name, not the local copy's title (which ends in the user's name)
    hname = doc.Title if hp.startswith(u"cloud:") else (os.path.splitext(os.path.basename(hp))[0] or doc.Title)
    host = {u"key": model_key(hp), u"name": hname, u"path": hp, u"is_host": True, u"loaded": True,
            u"link_type": u"", u"modified": _modified(doc.PathName)}
    run[u"models"].append(host)
    run[u"sheets"].extend(read_doc(doc, host))
    seen = set([host[u"key"]])
    for lt in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkType):
        try:
            loaded = lt.GetLinkedFileStatus() == DB.LinkedFileStatus.Loaded
        except Exception:
            loaded = False
        try:
            path = DB.ModelPathUtils.ConvertModelPathToUserVisiblePath(
                lt.GetExternalFileReference().GetAbsolutePath())
        except Exception:
            path = u""
        ldoc = None
        nested = bool(getattr(lt, "IsNestedLink", False))
        if loaded:
            for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
                if li.GetTypeId() == lt.Id:
                    ldoc = li.GetLinkDocument()
                    if ldoc is not None:
                        break
        if ldoc is not None:
            path = model_path(ldoc) or path
        key = model_key(path or type_name(lt))
        if key in seen:                # the same file loaded twice: one model
            continue
        seen.add(key)
        name = (ldoc.Title if ldoc is not None else os.path.splitext(os.path.basename(path))[0]) or type_name(lt)
        m = {u"key": key, u"name": name, u"path": path, u"is_host": False, u"loaded": ldoc is not None,
             u"link_type": type_name(lt), u"nested": bool(nested), u"modified": _modified(path)}
        run[u"models"].append(m)
        if ldoc is not None:
            run[u"sheets"].extend(read_doc(ldoc, m))
    run[u"seconds"] = round(time.time() - started, 1)
    return run
