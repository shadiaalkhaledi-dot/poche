# -*- coding: utf-8 -*-
"""A made-up leaf of a pivot door and a made-up plan swing, for the tests of poche_family_swing. All sizes in mm."""
import behaviours as B
import model as M
from model import Rec

SWING = "DET_Sample Swing"


def size(s, name, value, instance=True, formula=None):
    p = B.add_param(s, name, "length", "GroupTypeId.Geometry", instance)
    for t in s.types:
        s.values[t.id][p.id] = value * M.MM
    s.unset.discard(p.id)
    p.formula = formula
    return p


def family(template):
    s = B.new_state(template)
    t = Rec("FamilyType", id=s.next_id, name="Standard")
    s.next_id += 1
    s.types, s.current, s.values = [t], t.id, {t.id: dict((i, "") for i in s.param_order)}
    return s


def swing(templates, leave_out=()):
    s = family(templates["Detail Items"])
    for name, value, instance in (("Leaf Width", 900, True), ("Leaf Thickness", 60, True), ("Pivot Offset", 150, False), ("Pivot Depth", 30, False)):
        if name not in leave_out:
            size(s, name, value, instance)
    # the open leaf and the ends of its two arcs. They don't follow the sizes here
    for a, b in (((150, 150), (150, -750)), ((210, 150), (210, -750)), ((900, 0), (150, -750)), ((0, 0), (150, 150))):
        s.add(Rec("DetailCurve", a=[v * M.MM for v in a] + [0.0], b=[v * M.MM for v in b] + [0.0], mid=None, circle=None, view_n=[0, 0, 1], settings={}, style=None, visibility=None))
    return s


def plane(s, name, axis, mm, label):
    """a plane at mm along X or Y, with a labelled dimension from the middle."""
    ends = ((mm * M.MM, -5, 0), (mm * M.MM, 5, 0)) if axis == 0 else ((-5, mm * M.MM, 0), (5, mm * M.MM, 0))
    p = s.add(B.new_plane(name, ends[0], ends[1], (1, 0, 0) if axis == 0 else (0, 1, 0)))
    middle = [q for q in s.all("ReferencePlane") if q.axis == axis and q.origin][0]
    s.add(Rec("Dimension", sub="linear", axis=axis, refs=[("plane", middle.id), ("plane", p.id)], signs=[1.0], kept=[mm * M.MM], label=label.id, eq=False, locked=False))
    return p


def leaf(templates, swings=(SWING,), formula=True, solids=2, parts=2):
    """a leaf that runs right from the middle: a front and a core, a strip along each edge, and the swing loaded."""
    s = family(templates["Generic Models"])
    width = size(s, "Door Leaf", 1000)
    front, core = size(s, "Front Thickness", 20), size(s, "Core Thickness", 50)
    deep = size(s, "Depth", 70, formula="Front Thickness + Core Thickness" if formula else None)
    for name in ("Thickness", "Rough Width"):        # a family that was switched to Doors gets these, empty
        s.empty.add(size(s, name, 0, instance=False).id)
    plane(s, "Edge_Far", 0, 1000, width)
    plane(s, "Front_Back", 1, 20, front)
    plane(s, "Core_Back", 1, 70, deep)
    for i in range(solids):
        v = [[x * M.MM, y * M.MM, 0.0] for x, y in ((100, 10), (200, 10), (200, 20 + i), (100, 20 + i))]
        s.add(Rec("Extrusion", loops=[{"v": v, "mid": [None] * 4}], n=[0.0, 0.0, 1.0], start=0.0, end=1.0, settings={}, solid=True, visibility=None))
    strip = family(templates["Generic Models"])
    B.load_family(s, "GEN_Sample Strip", strip)
    kind = s.all("FamilySymbol")[-1]
    for i in range(parts):
        s.add(Rec("FamilyInstance", name=kind.name, point=[0.0, 0.0, 0.0], type=kind.id, nested=strip.copy(), settings={}, visibility=None))
    for name in swings:
        B.load_family(s, name, swing(templates))
    for rec in s.elements.values():
        rec.fresh = False
    return s


def door(templates, swings=2, strips=3, solids=0):
    """a door of two leaves and some strips. swings = how many of its leaves hold a placed swing."""
    s = family(templates["Generic Models"])
    size(s, "Door Width", 2000)
    strip = family(templates["Generic Models"])
    for k in range(2):
        one = leaf(templates)
        if k < swings:
            kind = [e for e in one.all("FamilySymbol") if one.elements[e.family].nested.flat][0]
            one.add(Rec("FamilyInstance", name=kind.name, point=[0.0, 0.0, 0.0], type=kind.id, nested=swing(templates), settings={}, visibility=None))
        B.load_family(s, "GEN_Sample Leaf-%s" % ("Left", "Right")[k], one)
    B.load_family(s, "GEN_Sample Strip", strip)
    for kind in s.all("FamilySymbol"):
        for i in range(strips if kind.family == s.all("Family")[-1].id else 1):
            s.add(Rec("FamilyInstance", name=kind.name, point=[0.0, 0.0, 0.0], type=kind.id, nested=s.elements[kind.family].nested.copy(), settings={}, visibility=None))
    for i in range(solids):
        v = [[x * M.MM, y * M.MM, 0.0] for x, y in ((100, 10), (200, 10), (200, 20), (100, 20))]
        s.add(Rec("Extrusion", loops=[{"v": v, "mid": [None] * 4}], n=[0.0, 0.0, 1.0], start=0.0, end=1.0, settings={}, solid=True, visibility=None))
    for rec in s.elements.values():
        rec.fresh = False
    return s
