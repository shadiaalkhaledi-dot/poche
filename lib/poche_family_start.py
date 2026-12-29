# -*- coding: utf-8 -*-
"""Before and after the build of one family: opens a new family that is ready for it, and puts everything to send in one file.

    start(app, ui_app, template, path, flat)   a new family from this template, at Fine, saved at path and opened on screen
    picture(doc, folder)                       the view that is open, at Fine, as a .png. (path or None, why not)
    one_file(report, picture, parts, own)      puts the picture, the small parts' reports and the family's own path into the report itself

The parts are still loaded by a person. No family is ever loaded from here.

Calls checked against Poche's Revit 2025 reference: Application.NewFamilyDocument, Document: SaveAs Close ExportImage ActiveView, View:
HasDetailLevel CanModifyDetailLevel DetailLevel Scale, ImageExportOptions. And against Autodesk's page for
UIApplication.OpenAndActivateDocument, which wants no open transaction and no event: https://rvtdocs.com/2025/3b3d671d-47ec-2ed8-1818-a7c19d01884b
Nobody has seen them run in Revit yet. Not known: whether the picture shows the reference planes.
"""
import base64
import io
import json
import os
import shutil
import tempfile

from Autodesk.Revit import DB

import poche_family_record as known
import poche_family_report as report

SCALE = 5                                            # 1 : 5 for a detail. Revit's own list goes by whole numbers
WIDE = 2400                                          # pixels


def place(folder, name):
    """the path for a new family with this name. In the next folder when there is one already, so nothing is written over."""
    path, n = os.path.join(folder, name + u".rfa"), 1
    while os.path.exists(path):
        n += 1
        path = os.path.join(u"%s (%d)" % (folder, n), name + u".rfa")
    return path


def start(app, ui_app, template, path, flat):
    """flat = a 2D detail, which also gets its scale."""
    doc = app.NewFamilyDocument(template)
    try:
        change = DB.Transaction(doc, "Poche: ready to build")
        change.Start()
        try:
            for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
                to_fine(v)
                if flat and not v.IsTemplate and v.ViewType == DB.ViewType.FloorPlan:
                    try:
                        v.Scale = SCALE
                    except Exception:                # only the size of the text on screen: Fine and the rest still count
                        continue
            change.Commit()
        finally:
            if change.HasStarted() and not change.HasEnded():
                change.RollBack()
        if not os.path.isdir(os.path.dirname(path)):
            os.makedirs(os.path.dirname(path))
        doc.SaveAs(path)
    finally:
        doc.Close(False)
    if not os.path.isfile(path):
        raise IOError(u"Revit raised no error, but there is no file at %s." % path)
    ui_app.OpenAndActivateDocument(path)


def to_fine(view):
    """set a view to Fine where it has a detail level. True when it is at Fine now."""
    if view.IsTemplate or not view.HasDetailLevel():
        return False
    if view.DetailLevel != DB.ViewDetailLevel.Fine and view.CanModifyDetailLevel():
        view.DetailLevel = DB.ViewDetailLevel.Fine
    return view.DetailLevel == DB.ViewDetailLevel.Fine


def picture(doc, folder, fine=True):
    """(path of the .png, "") or (None, why). The view on screen is set to Fine for it, and stays so. fine=False changes nothing: setting it is
    one more thing for a person to undo."""
    try:
        view = doc.ActiveView
        if view is None:
            return None, u"no view is open"
        if fine and view.HasDetailLevel() and view.DetailLevel != DB.ViewDetailLevel.Fine:
            change = DB.Transaction(doc, "Poche: show at Fine")
            change.Start()
            try:
                to_fine(view)
                change.Commit()
            finally:
                if change.HasStarted() and not change.HasEnded():
                    change.RollBack()
        how = DB.ImageExportOptions()
        how.ExportRange = DB.ExportRange.CurrentView
        how.ZoomType = DB.ZoomFitType.FitToPage
        how.FitDirection = DB.FitDirectionType.Horizontal
        how.PixelSize = WIDE
        how.HLRandWFViewsFileType = how.ShadowViewsFileType = DB.ImageFileType.PNG
        how.FilePath = os.path.join(folder, u"picture")
        doc.ExportImage(how)
        made = [n for n in sorted(os.listdir(folder)) if n.lower().endswith(u".png")]      # Revit may add the view's name
        return (os.path.join(folder, made[0]), u"") if made else (None, u"Revit raised no error, but there is no picture")
    except Exception as ex:                          # a report without a picture is still a report
        return None, u"%s" % ex


def one_file(path, image=None, parts=None, own=None):
    """add a picture, the report of the small parts and the family's own file to a saved report. What it says doesn't change, and it stays
    whole when the writing goes wrong half way."""
    with io.open(path, encoding="utf-8") as f:
        r = json.load(f)
    if image:
        with io.open(image, "rb") as f:
            r["picture"] = {"type": u"image/png", "base64": u"" + base64.b64encode(f.read()).decode("ascii")}
    if parts:
        with io.open(parts, encoding="utf-8") as f:
            r["parts_report"] = json.load(f)
    if own:
        r["family_file"] = known.for_report(own)
    text, beside = report.as_json(r), path + u".new"
    try:
        with io.open(beside, "w", encoding="utf-8") as f:
            f.write(text)
        os.remove(path)                              # Windows doesn't rename over a file that is there
        os.rename(beside, path)
    finally:
        if os.path.isfile(beside) and os.path.isfile(path):
            os.remove(beside)


def set_report(folder, recipe):
    """the newest report of this recipe's small parts, or None."""
    begin = u"%s v%s revit " % (recipe["id"], recipe["version"])
    found = [n for n in sorted(os.listdir(folder)) if n.startswith(begin) and n.endswith(u" set.json")] if os.path.isdir(folder) else []
    return os.path.join(folder, found[-1]) if found else None


def to_send(doc, done, recipe, reports):
    """everything to send, in the report that is saved already. What didn't work is named under done["problems"]."""
    if not done["file"]:
        return []
    work, held = tempfile.mkdtemp(), []
    try:
        image, why = picture(doc, work)
        parts = set_report(reports, recipe)
        one_file(done["file"], image, parts, doc.PathName)
        held = ([u"a picture of the open view"] if image else []) + ([u"the report of the small parts"] if parts else [])
        if not image:
            done["problems"].append(u"There is no picture in the report (%s). Send a screenshot with it." % why)
    except Exception as ex:
        done["problems"].append(u"The picture and the parts' report could not be added (%s). Send a screenshot with the report." % ex)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return held


def to_send_picture(doc, done):
    """only the picture of the open view as it is, in the report that is saved already."""
    if not done["file"]:
        return
    work = tempfile.mkdtemp()
    try:
        image, why = picture(doc, work, False)
        if image:
            one_file(done["file"], image)
        else:
            done["problems"].append(u"There is no picture in the report (%s). Send a screenshot with it." % why)
    except Exception as ex:
        done["problems"].append(u"The picture could not be added (%s). Send a screenshot with the report." % ex)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def in_its_own_words(steps, name, path, held=()):
    """the steps, for a family that Poch\u00e9 started: it has its name and its folder already, so Save is enough."""
    ours = os.path.basename(path or u"").lower() == (name + u".rfa").lower()
    out = [s.replace(u"save it as %s.rfa" % name, u"click Save. It has its name already, in %s" % os.path.dirname(path))
           .replace(u"Save it as %s.rfa" % name, u"Click Save. It has its name already, in %s" % os.path.dirname(path)) if ours else s for s in steps]
    return [s + u"\nIn it too: %s." % u" and ".join(held) if held and s.startswith(u"Upload the report") else s for s in out]
