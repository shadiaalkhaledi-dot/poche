# -*- coding: utf-8 -*-
"""Room separation lines traced from a linked CAD's wall lines, marked as Poché's.

Used by Rooms from CAD (boundaries come with the rooms) and Remove Boundaries.
Every line Poché makes carries the Comments value MARK, so it can be found and
removed later without touching anything else.

API (Revit API 25.5): Element.get_Geometry(Options), GeometryInstance.GetInstanceGeometry,
GeometryObject.GraphicsStyleId, GraphicsStyle.GraphicsStyleCategory, PolyLine.GetCoordinates,
Line.CreateBound, Arc.Create(end0, end1, pointOnArc), SketchPlane.Create(Document, Plane),
Plane.CreateByNormalAndOrigin, Document.Create.NewRoomBoundaryLines(SketchPlane, CurveArray, View),
Application.ShortCurveTolerance, BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS.
"""
import math

from pyrevit import DB

MARK = u"Poché boundary"


def _layer(doc, g):
    try:
        st = doc.GetElement(g.GraphicsStyleId)
        return st.GraphicsStyleCategory.Name if st is not None else u""
    except Exception:
        return u""


def cad_curves(doc, inst, view=None):
    """[(layer, curve)] of a CAD link/import, in model coordinates (curves only, no text)."""
    opts = DB.Options()
    if view is not None:
        opts.View = view
    out = []

    def walk(geo):
        for g in geo:
            if isinstance(g, DB.GeometryInstance):
                walk(g.GetInstanceGeometry())
            elif isinstance(g, (DB.Curve, DB.PolyLine)):
                out.append((_layer(doc, g), g))
    walk(inst.get_Geometry(opts))
    return out


def layer_counts(curves):
    c = {}
    for lay, _ in curves:
        c[lay] = c.get(lay, 0) + 1
    return sorted(c.items(), key=lambda kv: -kv[1])


def _segments(g):
    """2D segments/arcs of a curve: [('line', p0, p1)] or [('arc', p0, p1, mid)]."""
    if isinstance(g, DB.PolyLine):
        pts = list(g.GetCoordinates())
        return [("line", pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    if isinstance(g, DB.Arc):
        if not g.IsBound:
            return []
        return [("arc", g.GetEndPoint(0), g.GetEndPoint(1), g.Evaluate(0.5, True))]
    if isinstance(g, DB.Line):
        return [("line", g.GetEndPoint(0), g.GetEndPoint(1))] if g.IsBound else []
    try:   # splines, ellipses: approximate with a polyline through tessellation
        pts = list(g.Tessellate())
        return [("line", pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    except Exception:
        return []


def near(curves, points, radius):
    """Curves with a point (end or middle) within `radius` (ft) of any of `points` [(x, y)]."""
    out = []
    for lay, g in curves:
        for seg in _segments(g):
            ps = [seg[1], seg[2]] + ([seg[3]] if seg[0] == "arc" else [])
            mx, my = (seg[1].X + seg[2].X) / 2.0, (seg[1].Y + seg[2].Y) / 2.0
            cand = [(p.X, p.Y) for p in ps] + [(mx, my)]
            if any(math.hypot(cx - x, cy - y) <= radius for x, y in points for cx, cy in cand):
                out.append(seg)
    return out


def make_lines(doc, view, level, segments):
    """Room separation lines on `level` (inside the caller's transaction). Returns how many."""
    z = level.Elevation
    tol = doc.Application.ShortCurveTolerance
    flat = lambda p: DB.XYZ(p.X, p.Y, z)
    arr = DB.CurveArray()
    seen = set()
    for seg in segments:
        a, b = flat(seg[1]), flat(seg[2])
        key = tuple(sorted([(round(a.X, 3), round(a.Y, 3)), (round(b.X, 3), round(b.Y, 3))]))
        if key in seen or a.DistanceTo(b) <= tol:
            continue
        seen.add(key)
        try:
            if seg[0] == "arc":
                arr.Append(DB.Arc.Create(a, b, flat(seg[3])))
            else:
                arr.Append(DB.Line.CreateBound(a, b))
        except Exception:
            continue
    if arr.Size == 0:
        return 0
    sp = DB.SketchPlane.Create(doc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ(0, 0, z)))
    made = doc.Create.NewRoomBoundaryLines(sp, arr, view)
    n = 0
    for mc in made:
        p = mc.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if p is not None and not p.IsReadOnly:
            p.Set(MARK)
        n += 1
    return n


def poche_lines(doc, level=None):
    """Room separation lines Poché made (optionally only on `level`)."""
    out = []
    for e in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_RoomSeparationLines) \
            .WhereElementIsNotElementType():
        p = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if p is None or (p.AsString() or u"") != MARK:
            continue
        if level is not None:
            try:
                z = e.GeometryCurve.GetEndPoint(0).Z
            except Exception:
                z = None
            if z is None or abs(z - level.Elevation) > 0.5:
                continue
        out.append(e)
    return out


def with_bridges(segments, max_gap_ft=6.0):
    """Add segments that close door openings and small breaks in the traced wall lines
    (poche_rooms.bridge_gaps). Returns (segments + bridges, number of bridges)."""
    import poche_rooms as R
    lines = [(s[1].X, s[1].Y, s[2].X, s[2].Y) for s in segments if s[0] == "line"]
    br = R.bridge_gaps(lines, max_gap_ft)
    return segments + [("line", DB.XYZ(x0, y0, 0), DB.XYZ(x1, y1, 0)) for x0, y0, x1, y1 in br], len(br)
