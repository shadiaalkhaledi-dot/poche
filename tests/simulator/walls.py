# -*- coding: utf-8 -*-
"""A wall in a family from a wall based generic template: its faces, its type, and an opening that a script cuts in it.

Seen in Revit 2025 on 2026-12-28: a script cuts the opening, its sides follow planes locked to the lines of its sketch, not planes locked to the faces it leaves
in the wall, and a plane locked to a face of the wall goes along when the wall is thicker. The rest is our guess."""
import behaviours as B
import model as M
from formula import NotKnown
from model import Rec
from standin import RULES, rule

FLAT = {0: 2, 1: 0, 2: 2, 3: 0}                      # side of an opening: bottom, right, top, left: the axis it is square to
B.SETTINGS["Family"].setdefault("FAMILY_HOSTING_BEHAVIOR", "Integer")
B.SETTINGS["ReferencePlane"].setdefault("DATUM_PLANE_DEFINES_WALL_CLOSURE", "Integer")


def is_based(entry):
    """is it the template with a wall and no opening?"""
    return "host_wall" in entry and not entry.get("planes_given")


def as_in(state, entry):
    """the planes, views and sizes of the wall based template, as the standards list them: its middle isn't at Revit's own 0."""
    names = entry["origin_planes_in_template"]
    for p in state.all("ReferencePlane"):
        about = names["X" if p.axis == 0 else "Y"]
        p.name, p.is_ref = about["name"], about["is_reference_number"]
        B.M.shift(p, about["at_in_revit"] * M.MM - p.pos)
    for name, p in entry["other_planes"].items():
        state.add(B.new_plane(name, (5, p["at"] * M.MM, 0), (-5, p["at"] * M.MM, 0), (0, 1, 0), p["is_reference_number"]))
    for v in state.all("ViewSection"):
        v.name = "Placement Side" if v.name == "Back" else "Back" if v.name == "Front" else v.name
    state.wall_box = entry["host_wall"]["box"]["x"] + entry["host_wall"]["box"]["z"]
    height = B.add_param(state, "Default Elevation", "length", "GroupTypeId.Constraints", False, "INSTANCE_ELEVATION_PARAM")
    for t in state.types:
        state.values[t.id][height.id] = 1200 * M.MM


def put_wall(state, thickness=150.0, opening=None, entry=None):
    """what the template brings: a wall round the origin, a note beside it, and maybe an opening (left, right, bottom, top) in mm.
    entry = that template in the standards, to have its planes and views as they are."""
    if entry:
        as_in(state, entry)
    kind = state.add(Rec("WallType", name="Sample - %gmm" % thickness, layers=[thickness * M.MM]))
    wall = state.add(Rec("Wall", name=kind.name, elevation=0.0, kind=kind.id, plain=True))
    note = state.add(Rec("TextNote", name="Text", text="Placement Side", at=[0.0, -3.0, 0.0]))
    made = [kind, wall, note]
    for rec in state.all("Family"):
        rec.settings["FAMILY_HOSTING_BEHAVIOR"] = 1
    if opening:
        left, right, low, high = [v * M.MM for v in opening]
        made.append(cut(state, wall, [[left, 0.0, low], [right, 0.0, low], [right, 0.0, high], [left, 0.0, high]]))
    for rec in made:
        rec.fresh, rec.template = False, True


def cut(state, wall, corners):
    rec = state.add(Rec("Opening", name="Rectangular Straight Wall Opening", host=wall.id, loops=[{"v": corners, "mid": [None] * 4}], n=[0.0, 1.0, 0.0]))
    rec.sketch = state.add(Rec("Sketch", name="Sketch", owner=rec.id, arcs=[])).id
    for i in range(4):
        state.elements[rec.sketch].arcs.append(state.add(Rec("ModelLine", name="Model Lines", owner=rec.id, loop=0, side=i, settings={})).id)
    return rec


def box_of(sim):
    return sim.wall_box or getattr(sim.state, "wall_box", None) or (-1500, 1500, 0, 3000)


def thickness(state, wall):
    return sum(state.elements[wall.kind].layers)


def before(kind, name):
    """the rule that is there now, for elements this file doesn't know."""
    return RULES[kind][name][0]


_where, _follow = M.where, M.follow


def where(state, ref):
    rec = state.elements.get(ref[1])
    if ref[0] == "wallface":
        return 1, ref[2] * thickness(state, rec) / 2.0
    if ref[0] in ("reveal", "cut face"):
        return FLAT[ref[2]], rec.loops[0]["v"][ref[2]][FLAT[ref[2]]]
    return _where(state, ref)


def follow(state, note):
    """planes go with the wall's face they are locked to, and the sides of an opening with their planes. The rest as always."""
    for d in state.all("Dimension"):
        if d.sub != "align" or not d.locked:
            continue
        a, b = d.refs if d.refs[1][0] == "reveal" else d.refs[::-1]
        if b[0] == "reveal":
            v, axis = state.elements[b[1]].loops[0]["v"], FLAT[b[2]]
            for i in (b[2], (b[2] + 1) % 4):
                v[i][axis] = _where(state, a)[1]
    ours = [d for d in state.all("Dimension") if d.sub == "align" and any(r[0] in ("wallface", "reveal", "cut face") for r in d.refs)]
    for d in ours:
        d.sub = "align to the wall"
    try:
        _follow(state, note)
    finally:
        for d in ours:
            d.sub = "align"


_regenerate = M.regenerate


def regenerate(state, note):
    """first the planes on a face of the wall go where it is, then everything that hangs on them."""
    for d in state.all("Dimension"):
        if d.sub == "align" and d.locked and "wallface" in (d.refs[0][0], d.refs[1][0]):
            a, b = d.refs if d.refs[1][0] == "wallface" else d.refs[::-1]
            plane = state.elements.get(a[1])
            if plane is not None and b[1] in state.elements:
                M.shift(plane, where(state, b)[1] - plane.pos)
                plane.to_wall = True
    _regenerate(state, note)


M.where, M.follow, M.regenerate = where, follow, regenerate


# ------------------------------------------------------------------ the wall
rule("get", "Wall.WallType", label="reference")(lambda sim, w: sim.proxy(sim.state.elements[sim.rec(w).kind]))
rule("get", "Wall.Width", label="reference")(lambda sim, w: thickness(sim.state, sim.rec(w)))
rule("get", "Wall.Orientation", label="reference")(lambda sim, w: sim.xyz((0, 1, 0)))
rule("get", "TextElement.Text", "TextNote.Text", label="reference")(lambda sim, t: sim.rec(t).text)
rule("get", "TextElement.Coord", "TextNote.Coord", label="reference")(lambda sim, t: sim.xyz(sim.rec(t).at))


@rule("set", "Wall.WallType", label="reference", edits=True)
def _(sim, w, t):
    sim.rec(w).kind = t._id
    sim.state.stale = True


@rule("call", "HostObjAttributes.GetCompoundStructure", label="reference")
def _(sim, t):
    return sim.make("CompoundStructure", _layers=list(sim.rec(t).layers))


rule("call", "CompoundStructure.GetLayerWidth", label="reference")(lambda sim, c, i: c._layers[i])


@rule("call", "CompoundStructure.SetLayerWidth", label="reference")
def _(sim, c, i, v):
    if v <= 0:
        sim.fail("ArgumentException", "The width of the layer is not valid.")
    c._layers[i] = v


@rule("call", "HostObjAttributes.SetCompoundStructure", label="reference", edits=True)
def _(sim, t, c):
    sim.rec(t).layers = list(c._layers)
    sim.state.stale = True


@rule("call", "HostObjectUtils.GetSideFaces", label="reference")
def _(sim, o, host, side):
    return [sim.make("Reference", _ref=("wallface", host._id, 1 if str(side).endswith("Exterior") else -1))]


@rule("call", "Element.GetGeometryObjectFromReference", label="reference")
def _(sim, e, ref):
    if ref._ref[0] != "wallface":
        raise NotKnown("the shape behind this reference")
    side = ref._ref[2]
    return sim.make("PlanarFace", _n=[0, side, 0], _o=[0, where(sim.state, ref._ref)[1], 0], _ref=ref._ref)


# ------------------------------------------------------------------ the opening
@rule("call", "FamilyItemFactory.NewOpening", label="reference", edits=True)
def _(sim, o, host, profile):
    if host._sim_type != "Wall":
        sim.fail("ArgumentException", "The host is not a wall or a ceiling.")
    corners = [list(c._a) for c in profile._items]
    if len(corners) != 4 or len(set(round(p[1], 6) for p in corners)) != 1:
        raise NotKnown("an opening that isn't a rectangle in the wall's plane")
    if sim.opening_at is not None and abs(corners[0][1] - sim.opening_at * thickness(sim.state, sim.rec(host))) > 1e-6:
        sim.fail("InvalidOperationException", "The opening could not be created.")
    a, b, foot, head = [v * M.MM for v in box_of(sim)]
    x, z = [p[0] for p in corners], [p[2] for p in corners]
    if min(x) < a or max(x) > b or max(z) > head or sim.off_the_floor and min(z) < foot + 1e-6:
        sim.fail("InvalidOperationException", "The opening could not be created.")
    sim.note("whether a script can cut an opening in a wall", "The trial in the wall based template asks")
    rec = cut(sim.state, sim.rec(host), corners)
    rec.fresh = False
    sim.state.stale = True
    return sim.proxy(rec)


@rule("call", "FamilyItemFactory.NewControl", label="reference", edits=True)
def _(sim, o, shape, view, at):
    sim.note("whether a script can make a flip arrow", "The first family with one shows it")
    return sim.create(Rec("Control", name=str(shape).split(".")[-1], at=list(at._v), view=view._id))


rule("get", "Opening.SketchId", label="reference")(lambda sim, o: sim.eid(sim.rec(o).sketch))
rule("get", "Opening.Host", label="reference")(lambda sim, o: sim.proxy(sim.state.elements[sim.rec(o).host]))


def of_ours(kind, name, ours, work):
    """work for elements of this file, and the rule from behaviours.py for all others."""
    other, label = before(kind, name), RULES[kind][name][1]
    rule(kind, name, label=label)(lambda sim, *a: work(sim, *a) if ours(sim, a[0]) else other(sim, *a))


def drawn(sim, o):
    v = sim.rec(o).loops[0]["v"]
    return sim.make("CurveArray", _items=[sim.make("Line", _a=list(v[i]), _b=list(v[(i + 1) % 4]), _mid=None, _owner=None) for i in range(4)])


def side_of(sim, c):
    rec = sim.state.elements.get(c._owner)
    owner = rec is not None and sim.state.elements.get(getattr(rec, "owner", None))
    return ("reveal", owner.id, rec.side) if owner and owner.cls == "Opening" else None


def shape(sim, w, options):
    rec, faces = sim.rec(w), []
    face = lambda ref, n, at: sim.make("PlanarFace", _n=n, _o=at, _ref=ref if options._refs else None)
    for side in (1, -1):
        faces.append(face(("wallface", rec.id, side), [0, side, 0], [0, side * thickness(sim.state, rec) / 2.0, 0]))
    for o in sim.state.all("Opening"):
        for i in range(4) if not sim.no_reveals else []:
            faces.append(face(("cut face", o.id, i), [1.0 if ax == FLAT[i] else 0.0 for ax in range(3)], list(o.loops[0]["v"][i])))
    return sim.make("GeometryElement", _items=[sim.make("Solid", _faces=faces, _volume=1.0, _edges=[])])


def outer(sim, w, view):
    t = thickness(sim.state, sim.rec(w)) / 2.0
    a, b, foot, head = [v * M.MM for v in box_of(sim)]
    return sim.make("BoundingBoxXYZ", _min=[a, -t, foot], _max=[b, t, head])


own = lambda sim, e: getattr(sim.rec(e), "loops", None) is not None
plain = lambda sim, e: getattr(sim.rec(e), "plain", False)
of_ours("get", "Opening.BoundaryCurves", own, drawn)
of_ours("get", "Opening.IsRectBoundary", own, lambda sim, o: False)        # so Revit says of four straight lines
of_ours("call", "Element.get_Geometry", plain, shape)
of_ours("call", "Element.get_BoundingBox", plain, outer)
of_ours("get", "Curve.Reference", side_of, lambda sim, c: None if sim.no_sketch_lines else sim.make("Reference", _ref=side_of(sim, c)))
of_ours("get", "Family.FamilyPlacementType", lambda sim, f: any(getattr(w, "plain", False) for w in sim.state.all("Wall")),
        lambda sim, f: sim.value("FamilyPlacementType", "OneLevelBasedHosted"))


@rule("call", "ReferencePlane.GetPlane", label="reference")
def _(sim, p):
    rec = sim.rec(p)
    return sim.make("Plane", _n=rec.n if hasattr(rec, "n") else [1.0 if i == rec.axis else 0.0 for i in range(3)], _o=list(rec.bubble))


@rule("call", "FamilyType.AsValueString", label="reference")
def _(sim, t, p):
    q = B.family_param(sim, p)
    if sim.unread == q.name:
        sim.fail("InvalidOperationException", "This parameter can't be read.")
    return "%g" % round(sim.state.values[t._id][q.id] / M.MM, 2) if q.kind == "length" else None


@rule("call", "Parameter.AsValueString", label="reference")
def _(sim, p):
    rec, kind, v = B.setting(sim, p)
    if p._key[1] == "FAMILY_HOSTING_BEHAVIOR":
        return {1: "Wall"}.get(v, "None")
    raise NotKnown("this setting in words")


_switch = RULES["set"]["Family.FamilyCategory"][0]


@rule("set", "Family.FamilyCategory", label="reference", edits=True)
def _(sim, f, c):
    """a wall based family that becomes a door gets the door's own sizes (our guess)."""
    _switch(sim, f, c)
    if sim.state.kind == "Doors" and any(getattr(w, "plain", False) for w in sim.state.all("Wall")):
        for name, builtin in (("Width", "DOOR_WIDTH"), ("Height", "DOOR_HEIGHT")):
            B.add_param(sim.state, name, "length", "GroupTypeId.Geometry", False, builtin)
