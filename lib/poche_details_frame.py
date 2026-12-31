# -*- coding: utf-8 -*-
"""The boxes that a title block draws on its sheet. Revit gives no lines for a title block on a sheet, so they are read in a
copy of its family, which is opened in memory and closed without saving. Read once for each title block and size, then kept
in exchange\\details\\sheets.json. When the family can't tell, a person clicks three corners and those are kept.

API (Revit API 25.5):
  Document.EditFamily(family) (never while a change is open), Document.Close(false) ........ the project is not changed
  FamilyManager.Types / CurrentType, CurveElement.GeometryCurve, Line.GetEndPoint, Instance.GetTransform, Transform.OfPoint
"""
import io
import json
import os

from pyrevit import DB

import poche_details as P
import poche_details_revit as R

MOST = 6                                                             # nested families to look in, at most


def _hidden(e):
    p = e.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM)
    return p is not None and p.AsInteger() == 0


def _lines(fam, way):
    """the straight lines of a family's document, as points on the sheet."""
    out = []
    for e in DB.FilteredElementCollector(fam).OfClass(DB.CurveElement):
        c = e.GeometryCurve
        if isinstance(c, DB.Line) and c.IsBound and not _hidden(e):
            out.append(tuple(way(c.GetEndPoint(i)) for i in (0, 1)))
    return out


def _kind(fam, name):
    """the copy gets the type that is on the sheet: its lines may sit elsewhere in another."""
    m = fam.FamilyManager
    for k in m.Types:
        if R.name_of(k) == name and R.name_of(m.CurrentType) != name:
            t = DB.Transaction(fam, u"type")
            t.Start()
            try:
                m.CurrentType = k
                t.Commit()
            except Exception:
                R._back(t)


def _inside(doc, one, way, deep, said):
    """the lines of a family that is placed, and of what is nested in it."""
    fam = doc.EditFamily(one.Symbol.Family)
    try:
        _kind(fam, R.name_of(one.Symbol))
        out = _lines(fam, way)
        if deep:
            nested = [e for e in DB.FilteredElementCollector(fam).OfClass(DB.FamilyInstance) if not _hidden(e)]
            for e in nested[:MOST]:
                try:
                    to = e.GetTransform()
                    out += _inside(fam, e, lambda p: way(to.OfPoint(p)), False, said)
                except Exception as ex:
                    said.append(u"A family inside the title block couldn't be read: %s" % ex)
        return out
    finally:
        fam.Close(False)


def _read(path):
    try:
        with io.open(path, encoding="utf-8") as f:
            return json.load(f)
    except (IOError, OSError, ValueError):
        return {}


class Frame(object):
    """cells: as P.grid gives them, or None. border: (left, bottom, right, top) of the drawing area, or None. said: for the report."""
    def __init__(self, doc, paper, home):
        self.cells = self.border = None
        self.said, self.path, self.size, self.key = [], os.path.join(home, u"sheets.json"), paper.size, None
        blocks = [b for b in DB.FilteredElementCollector(doc, paper.sheet.Id).OfCategory(DB.BuiltInCategory.OST_TitleBlocks)
                  .WhereElementIsNotElementType()]
        if not blocks:
            self.said.append(u"This sheet has no title block.")
            return
        block = max(blocks, key=lambda b: self._area(b, paper.sheet))
        self.key = u"%s | %s | %d x %d" % (R.name_of(block.Symbol.Family), R.name_of(block.Symbol), round(paper.size[0]), round(paper.size[1]))
        kept = _read(self.path).get(self.key)
        if isinstance(kept, dict):                                   # a plain list is from one box shown by hand: too rough
            self.cells = tuple(kept[u"cells"])
            self.said.append(u"The boxes are known from an earlier run: %s." % kept[u"from"])
            return
        lines = []
        try:
            to = block.GetTransform()

            def way(p):
                q = to.OfPoint(p)
                return q.X * R.MM - paper.corner[0], q.Y * R.MM - paper.corner[1]
            lines = [a + b for a, b in _inside(doc, block, way, True, self.said)]
        except Exception as ex:
            self.said.append(u"The title block couldn't be read: %s" % ex)
        self.cells, self.border = P.grid(lines, paper.size), P.border(lines, paper.size)
        self.said.append(u"Title block %s: %d straight lines. Long upright ones at %s, long level ones at %s" % (
            (self.key, len(lines)) + tuple(u", ".join(u"%d" % x for x in xs) or u"none" for xs in P.long_lines(lines, paper.size))))
        if self.cells:
            self._keep(u"read in the title block")

    @staticmethod
    def _area(block, sheet):
        b = block.get_BoundingBox(sheet)
        return (b.Max.X - b.Min.X) * (b.Max.Y - b.Min.Y) if b is not None else 0.0

    def _keep(self, how):
        known = _read(self.path)
        known[self.key] = {u"cells": list(self.cells), u"from": how}
        try:
            P.write_json(self.path, known)
        except (IOError, OSError):
            pass

    def shown(self, a, b, c):
        """three corners that a person clicked, in mm from the sheet's lower left. False when they don't make boxes."""
        self.cells = P.from_three(a, b, c, self.size)
        if self.cells and self.key:
            self.said.append(u"The boxes come from the corners you clicked.")
            self._keep(u"from the corners you clicked")
        return bool(self.cells)
