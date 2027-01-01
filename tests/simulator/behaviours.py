# -*- coding: utf-8 -*-
"""What each Revit call does in the simulator. One rule per call, each with its label.
Error texts are Revit's own words only where a real run showed them. The rest are ours.

edits=True means Revit needs an open transaction for it (that part is from the reference)."""
import copy
import io
import math
import os
import sys
import uuid
import weakref

import formula as F
import model as M
from formula import NotKnown
from model import Rec
from standin import rule

FACTOR = {"UnitTypeId.Millimeters": M.MM, "UnitTypeId.Centimeters": 10 * M.MM, "UnitTypeId.Meters": 1000 * M.MM,
          "UnitTypeId.Inches": 25.4 * M.MM, "UnitTypeId.Feet": 1.0, "UnitTypeId.Degrees": math.pi / 180,
          "UnitTypeId.Radians": 1.0, "UnitTypeId.SquareMillimeters": M.MM ** 2, "UnitTypeId.SquareMeters": 1e6 * M.MM ** 2,
          "UnitTypeId.CubicMillimeters": M.MM ** 3, "UnitTypeId.General": 1.0}
KINDS = {"SpecTypeId.Length": "length", "SpecTypeId.Angle": "angle", "SpecTypeId.Number": "number",
         "SpecTypeId.Int.Integer": "integer", "SpecTypeId.Boolean.YesNo": "yesno", "SpecTypeId.String.Text": "text",
         "SpecTypeId.Reference.Material": "material", "SpecTypeId.Area": "area", "SpecTypeId.Volume": "volume",
         "autodesk.spec.aec:material-1.0.0": "material", "autodesk.spec:spec.string-2.0.0": "text",
         "autodesk.revit.category.family:doors-1.0.0": "family type"}      # a shared field that picks a family
STORAGE = {"length": "Double", "angle": "Double", "number": "Double", "area": "Double", "volume": "Double",
           "integer": "Integer", "yesno": "Integer", "text": "String", "material": "ElementId", "family type": "ElementId"}
GROUPS = {"GroupTypeId.Geometry": "Dimensions", "GroupTypeId.Construction": "Construction", "": "Other",       # FRM_02
          "GroupTypeId.Visibility": "Visibility", "GroupTypeId.Constraints": "Constraints",
          "GroupTypeId.Materials": "Materials and Finishes"}
SOLIDS = ("Extrusion", "Revolution")
CURVES = ("DetailCurve", "SymbolicCurve", "ModelCurve")
SKETCHED = ("ModelLine", "ModelArc", "DetailLine", "DetailArc")           # the lines of a solid's or a fill's sketch
# settings an element has: {class: {built-in name: storage}}
SETTINGS = {"ReferencePlane": {"ELEM_REFERENCE_NAME": "Integer", "DATUM_PLANE_DEFINES_ORIGIN": "Integer", "CLINE_SUBCATEGORY": "ElementId"}, "ModelArc": {"ARC_CENTER_MARK": "Integer"},
            "DetailArc": {"ARC_CENTER_MARK": "Integer"},
            "Family": {"FAMILY_WORK_PLANE_BASED": "Integer", "FAMILY_ALWAYS_VERTICAL": "Integer",
                       "FAMILY_SHARED": "Integer", "FAMILY_ALLOW_CUT_WITH_VOIDS": "Integer"},
            "FamilyInstance": {"IS_VISIBLE_PARAM": "Integer", "GEOM_VISIBILITY_PARAM": "Integer", "ELEM_TYPE_PARAM": "ElementId",
                               "ELEM_FAMILY_AND_TYPE_PARAM": "ElementId", "FOREGROUND": "Integer", "SKETCH_PLANE_PARAM": None},
            "FilledRegion": {"IS_VISIBLE_PARAM": "Integer", "GEOM_VISIBILITY_PARAM": "Integer", "FAMILY_ELEM_SUBCATEGORY": "ElementId"}}
for _c in SOLIDS:
    SETTINGS[_c] = {"IS_VISIBLE_PARAM": "Integer", "MATERIAL_ID_PARAM": "ElementId", "FAMILY_ELEM_SUBCATEGORY": "ElementId", "GEOM_VISIBILITY_PARAM": "Integer"}
SETTINGS["Extrusion"].update(EXTRUSION_START_PARAM="Double", EXTRUSION_END_PARAM="Double")
for _c in CURVES:
    SETTINGS[_c] = {"IS_VISIBLE_PARAM": "Integer", "FAMILY_ELEM_SUBCATEGORY": "ElementId", "GEOM_VISIBILITY_PARAM": "Integer",
                    "ARC_CENTER_MARK": "Integer"}
TYPE_NAME = ("SYMBOL_NAME_PARAM", "ALL_MODEL_TYPE_NAME")


# ================================================================== plain values
@rule("new", "XYZ", label="reference")
def _(sim, o, *v):
    o._v = tuple(float(c) for c in v) if v else (0.0, 0.0, 0.0)


for _i, _n in enumerate(("X", "Y", "Z")):
    rule("get", "XYZ." + _n, label="reference")(lambda sim, o, i=_i: o._v[i])
    rule("get", "XYZ.Basis" + _n, label="reference")(lambda sim, o, i=_i: sim.xyz([1.0 if k == i else 0.0 for k in range(3)]))
rule("get", "XYZ.Zero", label="reference")(lambda sim, o: sim.xyz((0, 0, 0)))
rule("call", "XYZ.Add", label="reference")(lambda sim, a, b: a + b)
rule("call", "XYZ.Subtract", label="reference")(lambda sim, a, b: a - b)
rule("call", "XYZ.Multiply", label="reference")(lambda sim, a, k: a * k)
rule("call", "XYZ.Divide", label="reference")(lambda sim, a, k: a / k)
rule("call", "XYZ.Negate", label="reference")(lambda sim, a: -a)
rule("call", "XYZ.DotProduct", label="reference")(lambda sim, a, b: M.dot(a._v, b._v))
rule("call", "XYZ.CrossProduct", label="reference")(lambda sim, a, b: sim.xyz(M.cross(a._v, b._v)))
rule("call", "XYZ.GetLength", label="reference")(lambda sim, a: M.length(a._v))
rule("call", "XYZ.DistanceTo", label="reference")(lambda sim, a, b: M.length(M.sub(a._v, b._v)))


@rule("call", "XYZ.Normalize", label="reference")
def _(sim, a):
    n = M.length(a._v)
    return a / n if n > 1e-9 else sim.xyz((0, 0, 0))


@rule("call", "XYZ.IsAlmostEqualTo", label="reference")
def _(sim, a, b, tolerance=1e-9):
    return M.length(M.sub(a._v, b._v)) <= tolerance


@rule("new", "ElementId", label="reference")
def _(sim, o, v):
    if hasattr(v, "_value"):                         # a built-in category or parameter
        cat = next((c for c in sim.state.categories.values() if c.builtin == str(v)), None)
        o._id = cat.id if cat else v._value
    else:
        o._id = int(v)


rule("get", "ElementId.IntegerValue", "ElementId.Value", label="reference")(lambda sim, o: o._id)
rule("get", "ElementId.InvalidElementId", label="reference")(lambda sim, o: sim.eid(-1))


@rule("new", "ForgeTypeId", label="revit")
def _(sim, o, text=""):
    o._text = text


rule("get", "ForgeTypeId.TypeId", label="reference")(lambda sim, o: o._text)
rule("call", "ForgeTypeId.Empty", label="reference")(lambda sim, o: o._text == "")


# ------------------------------------------------------------------ shared parameters
class Guid(object):
    """.NET's Guid, as far as a script needs it."""
    _sim_type = "Guid"

    def __init__(self, text):
        self._text = str(uuid.UUID(str(text)))

    def __str__(self):
        return self._text

    def __eq__(self, other):
        return isinstance(other, Guid) and self._text == other._text

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash(self._text)


rule("get", "Application.SharedParametersFilename", label="reference")(lambda sim, a: sim.shared_file)


@rule("set", "Application.SharedParametersFilename", label="reference")
def _(sim, a, path):
    sim.shared_file = path


@rule("call", "Application.OpenSharedParameterFile", label="assumed")
def _(sim, a):
    """an empty file is taken as a new one. Autodesk's own examples start that way."""
    if not os.path.isfile(sim.shared_file):
        return None
    sim.shared_groups.setdefault(sim.shared_file, {})
    return sim.make("DefinitionFile", _file=sim.shared_file)


rule("get", "DefinitionFile.Groups", label="reference")(lambda sim, f: sim.make("DefinitionGroups", _file=f._file, _from=weakref.ref(f)))
rule("get", "DefinitionGroup.Definitions", label="reference")(
    lambda sim, g: sim.make("Definitions", _file=g._file, _group=g._name, _from=g._from))


@rule("call", "DefinitionGroups.Create", label="reference")
def _(sim, groups, name):
    have = sim.shared_groups[groups._file]
    if name in have:
        sim.fail("ArgumentException", "The group name is already in use.")
    have[name] = {}
    return sim.make("DefinitionGroup", _file=groups._file, _name=name, _from=groups._from)


@rule("new", "ExternalDefinitionCreationOptions", label="reference")
def _(sim, o, name, kind):
    o._name, o._kind, o._guid, o._about = name, kind, Guid(uuid.uuid4()), ""


rule("get", "ExternalDefinitionCreationOptions.GUID", label="reference")(lambda sim, o: o._guid)
rule("set", "ExternalDefinitionCreationOptions.GUID", label="reference")(lambda sim, o, v: setattr(o, "_guid", v))
rule("set", "ExternalDefinitionCreationOptions.Description", label="reference")(lambda sim, o, v: setattr(o, "_about", v))


@rule("call", "Definitions.Create", label="reference")
def _(sim, d, o):
    whole = sim.shared_groups[d._file]
    if any(o._name in g or o._guid in g.values() for g in whole.values()):
        sim.fail("ArgumentException", "The parameter name or its GUID is already in this file.")
    whole[d._group][o._name] = o._guid
    return sim.make("ExternalDefinition", _name=o._name, _guid=o._guid, _kind=o._kind, _file=d._file, _about=o._about, _from=d._from)


@rule("call", "UnitUtils.ConvertToInternalUnits", label="revit")
def _(sim, o, v, unit):
    return v * factor(unit)


@rule("call", "UnitUtils.ConvertFromInternalUnits", label="revit")
def _(sim, o, v, unit):
    return v / factor(unit)


def factor(unit):
    if unit._text not in FACTOR:
        raise NotKnown("the unit " + unit._text)
    return FACTOR[unit._text]


@rule("new", "Color", label="reference")
def _(sim, o, r, g, b):
    o._v = (r, g, b)


rule("get", "Color.Red", label="reference")(lambda sim, o: o._v[0])
rule("get", "Color.Green", label="reference")(lambda sim, o: o._v[1])
rule("get", "Color.Blue", label="reference")(lambda sim, o: o._v[2])


@rule("new", "CurveArray", "CurveArrArray", "ReferenceArray", "CurveLoop", label="reference")
def _(sim, o):
    o._items = []


@rule("call", "CurveArray.Append", "CurveArrArray.Append", "ReferenceArray.Append", label="reference")
def _(sim, o, item):
    o._items.append(item)


@rule("call", "CurveArray.get_Item", "CurveArrArray.get_Item", "ReferenceArray.get_Item", "FaceArray.get_Item", label="reference")
def _(sim, o, i):
    return o._items[i]


@rule("call", "CurveLoop.Append", label="reference")
def _(sim, o, curve):
    if o._items and M.length(M.sub(o._items[-1]._b, curve._a)) > 1e-6:
        sim.fail("ArgumentException", "This line doesn't start where the last one ended.")
    o._items.append(curve)


# ================================================================== lines and arcs
def curve(sim, cls, a, b, mid=None, owner=None):
    size = M.length(M.sub(a, b)) if mid is None else M.arc_length(a, b, mid)
    if size < M.SHORT and owner is None:
        sim.fail("ArgumentsInconsistentException", "Curve length is too small for Revit's tolerance (as identified by "
                 "Application.ShortCurveTolerance).", "a size that breaks")
    return sim.make(cls, _a=list(a), _b=list(b), _mid=mid and list(mid), _owner=owner, _size=size)


rule("call", "Line.CreateBound", label="reference")(lambda sim, o, a, b: curve(sim, "Line", a._v, b._v))


@rule("call", "Arc.Create", label="reference")
def _(sim, o, a, b, c, *more):
    if not more:
        return curve(sim, "Arc", a._v, b._v, c._v)
    if len(more) == 1:
        raise NotKnown("Arc.Create with a plane")
    at = lambda t: [a._v[i] + b * (math.cos(t) * more[1]._v[i] + math.sin(t) * more[2]._v[i]) for i in range(3)]
    if more[0] - c > 2 * math.pi - 1e-9:             # Revit makes it an unbound circle by itself
        return sim.make("Arc", _a=at(0), _b=at(0), _mid=None, _owner=None, _size=2 * math.pi * b,
                        _circle=[at(t * math.pi / 2) for t in range(4)])
    return curve(sim, "Arc", at(c), at(more[0]), at((c + more[0]) / 2.0))


@rule("call", "Curve.GetEndPoint", label="reference")
def _(sim, o, i):
    if getattr(o, "_circle", None):
        sim.fail("ArgumentException", "The input curve is not bound.")
    return sim.xyz(o._b if i else o._a)


@rule("call", "Curve.Evaluate", label="reference")
def _(sim, o, t, normalized):
    if not normalized:
        raise NotKnown("Curve.Evaluate with a raw parameter")
    if not 0 <= t <= 1:
        sim.fail("ArgumentOutOfRangeException", "The parameter is not a valid value for normalized evaluation.")
    if o._mid is None:
        return sim.xyz([a + (b - a) * t for a, b in zip(o._a, o._b)])
    if t not in (0, 0.5, 1):
        raise NotKnown("Curve.Evaluate on an arc, other than at its ends and its middle")
    points = M.arc_points(o._a, o._b, o._mid)
    return sim.xyz(points[int(t * (len(points) - 1))])


rule("get", "Curve.Length", "Curve.ApproximateLength", label="reference")(lambda sim, o: o._size)
@rule("get", "Arc.Radius", label="reference")
def _(sim, o):
    p = getattr(o, "_circle", None) or [o._a, o._mid, o._b]
    return M.length(M.sub(p[0], M.arc_centre(p[0], p[2], p[1])))


rule("get", "Curve.IsBound", label="reference")(lambda sim, o: not getattr(o, "_circle", None))


@rule("call", "Curve.MakeUnbound", label="reference")
def _(sim, o):
    if not getattr(o, "_circle", None):
        raise NotKnown("MakeUnbound on anything but a full circle")


@rule("get", "Arc.Center", label="reference")
def _(sim, o):
    p = getattr(o, "_circle", None) or [o._a, o._mid, o._b]
    return sim.xyz(M.arc_centre(p[0], p[2], p[1]))


@rule("get", "Curve.Reference", label="revit")
def _(sim, o):
    return None if o._owner is None else sim.make("Reference", _ref=("curve", o._owner))


@rule("call", "Curve.GetEndPointReference", label="revit")
def _(sim, o, i):
    if getattr(o, "_circle", None):
        sim.fail("InvalidOperationException", "This curve is unbound.")
    return None if o._owner is None else sim.make("Reference", _ref=("end", o._owner, i))


# ================================================================== document
rule("get", "Document.IsFamilyDocument", label="revit")(lambda sim, d: True)
rule("get", "Document.FamilyManager", label="revit")(lambda sim, d: sim.make("FamilyManager", _text="FamilyManager"))
rule("get", "Document.FamilyCreate", label="revit")(lambda sim, d: sim.make("FamilyItemFactory", _text="FamilyCreate"))
rule("get", "Document.Settings", label="reference")(lambda sim, d: sim.make("Settings", _text="Settings"))
rule("get", "Document.Application", label="revit")(lambda sim, d: sim.make("Application", _text="Application"))
rule("get", "Document.PathName", label="assumed")(lambda sim, d: d._open[1] if "_open" in d.__dict__ else sim.path)
rule("get", "Document.Title", label="assumed")(
    lambda sim, d: d._open[0] if "_open" in d.__dict__ else os.path.basename(sim.path)[:-4] or "Family1")
rule("get", "Document.IsModifiable", label="reference")(lambda sim, d: bool(sim.open))
rule("get", "Document.IsReadOnly", label="reference")(lambda sim, d: False)
rule("get", "Application.FamilyTemplatePath", label="reference")(lambda sim, a: "templates")


@rule("call", "Application.NewFamilyDocument", label="reference")
def _(sim, a, path):
    if path not in sim.template_files:
        sim.fail("ArgumentException", "The new family document cannot be created.")
    sim.behind.append(sim.state)                     # the script works in one file at a time, so one state is enough
    sim.paths.append(sim.path)
    sim.path = ""
    sim.state = new_state(sim.template_files[path])
    return sim.make("Document", _text="Family2")


@rule("call", "Document.SaveAs", label="reference")
def _(sim, d, path):
    if sim.no_save:
        sim.fail("InvalidOperationException", sim.no_save)
    if sim.open:
        sim.fail("InvalidOperationException", "There is an open transaction.")
    if os.path.exists(path):
        sim.fail("InvalidOperationException", "The file exists already.")
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"a simulated family")
    sim.saved[path] = sim.state
    sim.path = path


def persons(sim):
    return [sim.make("Document", _text="open: " + t, _open=(t, p)) for t, p in sorted(sim.also_open.items())]


def not_a_persons(d):
    if "_open" in d.__dict__:
        raise NotKnown("saving, changing or closing %s, which a person has open" % d._open[0], "Leave it alone")


@rule("call", "Document.Close", label="reference")
def _(sim, d, keep=True):
    not_a_persons(d)
    if keep or sim.open or not sim.behind:
        sim.fail("InvalidOperationException", "This document can't be closed.")
    sim.state, sim.path = sim.behind.pop(), sim.paths.pop()
    return True


@rule("call", "Application.OpenDocumentFile", label="reference")
def _(sim, a, path):
    """Autodesk doesn't say what it gives for a file that is open already. Here: the open one, which is the worst case."""
    flat = lambda p: os.path.realpath(p).lower()
    for d in persons(sim):
        if d._open[1] and flat(d._open[1]) == flat(path):
            return d
    if path not in sim.saved:
        sim.fail("FileNotFoundException", "The file could not be found.")
    sim.behind.append(sim.state)
    sim.paths.append(sim.path)
    sim.state, sim.path = copy.deepcopy(sim.saved[path]), path
    return sim.make("Document", _text="Family3")


@rule("call", "Document.Save", label="reference")
def _(sim, d):
    """Revit keeps the file as it was beside the new one, with a number in its name."""
    not_a_persons(d)
    if sim.no_save or sim.open:
        sim.fail("InvalidOperationException", sim.no_save or "There is an open transaction.")
    if sim.path not in sim.saved:
        sim.fail("InvalidOperationException", "The document has no file yet.")
    os.rename(sim.path, sim.path[:-4] + ".0001.rfa")
    with io.open(sim.path, "w", encoding="utf-8") as f:
        f.write(u"a simulated family")
    sim.saved[sim.path] = sim.state


rule("get", "Application.Documents", label="reference")(lambda sim, a: [sim.document] + persons(sim))
rule("call", "Document.Equals", label="reference")(lambda sim, d, other: d == other)


@rule("new", "ImageExportOptions", label="reference")
def _(sim, o):
    o._how = {}


for _n in ("ExportRange", "ZoomType", "FitDirection", "PixelSize", "HLRandWFViewsFileType", "ShadowViewsFileType", "FilePath"):
    rule("set", "ImageExportOptions." + _n, label="reference")(lambda sim, o, v, n=_n: o._how.update({n: v}))


@rule("call", "Document.ExportImage", label="reference")
def _(sim, d, how):
    """a picture of the view on screen. Revit adds the kind of file to the name, and it may add the view's name."""
    if sim.open:
        sim.fail("InvalidOperationException", "Exporting is not allowed in the current application mode.")
    if sim.no_picture:
        sim.fail("InvalidOperationException", sim.no_picture)
    v = sim.state.elements[sim.state.active_view]
    if not os.path.isdir(os.path.dirname(how._how["FilePath"])):
        sim.fail("FileNotFoundException", "The path indicated could not be found.")
    with io.open(how._how["FilePath"] + u" - " + v.name + u".png", "w", encoding="utf-8") as f:
        f.write(u"a picture of %s at %s" % (v.name, getattr(v, "level", "Coarse")))


rule("get", "Application.VersionNumber", label="revit")(lambda sim, a: "2025")
rule("get", "Application.ShortCurveTolerance", label="revit")(lambda sim, a: M.SHORT)
rule("get", "Document.OwnerFamily", label="reference")(
    lambda sim, d: sim.proxy(next(f for f in sim.state.all("Family") if f.owner)))


@rule("get", "Document.ActiveView", label="assumed")
def _(sim, d):
    return sim.proxy(sim.state.elements[sim.state.active_view])


@rule("call", "Document.GetElement", label="reference")
def _(sim, d, key):
    if isinstance(key, (str, type(u""))):            # by its UniqueId
        return sim.proxy(sim.state.elements.get(int(key.split("-")[-1], 16) if key.startswith("sim-") else None))
    if not hasattr(key, "_id"):
        raise NotKnown("GetElement from a reference")
    return sim.proxy(sim.state.elements.get(key._id))


@rule("call", "Document.Regenerate", label="revit", edits=True)
def _(sim, d):
    regenerate(sim)


def regenerate(sim):
    try:
        M.regenerate(sim.state, sim.note)
    except M.SizeError as ex:
        sim.note("how Revit words a size that breaks the family", "Any build that fails on a size shows it")
        sim.fail("RegenerationFailedException", str(ex), "a size that breaks")
    except F.FormulaError as ex:
        sim.fail("InvalidOperationException", str(ex), "a formula")
    for rec in sim.state.elements.values():
        rec.fresh = False


@rule("call", "Document.Delete", label="reference", edits=True)
def _(sim, d, what):
    ids = [what] if hasattr(what, "_id") else list(what)
    for i in ids:
        if sim.state.categories.get(i._id) is not None and sim.state.categories[i._id].parent is not None:
            del sim.state.categories[i._id]          # a subcategory a person or a script made. The planes on it go back to none
            for e in sim.state.elements.values():
                if getattr(e, "settings", None):
                    e.settings = dict((k, v) for k, v in e.settings.items() if k != "CLINE_SUBCATEGORY" or getattr(v, "_id", v) != i._id)
            continue
        if i._id not in sim.state.elements:
            sim.fail("ArgumentException", "The id %s can't be deleted: no such element." % i._id)
        if getattr(sim.state.elements[i._id], "template", False) and not sim.may_delete:
            sim.note("whether Revit really refuses to delete what a family has from its template",
                     "Autodesk's reference for Document.Delete says so. The first door build shows it")
            sim.fail("ArgumentException", "ElementId cannot be deleted.")
        sim.state.remove(i._id)
    for dim in sim.state.all("Dimension"):
        if any(r[1] not in sim.state.elements for r in dim.refs):
            sim.state.remove(dim.id)
    return ids


rule("get", "Element.Document", "Document.Document")(lambda sim, o: sim.document)
rule("call", "Document.GetUnits", label="reference")(lambda sim, d: sim.make("Units", _text="Units"))
rule("call", "Document.SetUnits", label="reference", edits=True)(lambda sim, d, u: None)
rule("call", "Units.SetFormatOptions", label="reference")(lambda sim, u, spec, options: None)
rule("new", "FormatOptions", label="reference")(lambda sim, o, *a: None)
rule("set", "FormatOptions.Accuracy", label="reference")(lambda sim, o, v: None)


rule("get", "Family.IsEditable", label="reference")(lambda sim, f: sim.rec(f).name not in sim.locked_families)


@rule("call", "Document.EditFamily", label="seen")
def _(sim, d, family):
    """a copy of the loaded family, open behind the one on screen."""
    crash_when_open(sim)
    rec = sim.rec(family)
    if rec.name in sim.edited_families:
        sim.fail("InvalidOperationException", "The family is already being edited.")
    sim.behind.append(sim.state)
    sim.paths.append(sim.path)
    sim.state, sim.path = rec.nested.copy(), ""
    return sim.make("Document", _text=rec.name)


def crash_when_open(sim):
    if sim.open:
        from standin import Crash
        text = "Revit crashes: a script loaded or edited a family while a change was open"
        sim.refused(sim.now[-1], text, "wrong call")
        raise Crash(text)


@rule("call", "Document.LoadFamily", label="assumed")
def _(sim, d, path, options=None, got=None):
    """The crash is what our rules remember, without which call it was. A file with answers and a place for the family, from the button, is the
    way others report as working. What it leaves of links and locks is not known: sim.reload makes it lose them."""
    if sim.host != "pyrevit" or options is None or got is None:
        crash_when_open(sim)
        raise NotKnown("loading a family from a script this way", "The rules say to load families by hand")
    if not sim.open:
        sim.fail("ModificationOutsideTransactionException", "Attempt to modify the model outside of transaction.")
    if path not in sim.saved:
        return False
    name = os.path.basename(path)[:-4]
    trouble, fresh = sim.reload.get(name), sim.saved[path].copy()
    if trouble == "refuse":
        sim.fail("InvalidOperationException", "The family can't be loaded.")
    if trouble == "no":
        return False
    old = [f for f in sim.state.all("Family") if f.name == name and not f.owner]
    if not old:
        load_family(sim.state, name, fresh)
        return True
    fam, ticked = old[0], [f.settings.get("FAMILY_SHARED") for f in fresh.all("Family") if f.owner][0]
    if trouble == "same" or getattr(fam, "from_file", None) == (path, ticked):
        return False
    boxes = [type("Box", (object,), {"Value": None})() for _ in range(2)]
    if not (options.OnSharedFamilyFound(sim.proxy(fam), True, *boxes) if ticked else options.OnFamilyFound(True, boxes[0])) or None in [b.Value for b in boxes[:1 + bool(ticked)]]:
        return False
    fam.nested, fam.from_file = fresh, (path, ticked)
    fam.settings["FAMILY_SHARED"] = ticked or 0
    for i in sim.state.all("FamilyInstance"):
        if sim.state.elements[i.type].family == fam.id:
            M.exchange(sim.state, i, sim.state.elements[i.type])
            if trouble == "links":
                for k in [k for k in sim.state.assoc if k[0] == i.id]:
                    del sim.state.assoc[k]
            if trouble == "locks":
                for a in [a for a in sim.state.all("Dimension") if a.sub == "align" and i.id in [r[1] for r in a.refs]]:
                    sim.state.remove(a.id)
            if trouble == "gone":
                sim.state.remove(i.id)
    sim.state.stale = True
    return True


# ================================================================== transactions
def push(sim, o, kind, name):
    sim.open.append({"kind": kind, "before": sim.state.copy(), "object": o, "made": len(sim.made), "name": name})
    o._status = "Started"
    return sim.value("TransactionStatus", "Started")


def pop(sim, o, keep):
    if o._status != "Started":
        sim.fail("InvalidOperationException", "This change is not open, so it can't be kept or undone.", "script fault")
    if sim.open[-1]["object"] is not o:
        sim.fail("InvalidOperationException", "A transaction inside this one is still open.", "script fault")
    t = sim.open[-1]
    if keep and sim.state.stale:
        regenerate(sim)
    sim.open.pop()
    if not keep:
        now = sim.state.next_id
        sim.state = t["before"]
        sim.state.next_id = now                       # an undone element never comes back under its number
        del sim.made[t["made"]:]
    o._status = "Committed" if keep else "RolledBack"
    return sim.value("TransactionStatus", o._status)


@rule("new", "Transaction", "SubTransaction", label="revit")
def _(sim, o, doc, name=""):
    o._status, o._name = "Uninitialized", name


@rule("call", "Transaction.Start", label="reference")
def _(sim, o, name=None):
    if sim.open:
        sim.fail("InvalidOperationException", "Another change is still open, so a new one can't start.", "script fault")
    if not (name or o._name):
        sim.fail("InvalidOperationException", "The change has no name.", "script fault")
    return push(sim, o, "main", name or o._name)


@rule("call", "SubTransaction.Start", label="reference")
def _(sim, o):
    if not sim.open:
        sim.fail("InvalidOperationException", "A sub-transaction can only be started inside an open transaction.",
                 "script fault")
    return push(sim, o, "sub", "")


rule("call", "SubTransaction.Commit", label="revit")(lambda sim, o: pop(sim, o, True))


@rule("call", "Transaction.Commit", label="revit")
def _(sim, o):
    """Revit says what is wrong when a change is kept: to a listener, or else in a window the person answers."""
    if not sim.posted:
        return keep(sim, o)
    listener, messages, answer = getattr(o, "_listener", None), sim.posted, "Continue"
    sim.posted = []
    if listener is not None:
        found = [sim.make("FailureMessageAccessor", _severity=s, _text=t) for s, t in messages]
        accessor = sim.make("FailuresAccessor", _found=found)
        answer = listener.PreprocessFailures(accessor)._name
        messages = [(f._severity, f._text) for f in accessor._found]
    if listener is None:
        sim.windows += messages
    if answer == "ProceedWithRollBack" or [s for s, _ in messages if s == "Error"] and sim.window == "cancel":
        return pop(sim, o, False)
    if [s for s, _ in messages if s == "Error"]:             # Remove Constraints
        for d in sim.state.all("Dimension"):
            d.locked = False
    return keep(sim, o)


def keep(sim, o):
    """Revit takes out the locks that say what the others already do (seen in Revit on 2026-12-25)."""
    status = pop(sim, o, True)
    if M.drop_doubles(sim.state):
        sim.note("whether lines still follow without the locks that Revit takes out as doubles", "The engine tests every size again")
    return status


rule("call", "Transaction.GetFailureHandlingOptions", label="reference")(
    lambda sim, o: sim.make("FailureHandlingOptions", _listener=getattr(o, "_listener", None), _clear=getattr(o, "_clear", False)))


@rule("call", "Transaction.SetFailureHandlingOptions", label="reference")
def _(sim, o, options):
    o._listener, o._clear = options._listener, options._clear


@rule("call", "FailureHandlingOptions.SetFailuresPreprocessor", "FailureHandlingOptions.SetClearAfterRollback", label="reference")
def _(sim, options, v):
    setattr(options, "_listener" if sim.now[-1].endswith("Preprocessor") else "_clear", v)
    return options


rule("call", "FailuresAccessor.GetFailureMessages", label="reference")(lambda sim, a: list(a._found))
rule("call", "FailuresAccessor.DeleteWarning", label="reference")(lambda sim, a, f: a._found.remove(f))
rule("call", "FailureMessageAccessor.GetSeverity", label="reference")(lambda sim, f: sim.value("FailureSeverity", f._severity))
rule("call", "FailureMessageAccessor.GetDescriptionText", label="reference")(lambda sim, f: f._text)
rule("call", "FailureMessageAccessor.GetFailingElementIds", label="reference")(
    lambda sim, f: [sim.eid(d.id) for d in sim.state.all("Dimension")[:1]])


@rule("call", "Transaction.RollBack", "SubTransaction.RollBack", label="revit")
def _(sim, o, options=None):
    """what was posted during the change shows in Revit's window, unless the options clear it."""
    ex = sys.exc_info()[1]
    if len(sim.open) == 1 and isinstance(ex, Exception):
        sim.broke(ex)
    if len(sim.open) == 1:
        if not getattr(options or o, "_clear", False):
            sim.windows += sim.posted
        sim.posted = []
    return pop(sim, o, False)


for _k in ("Transaction", "SubTransaction"):
    rule("call", _k + ".HasStarted", label="reference")(lambda sim, o: o._status != "Uninitialized")
    rule("call", _k + ".HasEnded", label="reference")(lambda sim, o: o._status in ("Committed", "RolledBack"))
    rule("call", _k + ".GetStatus", label="reference")(lambda sim, o: sim.value("TransactionStatus", o._status))
    rule("call", _k + ".Dispose", label="reference")(lambda sim, o: None)
rule("call", "Transaction.GetName", label="reference")(lambda sim, o: o._name)


@rule("new", "TransactionGroup", label="reference")
def _(sim, o, doc, name=""):
    o._status, o._before = "Uninitialized", None


@rule("call", "TransactionGroup.Start", "TransactionGroup.Assimilate", "TransactionGroup.RollBack", label="reference")
def _(sim, o):
    what = sim.now[-1].split(".")[-1]
    if sim.open or (o._status == "Started") == (what == "Start"):
        sim.fail("InvalidOperationException", "A change is still open, or the group is not at this point.", "script fault")
    if what == "Start":
        o._before = sim.state.copy()
    elif what == "RollBack":
        now, sim.state = sim.state.next_id, o._before
        sim.state.next_id = now
    o._status = {"Start": "Started", "Assimilate": "Committed", "RollBack": "RolledBack"}[what]
    return sim.value("TransactionStatus", o._status)


for _n, _f in (("HasStarted", lambda s: s != "Uninitialized"), ("HasEnded", lambda s: s in ("Committed", "RolledBack"))):
    rule("call", "TransactionGroup." + _n, label="reference")(lambda sim, o, f=_f: f(o._status))


# ================================================================== finding things
def shows(sim, rec):
    """does a plan show it? sim.vanishes(state, record) = True for what a test takes away."""
    if rec.cls not in SOLIDS + ("FamilyInstance", "ReferencePlane") or sim.vanishes and sim.vanishes(sim.state, rec):
        return False
    if rec.cls == "FamilyInstance" and not rec.nested.flat:
        return bool(rec.settings.get("GEOM_VISIBILITY_PARAM", 57406) & 2)
    return (getattr(rec, "visibility", None) or {}).get("_IsShownInTopBottom", True)


rule("call", "Element.IsHidden", label="reference")(lambda sim, e, view: False)
rule("call", "View.GetCategoryHidden", label="reference")(lambda sim, v, c: False)
rule("get", "View.DisplayStyle", label="reference")(lambda sim, v: sim.value("DisplayStyle", "HLR"))
rule("call", "View.IsTemporaryHideIsolateActive", label="reference")(lambda sim, v: False)
rule("get", "View.TemporaryViewModes", label="reference")(lambda sim, v: sim.make("TemporaryViewModes", _view=v))
rule("get", "TemporaryViewModes.PreviewFamilyVisibility", label="reference")(lambda sim, m: sim.value("PreviewFamilyVisibilityMode", "Off"))
rule("call", "ViewPlan.GetViewRange", label="reference")(lambda sim, v: sim.make("PlanViewRange", _view=v))
rule("call", "PlanViewRange.GetOffset", label="reference")(lambda sim, r, plane: {"CutPlane": 1200 * M.MM, "TopClipPlane": 2300 * M.MM}.get(str(plane), 0.0))


@rule("new", "FilteredElementCollector", label="revit")
def _(sim, o, doc, *more):
    if more and hasattr(more[0], "_id"):             # what one view shows. Only for a leaf with a swing: solids, parts and 2D parts in a plan
        view = sim.state.elements[more[0]._id]
        if (view.cls, view.kind) not in (("ViewPlan", "FloorPlan"), ("ViewPlan", "CeilingPlan"), ("ViewSection", "Elevation")):
            raise NotKnown("what a %s shows" % view.name)
        o._items = [sim.proxy(sim.state.elements[i]) for i in sorted(sim.state.elements) if shows(sim, sim.state.elements[i])]
        return
    if more:
        raise NotKnown("a collector for a list of ids")
    o._items = [sim.proxy(sim.state.elements[i]) for i in sorted(sim.state.elements)]


@rule("call", "FilteredElementCollector.OfClass", label="revit")
def _(sim, o, cls):
    if not sim.calls.is_a(cls._sim_type, "Element"):
        sim.fail("ArgumentException", "Only elements can be collected.", "wrong call")
    if cls._sim_type in CURVES:
        sim.fail("ArgumentException", "This kind of line can't be collected. Collect CurveElement instead.", "wrong call")
    o._items = [e for e in o._items if isinstance(e, cls)]
    return o


@rule("call", "FilteredElementCollector.WhereElementIsNotElementType", label="reference")
def _(sim, o):
    o._items = [e for e in o._items if not isinstance(e, sim.cls("ElementType"))]
    return o


@rule("call", "FilteredElementCollector.WhereElementIsElementType", label="reference")
def _(sim, o):
    o._items = [e for e in o._items if isinstance(e, sim.cls("ElementType"))]
    return o


rule("call", "FilteredElementCollector.FirstElement", label="reference")(lambda sim, o: o._items[0] if o._items else None)
rule("call", "FilteredElementCollector.ToElements", label="reference")(lambda sim, o: list(o._items))
rule("call", "FilteredElementCollector.GetElementCount", label="reference")(lambda sim, o: len(o._items))
rule("call", "FilteredElementCollector.ToElementIds", label="reference")(lambda sim, o: [sim.eid(e._id) for e in o._items])
rule("call", "FilteredElementCollector.FirstElementId", label="reference")(
    lambda sim, o: sim.eid(o._items[0]._id if o._items else -1))


# ================================================================== every element
rule("get", "Element.Id", label="reference")(lambda sim, e: sim.eid(e._id))
rule("get", "Element.UniqueId", label="reference")(lambda sim, e: "sim-%08x" % e._id)
rule("get", "Element.IsValidObject", label="reference")(lambda sim, e: e._id in sim.state.elements)
rule("get", "Element.Pinned", label="reference")(lambda sim, e: getattr(sim.rec(e), "pinned", False))
rule("set", "Element.Pinned", label="reference", edits=True)(lambda sim, e, v: setattr(sim.rec(e), "pinned", v))
rule("call", "Element.GetTypeId", label="reference")(lambda sim, e: sim.eid(getattr(sim.rec(e), "type", -1)))
rule("get", "Element.TypeName", label="assumed")(lambda sim, e: sim.rec(e).name)


@rule("get", "Element.Name", "ReferencePlane.Name", label="revit")
def _(sim, e):
    rec = sim.rec(e)
    if not hasattr(rec, "name"):
        raise NotKnown("the name of a " + rec.cls)
    return rec.name


@rule("set", "Element.Name", "ReferencePlane.Name", "ElementType.Name", label="reference", edits=True)
def _(sim, e, v):
    rec = sim.rec(e)
    if any(c in v for c in F.NAME_REFUSED):
        sim.fail("ArgumentException", "The name has a sign that names can't hold.")
    rec.name = v
    for m in sim.made:
        if m["id"] == rec.id:
            m["name"] = v


@rule("get", "Element.Category", label="reference")
def _(sim, e):
    rec = sim.rec(e)
    if rec.cls == "FamilySymbol" and sim.state.elements[rec.family].nested.kind != sim.state.kind:
        kind = sim.state.elements[rec.family].nested.kind
        return category(sim, next((i for i, c in sim.state.categories.items() if c.name == kind and c.parent is None), None) or
                        add_category(sim.state, kind, None, None))
    return category(sim, sim.state.family_category)


# ------------------------------------------------------------------ settings of an element
@rule("call", "Element.get_Parameter", label="revit")
def _(sim, e, key):
    rec = sim.rec(e)
    if key._sim_type != "BuiltInParameter":
        raise NotKnown("get_Parameter with a definition")
    name = str(key)
    if name in TYPE_NAME and sim.calls.is_a(rec.cls, "ElementType"):
        return sim.make("Parameter", _eid=rec.id, _key=("typename", name), _text=name)
    known = SETTINGS.get(rec.cls)
    if known is None or name not in known:
        raise NotKnown("whether a %s has the setting %s" % (rec.cls, name))
    if known[name] is None or name == "IS_VISIBLE_PARAM" and sim.unhideable == "none" and getattr(rec, "template", False):
        return None                                  # known[name] None: a test asks what happens when Revit hasn't got it
    if name == "FAMILY_WORK_PLANE_BASED" and sim.state.all("Wall"):
        return None                                  # read from an empty wall-hosted template on 2026-12-25: it has no such switch
    return sim.make("Parameter", _eid=rec.id, _key=("setting", name), _text=name)


@rule("call", "Element.LookupParameter", label="reference")
def _(sim, e, name):
    rec = sim.rec(e)
    if name == "Subcategory" and rec.cls in ("DetailLine", "DetailArc"):
        return None                                  # nobody has read it on a line in a fill's sketch yet
    if rec.cls not in ("FamilyInstance", "FamilySymbol"):
        raise NotKnown("LookupParameter on a %s" % rec.cls, "Use get_Parameter with a built-in name")
    on_type = rec.cls == "FamilySymbol"
    if name == "Draw in Foreground" and not on_type:
        return sim.make("Parameter", _eid=rec.id, _key=("setting", "FOREGROUND"), _text=name) if known_front(sim, rec) else None
    p = (sim.state.elements[rec.family] if on_type else rec).nested.param_named(name)
    if p is None or p.instance == on_type:           # a type size sits on the symbol, not on the placed part
        return None
    return sim.make("Parameter", _eid=rec.id, _key=("nested", p.id), _text=name)


def known_front(sim, rec):
    return rec.nested.flat and not sim.state.flat and not getattr(sim, "no_foreground", False)


@rule("get", "Element.Parameters", label="reference")
def _(sim, e):
    rec = sim.rec(e)
    if rec.cls == "FamilySymbol":                    # a nested type's own can't be linked here yet
        return []
    if rec.cls != "FamilyInstance":
        raise NotKnown("the parameters of a " + rec.cls)
    return [sim.make("Parameter", _eid=rec.id, _key=("nested", p.id), _text=p.name) for p in rec.nested.params.values() if p.instance] + [
        sim.make("Parameter", _eid=rec.id, _key=("setting", "IS_VISIBLE_PARAM"), _text="Visible")]


rule("get", "Parameter.Id", label="reference")(lambda sim, p: sim.eid(-1 if p._key[0] == "setting" else p._key[1]))


def setting(sim, p):
    """(record, storage, value) behind an element's Parameter."""
    rec = sim.state.elements.get(p._eid)
    if rec is None:
        sim.fail("InvalidObjectException", "The referenced object is not valid, possibly because it has been deleted "
                 "from the database, or its creation was undone.")
    if p._key[0] == "typename":
        return rec, "String", rec.name
    if p._key[0] == "nested":
        inner = sim.state.elements[rec.family].nested if rec.cls == "FamilySymbol" else rec.nested
        q = inner.params[p._key[1]]
        return rec, STORAGE.get(q.kind, "Double"), inner.value(q.id, getattr(rec, "type_id", None))
    name = p._key[1]
    kind = SETTINGS[rec.cls][name]
    if name == "ELEM_REFERENCE_NAME":
        return rec, kind, rec.is_ref
    if name == "GEOM_VISIBILITY_PARAM" and rec.cls in SOLIDS:
        sim.note("which bits of the number behind a solid's Visibility Settings stand for its views", "The tool learns them from the solid itself")
        return rec, kind, 57406 - sum(bit for n, bit in VIEW_BITS.items() if not (rec.visibility or {}).get("_" + n, True))
    if name == "DATUM_PLANE_DEFINES_ORIGIN":
        return rec, kind, int(rec.origin)
    if name in ("ELEM_TYPE_PARAM", "ELEM_FAMILY_AND_TYPE_PARAM"):
        return rec, kind, rec.type
    return rec, kind, rec.settings.get(name, {"IS_VISIBLE_PARAM": 1, "GEOM_VISIBILITY_PARAM": {"FilledRegion": 0, "DetailCurve": -1, "2D part": 57344}.get("2D part" if hasattr(rec, "frame") else rec.cls, 57406)}.get(name, {"ElementId": -1, "Double": 0.0}.get(kind, 0)))


VIEW_BITS = {"IsShownInTopBottom": 2, "IsShownInFrontBack": 4, "IsShownInLeftRight": 8, "IsShownInPlanRCPCut": 16}      # our guess


def reads(want):
    def read(sim, p):
        rec, kind, v = setting(sim, p)
        return v if kind == want else {"Double": 0.0, "Integer": 0, "String": None}[want]
    return read


rule("call", "Parameter.AsDouble", label="reference")(reads("Double"))
rule("call", "Parameter.AsInteger", label="revit")(reads("Integer"))
rule("call", "Parameter.AsString", label="reference")(reads("String"))
rule("call", "Parameter.AsElementId", label="reference")(lambda sim, p: sim.eid(setting(sim, p)[2]))
rule("get", "Parameter.StorageType", label="reference")(lambda sim, p: sim.value("StorageType", setting(sim, p)[1]))
rule("get", "Parameter.HasValue", label="reference")(lambda sim, p: setting(sim, p)[2] is not None)
rule("get", "Parameter.Definition", label="reference")(lambda sim, p: sim.make("InternalDefinition", _name=p._text, _pid=None))


@rule("get", "Parameter.IsReadOnly", label="assumed")
def _(sim, p):
    return p._key[0] == "typename" or (p._eid, p._key) in sim.state.assoc


@rule("call", "Parameter.Set", label="reference", edits=True)
def _(sim, p, v):
    rec, kind, now = setting(sim, p)
    if (p._eid, p._key) in sim.state.assoc or p._key[0] == "typename":
        sim.fail("InvalidOperationException", "The parameter is read-only.")
    given = {"ElementId": "ElementId"}.get(getattr(v, "_sim_type", None)) or \
        ("String" if isinstance(v, (str, type(u""))) else "Double" if isinstance(v, float) else "Integer")
    if given != kind:
        if (given, kind) != ("Integer", "Double"):
            sim.note("whether setting %s with the wrong kind of value fails" % p._text)
            return False
        raise NotKnown("a whole number set on the size %s" % p._text, "Write it as a decimal, such as 3.0")
    if sim.unhideable == "no" and getattr(rec, "template", False) and p._key[1] == "IS_VISIBLE_PARAM":
        return False
    if p._key[0] == "nested":
        if rec.cls == "FamilySymbol":
            raise NotKnown("changing a type size of a nested family", "Change it in the nested family itself")
        q = rec.nested.params[p._key[1]]
        if q.formula:
            sim.fail("InvalidOperationException", "The parameter is read-only.")
        for t in rec.nested.types:
            rec.nested.values[t.id][q.id] = v._id if kind == "ElementId" else v
    elif p._key[1] == "ELEM_REFERENCE_NAME":
        set_is_reference(sim, rec, v)
    else:
        if p._key[1] == "GEOM_VISIBILITY_PARAM":
            if not hasattr(rec, "frame"):            # a 2D part in a 3D family took it on 2026-12-26
                sim.note("whether the detail levels of a 2D line or a nested part can be set through the number behind them",
                         "Autodesk's Building Coder says so for detail lines. The build report shows it")
            # seen in Revit 2025: -8193 became this number, all three levels on. all_ticked: a test lets the first number, or every one, do that
            if v < 0 or sim.all_ticked == "always" or (sim.all_ticked == "first" and "GEOM_VISIBILITY_PARAM" not in rec.settings):
                v = 57406
            elif rec.cls == "FamilyInstance" and hasattr(rec, "frame"):      # 32768 read 32770, and 49152 read 49154
                v |= 2
        if p._key[1] == "CLINE_SUBCATEGORY":
            sim.note("whether a script can give a reference plane its subcategory", "The build report shows it")
        rec.settings[p._key[1]] = v._id if kind == "ElementId" else v
    sim.state.stale = True
    return True


def set_is_reference(sim, rec, v):
    if v >= 12 and v not in (13, 14):                # seen in Revit 2025: 13 is Strong Reference, 14 is Weak Reference
        sim.note("whether 12 means Not a Reference in a plane's Is Reference setting",
                 "Read the setting back from one plane set by hand")
    if v < 9 and any(q.is_ref == v and q.id != rec.id for q in sim.state.all("ReferencePlane")):
        sim.note("what happens when a second plane is set to Left, Right, Front, Back, Top, Bottom or a centre",
                 "Known: Revit allows one of each. Not known: whether it refuses or takes it from the first plane")
        sim.fail("ArgumentException", "Another reference plane already has this Is Reference value.")
    rec.is_ref = v


# ================================================================== views, planes, level
rule("get", "View.IsTemplate", label="reference")(lambda sim, v: False)
rule("call", "View.HasDetailLevel", "View.CanModifyDetailLevel", label="reference")(lambda sim, v: True)
rule("get", "View.DetailLevel", label="reference")(lambda sim, v: sim.value("ViewDetailLevel", getattr(sim.rec(v), "level", "Coarse")))
rule("set", "View.DetailLevel", label="reference", edits=True)(lambda sim, v, x: setattr(sim.rec(v), "level", x._name))
rule("get", "View.Scale", label="reference")(lambda sim, v: getattr(sim.rec(v), "scale", 10))
rule("set", "View.Scale", label="reference", edits=True)(lambda sim, v, x: setattr(sim.rec(v), "scale", x))
rule("get", "View.ViewType", label="reference")(lambda sim, v: sim.value("ViewType", sim.rec(v).kind))
rule("get", "View.ViewDirection", label="revit")(lambda sim, v: sim.xyz(sim.rec(v).n))
rule("get", "View.UpDirection", label="reference")(lambda sim, v: sim.xyz(up_in(sim.rec(v).n)))
rule("get", "View.RightDirection", label="reference")(lambda sim, v: sim.xyz(M.cross(up_in(sim.rec(v).n), sim.rec(v).n)))


def up_in(n):
    """which way is up in a view that looks along -n."""
    return (0.0, 1.0, 0.0) if M.main_axis(n) == 2 else (0.0, 0.0, 1.0)


@rule("call", "Instance.GetTransform", "FamilyInstance.GetTransform", label="reference")
def _(sim, i):
    frame = getattr(sim.rec(i), "frame", ((0, 1), (1, 1), (2, 1)))
    if sim.odd_ways and hasattr(sim.rec(i), "frame"):
        return sim.make("Transform", _ways=[[0.6, 0.8, 0.0], [-0.8, 0.6, 0.0], [0.0, 0.0, 1.0]])
    if getattr(sim.rec(i), "over", False):           # the mirroring is left out, and a half turn is all it shows (Revit, 2026-12-29)
        frame = sim.mirror_reads or tuple((axis, sign if k == 0 else -sign if k == 1 else sign) for k, (axis, sign) in enumerate(frame))
    return sim.make("Transform", _ways=[[sign if k == axis else 0.0 for k in range(3)] for axis, sign in frame])


rule("get", "Transform.BasisX", label="reference")(lambda sim, t: sim.xyz(t._ways[0]))
rule("get", "Transform.BasisY", label="reference")(lambda sim, t: sim.xyz(t._ways[1]))
rule("get", "Level.Elevation", "Level.ProjectElevation", label="reference")(lambda sim, l: sim.rec(l).elevation)
rule("call", "Level.GetPlaneReference", label="reference")(lambda sim, l: sim.make("Reference", _ref=("level", sim.rec(l).id)))
rule("call", "ReferencePlane.GetReference", label="reference")(
    lambda sim, p: sim.make("Reference", _ref=("plane", sim.rec(p).id)))
rule("get", "ReferencePlane.BubbleEnd", label="reference")(lambda sim, p: sim.xyz(sim.rec(p).bubble))
rule("get", "ReferencePlane.FreeEnd", label="reference")(lambda sim, p: sim.xyz(sim.rec(p).free))
rule("get", "ReferencePlane.Normal", label="reference")(lambda sim, p: sim.xyz(sim.rec(p).n))


@rule("new", "Reference", label="reference")
def _(sim, o, e):
    rec = sim.rec(e)
    if rec.cls not in ("ReferencePlane", "Level"):
        raise NotKnown("Reference( ) of a whole %s" % rec.cls)
    if rec.cls == "Level":
        sim.note("whether Reference(level) can hold a dimension or a lock", "The old kit tries it when GetPlaneReference fails")
    o._ref = ("plane" if rec.cls == "ReferencePlane" else "level", rec.id)


@rule("call", "ItemFactoryBase.NewReferencePlane", label="reference", edits=True)
def _(sim, o, a, b, cut, view):
    d = M.sub(b._v, a._v)
    n = M.cross(d, cut._v)
    if M.length(d) < M.SHORT or M.length(n) < 1e-9:
        sim.fail("InvalidOperationException", "The two ends and the cut direction don't make a plane.", "a size that breaks")
    return sim.create(new_plane("", a._v, b._v, M.unit(n)))


def new_plane(name, a, b, n, is_ref=12, origin=False):
    ax = M.main_axis(n)
    return Rec("ReferencePlane", name=name, bubble=list(a), free=list(b), n=list(n), axis=ax,
               pos=a[ax] if ax is not None else None, is_ref=is_ref, origin=origin, settings={})


rule("call", "Plane.CreateByNormalAndOrigin", label="revit")(
    lambda sim, o, n, p: sim.make("Plane", _n=M.unit(n._v), _o=list(p._v)))
rule("call", "Plane.CreateByOriginAndBasis", label="reference")(
    lambda sim, o, p, x, y: sim.make("Plane", _n=M.unit(M.cross(x._v, y._v)), _o=list(p._v), _x=list(x._v)))
rule("get", "Plane.Normal", label="reference")(lambda sim, p: sim.xyz(p._n))
rule("get", "Plane.Origin", label="reference")(lambda sim, p: sim.xyz(p._o))


@rule("call", "SketchPlane.Create", label="revit", edits=True)
def _(sim, o, doc, on):
    if on._sim_type == "Plane":
        n, at = on._n, on._o
    elif on._sim_type == "Reference":
        if on._ref[0] not in ("level", "plane"):
            raise NotKnown("a sketch plane on a face")
        sim.note("whether a sketch plane can be made from a level's or a plane's reference",
                 "The reference only names flat faces. The first solid built this way shows it")
        rec = sim.state.elements[on._ref[1]]
        n, at = ([0, 0, 1], [0, 0, rec.elevation]) if rec.cls == "Level" else (rec.n, rec.bubble)
    else:
        rec = sim.state.elements.get(on._id)
        if rec is None or rec.cls not in ("Level", "ReferencePlane"):
            sim.fail("ArgumentException", "A sketch plane needs a level or a reference plane.")
        n, at = ([0, 0, 1], [0, 0, rec.elevation]) if rec.cls == "Level" else (rec.n, rec.bubble)
    return sim.create(Rec("SketchPlane", name="", n=list(n), at=list(at), x=getattr(on, "_x", None) or M.cross(up_in(n), n), on=None if on._sim_type in ("Plane", "Reference") else rec.id))


rule("call", "SketchPlane.GetPlaneReference", label="reference")(lambda sim, p: sim.make("Reference", _ref=("sketch", sim.rec(p).id)))
rule("call", "SketchPlane.GetPlane", label="reference")(lambda sim, p: sim.make("Plane", _n=list(sim.rec(p).n), _o=list(sim.rec(p).at)))


# ================================================================== dimensions and locks
@rule("call", "ItemFactoryBase.NewDimension", label="revit", edits=True)
def _(sim, o, view, line, refs, *more):
    refs = [r._ref for r in refs._items]
    if len(refs) < 2:
        sim.fail("ArgumentException", "A dimension needs two or more references.")
    if any(r[0] not in ("plane", "level") for r in refs):
        raise NotKnown("a dimension to something other than a plane or a level", "The rules dimension planes only")
    if any(getattr(sim.state.elements[r[1]], "fresh", False) for r in refs):
        sim.note("whether a dimension can be made to a plane before Regenerate", "The rules regenerate first")
    at = [M.where(sim.state, r) for r in refs]
    if any(a is None for a in at) or len(set(a[0] for a in at)) != 1:
        sim.fail("ArgumentException", "The references are not parallel.")
    axis = at[0][0]
    run = M.unit(M.sub(line._b, line._a))
    if M.main_axis(run) != axis:
        sim.fail("ArgumentException", "The dimension line does not cross the references.")
    if abs(sim.rec(view).n[axis]) > 0.5:
        sim.fail("ArgumentException", "The references can't be seen in this view.")
    pos = [a[1] for a in at]
    kept = [b - a for a, b in zip(pos[:-1], pos[1:])]
    if any(abs(k) < 1e-7 for k in kept):
        sim.fail("ArgumentException", "Two of the references are in the same place.", "a size that breaks")
    sign = 1.0 if pos[-1] > pos[0] else -1.0
    if any(k * sign < 0 for k in kept):
        raise NotKnown("a dimension whose references are not in order")
    return sim.create(Rec("Dimension", sub="linear", axis=axis, refs=refs, signs=[sign] * len(kept), kept=kept,
                          label=None, eq=False, locked=False))


@rule("set", "Dimension.FamilyLabel", label="revit", edits=True)
def _(sim, d, p):
    rec = sim.rec(d)
    if p is None:
        rec.label = None
        return
    if getattr(rec, "template", False):
        sim.note("whether a dimension that came with the template takes another label from a script",
                 "In Revit a person can do it. The first door with its own opening shows it")
    q = family_param(sim, p)
    if q.kind != "length":
        sim.fail("InvalidOperationException", "The parameter can't label this dimension: it is not a length.")
    if len(rec.refs) > 2:
        raise NotKnown("a size label on a dimension with more than two references", "Label a dimension of its own")
    rec.label = q.id
    if q.id in sim.state.unset and not q.formula:
        for t in sim.state.types:
            sim.state.values[t.id][q.id] = abs(rec.kept[0])
        sim.note("that a size with no value takes the dimension's length when it labels one")
    sim.state.stale = True


@rule("get", "Dimension.References", label="reference")
def _(sim, d):
    return sim.make("ReferenceArray", _items=[sim.make("Reference", _ref=r) for r in sim.rec(d).refs])


rule("get", "Reference.ElementId", label="reference")(lambda sim, r: sim.eid(r._ref[1]))


# ------------------------------------------------------------------ the opening in a template's own wall
def opening_sides(sim, o):
    sim.note("whether the wall opening follows its planes once a script gives their dimensions another label",
             "The first door with its own opening shows it")
    a, b, top = [sim.state.elements[i].pos for i in sim.rec(o).sides]
    if sim.stuck:
        a, b, top = [k * 304.8 ** -1 for k in (-400, 400, 1900)]
    y = -sim.rec(o).thickness / 2.0
    return [(a, y, 0.0), (b, y, 0.0), (b, y, top), (a, y, top)]


rule("get", "Opening.IsRectBoundary", label="reference")(lambda sim, o: False)      # so the empty template answered


@rule("get", "Opening.BoundaryRect", label="reference")
def _(sim, o):
    raise NotKnown("the rectangle of an opening that says it isn't one")


@rule("get", "Opening.BoundaryCurves", label="reference")
def _(sim, o):
    p = opening_sides(sim, o)
    return sim.make("CurveArray", _items=[sim.make("Line", _a=list(p[i]), _b=list(p[(i + 1) % 4]), _mid=None, _owner=None)
                                          for i in range(4)])


@rule("get", "Dimension.FamilyLabel", label="reference")
def _(sim, d):
    if sim.rec(d).sub == "align":
        sim.fail("InvalidOperationException", "The dimension can't be labeled.")
    pid = sim.rec(d).label
    return None if pid is None else sim.make("FamilyParameter", _id=pid)


@rule("set", "Dimension.AreSegmentsEqual", label="revit", edits=True)
def _(sim, d, v):
    rec = sim.rec(d)
    if len(rec.refs) < 3:
        sim.fail("InvalidOperationException", "A dimension with one segment can't be set equal.")
    rec.eq = v
    sim.state.stale = True


rule("get", "Dimension.AreSegmentsEqual", label="reference")(lambda sim, d: sim.rec(d).eq)
rule("get", "Dimension.IsLocked", label="reference")(lambda sim, d: sim.rec(d).locked)


@rule("set", "Dimension.IsLocked", label="seen", edits=True)
def _(sim, d, v):
    rec = sim.rec(d)
    if rec.sub == "linear" and v and rec.label is not None:
        raise NotKnown("a padlock on a dimension that already has a label", "Lock or label, not both")
    if rec.sub == "align" and v:
        for other in sim.state.all("Dimension"):
            if other.id != rec.id and other.sub == "align" and other.locked and set(other.refs) & set(
                    r for r in rec.refs if r[0] not in ("plane", "level")):
                sim.note("what Revit does with a face, line or part locked twice in the same direction",
                         "Often refused as over-constrained. Lock it once")
    rec.locked = v
    sim.state.stale = True


@rule("call", "ItemFactoryBase.NewAlignment", label="revit", edits=True)
def _(sim, o, view, a, b):
    if a is None or b is None:
        sim.fail("ArgumentNullException", "One of the two things to align is missing.")
    refs = [a._ref, b._ref]
    for r in refs:
        if r[1] not in sim.state.elements:
            sim.fail("ArgumentException", "One of the two things to align no longer exists.")
        if getattr(sim.state.elements[r[1]], "fresh", False):
            sim.note("whether something can be locked before Regenerate", "The rules regenerate first")
    if refs[0][0] == "end" or refs[1][0] == "end":
        end, plane = refs if refs[0][0] == "end" else (refs[1], refs[0])
        other = M.where(sim.state, plane)
        rec = sim.state.elements[end[1]]
        if rec.cls in SKETCHED:
            sim.note("whether the ends of a fill's sketch lines can be locked from outside the sketch",
                     "The first fill with an arc or a slanted side shows it")
        a, b = M.ends(sim.state, end[1])
        if M.main_axis(M.unit(M.sub(b, a))) is None:        # Revit took it for lines along X and Y on 2026-12-25
            sim.note("whether each end of a sloped line can be locked to two planes", "The first 2D family with one shows it")
        if getattr(rec, "mid", None) is not None:
            sim.note("whether the ends of an arc can be locked to planes", "The first 2D family with an arc shows it")
        at = [other, (other[0], (b if end[2] else a)[other[0]])] if other else [None, None]
    elif "centre" in (refs[0][0], refs[1][0]):
        sim.note("whether the centre of a circle can be locked to a plane from a script",
                 "The first build of a family without nested parts asks Revit")
        centre, plane = refs if refs[0][0] == "centre" else (refs[1], refs[0])
        other = M.where(sim.state, plane)
        at = [other, (other[0], M.centre_now(sim.state.elements[centre[1]], centre[2], sim.state)[other[0]])] if other else [None, None]
    else:
        at = [M.where(sim.state, r) for r in refs]
    if None in at:
        raise NotKnown("a lock on something slanted or curved")
    drawn = [sim.state.elements[r[1]] for r in refs if sim.state.elements[r[1]].cls == "SymbolicCurve"]
    if drawn:
        if getattr(drawn[0], "mid", None) is not None:                          # a straight one took it on 2026-12-26
            sim.note("whether a bent symbolic line in a 3D family can be locked to planes from a script", "The first 3D family with one shows it")
        if abs(M.dot(sim.rec(view).n, drawn[0].view_n)) < 0.999:
            sim.fail("ArgumentException", "The line doesn't show in this view.")
    if at[0][0] != at[1][0] or abs(at[0][1] - at[1][1]) > 1e-6:
        sim.fail("ArgumentException", "The two references are not lined up, so they can't be aligned.")
    if abs(sim.rec(view).n[at[0][0]]) > 0.5:
        sim.note("whether a lock works in a view that looks straight at the plane", "Lock heights in the Front view")
    return sim.create(Rec("Dimension", sub="align", axis=at[0][0], refs=refs, label=None, eq=False, locked=True))


# ================================================================== solids and lines
def loops_of(sim, profile, n, at):
    out = []
    for loop in profile:
        items = loop._items
        v, mid = [], []
        if len(items) == 1 and getattr(items[0], "_circle", None):       # Revit splits a circle in two faces
            p = items[0]._circle
            if abs(M.dot(M.sub(p[0], at), n)) > 1e-6:
                sim.fail("InvalidOperationException", "The outline is not on its sketch plane.")
            out.append({"v": [list(p[0]), list(p[2])], "mid": [list(p[1]), list(p[3])], "circle": True})
            continue
        for i, c in enumerate(items):
            if M.length(M.sub(c._b, items[(i + 1) % len(items)]._a)) > 1e-6:
                sim.fail("InvalidOperationException", "The outline is not closed: line %d doesn't meet the next one." % (i + 1))
            for p in (c._a, c._b):
                if abs(M.dot(M.sub(p, at), n)) > 1e-6:
                    sim.fail("InvalidOperationException", "The outline is not on its sketch plane.")
            v.append(list(c._a))
            mid.append(c._mid and list(c._mid))
        if len(items) < 2:
            sim.fail("ArgumentException", "The profile is empty.")
        out.append({"v": v, "mid": mid})
    if not out:
        sim.fail("ArgumentException", "The profile is empty.")
    if len(out) == 1 and crosses(M.outline(out[0]), n):
        sim.fail("InvalidOperationException", "The outline crosses itself.", "a size that breaks")
    return out


def crosses(p, n):
    ax = max(range(3), key=lambda i: abs(n[i]))
    q = [[c for i, c in enumerate(pt) if i != ax] for pt in p]
    side = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    k = len(q)
    for i in range(k):
        for j in range(i + 2, k):
            if i == 0 and j == k - 1:
                continue
            a, b, c, d = q[i], q[(i + 1) % k], q[j], q[(j + 1) % k]
            if side(a, b, c) * side(a, b, d) < -1e-18 and side(c, d, a) * side(c, d, b) < -1e-18:
                return True
    return False


@rule("call", "FamilyItemFactory.NewExtrusion", label="revit", edits=True)
def _(sim, o, solid, profile, plane, end):
    if sim.state.flat:
        sim.fail("InvalidOperationException", "Extrusions can't be created in a 2D family.")
    if abs(end) < M.SHORT:
        sim.fail("InvalidOperationException", "The extrusion is too thin.", "a size that breaks")
    p = sim.rec(plane)
    if end < 0:
        raise NotKnown("an extrusion with a negative depth")
    rec = Rec("Extrusion", loops=loops_of(sim, profile, p.n, p.at), n=list(p.n), start=0.0, end=end, settings={}, solid=solid,
              visibility=None)
    made = sim.create(rec)
    M.ties(sim.state, rec)                           # now, while the planes stand where the part was drawn
    return made


@rule("get", "Extrusion.Sketch", label="reference")
def _(sim, e):
    rec = sim.rec(e)
    if not getattr(rec, "sketch", None):
        rec.sketch = sim.state.add(Rec("Sketch", owner=rec.id, arcs=[])).id
        for k, loop in enumerate(rec.loops):
            for i in [0, 0] if loop.get("circle") else range(len(loop["mid"])):       # Revit listed two arcs for one circle, 2026-12-25
                line = sim.state.add(Rec("ModelLine" if loop["mid"][i] is None else "ModelArc", owner=rec.id, loop=k, side=i, settings={}))
                sim.state.elements[rec.sketch].arcs.append(line.id)
    return sim.proxy(sim.state.elements[rec.sketch])


@rule("call", "Sketch.GetAllElements", label="reference")
def _(sim, s):
    sim.note("which lines a sketch lists from a script", "One arc of a hole was seen on 2026-12-25. The straight ones are our guess")
    return [sim.eid(i) for i in sim.rec(s).arcs]


@rule("get", "CurveElement.CenterPointReference", label="revit")
def _(sim, e):
    rec = sim.rec(e)
    if rec.cls in CURVES and (rec.mid or rec.circle):
        sim.note("whether a circle drawn as a detail line gives its centre to a script, and whether Center Mark Visible has to be on",
                 "The first 2D family with a circle shows it")
        if sim.no_centre and not (sim.no_centre == "mark" and rec.settings.get("ARC_CENTER_MARK")):
            return None
        return sim.make("Reference", _ref=("centre", rec.id, None))
    if rec.cls == "DetailArc":                       # one side of a fill
        sim.note("whether an arc in a fill's sketch gives its centre to a script, and whether a lock there holds",
                 "The first fill with an arc round a point shows it")
        return None if sim.no_centre and not (sim.no_centre == "mark" and rec.settings.get("ARC_CENTER_MARK")) else sim.make("Reference", _ref=("centre", rec.id, None))
    if rec.cls != "ModelArc":
        raise NotKnown("the centre of a %s" % rec.cls)
    sim.note("whether a circle in a sketch gives its centre to a script, and whether Center Mark Visible has to be on",
             "The first build of a family without nested parts asks Revit")
    return sim.make("Reference", _ref=("centre", rec.owner, rec.loop))


for _n, _a in (("StartOffset", "start"), ("EndOffset", "end")):
    rule("get", "Extrusion." + _n, label="reference")(lambda sim, e, a=_a: getattr(sim.rec(e), a))

    @rule("set", "Extrusion." + _n, label="revit", edits=True)
    def _(sim, e, v, a=_a):
        rec = sim.rec(e)
        setattr(rec, a, v)
        sim.state.stale = True
        if a == "start" and rec.end - rec.start < M.SHORT:
            sim.note("whether setting StartOffset past the old EndOffset is refused, before EndOffset is set",
                     "Set EndOffset first when the solid moves up")


@rule("call", "FamilyItemFactory.NewRevolution", label="reference", edits=True)
def _(sim, o, solid, profile, plane, axis, a0, a1):
    if sim.state.flat:
        sim.fail("InvalidOperationException", "Revolutions can't be created in a 2D family.")
    if abs(abs(a1 - a0) - 2 * math.pi) > 1e-9 or M.main_axis(M.unit(M.sub(axis._b, axis._a))) != 2:
        raise NotKnown("a revolve that isn't a full turn about a vertical axis")
    p = sim.rec(plane)
    loops = loops_of(sim, profile, p.n, p.at)
    if len(loops) != 1 or any(loops[0]["mid"]):
        raise NotKnown("a revolve with holes or arcs in its outline")
    at = axis._a
    flat = [i for i in (0, 1) if i != M.main_axis(p.n)][0]
    return sim.create(Rec("Revolution", profile=[(v[flat] - at[flat], v[2]) for v in loops[0]["v"]], at=(at[0], at[1]),
                          settings={}, solid=solid, visibility=None))


@rule("call", "ItemFactoryBase.NewDetailCurve", label="revit", edits=True)
def _(sim, o, view, c):
    if not sim.state.flat:
        sim.fail("InvalidOperationException", "Detail lines can only be created in a 2D detail family.")
    n = sim.rec(view).n
    if any(abs(M.dot(p, n)) > 1e-6 for p in (c._a, c._b)):
        sim.fail("ArgumentException", "The curve is not in the plane of the view.")
    rec = new_line("DetailCurve", c, n)
    if sim.turned_arcs and rec.mid:
        rec.a, rec.b = rec.b, rec.a
    return sim.create(rec)


@rule("call", "FamilyItemFactory.NewSymbolicCurve", "ItemFactoryBase.NewModelCurve", label="reference", edits=True)
def _(sim, o, c, plane):
    symbolic, sketch = sim.now[-1].endswith("SymbolicCurve"), sim.rec(plane)
    if symbolic and sim.state.flat:
        raise NotKnown("a symbolic line in a 2D family")
    ax = M.main_axis(sketch.n)
    if ax is not None and any(abs(p[ax] - sketch.at[ax]) > 1e-6 for p in [c._a, c._b] + [p for p in getattr(c, "_circle", None) or []]):
        sim.fail("ArgumentException", "Curve must be in the plane")
    rec = new_line("SymbolicCurve" if symbolic else "ModelCurve", c, sketch.n)
    rec.on = sketch.on
    return sim.create(rec)


def new_line(cls, c, n):
    circle = getattr(c, "_circle", None)
    return Rec(cls, a=list(c._a), b=list(c._b), mid=c._mid, circle=circle and [list(p) for p in circle], view_n=list(n),
               settings={}, style=None, visibility=None)


@rule("get", "CurveElement.GeometryCurve", label="reference")
def _(sim, e):
    rec = sim.rec(e)
    if rec.cls in SKETCHED:
        loop = sim.state.elements[rec.owner].loops[rec.loop]
        if loop.get("circle"):
            (a, c), (b, d) = loop["v"], loop["mid"]
            return full_circle(sim, rec.id, [a, b, c, d])
        mid = loop["mid"][rec.side]
        return curve(sim, "Line" if mid is None else "Arc", loop["v"][rec.side], loop["v"][(rec.side + 1) % len(loop["v"])], mid,
                     owner=rec.id)
    return drawn(sim, rec)


def full_circle(sim, owner, points):
    return sim.make("Arc", _a=list(points[0]), _b=list(points[0]), _mid=None, _owner=owner, _size=0.0, _circle=points)


def drawn(sim, rec):
    if rec.circle:
        return full_circle(sim, rec.id, rec.circle)
    return curve(sim, "Line" if rec.mid is None else "Arc", rec.a, rec.b, rec.mid, owner=rec.id)


@rule("set", "CurveElement.LineStyle", label="reference", edits=True)
def _(sim, e, style):
    if style._sim_type != "GraphicsStyle":
        sim.fail("ArgumentException", "The line style is not valid for this line.")
    if getattr(sim.rec(e), "loop", None) is not None:
        sim.note("whether one side of a fill can have its own line style", "The first fill with one shows it. Look at the side")
        if sim.one_outline:
            sim.fail("InvalidOperationException", "No.")
        if style._id not in [i._id for i in offered(sim)]:
            return                                   # Revit raised nothing, and the outline stayed <Thin Lines> (2026-12-28)
    if sim.silent_lines:
        return
    sim.rec(e).style = style._id


rule("get", "CurveElement.LineStyle", label="reference")(lambda sim, e: sim.make("GraphicsStyle", _id=sim.rec(e).style))


@rule("call", "FilledRegion.CreateMaskingRegion", label="reference", edits=True)
def _(sim, o, doc, view, loops):
    return new_region(sim, None, view, loops)


@rule("call", "FilledRegion.Create", label="reference", edits=True)
def _(sim, o, doc, tid, view, loops):
    return new_region(sim, tid, view, loops)


def new_region(sim, tid, view, loops):
    if not sim.state.flat or view._sim_type == "SketchPlane":
        raise NotKnown("a filled or masking region in a 3D family")
    if tid is None:
        tid = sim.eid(next((t.id for t in sim.state.all("FilledRegionType")), -1))
    t = sim.state.elements.get(tid._id)
    if t is None or t.cls != "FilledRegionType":
        sim.fail("ArgumentException", "That is not a filled region type.")
    n = sim.rec(view).n
    rec = Rec("FilledRegion", loops=loops_of(sim, [l for l in loops], n, [0, 0, 0]), n=list(n), type=tid._id, settings={})
    out = sim.create(rec)
    rec.sketch = sim.state.add(Rec("Sketch", owner=rec.id, arcs=[])).id
    for k, loop in enumerate(rec.loops):
        for i, mid in enumerate(loop["mid"]):
            line = sim.state.add(Rec("DetailLine" if mid is None else "DetailArc", owner=rec.id, loop=k, side=i, settings={},
                                     style=[r.id for r in sim.state.all("GraphicsStyle") if r.name == "<Thin Lines>"][0]))
            sim.state.elements[rec.sketch].arcs.append(line.id)
    return out


@rule("call", "FilledRegion.GetBoundaries", label="reference")
def _(sim, r):
    rec = sim.rec(r)
    built(sim, rec)
    out = []
    for loop in rec.loops:
        n = len(loop["v"])
        out.append(sim.make("CurveLoop", _items=[curve(sim, "Line" if mid is None else "Arc", loop["v"][i], loop["v"][(i + 1) % n], mid, 0)
                                                 for i, mid in enumerate(loop["mid"])]))
    return out


@rule("call", "FilledRegion.GetValidLineStyleIdsForFilledRegion", label="reference")
def _(sim, o, doc):
    return offered(sim)


def offered(sim):
    """the names under Lines, and Revit's invisible ones. Not the family's own subcategories (seen on 2026-12-28)."""
    under = lambda r: sim.state.categories[r.category].parent
    return [sim.eid(r.id) for r in sim.state.all("GraphicsStyle") if r.kind == "Projection" and (
        r.name == "<Invisible lines>" or under(r) and sim.state.categories[under(r)].builtin == "OST_Lines") and not (
        sim.no_invisible and r.name == "<Invisible lines>" or r.name == sim.not_offered)]


rule("call", "CurveElement.GetLineStyleIds", label="reference")(lambda sim, e: offered(sim))


@rule("call", "FilledRegion.SetLineStyleId", label="reference", edits=True)
def _(sim, r, i):
    if i._id not in [k._id for k in offered(sim)]:
        sim.fail("ArgumentException", "lineStyleId is not a valid line style Id for a filled region.")
    if sim.silent_lines:
        return
    rec = sim.rec(r)
    rec.style = i._id
    for line in fill_lines(sim, rec.id):
        line.style = i._id


def fill_lines(sim, owner, loop=None, side=None):
    """the lines in a fill's sketch, or the one of one side."""
    return [r for r in sim.state.all("DetailLine", "DetailArc") if r.owner == owner and (loop is None or (r.loop, r.side) == (loop, side))]


@rule("get", "Edge.GraphicsStyleId", label="assumed")
def _(sim, e):
    if e._ref is None or e._ref[0] != "fill":
        raise NotKnown("the line style of a solid's edge")
    return sim.eid(getattr(fill_lines(sim, *e._ref[1:])[0], "style", None) or -1)


rule("new", "ElementClassFilter", label="reference")(lambda sim, o, cls, *a: setattr(o, "_cls", cls._sim_type))


@rule("call", "Element.GetDependentElements", label="assumed")
def _(sim, e, how):
    rec = sim.rec(e)
    if rec.cls == "FilledRegion" and getattr(how, "_cls", None) == "Sketch":
        return [sim.eid(rec.sketch)]
    raise NotKnown("what depends on a " + rec.cls)


@rule("new", "SketchEditScope", label="revit")
def _(sim, o, doc, name):
    sim.fail("ArgumentException", "document is not a project document.")


@rule("call", "SolidSolidCutUtils.CutExistsBetweenElements", label="assumed")
def _(sim, o, a, b):
    if a._id == b._id:
        return False, False
    sim.note("whether a new void cuts the solids around it by itself, when a script makes it",
             "Look for a hole in the solid after the first build with a void")
    return False, False


# ------------------------------------------------------------------ measuring
@rule("new", "Options", label="revit")
def _(sim, o, *a):
    o._refs = o._every = False


rule("get", "Options.ComputeReferences", label="reference")(lambda sim, o: o._refs)
rule("set", "Options.ComputeReferences", label="reference")(lambda sim, o, v: setattr(o, "_refs", v))
rule("set", "Options.DetailLevel", "Options.View", label="reference")(lambda sim, o, v: None)
rule("set", "Options.IncludeNonVisibleObjects", label="reference")(lambda sim, o, v: setattr(o, "_every", bool(v)))


def built(sim, rec):
    if getattr(rec, "loose", False):
        sim.note("the measured size of a solid with slanted or unlocked sides, once its locked sides have moved",
                 "Don't trust a PASS or a FAIL that reads it")
    if getattr(rec, "fresh", False):
        raise NotKnown("measuring a new part before Regenerate", "Call doc.Regenerate() first")
    if sim.state.stale:
        sim.note("whether sizes read before Regenerate are the old ones", "Regenerate after every change, then measure")
    if rec.cls in SOLIDS and rec.settings.get("IS_VISIBLE_PARAM", 1) == 0:
        sim.note("whether a hidden solid gives its size without asking for hidden shapes", "The build report names the parts it had to ask twice for")


@rule("call", "Element.get_Geometry", label="revit")
def _(sim, e, options):
    rec = sim.rec(e)
    built(sim, rec)
    if rec.cls == "FamilyInstance":
        return sim.make("GeometryElement", _items=[sim.make("GeometryInstance", _eid=rec.id)])
    if rec.cls in CURVES:
        return sim.make("GeometryElement", _items=[drawn(sim, rec)])
    if rec.cls == "FilledRegion":
        if len(rec.loops) > 1 or any(m for loop in rec.loops for m in loop["mid"]):      # a plain rectangle does
            sim.note("whether a fill with a hole or an arc keeps its edges on their planes",
                     "The first 2D family with such a fill shows it")
        if sim.no_edges and options._refs and (sim.no_edges == "ever" or getattr(rec, "style", None)):
            return None
        return sim.make("GeometryElement", _items=[sim.make("Solid", _faces=[], _volume=0.0, _edges=[
            (loop["v"][i], loop["v"][(i + 1) % len(loop["v"])], loop["mid"][i], ("fill", rec.id, k, i) if options._refs else None)
            for k, loop in enumerate(rec.loops) for i in range(len(loop["v"]))])])
    if rec.cls not in SOLIDS:
        raise NotKnown("the geometry of a " + rec.cls)
    if sim.unseen and sim.unseen(rec, options._every):
        return sim.make("GeometryElement", _items=[])
    faces = [sim.make(kind, _n=n, _o=at, _ref=ref if options._refs else None) for kind, ref, n, at in M.faces(rec)]
    return sim.make("GeometryElement", _items=[sim.make("Solid", _faces=faces, _volume=M.volume(rec),
                                                             _edges=M.edges(rec))])


def lines_in(rec):
    """the straight lines of a placed 2D part and of the parts inside it. What a tick in it hides is left out."""
    out, s = [], rec.nested
    for e in s.all("DetailCurve", "FamilyInstance"):
        ticks = [s.value(p) for (eid, key), p in s.assoc.items() if eid == e.id and key[1] == "IS_VISIBLE_PARAM"]
        if 0 in ticks or e.cls == "DetailCurve" and (e.circle or e.mid is not None):
            continue
        out += [(e.a, e.b)] if e.cls == "DetailCurve" else lines_in(e)

    def put(p):
        q = list(rec.point)
        for k, (axis, sign) in enumerate(getattr(rec, "frame", ((0, 1), (1, 1), (2, 1)))):
            q[axis] += sign * p[k]
        return q
    return [(put(a), put(b)) for a, b in out]


@rule("call", "GeometryInstance.GetInstanceGeometry", label="reference")
def _(sim, g):
    """only how much there is of it. Where its faces are isn't worked out. Of a 2D part: its lines, as they lie in the family."""
    rec = sim.state.elements[g._eid]
    if rec.nested.flat:
        sim.note("whether a placed detail item gives its lines to a script", "The elevation lines tool asks Revit, and goes by place and sizes without them")
        return sim.make("GeometryElement", _items=[] if sim.no_lines else [curve(sim, "Line", a, b, owner=0) for a, b in lines_in(rec)])
    return sim.make("GeometryElement", _items=[
        sim.make("Solid", _volume=M.volume(s)) for s in sim.state.elements[g._eid].nested.all(*SOLIDS)])


rule("get", "Solid.Volume", label="reference")(lambda sim, s: s._volume)
rule("get", "Solid.Faces", label="reference")(lambda sim, s: sim.make("FaceArray", _items=s._faces))
rule("get", "Solid.Edges", label="reference")(lambda sim, s: sim.make("EdgeArray", _items=[
    sim.make("Edge", _a=e[0], _b=e[1], _mid=e[2], _ref=e[3] if len(e) > 3 else None) for e in s._edges]))
rule("get", "Edge.Reference", label="assumed")(lambda sim, e: e._ref and sim.make("Reference", _ref=e._ref))
@rule("call", "Edge.GetEndPointReference", label="assumed")
def _(sim, e, i):
    if e._ref is None or e._ref[0] != "fill":
        sim.note("whether the end of a solid's edge can be locked", "It is only tried where Revit refuses the end of the sketch line")
        return None
    sim.note("whether the end of a fill's edge can be locked", "The first fill with an arc or a slanted side shows it")
    _, owner, k, side = e._ref
    return sim.make("Reference", _ref=("end", fill_lines(sim, owner, k, side)[0].id, i))


rule("call", "Edge.AsCurve", label="reference")(
    lambda sim, e: curve(sim, "Line" if e._mid is None else "Arc", e._a, e._b, e._mid, owner=0))
rule("get", "PlanarFace.FaceNormal", label="reference")(lambda sim, f: sim.xyz(f._n))
rule("get", "PlanarFace.Origin", label="reference")(lambda sim, f: sim.xyz(f._o))
rule("call", "ElementId.ToString", label="revit")(lambda sim, i: str(i._id))
rule("get", "CylindricalFace.Origin", label="reference")(lambda sim, f: sim.xyz(f._o))
rule("get", "Face.Reference", label="reference")(lambda sim, f: f._ref and sim.make("Reference", _ref=f._ref))


@rule("call", "Element.get_BoundingBox", label="assumed")
def _(sim, e, view):
    rec = sim.rec(e)
    built(sim, rec)
    if rec.cls not in SOLIDS + CURVES + ("FamilyInstance", "FilledRegion"):
        raise NotKnown("the outer size of a " + rec.cls)
    box = M.box_of(rec)
    return None if box is None else sim.make("BoundingBoxXYZ", _min=box[0], _max=box[1])


rule("get", "BoundingBoxXYZ.Min", label="reference")(lambda sim, b: sim.xyz(b._min))
rule("get", "BoundingBoxXYZ.Max", label="reference")(lambda sim, b: sim.xyz(b._max))


@rule("new", "FamilyElementVisibility", label="reference")
def _(sim, o, kind):
    o._kind = str(kind)


for _n in ("IsShownInCoarse", "IsShownInMedium", "IsShownInFine", "IsShownInTopBottom", "IsShownInFrontBack",
           "IsShownInLeftRight", "IsShownInPlanRCPCut", "IsShownOnlyWhenCut"):
    rule("get", "FamilyElementVisibility." + _n, label="reference")(lambda sim, o, n=_n: o.__dict__.get("_" + n, True))
    rule("set", "FamilyElementVisibility." + _n, label="reference")(lambda sim, o, v, n=_n: setattr(o, "_" + n, v))


@rule("call", "GenericForm.SetVisibility", "SymbolicCurve.SetVisibility", "ModelCurve.SetVisibility",
      "FamilyInstance.SetVisibility", label="reference", edits=True)
def _(sim, e, vis):
    if sim.stays_in_plan and sim.rec(e).cls in SOLIDS:
        sim.fail("InvalidOperationException", "The visibility can't be changed.")
    sim.rec(e).visibility = dict((k, v) for k, v in vis.__dict__.items() if k.startswith("_IsShown"))


rule("get", "SymbolicCurve.IsDrawnInForeground", label="reference")(lambda sim, e: getattr(sim.rec(e), "foreground", False))


@rule("set", "SymbolicCurve.IsDrawnInForeground", label="reference", edits=True)
def _(sim, e, v):
    sim.rec(e).foreground = v


rule("get", "GenericForm.IsSolid", label="reference")(lambda sim, e: getattr(sim.rec(e), "solid", True))


@rule("call", "SymbolicCurve.GetVisibility", "GenericForm.GetVisibility", label="reference")
def _(sim, e):
    return sim.make("FamilyElementVisibility", **(sim.rec(e).visibility or {}))


# ================================================================== categories, subcategories and styles
def category(sim, cid):
    return sim.make("Category", _id=cid)


def cat_rec(sim, c):
    return sim.state.categories[c._id]


rule("get", "FamilySymbol.FamilyName", label="reference")(lambda sim, t: sim.state.elements[sim.rec(t).family].name)
rule("get", "Family.FamilyCategory", label="reference")(lambda sim, f: category(sim, sim.rec(f).category))


@rule("set", "Family.FamilyCategory", label="reference", edits=True)
def _(sim, f, c):
    """the family takes the other category, and its own subcategories stay with the old one."""
    if c is None:
        sim.fail("ArgumentNullException", "A non-optional argument was null.")
    rec = cat_rec(sim, c)
    if rec.builtin not in sim.category_switches:
        sim.fail("ArgumentException", "The category is not appropriate for this family.")
    if sim.category_stays:
        return
    sim.rec(f).category = sim.state.family_category = c._id
    sim.state.kind = rec.name
    if not any(r.parent == c._id and r.name == "Hidden Lines" for r in sim.state.categories.values()):
        add_category(sim.state, "Hidden Lines", c._id)


rule("get", "Settings.Categories", label="reference")(lambda sim, s: sim.make(
    "Categories", _text="Categories", _items=[category(sim, k) for k, r in sorted(sim.state.categories.items()) if r.parent is None]))
rule("get", "Category.Id", label="reference")(lambda sim, c: sim.eid(c._id))
rule("get", "Category.Name", label="revit")(lambda sim, c: cat_rec(sim, c).name)
rule("get", "Category.Parent", label="reference")(lambda sim, c: category(sim, cat_rec(sim, c).parent) if cat_rec(sim, c).parent else None)
rule("get", "Category.SubCategories", label="revit")(lambda sim, c: sim.make(
    "CategoryNameMap", _items=[category(sim, k) for k, r in sorted(sim.state.categories.items()) if r.parent == c._id]))
rule("get", "Category.LineColor", label="reference")(lambda sim, c: sim.make("Color", _v=tuple(cat_rec(sim, c).color)))
rule("set", "Category.LineColor", label="reference", edits=True)(lambda sim, c, v: setattr(cat_rec(sim, c), "color", v._v))
rule("call", "Category.GetLineWeight", label="revit")(lambda sim, c, t: cat_rec(sim, c).pens.get(str(t)))
rule("call", "Category.GetLinePatternId", label="reference")(lambda sim, c, t: sim.eid(cat_rec(sim, c).pattern))


@rule("call", "Categories.get_Item", label="reference")
def _(sim, o, key):
    for k, r in sim.state.categories.items():
        if r.parent is None and key in (r.name, r.builtin) or str(key) == r.builtin:
            return category(sim, k)
    raise NotKnown("the category %s" % key)


@rule("call", "Category.GetCategory", label="reference")
def _(sim, o, doc, key):
    return next((category(sim, k) for k, r in sim.state.categories.items() if str(key).split(".")[-1] == r.builtin), None)


@rule("call", "Categories.NewSubcategory", label="reference", edits=True)
def _(sim, o, parent, name):
    if any(c in name for c in F.NAME_REFUSED) or not name:
        sim.fail("ArgumentException", "The name has a sign that names can't hold.")
    if any(r.parent == parent._id and r.name.lower() == name.lower() for r in sim.state.categories.values()):
        sim.fail("ArgumentException", "The name \"%s\" is already in use." % name)
    cid = add_category(sim.state, name, parent._id)
    style_of(sim, cid, "Projection")                 # its line style is there from the start, so a fill is offered it
    sim.made.append({"step": "subcategories", "what": "Subcategory", "id": cid, "name": name})
    return category(sim, cid)


def add_category(state, name, parent, builtin=None, pens=(1, 1), color=(0, 0, 0), pattern=-3000010, cid=None):
    cid = cid or state.next_id
    state.next_id += 1
    state.categories[cid] = Rec("Category", id=cid, name=name, parent=parent, builtin=builtin, color=tuple(color),
                                pattern=pattern, pens={"Projection": pens[0], "Cut": pens[1]})
    return cid


@rule("call", "Category.SetLineWeight", label="reference", edits=True)
def _(sim, c, pen, kind):
    if not 1 <= pen <= 16:
        sim.fail("ArgumentOutOfRangeException", "The line weight must be from 1 to 16.")
    cat_rec(sim, c).pens[str(kind)] = pen


@rule("call", "Category.SetLinePatternId", label="reference", edits=True)
def _(sim, c, pid, kind):
    if pid._id != -3000010 and getattr(sim.state.elements.get(pid._id), "cls", "") != "LinePatternElement":
        sim.fail("ArgumentOutOfRangeException", "That is not a line pattern.")
    cat_rec(sim, c).pattern = pid._id


@rule("call", "Category.GetGraphicsStyle", label="reference")
def _(sim, c, kind):
    return style_of(sim, c._id, str(kind))


def style_of(sim, cid, kind):
    for r in sim.state.all("GraphicsStyle"):
        if r.category == cid and r.kind == kind:
            return sim.proxy(r)
    rec = sim.state.add(Rec("GraphicsStyle", name=sim.state.categories[cid].name, category=cid, kind=kind))
    return sim.proxy(rec)


rule("get", "GraphicsStyle.GraphicsStyleCategory", label="reference")(lambda sim, g: category(sim, sim.rec(g).category))
rule("get", "GraphicsStyle.GraphicsStyleType", label="reference")(lambda sim, g: sim.value("GraphicsStyleType", sim.rec(g).kind))


@rule("set", "SymbolicCurve.Subcategory", "ModelCurve.Subcategory", label="reference", edits=True)
def _(sim, e, style):
    rec, cid = sim.rec(e), sim.rec(style).category
    if sim.state.categories[cid].parent != sim.state.family_category:
        sim.fail("ArgumentException", "The line style does not belong to the family's category.")
    rec.style, rec.settings["FAMILY_ELEM_SUBCATEGORY"] = style._id, cid


@rule("get", "SymbolicCurve.Subcategory", "ModelCurve.Subcategory", label="reference")
def _(sim, e):
    cid = sim.rec(e).settings.get("FAMILY_ELEM_SUBCATEGORY", -1)
    return None if cid == -1 else style_of(sim, cid, "Projection")


@rule("set", "GenericForm.Subcategory", label="reference", edits=True)
def _(sim, e, c):
    rec = sim.rec(e)
    if c is None:
        sim.fail("ArgumentNullException", "There is no subcategory to put the part on.")
    if c._sim_type != "Category" or cat_rec(sim, c).parent != sim.state.family_category:
        sim.fail("ArgumentException", "The subcategory does not belong to the family's category.")
    rec.settings["FAMILY_ELEM_SUBCATEGORY"] = c._id


@rule("get", "GenericForm.Subcategory", label="reference")
def _(sim, e):
    cid = sim.rec(e).settings.get("FAMILY_ELEM_SUBCATEGORY", -1)
    return category(sim, cid) if cid != -1 else None


rule("call", "LinePatternElement.GetSolidPatternId", label="reference")(lambda sim, o: sim.eid(-3000010))


@rule("call", "LinePatternElement.GetLinePatternElementByName", "FillPatternElement.GetFillPatternElementByName", label="reference")
def _(sim, o, doc, *name):
    cls = sim.now[-1].split(".")[0]
    return sim.proxy(next((r for r in sim.state.all(cls) if r.name == name[-1]), None))


rule("call", "FillPatternElement.GetFillPattern", label="reference")(lambda sim, f: sim.make("FillPattern", _eid=f._id))
rule("get", "FillPattern.IsSolidFill", label="reference")(lambda sim, f: sim.state.elements[f._eid].solid)
rule("get", "FillPattern.Name", label="reference")(lambda sim, f: sim.state.elements[f._eid].name)
rule("get", "FillPattern.Target", label="reference")(lambda sim, f: sim.value("FillPatternTarget", sim.state.elements[f._eid].target))


@rule("new", "FillGrid", label="reference")
def _(sim, o, angle, offset):
    o._angle, o._offset, o._origin = angle, offset, (0.0, 0.0)


rule("new", "UV", label="reference")(lambda sim, o, u, v: setattr(o, "_v", (u, v)))
rule("set", "FillGrid.Origin", label="reference")(lambda sim, g, uv: setattr(g, "_origin", uv._v))


rule("get", "FillGrid.Angle", label="revit")(lambda sim, g: g._angle)
rule("get", "FillGrid.Offset", label="reference")(lambda sim, g: g._offset)


@rule("call", "FillPattern.GetFillGrids", label="reference")
def _(sim, p):
    out = []
    for angle, offset, origin in sim.state.elements[p._eid].grids:
        out.append(sim.make("FillGrid", _angle=angle * sim.grid_turn, _offset=offset, _origin=origin))
    return out


rule("get", "FilledRegionType.IsMasking", label="reference")(lambda sim, t: sim.rec(t).masking)
rule("set", "FilledRegionType.IsMasking", label="reference", edits=True)(lambda sim, t, on: setattr(sim.rec(t), "masking", on))


rule("call", "FilledRegionType.IsValidMasking", label="reference")(lambda sim, t, on: bool(on))


@rule("new", "FillPattern", label="reference")
def _(sim, o, name, target, how):
    o._made = {"name": name, "target": str(target), "solid": False, "grids": []}


@rule("call", "FillPattern.SetFillGrids", label="reference")
def _(sim, p, grids):
    p._made["grids"] = [(g._angle, g._offset, g._origin) for g in grids]


@rule("call", "FillPatternElement.Create", label="reference", edits=True)
def _(sim, o, doc, p):
    if any(r.name == p._made["name"] for r in sim.state.all("FillPatternElement")):
        sim.fail("ArgumentException", "The name of the fillPattern already exists.")
    if not p._made["grids"] or min(g[1] for g in p._made["grids"]) <= 0:
        sim.fail("ArgumentException", "The fillPattern contains FillGrids with a zero Offset.")
    sim.note("how a hatch made by a script looks", "Look at the first fill in Revit")
    return sim.create(Rec("FillPatternElement", **p._made))


@rule("call", "ElementType.Duplicate", label="reference", edits=True)
def _(sim, t, name):
    rec = sim.rec(t)
    if any(r.name == name for r in sim.state.all(rec.cls)):
        sim.fail("ArgumentException", "The name is already in use for this element type.")
    new = Rec(rec.cls, **dict((k, v) for k, v in rec.__dict__.items() if k not in ("cls", "id")))
    new.name = name
    return sim.create(new, name)


for _n in ("ForegroundPatternId", "BackgroundPatternId", "ForegroundPatternColor", "BackgroundPatternColor", "LineWeight"):
    rule("get", "FilledRegionType." + _n, label="reference")(lambda sim, t, n=_n: getattr(sim.rec(t), n, None))

    @rule("set", "FilledRegionType." + _n, label="reference", edits=True)
    def _(sim, t, v, n=_n):
        solid = hasattr(v, "_id") and getattr(sim.state.elements.get(v._id), "solid", False)
        if solid and not sim.rec(t).masking:
            sim.fail("ArgumentException", "In a family the pattern can't be a solid fill if IsMasking is false.")
        setattr(sim.rec(t), n, v._id if hasattr(v, "_id") else tuple(v._v) if hasattr(v, "_v") else v)


# ================================================================== family types and parameters
def family_param(sim, p):
    if p is None:
        sim.fail("ArgumentNullException", "The family parameter is missing.")
    q = sim.state.params.get(p._id)
    if q is None:
        sim.fail("InvalidObjectException", "The referenced object is not valid, possibly because it has been deleted "
                 "from the database, or its creation was undone.")
    return q


def no_type(sim):
    if sim.state.current is None:
        sim.fail("InvalidOperationException", "There is no current type.")         # seen with a Detail Item template


@rule("get", "FamilyManager.CurrentType", label="revit")
def _(sim, fm):
    return None if sim.state.current is None else sim.make("FamilyType", _id=sim.state.current)


@rule("set", "FamilyManager.CurrentType", label="reference", edits=True)
def _(sim, fm, t):
    if t is None or t._id not in sim.state.values:
        sim.fail("InvalidOperationException", "The family type is not valid.")
    sim.state.current = t._id
    sim.state.stale = True


rule("get", "FamilyManager.Types", label="reference")(
    lambda sim, fm: sim.make("FamilyTypeSet", _items=[sim.make("FamilyType", _id=t.id) for t in sim.state.types]))
rule("get", "FamilyManager.Parameters", label="reference")(
    lambda sim, fm: sim.make("FamilyParameterSet", _items=[sim.make("FamilyParameter", _id=i) for i in sim.state.param_order]))
rule("call", "FamilyManager.GetParameters", label="reference")(
    lambda sim, fm: [sim.make("FamilyParameter", _id=i) for i in sim.state.param_order])


@rule("call", "FamilyManager.NewType", label="revit", edits=True)
def _(sim, fm, name):
    s = sim.state
    if any(t.name == name for t in s.types):
        sim.fail("ArgumentException", "A type with this name exists already.")
    t = Rec("FamilyType", id=s.next_id, name=name)
    s.next_id += 1
    s.types.append(t)
    start = dict((i, {"text": "", "material": -1, "family type": -1, "integer": 0, "yesno": 1}.get(s.params[i].kind, 0.0)) for i in s.param_order)
    s.values[t.id] = dict(s.values[s.current]) if s.current is not None else start
    s.current = t.id
    sim.made.append({"step": "family type", "what": "Type", "id": t.id, "name": name})
    return sim.make("FamilyType", _id=t.id)


rule("get", "FamilyType.Name", label="reference")(lambda sim, t: next(x.name for x in sim.state.types if x.id == t._id))


@rule("call", "FamilyManager.RenameCurrentType", label="reference", edits=True)
def _(sim, fm, name):
    no_type(sim)
    next(t for t in sim.state.types if t.id == sim.state.current).name = name


@rule("call", "FamilyManager.get_Parameter", label="revit")
def _(sim, fm, key):
    if getattr(key, "_sim_type", "") == "BuiltInParameter":
        hit = next((p for p in sim.state.params.values() if p.builtin == str(key)), None)
        if hit is None:
            raise NotKnown("whether the family has the built-in parameter %s" % key)
    elif isinstance(key, (str, type(u""))):
        hit = sim.state.param_named(key)
    elif isinstance(key, Guid):
        hit = next((p for p in sim.state.params.values() if p.guid == key), None)
    else:
        raise NotKnown("get_Parameter with a definition")
    return hit and sim.make("FamilyParameter", _id=hit.id)


def add_param(state, name, kind, group, instance, builtin=None, spec="", guid=None):
    p = Rec("FamilyParameter", id=state.next_id, name=name, kind=kind, group=group, instance=instance, formula=None,
            builtin=builtin, spec=spec, description="", guid=guid)
    state.next_id += 1
    state.params[p.id] = p
    state.param_order.append(p.id)
    state.unset.add(p.id)
    for row in state.values.values():
        row[p.id] = {"text": "", "material": -1, "family type": -1, "integer": 0, "yesno": 1}.get(kind, 0.0)
    return p


@rule("call", "FamilyManager.AddParameter", label="revit", edits=True)
def _(sim, fm, name, group, spec, *instance):
    if getattr(name, "_sim_type", "") == "ExternalDefinition":
        return shared_param(sim, name, group, spec)
    if spec._sim_type == "Category":                 # a family type parameter: its value is a loaded type of that category
        if not sim.state.all("FamilySymbol"):
            sim.fail("InvalidOperationException", "No family of this category is loaded.")
    elif not instance or spec._sim_type != "ForgeTypeId":
        raise NotKnown("adding a parameter this way")
    if any(c in name for c in F.NAME_REFUSED):
        sim.fail("ArgumentException", "The name cannot contain these prohibited chars-\"\\ : { } [ ] | ; < > ? ` ~\".")
    if sim.state.param_named(name) is not None:
        sim.fail("ArgumentException", "A parameter with this name exists already.")
    text = "family type" if spec._sim_type == "Category" else spec._text
    p = add_param(sim.state, name, KINDS.get(text, text), group._text, instance[0], spec=text)
    sim.made.append({"step": "parameters", "what": "Parameter", "id": p.id, "name": name})
    return sim.make("FamilyParameter", _id=p.id)


def shared_param(sim, d, group, instance):
    sim.note("whether Revit takes a shared parameter made from a file that is only there for a moment",
             "The first build with shared parameters shows it")
    if d._from() is None:                            # seen in Revit on 2026-12-29, there only when .NET had cleared the file away. Here at once
        sim.fail("InvalidObjectException", "The referenced object is not valid, possibly because it has been deleted from the database, or its creation was undone.")
    if sim.shared_file != d._file:
        raise NotKnown("adding a shared parameter after Revit was pointed at another file")
    if sim.state.param_named(d._name) is not None or [p for p in sim.state.params.values() if p.guid == d._guid]:
        sim.fail("InvalidOperationException", "The parameter is in the family already.")
    p = add_param(sim.state, d._name, KINDS.get(d._kind._text, d._kind._text), group._text, instance, spec=d._kind._text,
                  guid=d._guid)
    p.description = d._about
    sim.made.append({"step": "parameters", "what": "Parameter", "id": p.id, "name": d._name})
    return sim.make("FamilyParameter", _id=p.id)


rule("get", "FamilyParameter.IsShared", label="reference")(lambda sim, p: family_param(sim, p).guid is not None)


@rule("get", "FamilyParameter.GUID", label="reference")
def _(sim, p):
    if family_param(sim, p).guid is None:
        sim.fail("InvalidOperationException", "The parameter is not shared.")
    return family_param(sim, p).guid


@rule("call", "FamilyManager.Set", label="revit", edits=True)
def _(sim, fm, p, v):
    q = family_param(sim, p)
    no_type(sim)
    if q.formula:
        sim.fail("InvalidOperationException", "The parameter has a formula, so it can't be set.")
    want = STORAGE.get(q.kind, "Double")
    if hasattr(v, "_id"):
        given, v = "ElementId", v._id
    else:
        given = "String" if isinstance(v, (str, type(u""))) else "Double" if isinstance(v, float) else "Integer"
    if given != want:
        if (given, want) == ("Integer", "Double"):
            raise NotKnown("a whole number set on the size '%s'" % q.name, "Write it as a decimal, such as 3.0")
        sim.fail("ArgumentException", "The value is the wrong kind for this parameter.")
    if q.kind == "yesno" and v not in (0, 1):
        sim.fail("ArgumentOutOfRangeException", "The value is out of range.")
    now = sim.state.values[sim.state.current]
    was = now.get(q.id)
    now[q.id] = v
    sim.state.unset.discard(q.id)
    sim.state.stale = True
    recalculate(sim)
    if sim.each_set and was is not None:
        try:
            M.regenerate(copy.deepcopy(sim.state), sim.note)
        except M.SizeError as ex:
            now[q.id] = was
            recalculate(sim)
            sim.fail("InvalidOperationException", str(ex), "a size that breaks")


def recalculate(sim):
    try:
        sim.state.work_formulas(sim.note)
    except F.FormulaError as ex:
        sim.fail("InvalidOperationException", str(ex), "a formula")


@rule("call", "FamilyManager.SetFormula", label="revit", edits=True)
def _(sim, fm, p, text):
    q, s = family_param(sim, p), sim.state
    before = q.formula
    no_type(sim)
    q.claims = None
    if text is None:
        q.formula = None
        return
    q.formula = text
    try:
        s.work_formulas(sim.note)
    except F.FormulaError as ex:
        q.formula = before
        recalculate(sim)
        sim.fail("InvalidOperationException", str(ex), "a formula", "%s = %s: %s" % (q.name, text, ex.why))
    how = sim.drops and sim.drops(q.name)
    if how:                                          # only in a test: the answer stays, the formula doesn't
        q.formula, q.claims = None, text if how == "keeps its text" else None
    s.stale = True


@rule("call", "FamilyManager.SetDescription", label="revit", edits=True)
def _(sim, fm, p, text):
    family_param(sim, p).description = text


@rule("call", "FamilyManager.RemoveParameter", label="reference", edits=True)
def _(sim, fm, p):
    q, s = family_param(sim, p), sim.state
    if q.builtin:
        sim.fail("ArgumentException", "The parameter is a built-in parameter.")
    if [d for d in s.all("Dimension") if d.label == q.id] or q.id in s.assoc.values():
        sim.note("what Revit does when a parameter that something uses is removed", "Take it off what uses it first")
        sim.fail("InvalidOperationException", "The family parameter deletion failed.")
    del s.params[q.id]
    s.param_order.remove(q.id)


@rule("call", "FamilyManager.IsParameterLockable", label="reference")
def _(sim, fm, p):
    return False                                     # only Conceptual Mass and Curtain Panel families


@rule("call", "FamilyManager.SetParameterLocked", label="reference", edits=True)
def _(sim, fm, p, v):
    sim.fail("InvalidOperationException", "The parameter can't be locked in this kind of family.")


rule("get", "FamilyParameter.Definition", label="revit")(
    lambda sim, p: sim.make("InternalDefinition", _name=family_param(sim, p).name, _pid=p._id))
rule("get", "FamilyParameter.Id", label="reference")(lambda sim, p: sim.eid(p._id))
rule("get", "FamilyParameter.IsInstance", label="reference")(lambda sim, p: family_param(sim, p).instance)
rule("get", "FamilyParameter.Formula", label="reference")(
    lambda sim, p: family_param(sim, p).formula or getattr(family_param(sim, p), "claims", None) or sim.no_formula)


@rule("get", "FamilyParameter.IsDeterminedByFormula", label="revit")
def _(sim, p):
    """Seen in Revit 2025: False for "Plate Height / 2", though it keeps the formula and works it out. True for sums of
    two sizes and for every yes/no answer, also one that reads a single size. So the ones it says False for are likely
    those it can solve backwards, and those reading one size are taken as such."""
    q = family_param(sim, p)
    if not q.formula:
        return False
    if q.kind == "yesno" or len(set(F.reads(sim.state.trees()[q.name]))) != 1:
        return True
    sim.note("which formulas Revit doesn't call 'determined by formula'", "Each build's report shows it, formula by formula")
    return False


rule("get", "FamilyParameter.CanAssignFormula", "FamilyParameter.UserModifiable", label="assumed")(lambda sim, p: True)
rule("get", "FamilyParameter.IsReadOnly", label="assumed")(lambda sim, p: bool(family_param(sim, p).formula))
rule("get", "FamilyParameter.StorageType", label="reference")(
    lambda sim, p: sim.value("StorageType", STORAGE.get(family_param(sim, p).kind, "Double")))
rule("get", "Definition.Name", label="revit")(lambda sim, d: d._name)
rule("call", "Definition.GetGroupTypeId", label="revit")(
    lambda sim, d: sim.make("ForgeTypeId", _text=sim.state.params[d._pid].group))
rule("call", "Definition.GetDataType", label="reference")(
    lambda sim, d: sim.make("ForgeTypeId", _text=sim.state.params[d._pid].spec))


def type_reads(want):
    def read(sim, t, p):
        q = family_param(sim, p)
        if STORAGE.get(q.kind, "Double") != want:
            return None
        if q.id in sim.state.empty:                  # seen in Revit on 2026-12-29: a door's own Thickness, never filled in
            return None
        return sim.state.value(q.id, t._id)
    return read


rule("call", "FamilyType.AsDouble", label="revit")(type_reads("Double"))
rule("call", "FamilyType.AsInteger", label="revit")(type_reads("Integer"))
rule("call", "FamilyType.AsString", label="revit")(type_reads("String"))
rule("call", "FamilyType.AsElementId", label="reference")(lambda sim, t, p: sim.eid(type_reads("ElementId")(sim, t, p)))
rule("call", "FamilyType.HasValue", label="reference")(lambda sim, t, p: p._id not in sim.state.unset)
rule("call", "FormulaManager.GetFunctions", label="revit")(lambda sim, o: list(F.REVIT_FUNCTIONS))
rule("call", "FormulaManager.GetOperators", label="revit")(lambda sim, o: list(F.REVIT_OPERATORS))
rule("call", "NamingUtils.IsValidName", label="revit")(lambda sim, o, s: not any(c in s for c in F.NAME_REFUSED))


@rule("call", "LabelUtils.GetLabelForGroup", label="revit")
def _(sim, o, g):
    if g._text not in GROUPS:
        raise NotKnown("the Properties name of " + g._text)
    return GROUPS[g._text]


# ------------------------------------------------------------------ links
LINKABLE = {"IS_VISIBLE_PARAM": "yesno", "MATERIAL_ID_PARAM": "material", "EXTRUSION_START_PARAM": "length",
            "EXTRUSION_END_PARAM": "length"}


@rule("call", "FamilyManager.CanElementParameterBeAssociated", label="revit")
def _(sim, fm, p):
    if p._key[0] == "nested":
        rec = sim.state.elements[p._eid]
        return rec.cls == "FamilyInstance" and not rec.nested.params[p._key[1]].formula
    return p._key[1] in LINKABLE


@rule("call", "FamilyManager.AssociateElementParameterToFamilyParameter", label="revit", edits=True)
def _(sim, fm, p, f):
    if p is None:
        sim.fail("ArgumentNullException", "The setting to link doesn't exist on this part.")
    if p._key[1] in ("ELEM_TYPE_PARAM", "ELEM_FAMILY_AND_TYPE_PARAM"):      # Revit's own words, 2026-12-26: a person ties it with Label
        sim.fail("ArgumentException", "This parameter cannot be associated.")
    if f is None:
        sim.state.assoc.pop((p._eid, p._key), None)
        return
    q = family_param(sim, f)
    rec, kind, now = setting(sim, p)
    if p._key[0] == "nested":
        inner = rec.nested.params[p._key[1]]
        fits = inner.kind == q.kind
        if inner.formula:
            sim.fail("ArgumentException", "The two parameters are different kinds, or one has a formula, so they can't be linked.")
    else:
        wants = LINKABLE.get(p._key[1])
        if wants is None:
            raise NotKnown("linking the setting %s to a family parameter" % p._key[1])
        fits = wants == q.kind
    if not fits:
        sim.fail("ArgumentException", "The two parameters are different kinds, or one has a formula, so they can't be linked.")
    if q.name in sim.loose_links:                    # no error, and no link either
        return
    sim.state.assoc[(p._eid, p._key)] = q.id
    sim.state.stale = True


@rule("call", "FamilyManager.GetAssociatedFamilyParameter", label="reference")
def _(sim, fm, p):
    if p._key == ("setting", "ELEM_TYPE_PARAM"):     # Revit gave nothing for three parts that a person had tied (2026-12-26)
        return None
    pid = sim.state.assoc.get((p._eid, p._key))
    return pid and sim.make("FamilyParameter", _id=pid)


@rule("call", "Material.Create", label="reference", edits=True)
def _(sim, o, doc, name):
    if any(m.name == name for m in sim.state.all("Material")):
        sim.fail("ArgumentException", "The given value for name is already in use as a material element name.")
    return sim.eid(sim.state.add(Rec("Material", name=name)).id)


# ================================================================== nested parts and arrays
rule("get", "FamilySymbol.Family", label="reference")(lambda sim, s: sim.proxy(sim.state.elements[sim.rec(s).family]))
rule("get", "FamilyInstance.Symbol", label="reference")(lambda sim, i: sim.proxy(sim.state.elements[sim.rec(i).type]))


@rule("set", "FamilyInstance.Symbol", label="reference", edits=True)
def _(sim, i, symbol):
    M.exchange(sim.state, sim.rec(i), sim.rec(symbol))
    sim.state.stale = True


rule("get", "FamilySymbol.IsActive", label="reference")(lambda sim, s: sim.rec(s).active)
rule("call", "FamilySymbol.Activate", label="reference", edits=True)(lambda sim, s: setattr(sim.rec(s), "active", True))
rule("get", "Family.FamilyPlacementType", label="reference")(
    lambda sim, f: placement_type(sim, sim.rec(f)))


def placement_type(sim, fam):
    """in a 3D family a detail item is WorkPlaneBased. Read in Revit on 2026-12-26."""
    if not fam.nested.flat or sim.state.flat:
        return sim.value("FamilyPlacementType", "ViewBased" if fam.nested.flat else "OneLevelBased")
    return sim.value("FamilyPlacementType", "ViewBased" if "view" in sim.flat_ways else "WorkPlaneBased")


rule("call", "Family.GetFamilySymbolIds", label="reference")(
    lambda sim, f: [sim.eid(s.id) for s in sim.state.all("FamilySymbol") if s.family == f._id])


@rule("call", "ItemFactoryBase.NewFamilyInstance", label="revit", edits=True)
def _(sim, o, point, symbol, where, *more):
    if (sim.flat_in_flat or not sim.state.flat) and sim.rec(symbol if point._sim_type == "XYZ" else more[0]).cls == "FamilySymbol" and sim.state.elements[
            sim.rec(symbol if point._sim_type == "XYZ" else more[0]).family].nested.flat:
        return flat_in_3d(sim, point, symbol, where, *more)
    if len(more) == 1 and where._sim_type == "Level":        # the same, with the level named
        where, more = more[0], ()
    if more or point._sim_type != "XYZ" or where._sim_type not in ("StructuralType",) and not sim.calls.is_a(
            where._sim_type, "View"):
        raise NotKnown("placing a nested part this way", "Place it at a point")
    s = sim.rec(symbol)
    if not s.active:
        sim.fail("ArgumentException", "The symbol is not active.")
    fam = sim.state.elements[s.family]
    if sim.calls.is_a(where._sim_type, "View") != bool(fam.nested.flat):
        sim.fail("ArgumentException", "A 3D family can't be placed in a view." if not fam.nested.flat else
                 "The symbol can only be placed in a view.")
    if fam.nested.flat:
        sim.note("whether a nested 2D part gives its two centre planes and takes locks and links as a 3D one does",
                 "The first 2D family with a nested part shows it")
    inner = fam.nested.copy()
    inner.current = s.type_id
    rec = Rec("FamilyInstance", name=s.name, point=list(point._v), type=s.id, nested=inner, settings={}, visibility=None)
    if fam.nested.flat and "view" in sim.mirrored_ways:
        rec.frame = MIRRORED
    return sim.create(rec, fam.name)


MIRRORED = ((0, -1), (1, 1), (2, -1))                 # left and right swapped, as seen from above
QUARTER = ((1, 1), (0, -1), (2, 1))                  # turned once with the space bar


def flat_in_3d(sim, first, *more):
    """a 2D part in a 3D family, as Revit did it on 2026-12-26, with its own words for the refusals. sim.flat_ways = the ways it takes."""
    if first._sim_type == "Reference":               # (reference, point, direction, symbol)
        point, right, symbol = more
        way, n = "face", sim.state.elements[first._ref[1]]
        way, n = "own face" if n.cls == "SketchPlane" else "face", [0, 0, 1] if n.cls == "Level" else n.n
    else:
        point, symbol, where, right = first, more[0], more[1], None
        if where._sim_type == "XYZ":
            right, where = where, more[2]
        way = {"SketchPlane": "direction" if right else "sketch", "Level": "level", "StructuralType": "point"}.get(where._sim_type, "view")
        n = sim.rec(where).n if way in ("view", "sketch", "direction") else [0, 0, 1]
        if way == "sketch" and sim.rec(where).on is not None:
            way = "datum"
        if way in ("sketch", "direction") and right is None:
            right = sim.xyz(sim.rec(where).x)
    s = sim.rec(symbol)
    if not s.active:
        sim.fail("ArgumentException", "The symbol is not active.")
    if way not in sim.flat_ways:
        sim.fail("ArgumentException", {
            "view": "Family cannot be placed as hosted on an input face reference, because its FamilyPlacementType is not ViewBased.",
            "own face": "Failed to create family instance on face.",
            "face": "Family cannot be placed as hosted on an input face reference, because its FamilyPlacementType is not WorkPlaneBased."}.get(
                way, "The family symbol can't be placed this way."))
    fam = sim.state.elements[s.family]
    inner = fam.nested.copy()
    inner.current = s.type_id
    rec = Rec("FamilyInstance", name=s.name, point=list(point._v), type=s.id, nested=inner, settings={"FOREGROUND": 1}, visibility=None)
    if sim.state.flat and way in sim.mirrored_ways:
        rec.frame = MIRRORED
        return sim.create(rec, fam.name)
    if way in ("level", "point"):                    # it lies on the floor, whatever view it was meant for
        return sim.create(rec, fam.name)
    if sim.own_depth is not None:                    # it goes in the plane of the view, whatever the point says
        rec.point[M.main_axis(n)] = sim.own_depth / 304.8
    x = list(right._v) if right is not None else M.cross(up_in(n), n)
    y = M.cross(n, x)
    if sim.turned_2d:                                # Revit starts it a quarter turn off
        x, y = y, [-v for v in x]
    rec.frame = tuple(along(v) for v in (x, y, n))
    if way in ("datum", "face") and not sim.stays_put:
        on = sim.rec(where).on if way == "datum" else first._ref[1]
        if sim.state.elements[on].cls == "ReferencePlane":
            sim.note("whether a 2D part placed on a reference plane moves with it", "The elevation lines tool moves the door in its tests, and says so if they stay behind")
            rec.on = on
    return sim.create(rec, fam.name)


def along(v):
    axis = M.main_axis(v)
    if axis is None:
        raise NotKnown("a 2D part that doesn't run along X, Y or Z")
    return axis, 1 if v[axis] > 0 else -1


@rule("call", "ElementTransformUtils.RotateElement", label="reference", edits=True)
def _(sim, o, doc, eid, axis, angle):
    rec = sim.state.elements.get(eid._id)
    if rec is None or rec.cls != "FamilyInstance":
        raise NotKnown("turning this")
    a = M.unit(M.sub(axis._b, axis._a))
    if max(abs(p - q) for p, q in zip(axis._a, rec.point)) > 1e-9:
        raise NotKnown("turning a part about another point than its own")
    turned = []
    for k, sign in getattr(rec, "frame", ((0, 1), (1, 1), (2, 1))):
        v = [float(sign) if i == k else 0.0 for i in range(3)]
        c, s, d = math.cos(angle), math.sin(angle), M.dot(a, v) * (1 - math.cos(angle))
        turned.append(along([v[i] * c + M.cross(a, v)[i] * s + a[i] * d for i in range(3)]))
    rec.frame = tuple(turned)
    sim.state.stale = True


def turned_over(rec):
    """left and right swapped, about the part's own point."""
    rec.frame = tuple((k, -sign if k == 0 else sign) for k, sign in getattr(rec, "frame", ((0, 1), (1, 1), (2, 1))))
    rec.over = not getattr(rec, "over", False)


@rule("call", "ElementTransformUtils.MirrorElements", label="reference", edits=True)
def _(sim, o, doc, ids, plane, copies):
    if sim.no_mirror:
        sim.fail("InvalidOperationException", "The element can't be mirrored.")
    if copies or M.main_axis(plane._n) != 0:
        raise NotKnown("mirroring as a copy, or up and down")
    sim.note("whether Revit mirrors a detail item in a 3D family, and what its locks do then", "The first swing in a right-hand leaf shows it")
    for i in list(ids):
        rec = sim.state.elements[i._id]
        if rec.cls != "FamilyInstance" or abs(plane._o[0] - rec.point[0]) > 1e-9:
            raise NotKnown("mirroring this, or about another point than its own")
        turned_over(rec)
    sim.state.stale = True
    return list(ids)


rule("get", "FamilyInstance.Mirrored", "FamilyInstance.FacingFlipped", label="assumed")(lambda sim, i: getattr(sim.rec(i), "over", False))
rule("get", "FamilyInstance.HandFlipped", label="assumed")(lambda sim, i: False)
for _n, _k in (("HandOrientation", 0), ("FacingOrientation", 1)):
    rule("get", "FamilyInstance." + _n, label="assumed")(lambda sim, i, k=_k: sim.xyz([sign if a == axis else 0.0 for axis, sign in [
        getattr(sim.rec(i), "frame", ((0, 1), (1, 1), (2, 1)))[k]] for a in range(3)]))
rule("get", "Element.OwnerViewId", label="reference")(
    lambda sim, i: sim.eid(sim.state.all("ViewPlan")[0].id if sim.rec(i).nested.flat and sim.state.all("ViewPlan") else -1))
rule("get", "FamilyParameter.IsReporting", label="reference")(lambda sim, p: False)      # no part here has one
rule("get", "FamilyInstance.SuperComponent", label="reference")(lambda sim, i: None)       # no part here is shared
rule("get", "FamilyInstance.CanFlipHand", label="reference")(lambda sim, i: sim.can_flip)


@rule("call", "FamilyInstance.flipHand", label="reference", edits=True)
def _(sim, i):
    if not sim.can_flip:
        sim.fail("InvalidOperationException", "The hand can't be flipped.")
    turned_over(sim.rec(i))
    sim.state.stale = True
    return True


@rule("get", "FamilyInstance.Host", label="reference")
def _(sim, i):
    return None


def place_by_hand(state, family, points, lock=True, type_name=None, levels=None, frame=None):
    """what a person does with Annotate > Detail Component and Align in the view from the left. points = [(point in mm, the names of the two planes)].
    lock = with both padlocks closed. levels = the number behind its Visibility Settings."""
    fam = [f for f in state.all("Family") if f.name == family][0]
    s = [s for s in state.all("FamilySymbol") if s.family == fam.id and type_name in (None, s.name)][0]
    planes = dict((p.name, p) for p in state.all("ReferencePlane"))
    for point, (across, up) in points:
        inner = fam.nested.copy()
        inner.current = s.type_id
        rec = Rec("FamilyInstance", name=s.name, point=[v / 304.8 for v in point], type=s.id, nested=inner, settings={"FOREGROUND": 1}, visibility=None)
        if levels is not None:
            rec.settings["GEOM_VISIBILITY_PARAM"] = levels
        if not state.flat:
            rec.frame = ((1, -1), (2, 1), (0, -1))
        elif frame:
            rec.frame = frame
        state.add(rec).fresh = False
        for kind, name in ((1, across), (4, up)):
            axis = planes[name].axis
            rec.point[axis] = planes[name].pos
            if lock:
                state.add(Rec("Dimension", sub="align", axis=axis, refs=[("plane", planes[name].id), ("inst", rec.id, kind)], label=None, eq=False, locked=True)).fresh = False
    state.stale = True


@rule("call", "FamilyInstance.GetReferences", label="revit")
def _(sim, i, kind):
    rec = sim.rec(i)
    if getattr(rec, "fresh", False):
        raise NotKnown("reading a nested part's references before Regenerate", "Call doc.Regenerate() first")
    k = kind._value
    if k > 8:
        raise NotKnown("a nested part's strong, weak or other references", "Lock to its centre planes")
    return [sim.make("Reference", _ref=("inst", rec.id, k)) for p in rec.nested.all("ReferencePlane") if p.is_ref == k]


rule("get", "FamilyInstance.Location", "Element.Location", label="reference")(
    lambda sim, i: sim.make("LocationPoint", _eid=sim.rec(i).id) if sim.rec(i).cls == "FamilyInstance" else
    not_known_location(sim.rec(i)))


def not_known_location(rec):
    raise NotKnown("the location of a " + rec.cls)


@rule("call", "ElementTransformUtils.MoveElement", label="reference", edits=True)
def _(sim, o, doc, eid, by):
    rec = sim.state.elements.get(eid._id)
    if rec is None:
        sim.fail("ArgumentException", "The part to move does not exist.")
    if rec.cls == "ReferencePlane" and rec.axis is not None:
        if any(d.sub != "align" and any(r[1] == rec.id for r in d.refs) for d in sim.state.all("Dimension")):
            held = [d for d in sim.state.all("Dimension") if d.sub != "align" and any(r[1] == rec.id for r in d.refs)]
            if len(held) != 1 or held[0].label is None or held[0].refs[1][1] != rec.id or len(held[0].refs) != 2:
                raise NotKnown("moving a plane that a dimension holds", "Change the dimension's parameter")
            sim.note("what a script's move does to a plane that a labelled dimension holds", "The build asks Revit itself, see poche_family_settle.dragged")
            q = sim.state.params[held[0].label]
            if held[0].locked:
                return                               # what we hope for
            sim.state.values[sim.state.current][q.id] += by._v[rec.axis]
            sim.state.stale = True
            return
        rec.bubble, rec.free = [[p[i] + by._v[i] for i in range(3)] for p in (rec.bubble, rec.free)]
        rec.pos = rec.bubble[rec.axis]
        sim.state.stale = True
        return
    if rec.cls != "FamilyInstance":
        raise NotKnown("moving a " + rec.cls)
    if any(d.sub == "align" and d.locked and any(r[1] == rec.id for r in d.refs) for d in sim.state.all("Dimension")):
        raise NotKnown("moving a part that is already locked", "Move it first, then lock it")
    if sim.own_depth is not None and hasattr(rec, "frame") and by._v[rec.frame[2][0]]:
        sim.fail("InvalidOperationException", "The element can't leave its view.")
    rec.point = [rec.point[i] + by._v[i] for i in range(3)]
    sim.state.stale = True


rule("get", "LocationPoint.Point", label="reference")(lambda sim, l: sim.xyz(sim.state.elements[l._eid].point))


@rule("call", "LinearArray.Create", label="seen", edits=True)
def _(sim, o, doc, view, what, count, move, anchor):
    ids = [what._id] if hasattr(what, "_id") else [i._id for i in what]
    if len(ids) != 1:
        raise NotKnown("an array of several parts at once", "Rule Y7: nest them in one family and array that")
    rec = sim.state.elements.get(ids[0])
    if rec is None:
        sim.fail("ArgumentException", "The part to array no longer exists.")
    if not 0 <= count <= 200:
        sim.fail("ArgumentException", "An array in a family holds 200 at most.", "a size that breaks")
    if count < 2:
        raise NotKnown("an array of %d" % count, "The rules keep every count at 2 or more")
    M.place(rec)
    vector = list(move._v) if str(anchor) == "Last" else [c * (count - 1) for c in move._v]
    if M.length(vector) < M.SHORT:
        sim.fail("ArgumentException", "The array has no length.", "a size that breaks")
    s = sim.state
    sim.note("that the original part is replaced when it is arrayed, and that its lock moves to the first member",
             "Rule Y3 says to fetch it again. The first array build shows whether the first lock holds")
    arr = Rec("LinearArray", name="", label=None, count=count, vector=vector, members=[], groups={})
    first = s.elements[M.copy_member(s, arr, rec)]
    old = rec.id
    s.remove(old)
    for d in s.all("Dimension"):
        d.refs = [(r[0], first.id) + tuple(r[2:]) if r[1] == old else r for r in d.refs]
    for key in [k for k in s.assoc if k[0] == old]:
        del s.assoc[key]
    arr.members = [first.id]
    for k in range(1, count):
        eid = M.copy_member(s, arr, first)
        s.elements[eid].point = [first.point[i] + vector[i] * k / float(count - 1) for i in range(3)]
        arr.members.append(eid)
    return sim.create(arr)


rule("get", "BaseArray.NumMembers", "LinearArray.NumMembers", label="reference")(lambda sim, a: sim.rec(a).count)
rule("call", "BaseArray.GetOriginalMemberIds", "LinearArray.GetOriginalMemberIds", label="assumed")(
    lambda sim, a: [sim.eid(sim.rec(a).groups[sim.rec(a).members[0]])])
rule("call", "BaseArray.GetCopiedMemberIds", "LinearArray.GetCopiedMemberIds", label="assumed")(
    lambda sim, a: [sim.eid(sim.rec(a).groups[i]) for i in sim.rec(a).members[1:]])
rule("call", "Group.GetMemberIds", label="reference")(lambda sim, g: [sim.eid(i) for i in sim.rec(g).members])


@rule("set", "BaseArray.Label", label="seen", edits=True)
def _(sim, a, p):
    q = family_param(sim, p)
    if q.kind != "integer":
        sim.fail("InvalidOperationException", "An array can only be labelled with a whole number parameter.")
    sim.rec(a).label = q.id
    sim.state.stale = True


# ================================================================== a new family from a template
def new_state(template):
    """an empty family as the template gives it. template = one entry of templates.json."""
    s = M.State()
    s.flat = template["flat"]
    s.categories, s.kind = {}, template["category"]
    s.family_category = add_category(s, template["category"], None, template["builtin"], template.get("pens") or (1, 1))
    patterns = {"Solid": -3000010}
    for name in template["line_patterns"]:
        patterns[name] = s.add(Rec("LinePatternElement", name=name)).id
    for sub in template["subcategories"]:
        add_category(s, sub["name"], s.family_category, None, sub["pens"], sub["color"], patterns.get(sub["pattern"], -3000010))
    add_category(s, "Reference Planes", None, "OST_CLines")
    if template["category"] == "Generic Models":     # a family can be switched to another category
        add_category(s, "Doors", None, "OST_Doors")
    lines = add_category(s, "Lines", None, "OST_Lines")
    s.add(Rec("GraphicsStyle", name="<Thin Lines>", kind="Projection", category=add_category(s, "<Thin Lines>", lines)))
    s.add(Rec("GraphicsStyle", name="<Invisible lines>", kind="Projection",
              category=add_category(s, "<Invisible lines>", None, "OST_InvisibleLines")))
    for f in template["fill_patterns"]:
        s.add(Rec("FillPatternElement", name=f["name"], solid=f["solid"], target=f["target"]))
    for name in template["filled_region_types"]:
        s.add(Rec("FilledRegionType", name=name, masking=template.get("fills_mask", True)))
    s.add(Rec("Family", name="Family1", owner=True, category=s.family_category, settings={}))
    s.add(Rec("Level", name="Ref. Level", elevation=0.0, axis=2))
    wall = template.get("wall")
    if not wall:
        s.add(new_plane("Center (Left/Right)", (0, -5, 0), (0, 5, 0), (1, 0, 0), 1, True))
        s.add(new_plane("Center (Front/Back)", (-5, 0, 0), (5, 0, 0), (0, 1, 0), 4, True))
    views = [("ViewPlan", "Ref. Level", "FloorPlan", (0, 0, 1))]
    if not s.flat:
        front, back = ("Interior", "Exterior") if wall else ("Front", "Back")
        views += [("ViewPlan", "Ref. Level", "CeilingPlan", (0, 0, -1)), ("ViewSection", front, "Elevation", (0, -1, 0)),
                  ("ViewSection", back, "Elevation", (0, 1, 0)), ("ViewSection", "Left", "Elevation", (-1, 0, 0)),
                  ("ViewSection", "Right", "Elevation", (1, 0, 0)), ("View3D", "View 1", "ThreeD", (0.577, -0.577, 0.577))]
    for cls, name, kind, n in views:
        s.add(Rec(cls, name=name, kind=kind, n=n))
    s.active_view = s.all("ViewPlan")[0].id
    for name, builtin in (("Description", "ALL_MODEL_DESCRIPTION"), ("Manufacturer", "ALL_MODEL_MANUFACTURER"),
                          ("Model", "ALL_MODEL_MODEL")):
        add_param(s, name, "text", "GroupTypeId.IdentityData", False, builtin)
    if wall:
        add_wall(s, wall)
    for rec in s.elements.values():
        rec.fresh = False
    s.stale = False
    return s


def add_wall(s, wall):
    """a template with a wall in it: its planes, their dimensions, the opening, and what else came with it.
    planes = {key: [name, axis, mm, Is Reference number, defines origin]}, labelled = [[key, key, parameter]]."""
    mm, ids = M.MM, {}
    t = Rec("FamilyType", id=s.next_id, name=" ")
    s.next_id += 1
    s.types, s.current, s.values = [t], t.id, {t.id: dict((i, "") for i in s.param_order)}
    for name, value, builtin in wall["parameters"]:
        p = add_param(s, name, "length", "GroupTypeId.Geometry", False, builtin)
        s.values[t.id][p.id] = value * mm
        s.unset.discard(p.id)
    s.add(Rec("Wall", name="Wall", elevation=0.0))
    ids["wall"] = s.all("Wall")[0].id
    for key, (name, axis, at, is_ref, origin) in sorted(wall["planes"].items()):
        i, at = "XYZ".index(axis), at * mm
        a, b = [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]]
        a[i] = b[i] = at
        along = 1 if i == 0 else 0
        a[along], b[along] = 5.0, -5.0
        plane = s.add(new_plane(name, a, b, [1.0 if k == i else 0.0 for k in range(3)], is_ref, origin))
        plane.pinned, plane.to_wall = origin, key in wall["on_the_wall"]
        ids[key] = plane.id
    ref = lambda key: ("wall" if key == "wall" else "plane", ids[key])
    pos = lambda key: 0.0 if key == "wall" else s.elements[ids[key]].pos
    for keys, label in [(k, None) for k in wall["equal"]] + [(k[:2], k[2]) for k in wall["labelled"]]:
        s.add(Rec("Dimension", sub="linear", axis=s.elements[ids[keys[-1]]].axis, refs=[ref(k) for k in keys],
                  signs=[1.0] * (len(keys) - 1), kept=[pos(b) - pos(a) for a, b in zip(keys[:-1], keys[1:])],
                  label=label and s.param_named(label).id, eq=label is None, locked=False))
    s.add(Rec("Opening", name="", sides=[ids[k] for k in wall["opening"]], thickness=wall["thickness"] * mm))
    for sub, a, b in wall["lines"]:
        line = s.add(new_line("SymbolicCurve", Rec("Line", _a=[v * mm for v in a], _b=[v * mm for v in b], _mid=None), (0, 1, 0)))
        line.settings["FAMILY_ELEM_SUBCATEGORY"] = next(c.id for c in s.categories.values() if c.name == sub)
    for rec in s.all("Wall", "ReferencePlane", "Dimension", "Opening", "SymbolicCurve"):
        rec.template = True


def tie_by_hand(state, parameter, parts=None):
    """what a person does with the Label list: placed parts follow a family type parameter. parts = which of them, from 0."""
    placed = state.all("FamilyInstance")
    for i in range(len(placed)) if parts is None else parts:
        state.assoc[(placed[i].id, ("setting", "ELEM_TYPE_PARAM"))] = state.param_named(parameter).id
    state.stale = True


def link_by_hand(state, links):
    """what a person does with the small box beside a parameter in Properties. links = [(which placed part from 0, its parameter, ours)]."""
    placed = state.all("FamilyInstance")
    for i, inner, ours in links:
        p = [p for p in placed[i].nested.params.values() if p.name == inner][0]
        state.assoc[(placed[i].id, ("nested", p.id))] = state.param_named(ours).id
    state.stale = True


def load_family(state, name, nested):
    """what Insert > Load Family does by hand: a finished family and its types join the open one."""
    nested = nested.copy()
    category = state.family_category
    if nested.flat and not state.flat:               # a detail item stays one in a 3D family
        category = ([c.id for c in state.categories.values() if c.builtin == "OST_DetailComponents"] or [
            add_category(state, "Detail Items", None, "OST_DetailComponents")])[0]
    fam = state.add(Rec("Family", name=name, owner=False, category=category, nested=nested, settings={}))
    fam.fresh = False
    for t in nested.types or [Rec("FamilyType", id=None, name=name)]:
        state.add(Rec("FamilySymbol", name=t.name, family=fam.id, type_id=t.id, active=False)).fresh = False
    if nested.kind == state.kind:
        mine = set(c.name for c in state.categories.values() if c.parent == state.family_category)
        for c in nested.categories.values():
            if c.parent == nested.family_category and c.name not in mine:
                add_category(state, c.name, state.family_category, None, (c.pens["Projection"], c.pens["Cut"]), c.color)
    state.stale = False
