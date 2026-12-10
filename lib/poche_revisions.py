# -*- coding: utf-8 -*-
"""Revision clouds: the pure part of Combine Clouds and Wrap Clouds (no Revit, testable on its own).

Both tools ADD clouds. They never delete, move or re-assign an existing cloud or revision.
  Combine Clouds: in each view, one new cloud on the target revision drawn from the outlines of the
                  chosen revisions' clouds in that view (same shapes, one element).
  Wrap Clouds:    in each view, one new rectangular cloud on the target revision around all of them.
A cloud belongs to one view (or sits on a sheet directly), so there is one new cloud per view.
"""

MM_PER_FT = 304.8


def group(clouds, sources, sheets=None):
    """clouds: [{"id", "rev", "view", "sheets": [sheet ids it shows on]}]   (legend clouds already left out)
    sources: rev ids whose clouds are gathered (the target is never among them)
    sheets: None = whole project, else only clouds that show on one of these sheets

    Returns {"views": {view id: [cloud ids]}, "order": [view ids, first seen first],
             "revs": {view id: [rev ids present, sorted]}, "per_sheet": {sheet id: number of new clouds}}"""
    src = set(sources)
    scope = None if sheets is None else set(sheets)
    views, order, revs, per_sheet, view_sheets = {}, [], {}, {}, {}
    for c in clouds:
        if c["rev"] not in src:
            continue
        on = set(c["sheets"])
        if scope is not None and not (on & scope):
            continue
        v = c["view"]
        if v not in views:
            views[v] = []
            order.append(v)
            revs[v] = set()
            view_sheets[v] = set()
        views[v].append(c["id"])
        revs[v].add(c["rev"])
        view_sheets[v] |= on
    for v in order:
        for s in view_sheets[v]:
            per_sheet[s] = per_sheet.get(s, 0) + 1
    return {"views": views, "order": order, "revs": dict((v, sorted(r)) for v, r in revs.items()),
            "per_sheet": per_sheet}


def pad_ft(scale, mm=5.0):
    """Margin around a wrap: `mm` on paper, in model feet for a view at 1:scale (sheets: scale 1)."""
    return mm / MM_PER_FT * max(1, scale or 1)


def box(points, pad=0.0):
    """points: [(u, v)] in the view's own plane. Returns (u0, v0, u1, v1) grown by pad on every side."""
    us = [p[0] for p in points]
    vs = [p[1] for p in points]
    return (min(us) - pad, min(vs) - pad, max(us) + pad, max(vs) + pad)


def corners(b):
    """The rectangle as 4 corners, anticlockwise from bottom-left, ready to join into 4 lines."""
    u0, v0, u1, v1 = b
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def paper_mm(b, scale):
    """Printed size of a wrap box, (width, height) in mm, for a view at 1:scale."""
    s = float(max(1, scale or 1))
    return ((b[2] - b[0]) * MM_PER_FT / s, (b[3] - b[1]) * MM_PER_FT / s)
