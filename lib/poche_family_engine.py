# -*- coding: utf-8 -*-
"""Builds one family of a recipe in the open, empty family, then tests every size.

    report = build(doc, recipe, standards, family_name)

Order: type, parameters, planes, dimensions, subcategories, solids, locks, nested parts, visibility,
formulas, types, tests. Any error undoes everything and the report says where it broke. A part that
doesn't follow a size is a FAIL. The same file runs in Revit (IronPython 2.7) and in the Revit
simulator (tests/simulator), so it has no special case for either.

NOT PROVEN IN REVIT YET. Calls checked against Poché's Revit 2025 reference:
  Family.FamilyCategory  Element.get_Parameter  Element.LookupParameter  Element.Pinned  Parameter.Set / As...
  FamilyManager: NewType RenameCurrentType CurrentType Types AddParameter SetDescription Set SetFormula
    CanElementParameterBeAssociated AssociateElementParameterToFamilyParameter
  FamilyItemFactory: NewReferencePlane NewDimension NewAlignment NewExtrusion NewFamilyInstance
  Dimension: FamilyLabel AreSegmentsEqual IsLocked     Level.GetPlaneReference  ReferencePlane.GetReference
  Categories.NewSubcategory  Category: SetLineWeight GetLineWeight LineColor SetLinePatternId
  SketchPlane.Create GetPlane  Extrusion: StartOffset EndOffset  GenericForm: Subcategory SetVisibility
  Element.get_Geometry  Solid: Faces Edges  FamilyInstance.GetReferences  ElementTransformUtils.MoveElement
  Transaction, SubTransaction, Document.Regenerate
"""
import math
import sys

from pyrevit import DB

import poche_family_recipe as R
import poche_family_report as report
from poche_names import name_of

VERSION = u"1"
MM = 304.8                                           # mm in a foot, Revit's own unit
NEAR = 0.01                                          # mm. Closer than this counts as held
IS_REFERENCE = {u"left": 0, u"centre_lr": 1, u"right": 2, u"front": 3, u"centre_fb": 4, u"back": 5, u"bottom": 6,
                u"centre_elev": 7, u"top": 8, u"none": 12, u"strong": 13}      # weak is what a new plane already is
NESTED_REF = {u"left": "Left", u"centre_lr": "CenterLeftRight", u"right": "Right", u"front": "Front",
              u"centre_fb": "CenterFrontBack", u"back": "Back", u"bottom": "Bottom", u"centre_elev": "CenterElevation",
              u"top": "Top"}
SWITCHES = ((u"work_plane_based", "FAMILY_WORK_PLANE_BASED", False), (u"always_vertical", "FAMILY_ALWAYS_VERTICAL", True),
            (u"shared", "FAMILY_SHARED", False))
STEPS = report.STEPS


class BuildError(Exception):
    """The build stops here, for a reason we can put in plain words."""


def first_line(ex):
    lines = (u"%s" % ex).splitlines()
    return lines[0] if lines else type(ex).__name__


def rounded(x):
    return round(x, 4) + 0.0


def flat(v):
    return u"%.4f" % v if isinstance(v, float) else u"%s" % v


def own_mistake(ex):
    """a mistake in this file, not something Revit or the recipe did."""
    return type(ex).__module__ in ("exceptions", "builtins")


class Build(object):
    def __init__(self, doc, recipe, standards, name):
        self.doc, self.recipe, self.standards = doc, recipe, standards
        self.family = R.family_of(recipe, name)
        self.fm = doc.FamilyManager
        self.make = doc.FamilyCreate
        self.step, self.item = STEPS[0], u""
        self.log, self.refused, self.cases, self.held = [], [], [], {}
        self.params, self.kinds = {}, {}             # FamilyParameter and kind by name
        self.values = {}                             # every value at the normal size, in mm or degrees
        self.plane, self.at = {}, {}                 # element by name; {name: (axis, mm)}
        self.solids, self.nested = {}, {}
        self.dim_count = dict((a, 0) for a in R.AXES)

    # -------------------------------------------------------------- small helpers
    def start(self, step, item=u""):
        self.step, self.item = STEPS[step - 1], item

    def note(self, what, name, **numbers):
        """one line of the build log: the step, what was made, its name, its measured numbers in mm."""
        self.log.append({"step": self.step, "step_number": STEPS.index(self.step) + 1, "what": what, "name": name,
                         "numbers": dict((k, rounded(v)) for k, v in numbers.items())})

    def all(self, cls):
        return list(DB.FilteredElementCollector(self.doc).OfClass(cls))

    def xyz(self, point):
        """a point given in mm."""
        return DB.XYZ(point[0] / MM, point[1] / MM, point[2] / MM)

    def view(self, axis):
        return self.front if axis == u"Z" else self.plan

    def reference(self, name):
        e = self.plane[name]
        return e.GetPlaneReference() if isinstance(e, DB.Level) else e.GetReference()

    def where(self, name):
        """where a plane or the level is now, in mm along its own axis."""
        e = self.plane[name]
        if isinstance(e, DB.Level):
            return e.Elevation * MM
        p = e.BubbleEnd
        return (p.X, p.Y, p.Z)[R.AXES.index(self.at[name][0])] * MM

    # -------------------------------------------------------------- 1. template and category
    def check_template(self):
        doc, f = self.doc, self.family
        self.start(1, f["template"])
        self.note(u"Revit's shortest edge", u"", value=doc.Application.ShortCurveTolerance * MM)
        if not doc.IsFamilyDocument:
            raise BuildError(u"The open file is not a family. Open the template '%s' first." % f["template"])
        cat = doc.OwnerFamily.FamilyCategory
        if name_of(cat) != f["category"]:
            raise BuildError(u"The open family is a '%s'. This recipe needs '%s'." % (name_of(cat), f["category"]))
        planes = dict((name_of(p), p) for p in self.all(DB.ReferencePlane))
        level = [l for l in self.all(DB.Level)]
        views = self.standards["templates"][f["template"]]["views"]
        for axis, name in sorted(R.origin_planes(f, self.standards).items()):
            hit = [l for l in level if name_of(l) == name] if axis == u"Z" else [planes[name]] if name in planes else []
            if len(hit) != 1:
                raise BuildError(u"The template's own plane '%s' was not found." % name)
            self.plane[name] = hit[0]
        self.plan = self.one_view(views["plan"], DB.ViewType.FloorPlan)
        self.front = self.one_view(views["front"], DB.ViewType.Elevation)
        used = [n for n, _ in R.references(f) if n in planes]
        if used or self.all(DB.Extrusion) or self.all(DB.FamilyInstance):
            raise BuildError(u"This family already has parts or planes in it. Start from a new, empty template.")
        self.symbols = dict((n["name"], self.symbol(n)) for n in f.get("nested", []))
        for name in sorted(R.origin_planes(f, self.standards).values()):
            self.plane[name].Pinned = True
            self.note(u"Origin plane pinned", name)
        for key, setting, usual in SWITCHES:
            self.set_switch(setting, int((f.get("settings") or {}).get(key, usual)))

    def one_view(self, name, kind):
        for v in self.all(DB.View):
            if name_of(v) == name and v.ViewType == kind and not v.IsTemplate:
                return v
        raise BuildError(u"The template's view '%s' was not found." % name)

    def set_switch(self, setting, want):
        """a family switch, such as Always vertical. If Revit refuses, it is a hand step and the report says so."""
        p = self.doc.OwnerFamily.get_Parameter(getattr(DB.BuiltInParameter, setting))
        now = p.AsInteger() if p is not None else None
        why = u""
        if now != want:
            try:
                if p is None or not p.Set(want):
                    why = u"Revit doesn't let a script change it."
            except Exception as ex:
                why = first_line(ex)
        if why:
            self.refused.append({"call": setting, "error": why, "line": None, "step": self.step,
                                 "why": u"Set it to %s by hand in Family Category and Parameters" % (u"on" if want else u"off")})
        else:
            self.note(u"Family switch", setting, value=want)

    def symbol(self, nested):
        """the loaded type a placement needs, by its exact names. A person loads it by hand."""
        self.item = nested["family"]
        types = [s for s in self.all(DB.FamilySymbol) if name_of(s.Family) == nested["family"]]
        if not types:
            raise BuildError(u"'%s' is not loaded. Use Insert, Load Family, then run again." % nested["family"])
        for s in types:
            if name_of(s) == nested["type"]:
                return s
        raise BuildError(u"'%s' is loaded, but has no type called '%s'." % (nested["family"], nested["type"]))

    # -------------------------------------------------------------- 2 and 3. type and parameters
    def make_type(self):
        name = self.family["types"][0]["name"]
        self.start(2, name)
        if self.fm.CurrentType is None:
            self.fm.NewType(name)
        else:
            self.fm.RenameCurrentType(name)
        self.note(u"Type", name)

    def make_parameters(self):
        rules = self.standards["parameters"]
        for p in self.family["parameters"]:
            self.start(3, p["name"])
            new = self.fm.AddParameter(p["name"], forge(rules["groups"][p["group"]]["revit"]),
                                       forge(rules["kinds"][p["kind"]]["revit"]), bool(p["instance"]))
            self.params[p["name"]], self.kinds[p["name"]] = new, p["kind"]
            self.fm.SetDescription(new, p["tooltip"])
        self.values = R.values(self.recipe, self.family, self.family["types"][0]["name"])
        for p in self.family["parameters"]:
            if p["name"] in self.values:
                self.start(3, p["name"])
                self.set(p["name"], self.values[p["name"]])
        self.try_formulas()
        for p in self.family["parameters"]:
            if p["kind"] != u"material" and p["kind"] != u"text":
                self.note(u"Parameter", p["name"], value=self.values[p["name"]])
            else:
                self.note(u"Parameter", p["name"])
        about = self.family.get("description")
        if about:
            self.item = u"Description"
            self.fm.Set(self.fm.get_Parameter(DB.BuiltInParameter.ALL_MODEL_DESCRIPTION), about)

    def set(self, name, value):
        kind, p = self.kinds[name], self.params[name]
        if kind == u"length":
            self.fm.Set(p, value / MM)
        elif kind == u"angle":
            self.fm.Set(p, math.radians(value))
        elif kind == u"number":
            self.fm.Set(p, float(value))
        elif kind == u"text":
            self.fm.Set(p, value)
        else:
            self.fm.Set(p, int(value))

    def read(self, name):
        """a parameter's value in the current type, in mm, degrees or as a whole number."""
        kind, now = self.kinds[name], self.fm.CurrentType
        if kind == u"length":
            return now.AsDouble(self.params[name]) * MM
        if kind == u"angle":
            return math.degrees(now.AsDouble(self.params[name]))
        return now.AsDouble(self.params[name]) if kind == u"number" else now.AsInteger(self.params[name])

    def read_all(self):
        return dict((n, self.read(n)) for n, kind in self.kinds.items() if kind not in (u"material", u"text"))

    def try_formulas(self):
        """Formulas go in last, but the planes need their answers now. So Revit works them out once,
        that is undone, and the answers are typed in as plain values until step 11."""
        todo = R.formulas(self.family)
        if not todo:
            return
        trial = DB.SubTransaction(self.doc)
        trial.Start()
        try:
            for p in todo:
                self.item = u"%s = %s" % (p["name"], p["formula"])
                self.fm.SetFormula(self.params[p["name"]], p["formula"])
            answers = dict((p["name"], self.read(p["name"])) for p in todo)
        finally:
            trial.RollBack()
        for p in todo:
            self.item = p["name"]
            self.set(p["name"], answers[p["name"]])
        self.values.update(answers)

    # -------------------------------------------------------------- 4 and 5. planes and dimensions
    def make_planes(self):
        self.at = R.planes(self.family, self.standards, self.values)
        reach = max([1500.0] + [1.5 * abs(p) for _, p in self.at.values()])
        for name, word in R.references(self.family):
            self.start(4, name)
            axis, p = self.at[name]
            ends = {u"X": ((p, -reach, 0), (p, reach, 0)), u"Y": ((-reach, p, 0), (reach, p, 0)),
                    u"Z": ((-reach, 0, p), (reach, 0, p))}[axis]
            cut = DB.XYZ.BasisY if axis == u"Z" else DB.XYZ.BasisZ
            new = self.make.NewReferencePlane(self.xyz(ends[0]), self.xyz(ends[1]), cut, self.view(axis))
            new.Name = name
            self.plane[name] = new
            setting = new.get_Parameter(DB.BuiltInParameter.ELEM_REFERENCE_NAME)
            if word != u"weak":
                setting.Set(IS_REFERENCE[word])
                if setting.AsInteger() != IS_REFERENCE[word]:
                    raise BuildError(u"Is Reference on '%s' was set to %s but reads back as %s." % (
                        name, word, setting.AsInteger()))
        self.doc.Regenerate()
        for name, word in R.references(self.family):
            self.note(u"Reference plane, " + word, name, at=self.where(name))

    def make_dimensions(self):
        for p in self.family["planes"]:
            if "pair" in p:
                self.dimension(p["axis"], [p["pair"][0], p["centred_on"], p["pair"][1]], None)
                self.dimension(p["axis"], p["pair"], p["size"])
            elif "midway_between" in p:
                a, b = p["midway_between"]
                self.dimension(p["axis"], [a, p["name"], b], None)
            else:
                self.dimension(p["axis"], [p["from"], p["name"]], p["distance"])
        self.start(5, u"checking that the planes stayed where they were")
        self.doc.Regenerate()
        self.check_planes(self.values, u"after the dimensions were labelled")

    def dimension(self, axis, names, label):
        """a labelled dimension between two planes, or an equal one across three."""
        names = sorted(names, key=lambda n: self.at[n][1])
        what = u"%s across %s" % (label or u"Equal", u", ".join(names))
        self.start(5, what)
        self.dim_count[axis] += 1
        off = -(400.0 + 60.0 * self.dim_count[axis])
        a, b = self.at[names[0]][1], self.at[names[-1]][1]
        ends = {u"X": ((a, off, 0), (b, off, 0)), u"Y": ((off, a, 0), (off, b, 0)), u"Z": ((off, 0, a), (off, 0, b))}[axis]
        refs = DB.ReferenceArray()
        for n in names:
            refs.Append(self.reference(n))
        d = self.make.NewDimension(self.view(axis), DB.Line.CreateBound(self.xyz(ends[0]), self.xyz(ends[1])), refs)
        if label:
            d.FamilyLabel = self.params[label]
        else:
            d.AreSegmentsEqual = True
        self.note(u"Dimension", what, value=b - a)

    def check_planes(self, params, when):
        want = R.planes(self.family, self.standards, params)
        for name in sorted(want):
            if abs(self.where(name) - want[name][1]) > NEAR:
                raise BuildError(u"'%s' is at %.3f mm %s. It should be at %.3f." % (
                    name, self.where(name), when, want[name][1]))

    # -------------------------------------------------------------- 6. subcategories
    def make_subcategories(self):
        parent = self.doc.OwnerFamily.FamilyCategory
        styles = self.standards["object_styles"]["categories"][self.family["category"]]["subcategories"]
        have = dict((name_of(c), c) for c in parent.SubCategories)
        seen, cut = DB.GraphicsStyleType.Projection, DB.GraphicsStyleType.Cut
        self.sub = {}
        for name in sorted(set(s["subcategory"] for s in self.family.get("solids", []))):
            self.start(6, name)
            style = styles[name]
            c = have.get(name) or self.doc.Settings.Categories.NewSubcategory(parent, name)
            c.SetLineWeight(style["seen"], seen)
            if style["cut"]:
                c.SetLineWeight(style["cut"], cut)
            c.LineColor = DB.Color(*style["colour"])
            c.SetLinePatternId(self.pattern(style["pattern"]), seen)
            if c.GetLineWeight(seen) != style["seen"] or style["cut"] and c.GetLineWeight(cut) != style["cut"]:
                raise BuildError(u"The pens of '%s' read back different from what was set." % name)
            self.sub[name] = c
            self.note(u"Subcategory", name, seen=style["seen"], cut=style["cut"] or 0)

    def pattern(self, name):
        if name == u"Solid":
            return DB.LinePatternElement.GetSolidPatternId()
        hit = DB.LinePatternElement.GetLinePatternElementByName(self.doc, name)
        if hit is None:
            raise BuildError(u"This template has no line pattern called '%s'." % name)
        return hit.Id

    # -------------------------------------------------------------- 7. solids
    def make_solids(self):
        for s in self.family.get("solids", []):
            self.start(7, s["name"])
            shape = R.outline(s)
            low, high = [self.at[n][1] for n in shape["between"]]
            k = R.AXES.index(shape["along"])
            normal = [DB.XYZ.BasisX, DB.XYZ.BasisY, DB.XYZ.BasisZ][k]
            sketch = DB.SketchPlane.Create(self.doc, DB.Plane.CreateByNormalAndOrigin(normal, DB.XYZ.Zero))
            n = sketch.GetPlane().Normal
            if (n.X, n.Y, n.Z)[k] < 0:               # Revit turned the sketch round, so its depth runs the other way
                low, high = -high, -low
            solid = self.make.NewExtrusion(True, self.profile(shape), sketch, (high - low) / MM)
            if low >= 0:                             # it starts at 0 to depth, so move the free end first
                solid.EndOffset = high / MM
                solid.StartOffset = low / MM
            else:
                solid.StartOffset = low / MM
                solid.EndOffset = high / MM
            solid.Subcategory = self.sub[s["subcategory"]]
            self.link(solid.get_Parameter(DB.BuiltInParameter.MATERIAL_ID_PARAM), s["material"], u"its material")
            self.solids[s["name"]] = (s, shape, solid)
        self.start(7, u"measuring the new solids")
        self.doc.Regenerate()
        for s in self.family.get("solids", []):
            self.item = s["name"]
            size = self.solid_box(s["name"], self.look_at(s["name"]))
            want = self.wanted_box(self.solids[s["name"]][1])
            if [1 for a, b in zip(size, want) if abs(a - b) > NEAR]:
                raise BuildError(u"'%s' came out at %s. It should be at %s." % (
                    s["name"], [rounded(v) for v in size], [rounded(v) for v in want]))
            self.note(u"Solid", s["name"], **dict((k, v) for k, v in zip(
                ("min x", "max x", "min y", "max y", "min z", "max z"), size)))

    def profile(self, shape):
        """the outline as Revit's list of lines, on the sketch plane through the origin."""
        flat_axes = [R.AXES.index(a) for a in shape["flat"]]
        points = []
        for pair in R.corner_points(shape, self.at):
            p = [0.0, 0.0, 0.0]
            p[flat_axes[0]], p[flat_axes[1]] = pair
            points.append(self.xyz(p))
        loop, loops = DB.CurveArray(), DB.CurveArrArray()
        for i, p in enumerate(points):
            loop.Append(DB.Line.CreateBound(p, points[(i + 1) % len(points)]))
        loops.Append(loop)
        return loops

    def wanted_box(self, shape):
        """[min x, max x, min y, max y, min z, max z] in mm, from the planes."""
        points, out = R.corner_points(shape, self.at), {}
        for i, axis in enumerate(shape["flat"]):
            out[axis] = [min(p[i] for p in points), max(p[i] for p in points)]
        out[shape["along"]] = [self.at[n][1] for n in shape["between"]]
        return out[u"X"] + out[u"Y"] + out[u"Z"]

    def look_at(self, name):
        """what Revit draws for a solid: {"faces": [(axis, direction, mm, reference)], "points": [[x, y, z] mm]}."""
        s, _, element = self.solids[name]
        options = DB.Options()
        options.ComputeReferences = True
        options.DetailLevel = getattr(DB.ViewDetailLevel, str((s.get("detail") or [u"fine"])[-1]).capitalize())
        out = {"faces": [], "points": []}
        for g in element.get_Geometry(options) or []:
            if not isinstance(g, DB.Solid) or g.Volume <= 0:
                continue
            for f in g.Faces:
                if not isinstance(f, DB.PlanarFace):
                    continue
                n, o = f.FaceNormal, f.Origin
                for axis, along, mm in zip(R.AXES, (n.X, n.Y, n.Z), (o.X, o.Y, o.Z)):
                    if abs(along) > 0.999999:
                        out["faces"].append((axis, 1 if along > 0 else -1, mm * MM, f.Reference))
            for e in g.Edges:
                c = e.AsCurve()
                out["points"] += [[p.X * MM, p.Y * MM, p.Z * MM] for p in (c.GetEndPoint(0), c.GetEndPoint(1))]
        return out

    def solid_box(self, name, look):
        if not look["points"]:
            raise BuildError(u"Revit gave no shape for '%s', so it can't be measured." % name)
        out = []
        for i in (0, 1, 2):
            out += [min(p[i] for p in look["points"]), max(p[i] for p in look["points"])]
        return out

    # -------------------------------------------------------------- 8. locks
    def facing(self, name):
        """{lock id: (axis, direction the face looks, plane)} for every straight side and both ends."""
        s, shape, _ = self.solids[name]
        out = {}
        for side, way, plane in zip(R.SIDES[shape["along"]], (-1, 1), shape["between"]):
            out[u"%s/%s" % (name, side)] = (shape["along"], way, plane)
        points = R.corner_points(shape, self.at)
        n = len(points)
        area = sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1] for i in range(n))
        for i, (key, plane) in enumerate(shape["sides"]):
            if plane is None:
                continue
            a, b, k = points[i], points[(i + 1) % n], R.side_axis(shape, key)
            way = (b[1] - a[1]) if k == 0 else (a[0] - b[0])
            out[key] = (shape["flat"][k], 1 if way * area > 0 else -1, plane)
        return out

    def make_locks(self):
        for s in self.family.get("solids", []):
            self.start(8, s["name"])
            self.doc.Regenerate()                    # the locks of the solid before this one
            faces = self.look_at(s["name"])["faces"]
            for key, (axis, way, plane) in sorted(self.facing(s["name"]).items()):
                self.item = u"%s to %s" % (key, plane)
                hit = [f for f in faces if f[:2] == (axis, way) and abs(f[2] - self.at[plane][1]) <= NEAR]
                if not hit:
                    raise BuildError(u"No face of '%s' lies on '%s', so it can't be locked." % (s["name"], plane))
                faces.remove(hit[0])
                self.lock(axis, plane, hit[0][3], key)
        self.start(8, u"checking that nothing moved")
        self.doc.Regenerate()
        self.check_planes(self.values, u"after the locks")

    def lock(self, axis, plane, other, key):
        d = self.make.NewAlignment(self.view(axis), self.reference(plane), other)
        d.IsLocked = True
        if not d.IsLocked:
            raise BuildError(u"Revit made the alignment for '%s' but didn't keep the lock." % key)
        self.note(u"Lock", key, at=self.at[plane][1])

    # -------------------------------------------------------------- 9. nested parts and links
    def make_nested(self):
        for n in self.family.get("nested", []):
            self.start(9, n["name"])
            symbol = self.symbols[n["name"]]
            if not symbol.IsActive:
                symbol.Activate()
                self.doc.Regenerate()
            goal = [self.at[h["plane"]][1] for h in sorted(n["holds"], key=lambda h: h["axis"])]
            part = self.make.NewFamilyInstance(self.xyz(goal), symbol, DB.Structure.StructuralType.NonStructural)
            self.nested[n["name"]] = (n, part)
            self.doc.Regenerate()
            self.check_loaded(n, part)
            for l in n.get("links", []):
                self.item = u"%s, %s" % (n["name"], l["nested"])
                self.link(part.LookupParameter(l["nested"]), l["host"], u"'%s' inside it" % l["nested"])
            self.item = n["name"]
            self.doc.Regenerate()
            now = self.nested_at(n, part)
            move = [goal[i] - now[i] for i in (0, 1, 2)]
            if max(abs(m) for m in move) > 1e-6:
                DB.ElementTransformUtils.MoveElement(self.doc, part.Id, self.xyz(move))
                self.doc.Regenerate()
            for h in n["holds"]:
                key = u"%s/%s" % (n["name"], h["axis"])
                self.item = u"%s to %s" % (key, h["plane"])
                refs = list(part.GetReferences(getattr(DB.FamilyInstanceReferenceType, NESTED_REF[h["ref"]])))
                if len(refs) != 1:
                    raise BuildError(u"'%s' gives %d references for %s. It should give one." % (
                        n["family"], len(refs), h["ref"]))
                self.lock(h["axis"], h["plane"], refs[0], key)
        if self.nested:
            self.start(9, u"checking that nothing moved")
            self.doc.Regenerate()
            self.check_planes(self.values, u"after the nested parts")

    def link(self, setting, name, what):
        """tie a setting of a part to a family parameter."""
        if setting is None:
            raise BuildError(u"'%s' can't be linked: %s was not found. In a nested family it must be an instance "
                             u"parameter." % (name, what))
        if not self.fm.CanElementParameterBeAssociated(setting):
            raise BuildError(u"Revit says %s can't be linked to '%s'." % (what, name))
        self.fm.AssociateElementParameterToFamilyParameter(setting, self.params[name])

    def nested_values(self, n, part):
        """{name: value} read from a placed part, for every parameter its recipe names."""
        out = {}
        for p in R.family_of(self.recipe, n["family"])["parameters"]:
            if p["kind"] in (u"material", u"text"):
                continue
            q = part.LookupParameter(p["name"]) or part.Symbol.LookupParameter(p["name"])
            if q is None:
                raise BuildError(u"The loaded '%s' has no parameter '%s'. Build and load its latest version." % (
                    n["family"], p["name"]))
            out[p["name"]] = value_of(q, p["kind"])
        return out

    def known(self, n):
        return [f for f in self.recipe["families"] if f["name"] == n["family"]]

    def check_loaded(self, n, part):
        """the loaded family must be the one this recipe describes, not an older build."""
        if not self.known(n):
            return
        now = self.nested_values(n, part)
        want = R.values(self.recipe, self.known(n)[0], n["type"])
        for name in sorted(want):
            if name in now and abs(now[name] - want[name]) > NEAR:
                raise BuildError(u"The loaded '%s' has %s at %s. The recipe says %s. Build and load its latest version." % (
                    n["family"], name, flat(now[name]), flat(want[name])))

    def nested_at(self, n, part):
        """[x, y, z] in mm of the three references that hold a nested part."""
        p = part.Location.Point
        out = [p.X * MM, p.Y * MM, p.Z * MM]
        inner = self.known(n)
        at = R.planes(inner[0], self.standards, self.nested_values(n, part)) if inner else {}
        for h in n["holds"]:
            if inner:
                out[R.AXES.index(h["axis"])] += at[R.reference_plane(inner[0], self.standards, h["ref"])][1]
            elif h["ref"] not in (u"centre_lr", u"centre_fb"):
                raise BuildError(u"'%s' is not in this recipe, so only its two centre planes can hold it, not %s." % (
                    n["family"], h["ref"]))
        return out

    # -------------------------------------------------------------- 10. visibility and detail levels
    def make_visibility(self):
        for s in self.family.get("solids", []):
            self.start(10, s["name"])
            solid = self.solids[s["name"]][2]
            if s.get("detail"):
                show = DB.FamilyElementVisibility(DB.FamilyElementVisibilityType.Model)
                show.IsShownInCoarse = u"coarse" in s["detail"]
                show.IsShownInMedium = u"medium" in s["detail"]
                show.IsShownInFine = u"fine" in s["detail"]
                solid.SetVisibility(show)
                self.note(u"Detail levels: " + u", ".join(s["detail"]), s["name"])
            self.link_visible(solid, s)
        for n, part in self.in_order(self.nested, "nested"):
            self.start(10, n["name"])
            self.link_visible(part, n)

    def link_visible(self, element, entry):
        if entry.get("visible"):
            self.link(element.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM), entry["visible"], u"its Visible setting")
            self.note(u"Visible follows " + entry["visible"], entry["name"])

    def in_order(self, made, key):
        return [made[x["name"]] for x in self.family.get(key, [])]

    # -------------------------------------------------------------- 11 and 12. formulas and types
    def make_formulas(self):
        for p in R.formulas(self.family):
            self.start(11, u"%s = %s" % (p["name"], p["formula"]))
            self.fm.SetFormula(self.params[p["name"]], p["formula"])
            if not self.params[p["name"]].IsDeterminedByFormula:
                raise BuildError(u"Revit took the formula of '%s' but didn't keep it." % p["name"])
            self.note(u"Formula", p["name"], value=self.read(p["name"]))
        self.start(11, u"checking that nothing moved")
        self.doc.Regenerate()
        self.check_planes(self.read_all(), u"after the formulas")

    def make_types(self):
        first = self.fm.CurrentType
        for t in self.family["types"][1:]:
            self.start(12, t["name"])
            self.fm.NewType(t["name"])
            for name in sorted(t["set"]):
                self.item = u"%s, %s" % (t["name"], name)
                self.set(name, R.plain(t["set"][name]))
            self.note(u"Type", t["name"])
        self.fm.CurrentType = first
        self.item = u"checking the list of types"
        have, want = sorted(name_of(t) for t in self.fm.Types), sorted(t["name"] for t in self.family["types"])
        if have != want:
            raise BuildError(u"The family has the types %s. It should have %s." % (u", ".join(have), u", ".join(want)))
        self.doc.Regenerate()

    # -------------------------------------------------------------- 13. tests
    def test(self):
        types = dict((name_of(t), t) for t in self.fm.Types)
        table = R.locks(self.family)
        self.held = dict((l["id"], {"id": l["id"], "plane": l["plane"], "held_by": l["held_by"], "tests": 0, "held": 0,
                                    "worst": 0.0}) for l in table)
        for case in R.cases(self.recipe, self.family):
            self.start(13, case["name"])
            row = {"name": case["name"], "numbers": {}, "faults": []}
            self.cases.append(row)
            if case["skipped"]:
                row["skipped"] = case["skipped"]
                continue
            trial = DB.SubTransaction(self.doc)
            trial.Start()
            try:
                self.fm.CurrentType = types[case["type"]]
                for name in [p["name"] for p in self.family["parameters"] if p["name"] in case["set"]]:
                    self.set(name, case["set"][name])
                self.doc.Regenerate()
                self.measure(case, row, table)
            except Exception as ex:
                if own_mistake(ex):
                    raise
                row["faults"].append(u"Revit couldn't build this size: " + first_line(ex))
            finally:
                trial.RollBack()
        self.start(13, u"putting the normal size back")
        self.doc.Regenerate()
        self.check_planes(self.values, u"after the tests")

    def measure(self, case, row, table):
        """every number the format names for one case, and a fault for each that is off."""
        numbers, faults = row["numbers"], row["faults"]
        params = self.read_all()
        for name, v in params.items():
            numbers[u"param:" + name] = rounded(v)
        for name, v in sorted(case["set"].items()):
            if abs(params[name] - v) > NEAR:
                faults.append(u"%s was set to %s but is %s." % (name, flat(v), flat(params[name])))
        want = R.planes(self.family, self.standards, params)
        for name in sorted(want):
            now = self.where(name)
            numbers[u"plane:" + name] = rounded(now)
            if abs(now - want[name][1]) > NEAR:
                faults.append(u"Plane %s is at %.3f. It should be at %.3f." % (name, now, want[name][1]))
        spots, hidden = {}, []
        for s, shape, solid in self.in_order(self.solids, "solids"):
            shown = solid.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM).AsInteger()
            self.check_visible(s, shown, params, numbers, faults)
            look = self.look_at(s["name"])
            if not look["points"] and not shown:
                hidden.append(s["name"])             # Revit may give no shape for a hidden part
                continue
            size = self.solid_box(s["name"], look)
            for i, axis in enumerate(u"xyz"):
                numbers[u"solid:%s:%s" % (s["name"], axis)] = rounded(size[2 * i + 1] - size[2 * i])
                numbers[u"solid:%s:min %s" % (s["name"], axis)] = rounded(size[2 * i])
            spots.update(self.faces_now(s["name"], look, want, faults))
            spots.update(self.slants_now(s["name"], look, want))
        for n, part in self.in_order(self.nested, "nested"):
            shown = part.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM).AsInteger()
            self.check_visible(n, shown, params, numbers, faults)
            p = part.Location.Point
            for axis, v in zip(u"xyz", (p.X, p.Y, p.Z)):
                numbers[u"nested:%s:%s" % (n["name"], axis)] = rounded(v * MM)
            for axis, v in zip(R.AXES, self.nested_at(n, part)):
                spots[u"%s/%s" % (n["name"], axis)] = v
            for l in n.get("links", []):
                kind = self.kinds[l["host"]]
                if kind in (u"material", u"text"):
                    continue
                now = value_of(part.LookupParameter(l["nested"]), kind)
                numbers[u"link:%s:%s" % (n["name"], l["nested"])] = rounded(now)
                if abs(now - params[l["host"]]) > NEAR:
                    faults.append(u"%s inside %s is %s. %s is %s." % (
                        l["nested"], n["name"], flat(now), l["host"], flat(params[l["host"]])))
        self.check_locks(table, spots, hidden, want, numbers, faults)
        for name, v in sorted(case["expect"].items()):
            if name not in numbers or abs(numbers[name] - v) > NEAR:
                faults.append(u"%s should be %s. It is %s." % (name, flat(v), flat(numbers.get(name, u"not measured"))))
        if hidden:
            row["not_measured"] = hidden

    def check_visible(self, entry, shown, params, numbers, faults):
        numbers[u"visible:" + entry["name"]] = shown
        want = params[entry["visible"]] if entry.get("visible") else 1
        if shown != want:
            faults.append(u"%s is %s. It should be %s." % (
                entry["name"], u"shown" if shown else u"hidden", u"shown" if want else u"hidden"))

    def faces_now(self, name, look, want, faults):
        """{lock id: mm}. A face is known by the way it looks. Where several look the same way, they are taken
        in order along the axis, so one that stayed behind still shows."""
        groups, out = {}, {}
        for key, (axis, way, plane) in self.facing(name).items():
            groups.setdefault((axis, way), []).append((want[plane][1], key))
        for (axis, way), keys in sorted(groups.items()):
            found = sorted(f[2] for f in look["faces"] if f[:2] == (axis, way))
            if len(found) != len(keys):
                faults.append(u"%s has %d flat faces looking along %s%s. It should have %d." % (
                    name, len(found), u"+" if way > 0 else u"-", axis, len(keys)))
                continue
            for (_, key), v in zip(sorted(keys), found):
                out[key] = v
        return out

    def slants_now(self, name, look, want):
        """a slanted side has no plane. Its number is how far its corners are from where the planes cross: 0 is held."""
        _, shape, _ = self.solids[name]
        if not [1 for _, plane in shape["sides"] if plane is None]:
            return {}
        k, flat_axes = R.AXES.index(shape["along"]), [R.AXES.index(a) for a in shape["flat"]]
        off, out = [], {}
        for pair in R.corner_points(shape, want):
            worst = 0.0
            for end in shape["between"]:
                p = [0.0, 0.0, 0.0]
                p[k], p[flat_axes[0]], p[flat_axes[1]] = want[end][1], pair[0], pair[1]
                worst = max(worst, min(math.sqrt(sum((p[i] - q[i]) ** 2 for i in (0, 1, 2))) for q in look["points"]))
            off.append(worst)
        for i, (key, plane) in enumerate(shape["sides"]):
            if plane is None:
                out[key] = max(off[i], off[(i + 1) % len(off)])
        for i, c in enumerate(shape["corners"]):
            if c["loose"]:
                out[u"%s/corner %d" % (name, i + 1)] = off[i]
        return out

    def check_locks(self, table, spots, hidden, want, numbers, faults):
        for l in table:
            key, line = l["id"], self.held[l["id"]]
            if key.split(u"/")[0] in hidden:
                continue
            line["tests"] += 1
            if key not in spots:
                faults.append(u"Lock %s could not be measured." % key)
                continue
            goal = want[l["plane"]][1] if l["plane"] != u"-" else 0.0
            numbers[u"lock:" + key] = rounded(spots[key])
            miss = abs(spots[key] - goal)
            line["worst"] = max(line["worst"], rounded(miss))
            if miss <= NEAR:
                line["held"] += 1
            else:
                faults.append(u"Lock %s NOT HELD: it is %.3f mm from %s." % (
                    key, miss, l["plane"] if l["plane"] != u"-" else u"the crossing of its planes"))

    # -------------------------------------------------------------- after the tests
    def lock_fixed_sizes(self):
        """parameters marked locked are written as a formula, so nobody can type over them."""
        unit = {u"length": u" mm", u"angle": u"\u00b0"}
        for p in self.family["parameters"]:
            if p.get("locked"):
                self.start(11, p["name"])
                v = (u"%.4f" % self.values[p["name"]]).rstrip(u"0").rstrip(u".")
                self.fm.SetFormula(self.params[p["name"]], v + unit.get(p["kind"], u""))
                self.note(u"Fixed size", p["name"], value=self.read(p["name"]))

    def run(self):
        self.check_template()
        self.make_type()
        self.make_parameters()
        self.make_planes()
        self.make_dimensions()
        self.make_subcategories()
        self.make_solids()
        self.make_locks()
        self.make_nested()
        self.make_visibility()
        self.make_formulas()
        self.make_types()
        self.test()
        self.lock_fixed_sizes()


def forge(text):
    """'GroupTypeId.Geometry' in the standards file, as Revit's own object."""
    if text == u"ForgeTypeId()":
        return DB.ForgeTypeId()
    out = DB
    for part in text.split(u"."):
        out = getattr(out, str(part))
    return out


def value_of(parameter, kind):
    """a placed part's parameter in mm, degrees or as a whole number."""
    if kind == u"length":
        return parameter.AsDouble() * MM
    if kind == u"angle":
        return math.degrees(parameter.AsDouble())
    return parameter.AsDouble() if kind == u"number" else parameter.AsInteger()


def lines_of(tb):
    """line numbers in this file, outermost first."""
    out = []
    while tb is not None:
        if u"poche_family_engine" in (u"%s" % tb.tb_frame.f_code.co_filename):
            out.append(tb.tb_lineno)
        tb = tb.tb_next
    return out


def build(doc, recipe, standards, name, where=u"revit", when=u"", versions=None):
    """build one family and return its report (poche_family_report). Never raises for a failed build."""
    b, broke = None, None
    about = {"id": recipe.get("id"), "version": recipe.get("version"), "fingerprint": R.fingerprint(recipe), "family": name}
    change = DB.Transaction(doc, "Poche: build " + name)
    try:
        b = Build(doc, recipe, standards, name)
        missing = R.not_built_yet(b.family)
        if missing:
            raise BuildError(u"The engine can't build these yet: %s." % u", ".join(missing))
        change.Start()
        b.run()
        b.start(13, u"keeping the changes")
        if change.Commit() != DB.TransactionStatus.Committed:
            raise BuildError(u"Revit didn't keep the changes.")
    except Exception as ex:
        lines = lines_of(sys.exc_info()[2])
        undone = True
        if change.GetStatus() == DB.TransactionStatus.Started:
            undone = change.RollBack() == DB.TransactionStatus.RolledBack
        kind = u"script fault" if own_mistake(ex) else None
        broke = report.make_break(b.step if b else STEPS[0], first_line(ex), type(ex).__name__,
                                  None if isinstance(ex, (BuildError, R.RecipeError)) else kind, item=b.item if b else u"",
                                  lines=lines, made=b.log if b else [], undone=undone,
                                  namespace=u"Autodesk" if kind is None else u"")
    versions = dict(versions or {}, engine=VERSION)
    return report.make_report(where, name, when, versions, broke, b.refused if b else [], b.log if b else [],
                              b.cases if b else [], recipe=about, locks=[b.held[l["id"]] for l in R.locks(b.family)]
                              if b and b.held else [])
