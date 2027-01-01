# -*- coding: utf-8 -*-
"""A made-up leaf of a pivot door and a made-up plan swing, for the tests of poche_family_swing. A made-up pair of leaves and its elevation lines, for
poche_family_lines. All sizes in mm."""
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


LINES = "DET_Sample Elevation Lines"


def tick(s, name, on):
    p = B.add_param(s, name, "yesno", "GroupTypeId.Visibility", True)
    for t in s.types:
        s.values[t.id][p.id] = on
    return p


def elevation_lines(templates, leave_out=()):
    """the item. Its lines don't follow its sizes here: they are only right at the sizes it starts with."""
    s = family(templates["Detail Items"])
    for name, value in (("Leaf Width", 1000), ("Leaf Height", 2000), ("Meeting Gap", 10), ("Pivot Offset", 200), ("Key Height", 600), ("Steel Inset", 20), ("Steel Size", 50),
                        ("Post Clearance", 250), ("Lock Rail Offset", 120), ("Lock Box Clear", 160), ("Axis Overrun", 70)):
        if name not in leave_out:
            size(s, name, value)
    for name in ("Show Steel", "Show Opening Lines", "Show Pivot Axis"):
        tick(s, name, 1)
    for a, b in (((1000, 2000), (200, 1000)), ((1000, 0), (200, 1000)), ((1010, 2000), (1810, 1000)), ((1010, 0), (1810, 1000)), ((200, -70), (200, 2070)), ((1810, -70), (1810, 2070)),
                 ((20, 0), (20, 2000)), ((1990, 0), (1990, 2000)), ((1030, 520), (1130, 520)), ((1030, 680), (1130, 680))):
        s.add(Rec("DetailCurve", a=[v * M.MM for v in a] + [0.0], b=[v * M.MM for v in b] + [0.0], mid=None, circle=None, view_n=[0, 0, 1], settings={}, style=None, visibility=None))
    return s


def pair(templates, width2=1000, leave_out=(), steel=60, items=(LINES,)):
    """a door of two leaves, as its planes and sizes, with a frame inside and the elevation lines loaded. steel = the frame's own Steel Size."""
    s, p = family(templates["Generic Models"]), {}
    for name, value, instance in (("Panel_1_Width", 1000, True), ("Panel_2_Width", width2, True), ("Panel_Height", 2000, True), ("Meeting Gap", 10, False), ("Bottom Gap", 40, False),
                                  ("Pivot Offset", 200, False), ("Key Height", 600, False), ("Door Offset", 0, True), ("Base", 500, True), ("Backer Back Formula", 20, True)):
        if name not in leave_out:
            p[name] = size(s, name, value, instance)
    tick(s, "Show Steel Behind", 0)
    p["Depth Formula"] = size(s, "Depth Formula", 500, formula="Base - Door Offset")
    places = {"Center (Left/Right)": 0, "Center (Front/Back)": 0, "Ref. Level": 0}
    for name, axis, start, by, label in (
            ("Leaf 1_Meeting", 0, "Leaf 1_Hinge", 1000, "Panel_1_Width"), ("Leaf 2_Meeting", 0, "Leaf 1_Meeting", 10, "Meeting Gap"), ("Leaf 2_Hinge", 0, "Leaf 2_Meeting", width2, "Panel_2_Width"),
            ("Pivot 1_Centre", 0, "Leaf 1_Hinge", 200, "Pivot Offset"), ("Pivot 2_Centre", 0, "Leaf 2_Hinge", -200, "Pivot Offset"), ("Base_Back", 1, "Center (Front/Back)", -500, "Base"),
            ("Leaf_Face", 1, "Base_Back", 500, "Depth Formula"), ("Leaf_Bottom", 2, "Ref. Level", 40, "Bottom Gap"), ("Leaf_Top", 2, "Leaf_Bottom", 2000, "Panel_Height"),
            ("Key_Height", 2, "Leaf_Bottom", 600, "Key Height")):
        if name in leave_out:
            continue
        if name == "Leaf 1_Meeting":                 # the hinge edge is the door's middle here
            places["Leaf 1_Hinge"] = 0
            [q for q in s.all("ReferencePlane") if q.axis == 0][0].name = "Leaf 1_Hinge"
        at = places[name] = places[start] + by
        ends = {0: ((at * M.MM, -5, 0), (at * M.MM, 5, 0)), 1: ((-5, at * M.MM, 0), (5, at * M.MM, 0)), 2: ((-5, 0, at * M.MM), (5, 0, at * M.MM))}[axis]
        new = s.add(B.new_plane(name, ends[0], ends[1], [1.0 if k == axis else 0.0 for k in range(3)]))
        first = ("level", s.all("Level")[0].id) if start == "Ref. Level" else ("plane", [q for q in s.all("ReferencePlane") if q.name == start][0].id)
        s.add(Rec("Dimension", sub="linear", axis=axis, refs=[first, ("plane", new.id)], signs=[1.0 if by > 0 else -1.0], kept=[by * M.MM], label=p[label].id, eq=False, locked=False))
    frame = family(templates["Generic Models"])
    for name, value in (("Steel Size", steel), ("Post Clearance", 250)):
        size(frame, name, value, instance=False)
    B.load_family(s, "GEN_Sample Frame", frame)
    kind = s.all("FamilySymbol")[-1]
    s.add(Rec("FamilyInstance", name=kind.name, point=[0.0, 0.0, 0.0], type=kind.id, nested=frame.copy(), settings={}, visibility=None))
    for name in items:
        B.load_family(s, name, elevation_lines(templates))
    for rec in s.elements.values():
        rec.fresh = False
    return s
