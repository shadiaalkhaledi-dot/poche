# -*- coding: utf-8 -*-
"""Reference marks: callouts and section lines in a plan, an elevation or a section that point at the views of our details.

Which marks go where is in the detail file, on each detail: "marks": [{"in": plan, elevation or section, "tool": callout or section,
"click": what to click, "height": mm above the click, for a level cut}]. A person clicks the places, so it works with any door.
What a view points at already is read first, so a mark is never doubled.

API (Revit API 25.5):
  ViewSection.CreateReferenceCallout(doc, view, view to refer to, corner, corner) / CreateReferenceSection(.., head, tail)
    a drafting view can always be referred to. The mark takes the type of the view it refers to, so there is none to choose.
  ReferenceableViewUtils.GetReferencedViewId(doc, mark): raises for anything that isn't such a mark
  View.SketchPlane, SketchPlane.Create(doc, Plane): a point can only be picked on a work plane, committed before the click
"""
from pyrevit import DB

import poche_details_revit as R

MM = 304.8
LEAST, LINE, ROUND = 15.0, 30.0, 1.15                                # paper mm: a callout's side, a section line. Air around a detail
KINDS = (u"plan", u"elevation", u"section")
TOOLS = (u"callout", u"section")


class Mark(object):
    """one mark to make: the detail, what the file says about it, and the view it points at."""
    def __init__(self, detail, spec, target):
        self.detail, self.spec, self.target = detail, spec, target

    def words(self):
        return u"Callout" if self.spec[u"tool"] == u"callout" else u"Level cut at %d" % self.spec[u"height"]


def kind_of(view):
    """plan, elevation or section, or None. An elevation that is made with the section tool counts by its name."""
    t = view.ViewType
    if t in (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan, DB.ViewType.EngineeringPlan):
        return u"plan"
    if t == DB.ViewType.Elevation:
        return u"elevation"
    if t in (DB.ViewType.Section, DB.ViewType.Detail):
        return u"elevation" if u"elevation" in R.name_of(view).lower() else u"section"
    return None


def usable(spec):
    h = spec.get(u"height")
    return spec.get(u"in") in KINDS and spec.get(u"tool") in TOOLS and bool(spec.get(u"click")) and \
        (spec[u"tool"] == u"callout" or isinstance(h, (int, float)) and not isinstance(h, bool))


def homes(doc, s):
    """{title: the drafting view that holds the detail}. One that Poché made wins, then one that is on a sheet."""
    titles, best = dict((v[u"family"], v[u"title"]) for v in s[u"views"]), {}
    for e in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_DetailComponents).WhereElementIsNotElementType():
        if not isinstance(e, DB.FamilyInstance) or e.SuperComponent is not None:
            continue
        title = titles.get(R.name_of(e.Symbol.Family))
        view = doc.GetElement(e.OwnerViewId) if title else None
        if not isinstance(view, DB.ViewDrafting) or view.IsTemplate:
            continue
        rank = (R.name_of(view).startswith(u"%s - %s" % (s[u"name"], title)), bool(sheet_of(view)))
        if title not in best or rank > best[title][0]:
            best[title] = (rank, view)
    return dict((t, v) for t, (_, v) in best.items())


def sheet_of(view):
    """detail number and sheet number, such as 3/A-801, or nothing when Revit gives none."""
    n = R._read(view, DB.BuiltInParameter.VIEWPORT_DETAIL_NUMBER)
    sheet = R._read(view, DB.BuiltInParameter.VIEWPORT_SHEET_NUMBER) or R._read(view, DB.BuiltInParameter.VIEWER_SHEET_NUMBER)
    return u"%s/%s" % (n, sheet) if sheet.strip(u"-") else u""


def there(doc, view):
    """ids of the views that the marks in this view point at."""
    out = set()
    for c in (DB.BuiltInCategory.OST_Viewers, DB.BuiltInCategory.OST_Callouts, DB.BuiltInCategory.OST_Sections):
        for e in DB.FilteredElementCollector(doc, view.Id).OfCategory(c).WhereElementIsNotElementType():
            try:
                out.add(DB.ReferenceableViewUtils.GetReferencedViewId(doc, e.Id).ToString())
            except Exception:                                        # a real section or callout, which refers to nothing
                continue
    return out


def find(doc, view, s, kind):
    """([Mark to make], [titles marked already], [titles without a view])."""
    new, old, gone, at, seen = [], [], [], homes(doc, s), there(doc, view)
    for v in s[u"views"]:
        for spec in v.get(u"marks") or []:
            if not usable(spec) or spec[u"in"] != kind:
                continue
            target = at.get(v[u"title"])
            if target is None:
                gone.append(v[u"title"])
            elif target.Id.ToString() in seen:
                old.append(v[u"title"])
            else:
                new.append(Mark(v, spec, target))
    return new, old, gone


def clicks(marks):
    """what to click, each once and in order: two cuts can hang on one click."""
    out = []
    for m in marks:
        if m.spec[u"click"] not in out:
            out.append(m.spec[u"click"])
    return out


def ask(doc, view, words, pick):
    """{words: point}. pick(words) asks for one point. The work plane this needs is taken back afterwards."""
    group = DB.TransactionGroup(doc, u"Poch\u00e9: work plane")
    group.Start()
    try:
        t = DB.Transaction(doc, u"Poch\u00e9: work plane")
        t.Start()
        try:
            view.SketchPlane = DB.SketchPlane.Create(doc, DB.Plane.CreateByNormalAndOrigin(view.ViewDirection, view.Origin))
            if t.Commit() != DB.TransactionStatus.Committed:
                raise Exception(u"Revit didn't take a work plane in this view.")
        finally:
            R._back(t)
        return dict((w, pick(w)) for w in words)
    finally:
        group.RollBack()


def _off(view, p, right, up):
    """a point beside p, in mm along the view."""
    a, b, x, y = view.RightDirection, view.UpDirection, right / MM, up / MM
    return DB.XYZ(p.X + a.X * x + b.X * y, p.Y + a.Y * x + b.Y * y, p.Z + a.Z * x + b.Z * y)


def _upright(view, points):
    """does the wall run up the page? Told by two clicks along it. None with fewer."""
    if len(points) < 2:
        return None
    p, q = points[0], points[1]
    gap = DB.XYZ(q.X - p.X, q.Y - p.Y, q.Z - p.Z)
    return abs(gap.DotProduct(view.UpDirection)) > abs(gap.DotProduct(view.RightDirection))


def ends(view, mark, points):
    """the two points Revit wants: corners of a callout around the click, or head and tail of a level line across it."""
    at, (x0, x1, y0, y1) = points[mark.spec[u"click"]], mark.detail[u"box"]
    scale = float(view.Scale)
    wide, high = [max(x * ROUND, LEAST * scale) for x in (x1 - x0, y1 - y0)]
    if mark.spec[u"tool"] == u"section":
        half, up = max(wide, LINE * scale) / 2, mark.spec[u"height"]
        return _off(view, at, half, up), _off(view, at, -half, up)
    if mark.spec[u"in"] == u"plan":
        turned = _upright(view, [points[w] for w in sorted(points)])
        if turned is None:
            wide = high = max(wide, high)
        elif turned:
            wide, high = high, wide
    return _off(view, at, -wide / 2, high / 2), _off(view, at, wide / 2, -high / 2)


def make(doc, view, marks, points, said):
    """makes the marks in one undo step. One that Revit refuses is left out and noted. Returns the marks made."""
    out, t = [], DB.Transaction(doc, u"Poch\u00e9: place marks")
    t.Start()
    try:
        for m in marks:
            a, b = ends(view, m, points)
            way = DB.ViewSection.CreateReferenceCallout if m.spec[u"tool"] == u"callout" else DB.ViewSection.CreateReferenceSection

            def work():
                way(doc, view.Id, m.target.Id, a, b)
                return True
            if R._soft(doc, said, u"%s to %s" % (m.words(), m.detail[u"title"]), work):
                out.append(m)
        if not out:
            return []
        doc.Regenerate()
        seen = there(doc, view)
        said += [u"Revit doesn't show the mark to %s back, so Poch\u00e9 won't know it next time." % m.detail[u"title"]
                 for m in out if m.target.Id.ToString() not in seen]
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception(u"Revit didn't keep the marks.")
        return out
    finally:
        R._back(t)
