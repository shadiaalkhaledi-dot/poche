# -*- coding: utf-8 -*-
"""Builds one family of a recipe in the open, empty family, then tests every size.

    report = build(doc, recipe, standards, family_name)

Order: type, parameters, planes, dimensions, subcategories, solids or 2D fills and lines, locks, nested parts, visibility,
formulas, types, tests. Any error undoes everything and the report says where it broke. Where Revit refuses
one dimension, lock, link or nested part, the build carries on to the end to learn what else it refuses, and
is undone then. A part or a formula that doesn't follow a size is a FAIL. The same file runs in Revit (IronPython
2.7) and in the Revit simulator (tests/simulator), so it has no special case for either.

A nested part that a family type parameter swaps can't be tied to it by a script. So the build makes the parameter, sets
it in every type and swaps the parts itself in the tests. A person ties them, and then check() tests the same family
without building or keeping anything: now the parameter has to do the swapping.

A 2D part in a view of a 3D family is tried in every way that Revit has (ways_in). Where it takes none of them, the rest is
built and tested without it. A person places it, and check() tests the family with it.

NOT PROVEN IN REVIT YET. Calls checked against Poché's Revit 2025 reference:
  Family.FamilyCategory (read and set)  Element.get_Parameter  Element.LookupParameter  Element.Pinned  Parameter.Set / As...
  FamilyManager: NewType RenameCurrentType CurrentType Types AddParameter SetDescription Set SetFormula
    CanElementParameterBeAssociated AssociateElementParameterToFamilyParameter get_Parameter
  Shared parameters: see poche_family_shared.py
  FamilyParameter: Formula IsDeterminedByFormula CanAssignFormula IsReadOnly UserModifiable     Options: ComputeReferences DetailLevel IncludeNonVisibleObjects
  FamilyItemFactory: NewReferencePlane NewDimension NewAlignment NewExtrusion NewFamilyInstance
  Dimension: FamilyLabel AreSegmentsEqual IsLocked     Level.GetPlaneReference  ReferencePlane.GetReference
  A material passed on to a part: Material.Create, in a trial that is undone
  A plane's type: BuiltInCategory.OST_CLines  BuiltInParameter.CLINE_SUBCATEGORY
  Categories.NewSubcategory  Category: SetLineWeight GetLineWeight LineColor SetLinePatternId GetCategory
  SketchPlane.Create GetPlane  Extrusion: StartOffset EndOffset  GenericForm: Subcategory SetVisibility
  View.ViewDirection  Element.IsValidObject  Reference(element)  Element.UniqueId  Document.GetElement(text)
  A line about the recipe: SpecTypeId.String.Text  GroupTypeId.IdentityData  FamilyManager.RemoveParameter
  A swap: FamilyManager.AddParameter(name, group, category, instance)  FamilyType.AsElementId  FamilyInstance.Symbol
    FamilyManager: GetAssociatedFamilyParameter Parameters  FamilyParameter.IsInstance  Definition.GetGroupTypeId
    GenericForm.GetVisibility
  Element.get_Geometry  Solid: Faces Edges  FamilyInstance.GetReferences  ElementTransformUtils.MoveElement
  Transaction: Start Commit GetFailureHandlingOptions RollBack(options)  FailureHandlingOptions.SetClearAfterRollback
  SubTransaction  Document.Regenerate
  Arc: Create Center Radius  Curve: IsBound Length Evaluate  Extrusion.Sketch  Sketch.GetAllElements
  CurveElement: GeometryCurve CenterPointReference LineStyle  BuiltInParameter.ARC_CENTER_MARK
  2D: ItemFactoryBase: NewDetailCurve NewFamilyInstance(point, symbol, view)  Category.GetGraphicsStyle
    Edge: Reference GetEndPointReference
    CurveElement.LineStyle  GeometryObject.GraphicsStyleId
    FilledRegion: Create GetBoundaries SetLineStyleId GetValidLineStyleIdsForFilledRegion  FillPatternElement.Create
    FillPattern.SetFillGrids  FilledRegionType: ForegroundPatternId LineWeight  Element.GetDependentElements
    Curve: Reference GetEndPointReference  BuiltInParameter.GEOM_VISIBILITY_PARAM
  Lines in a 3D family: FamilyItemFactory.NewSymbolicCurve  SketchPlane.Create(document, id)
    SymbolicCurve: Subcategory SetVisibility GetVisibility IsDrawnInForeground  FamilyElementVisibility(ViewSpecific)
  A 2D part in a 3D family: ItemFactoryBase.NewFamilyInstance, six of its forms  SketchPlane.GetPlaneReference  Plane.CreateByOriginAndBasis
    ElementTransformUtils.RotateElement  FamilyInstance.GetTransform  View: RightDirection UpDirection
  A hole in a wall that has none: FamilyItemFactory: NewOpening(host, profile) NewControl  Opening.SketchId  HostObjectUtils.GetSideFaces
    Element.GetGeometryObjectFromReference  HostObjAttributes.GetCompoundStructure  Wall.WallType (seen in the wall trial of 2026-12-28)
  A template with a wall: Opening: IsRectBoundary BoundaryRect BoundaryCurves  Dimension.References  Reference.ElementId
    Document.Delete(ElementId)  FamilyManager.RemoveParameter  BuiltInParameter.DATUM_PLANE_DEFINES_ORIGIN
    SymbolicCurve.Subcategory  GraphicsStyle.GraphicsStyleCategory
"""
import copy
import math
import sys
import time

from pyrevit import DB

import poche_family_recipe as R
import poche_family_report as report
import poche_family_shared as office
from poche_names import name_of

VERSION = u"20"
MM = 304.8                                           # mm in a foot, Revit's own unit
NEAR = 0.01                                          # mm. Closer than this counts as held
LOOK_AGAIN = 12                                      # how many failing sizes are tried a second and third time
IS_REFERENCE = {u"left": 0, u"centre_lr": 1, u"right": 2, u"front": 3, u"centre_fb": 4, u"back": 5, u"bottom": 6,
                u"centre_elev": 7, u"top": 8, u"none": 12, u"strong": 13}      # weak is what a new plane already is
NESTED_REF = {u"left": "Left", u"centre_lr": "CenterLeftRight", u"right": "Right", u"front": "Front",
              u"centre_fb": "CenterFrontBack", u"back": "Back", u"bottom": "Bottom", u"centre_elev": "CenterElevation",
              u"top": "Top"}
THICK = 300.0                                        # mm: the wall that a family with an opening is tried in once, besides the template's own
FLIPS = {u"single_vertical": ("VerticalArrow", u"Single Vertical"), u"double_vertical": ("DoubleVerticalArrow", u"Double Vertical"),
         u"single_horizontal": ("HorizontalArrow", u"Single Horizontal"), u"double_horizontal": ("DoubleHorizontalArrow", u"Double Horizontal")}
SWITCHES = ((u"work_plane_based", "FAMILY_WORK_PLANE_BASED", False), (u"always_vertical", "FAMILY_ALWAYS_VERTICAL", True),
            (u"shared", "FAMILY_SHARED", False))
LEVELS = {u"coarse": 1 << 13, u"medium": 1 << 14, u"fine": 1 << 15}      # Autodesk's own answer for lines in a detail family
ALL_ON = 57406                                       # Revit's own number when all three are ticked. A new line can read -1, which means the same
NO_NUMBER = (u"material", u"text", u"family_type")    # kinds of parameter whose value isn't a number
STEPS = report.STEPS
TEMPLATE = report.TEMPLATE


OUTLINE_BY_HAND = u"Select '%s', click Edit Boundary, pick %s and give it the line style %s"


class BuildError(Exception):
    """The build stops here, for a reason we can put in plain words."""


class Refusals(BuildError):
    """The build got to the end, but some things were refused on the way."""


def first_line(ex):
    lines = (u"%s" % ex).splitlines()
    return lines[0] if lines else type(ex).__name__


def whole_text(ex):
    """all of Revit's words. The second line often names the input it refused."""
    return u" / ".join(l.strip() for l in (u"%s" % ex).splitlines() if l.strip())[:600]


def rounded(x):
    return round(x, 4) + 0.0


def is_reference(plane):
    """a reference plane's Is Reference number, or -1 when it can't be read."""
    p = plane.get_Parameter(DB.BuiltInParameter.ELEM_REFERENCE_NAME)
    return -1 if p is None else p.AsInteger()


def is_origin(plane):
    p = plane.get_Parameter(DB.BuiltInParameter.DATUM_PLANE_DEFINES_ORIGIN)
    return p is not None and p.AsInteger() == 1


def label_of(d):
    """the parameter that labels a dimension. An alignment may not take the question."""
    try:
        return d.FamilyLabel
    except Exception:
        return None


def is_equal(d):
    try:
        return bool(d.AreSegmentsEqual)
    except Exception:
        return False


def holds(d):
    """the ids of everything a dimension runs between, as text."""
    try:
        return set(r.ElementId.ToString() for r in d.References)
    except Exception:
        return set()


def area_of(points):
    """the area inside an outline, below zero when it runs clockwise."""
    n = len(points)
    return sum(points[i][0] * points[(i + 1) % n][1] - points[(i + 1) % n][0] * points[i][1] for i in range(n)) / 2.0


def off_by(size, want):
    """the largest difference between two lists of numbers."""
    return max(abs(a - b) for a, b in zip(size, want))


def same_ends(a, b):
    """do two lines run between the same two points in mm, either way round?"""
    off = lambda p, q: max(abs(p[0] - q[0]), abs(p[1] - q[1]))
    return min(max(off(a[0], b[0]), off(a[1], b[1])), max(off(a[0], b[1]), off(a[1], b[0]))) <= NEAR


def flat(v):
    return u"%.4f" % v if isinstance(v, float) else u"%s" % v


def origin(ex):
    """(name, where it comes from) of an error. IronPython shows Revit's own errors as plain Python ones,
    with the real one kept in clsException. Ask for it directly: getattr() and hasattr() say it isn't there."""
    try:
        kind = ex.clsException.GetType()
        if (u"%s" % kind.Namespace).startswith(u"Autodesk"):
            return kind.ToString().split(u".")[-1], u"%s" % kind.Namespace
    except AttributeError:
        pass
    return type(ex).__name__, type(ex).__module__


NOT_READABLE = u"not readable"
VERSION_LINE = u"Poche Version"                      # the parameter every family gets, see Build.version_line()
FRONT = u"Draw in Foreground"                        # a setting of a placed 2D part that only Revit's Properties show
IN_VIEW = u"in the view"
MIDDLE = (u"centre_lr", u"centre_fb")


BY_EDGE, BY_SKETCH = u"the end of an edge", u"the end of a line in the sketch"      # how a corner can be held


def own_mistake(ex):
    """a mistake in this file, not something Revit or the recipe did."""
    return origin(ex)[1] in ("exceptions", "builtins")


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
        self.zero = [0.0, 0.0, 0.0]                  # mm: where the origin planes cross. A wall template has them beside Revit's own 0
        self.old_lines = []                          # lines of the template that this family leaves out
        self.wall = self.opening = None              # the template's wall, and the hole that the recipe cuts in it
        self.solids, self.nested, self.lines, self.fills = {}, {}, {}, {}
        self.fill_types = {}
        self.choices = {}                            # {family type parameter: [(choice, loaded type)]}
        self.choices_read = []                       # what each type has picked, read back: {"parameter", "type", "now", "wanted"}
        self.by_hand = False                         # True once a person has tied the parts, so Revit has to do the swapping
        self.plane_types = []                        # {"plane", "type", "wanted", "read"}: what Revit calls the plane, or why it refused
        self.learned = []                            # answers from Revit worth keeping, as in poche_family_settle
        self.outline_styles = {}                     # the line names again, under Lines, for the outlines of fills
        self.outlines = []                           # what Revit says of each fill's own outline
        self.doubles = []                            # locks Revit took out while another one of the same name is still there
        self.dropped = None                          # {"locks": [name], "not judged": [name], "sizes": tested again, "of": all} once it is kept
        self.adrift = set()                          # 2D parts that Revit keeps at another depth in their view
        self.untied_lines = []                       # lines whose Visible setting a person still has to tie
        self.asked_way = set()                       # 2D families whose placement type is written down already
        self.to_place = []                           # 2D parts that no script can place: a person does it, see by_a_person
        self.to_link = []                            # links that Revit refused a script: a person makes them, {"part", "nested", "host"}
        self.by_person = []                          # names of those that a person has placed since
        self.without = []                            # locks that Revit refused and the recipe leaves open: {"id", "why"}
        self.late = []                               # sizes that came right only when Revit was asked twice, see came_late()
        self.after_commit = False                    # True while an open family is tested that Revit has kept already
        self.sketched = {}                           # {element id as text: name} of the lines in a fill's sketch
        self.layers = sorted(set(x.get("front", 0) for key in ("fills", "lines", "nested") for x in self.family.get(key, []))) or [0]
        self.layer = self.layers[0]                  # the one being made: the lowest number lies at the back
        self.axes = R.axes(self.family)
        self.dim_count = dict((a, 0) for a in R.AXES)
        self.stopped = []                            # what Revit refused while the build carried on
        self.kept = []                               # [(what, element, how it holds)] to check again at the very end
        self.said = []                               # Revit's own messages, when the caller listens for them
        self.formulas = []                           # what Revit gives back for every formula, each time one goes in
        self.found_hidden = set()                    # solids that gave their shape only when hidden shapes were asked for
        self.shared = []                             # the office's shared parameters, as read back by their id
        self.answers = {}                            # {test size: {formula parameter: what Revit makes of it in the empty family}}
        self.reversed = set()                        # arcs that Revit runs from their second end to their first
        self.level_way = 0                           # which of the two references of the level works
        self.say = None                              # say(text) notes where the build is, in case Revit dies

    # -------------------------------------------------------------- small helpers
    def start(self, step, item=u""):
        self.step, self.item = STEPS[step - 1], item
        if self.say:
            self.say(u"step %d, %s: %s" % (step, self.step, item))

    def note(self, what, name, **numbers):
        """one line of the build log: the step, what was made, its name, its measured numbers in mm."""
        self.log.append({"step": self.step, "step_number": STEPS.index(self.step) + 1, "what": what, "name": name,
                         "numbers": dict((k, rounded(v)) for k, v in numbers.items())})

    def all(self, cls):
        return list(DB.FilteredElementCollector(self.doc).OfClass(cls))

    def xyz(self, point):
        """a point given in mm from the origin planes."""
        return DB.XYZ(*[(v + z) / MM for v, z in zip(point, self.zero)])

    def from_zero(self, p):
        """[x, y, z] in mm from the origin planes."""
        return [v * MM - z for v, z in zip((p.X, p.Y, p.Z), self.zero)]

    def names(self):
        """{element id as text: what the recipe calls it}, for messages in which Revit names elements by number."""
        out = dict(self.sketched)
        for what, e in [(u"plane " + n, e) for n, e in self.plane.items()] + [(n, x[2]) for n, x in self.solids.items()] + [
                (n, x[1]) for n, x in self.lines.items()] + [(n, x[2]) for n, x in self.fills.items()] + [
                (n, x[1]) for n, x in self.nested.items()] + [(what, e) for what, e, _ in self.kept]:
            try:
                out[e.Id.ToString()] = what
            except Exception:                        # one that Revit has thrown away has no name to give
                continue
        return out

    def view(self, axis):
        return self.front if axis == u"Z" else self.plan

    def attempt(self, item, work):
        """do one thing. If it is refused, write it down and carry on, so that one run shows every refusal."""
        self.item = item
        try:
            return work()
        except Exception as ex:
            if own_mistake(ex):
                raise
            self.stopped.append({"call": u"", "item": item, "error": first_line(ex), "words": whole_text(ex),
                                 "error_type": origin(ex)[0], "line": (lines_of(sys.exc_info()[2]) or [None])[-1],
                                 "step": self.step, "why": u""})

    def reference(self, name):
        e = self.plane[name]
        if not isinstance(e, DB.Level):
            return e.GetReference()
        return DB.Reference(e) if self.level_way else e.GetPlaneReference()

    def with_level(self, names, work):
        """do something with references of these planes. The level has two kinds of reference: where Revit refuses
        the first, the second is tried, and kept if it works."""
        try:
            return work()
        except Exception as ex:
            if own_mistake(ex) or self.level_way or not [n for n in names if isinstance(self.plane[n], DB.Level)]:
                raise
            self.level_way, first = 1, ex
        try:
            out = work()
        except Exception as ex:
            self.level_way = 0
            if own_mistake(ex):
                raise
            raise BuildError(u"%s With the level's other reference: %s" % (first_line(first), first_line(ex)))
        self.note(u"The level is held by Reference(element). GetPlaneReference was refused: " + first_line(first), names[0])
        return out

    def where(self, name):
        """where a plane or the level is now, in mm along its own axis."""
        e = self.plane[name]
        if isinstance(e, DB.Level):
            return e.Elevation * MM
        return self.from_zero(e.BubbleEnd)[R.AXES.index(self.at[name][0])]

    def allow(self, key, item, work, spare=False):
        """the same for a lock. Where the recipe leaves it open, a refusal is only written down: the tests still measure
        whether the part is where it should be. spare = the family can do without what it holds, see leave_out."""
        if not spare and not R.is_open(self.family, key):
            return self.attempt(item, work)
        self.item = item
        try:
            return work()
        except Exception as ex:
            if own_mistake(ex):
                raise
            self.without.append({"id": key, "why": whole_text(ex)})

    # -------------------------------------------------------------- 1. template and category
    def check_template(self):
        doc, f = self.doc, self.family
        self.start(1, f["template"])
        self.note(u"Revit's shortest edge", u"", value=doc.Application.ShortCurveTolerance * MM)
        if not doc.IsFamilyDocument:
            raise BuildError(u"The open file is not a family. Open the template '%s' first." % f["template"])
        self.check_category(name_of(doc.OwnerFamily.FamilyCategory), f["category"])
        found = self.all(DB.ReferencePlane)
        planes = dict((name_of(p), p) for p in found)
        level = self.all(DB.Level)
        self.list_template(found, level)
        about = self.standards["templates"][f["template"]]
        views, inside = about["views"], about.get("origin_planes_in_template") or {}
        for axis, name in sorted(R.origin_planes(f, self.standards).items()):
            if axis == u"Z":
                hit = [l for l in level if name_of(l) == name] or level
            else:                                    # by name, or else by what it is a reference for
                word = IS_REFERENCE[u"centre_lr" if axis == u"X" else u"centre_fb"]
                hit = [planes[name]] if name in planes else [p for p in found if is_reference(p) == word]
                if not hit and axis in inside:       # this template has it under another name, and more than one of that name
                    hit = [p for p in found if name_of(p) == inside[axis]["name"] and is_origin(p)
                           and abs((p.Normal.X, p.Normal.Y)[R.AXES.index(axis)]) > 0.999]
            if len(hit) != 1:
                raise BuildError(u"The template's own plane '%s' was not found. The report lists what is there." % name)
            self.plane[name] = hit[0]
        self.check_wall(planes)
        self.find_wall()
        self.check_empty_wall()
        self.plan = self.one_view(views["plan"], DB.ViewType.FloorPlan, lambda v: True)
        self.front = None if f["kind"] == "2d" else self.one_view(
            views["front"], DB.ViewType.Elevation, lambda v: v.ViewDirection.Y < -0.999)
        sides = [v for v in self.all(DB.View) if v.ViewType == DB.ViewType.Elevation and not v.IsTemplate
                 and abs(v.ViewDirection.X) > 0.999]
        self.side = sorted(sides, key=name_of)[0] if sides else None
        used = [n for n, _ in R.references(f) if n in planes]
        there = already_there(used, self.all(DB.Extrusion), self.all(DB.FamilyInstance))
        if there:
            raise BuildError(u"This family isn't empty. It has %s. Delete that, or start from a new family." % u" and ".join(there))
        self.symbols = dict((n["name"], self.symbol(n)) for n in f.get("nested", []))
        self.find_choices()
        for name in sorted(R.origin_planes(f, self.standards).values()):
            self.plane[name].Pinned = True
            self.note(u"Origin plane pinned", name)
            if name_of(self.plane[name]) != name and [a for a in inside if about["origin_planes"][a] == name]:
                self.rename(self.plane[name], name)
        asked = f.get("settings") or {}
        for key, setting, usual in [s for s in SWITCHES if f["kind"] == "3d" or s[0] in asked]:
            self.set_switch(setting, int(asked.get(key, usual)))

    def check_category(self, now, wanted):
        """the open family's category. Where the standards allow another one on a template, and the family still has the template's
        own, it is switched here, as a person does in Family Category and Parameters."""
        if now == wanted:
            return
        about = self.standards["templates"].get(self.family["template"]) or {}
        if now != about.get("category") or wanted not in about.get("category_by_hand", []):
            raise BuildError(u"The open family is a '%s'. This recipe needs '%s'." % (now, wanted))
        owner = self.doc.OwnerFamily
        try:
            to = [c for c in self.doc.Settings.Categories if name_of(c) == wanted]       # by its name: the built-in ones aren't all spelled alike
            if not to:
                raise BuildError(u"it has no category called '%s'" % wanted)
            owner.FamilyCategory = to[0]
            self.doc.Regenerate()
            said = None if name_of(owner.FamilyCategory) == wanted else u"it raised no error, and the category stayed '%s'" % name_of(owner.FamilyCategory)
        except Exception as ex:
            if own_mistake(ex):
                raise
            said = first_line(ex)
        if said:
            raise BuildError(u"This family has to be a '%s', and Revit didn't let Poch\u00e9 change it: %s. Change it by hand in Create > Family Category "
                             u"and Parameters, then click Build Family again." % (wanted, said))
        self.note(u"Category, was %s" % now, wanted)

    def rename(self, plane, name):
        """one name for the same plane in every template. Without it the build still knows which one it is."""
        before = name_of(plane)
        try:
            plane.Name = name
            self.note(u"The template's plane '%s', renamed" % before, name)
        except Exception as ex:
            if own_mistake(ex):
                raise
            self.note(u"The template's plane keeps its name '%s': %s" % (before, first_line(ex)), name)

    def check_wall(self, planes):
        """a template with a wall in it: the planes on the wall's faces, and its one opening."""
        for name, (axis, at) in sorted(R.fixed_planes(self.family, self.standards).items()):
            if name not in planes:
                raise BuildError(u"The template's own plane '%s' was not found. The report lists what is there." % name)
            p = planes[name].BubbleEnd
            now = (p.X, p.Y, p.Z)[R.AXES.index(axis)] * MM
            if abs(now - at) > NEAR:
                raise BuildError(u"The template's plane '%s' is at %.3f mm. It should be at %.3f. Start from a new, empty "
                                 u"template." % (name, now, at))
            self.plane[name] = planes[name]
        if not R.given(self.family):
            return
        count = len(self.all(DB.Opening))
        if count != 1:
            raise BuildError(u"The open family has %d wall openings. This recipe needs a template with one." % count)
        drop = self.drops("lines")
        styles = [(self.style_of(e), e) for e in self.all(DB.CurveElement) if isinstance(e, DB.SymbolicCurve)]
        self.old_lines = [(style, e) for style, e in styles if style in drop]
        self.note(TEMPLATE + u"wall opening", u"", **self.opening_now())
        names = dict((e.Id.ToString(), u"%s (%s)" % (name_of(e), is_reference(e))) for e in self.all(DB.ReferencePlane))
        for d in self.all(DB.Dimension):
            if label_of(d) is not None or is_equal(d):
                self.note(TEMPLATE + u"dimension", u"%s, between %s" % (
                    u"equal" if label_of(d) is None else label_of(d).Definition.Name,
                    u", ".join(sorted(names.get(i, u"something else") for i in holds(d)))))
        if drop and styles and not self.old_lines:
            self.refused.append({"call": u"the template's lines", "line": None, "step": self.step, "error": u"None is on %s. They are on: %s." % (
                u", ".join(drop), u", ".join(sorted(set(style or u"no subcategory" for style, _ in styles)))),
                "why": u"Look in the elevation views for the template's own swing lines, and delete them"})

    # -------------------------------------------------------------- a hole that the recipe cuts in the template's wall
    def find_wall(self):
        """the template's wall, for a family that cuts a hole in it or holds a plane to its face, and where the origin planes cross."""
        if not (self.family.get("opening") or R.wall_faces(self.family, self.standards)):
            return
        walls = self.all(DB.Wall)
        if len(walls) != 1:
            raise BuildError(u"The open family has %d walls. This recipe needs the template '%s', which has one." % (len(walls), self.family["template"]))
        self.wall = walls[0]
        for axis, name in R.origin_planes(self.family, self.standards).items():
            e, i = self.plane[name], R.AXES.index(axis)
            p = None if isinstance(e, DB.Level) else e.BubbleEnd
            self.zero[i] = e.Elevation * MM if p is None else (p.X, p.Y, p.Z)[i] * MM

    def check_empty_wall(self):
        if self.wall is None:
            return
        faces = (self.standards["templates"][self.family["template"]].get("host_wall") or {}).get("faces") or {}
        now = dict((word, self.face_at(word)) for word in sorted(faces))
        self.note(TEMPLATE + u"wall", name_of(self.wall), **dict(now, zero_x=self.zero[0], zero_y=self.zero[1], zero_z=self.zero[2]))
        for word, at in sorted(faces.items()):
            if abs(now[word] - at) > NEAR:
                raise BuildError(u"The %s face of the template's wall is at %.3f mm. It should be at %.3f. Start from a new, empty template." % (word, now[word], at))
        if self.family.get("opening") and self.all(DB.Opening):
            raise BuildError(u"The template's wall has an opening already. This recipe cuts its own. Start from a new, empty template.")

    def face_reference(self, word):
        side = DB.ShellLayerType.Exterior if word == u"exterior" else DB.ShellLayerType.Interior
        return list(DB.HostObjectUtils.GetSideFaces(self.wall, side))[0]

    def face_at(self, word):
        """where that face of the wall is, in mm along Y."""
        return self.from_zero(self.wall.GetGeometryObjectFromReference(self.face_reference(word)).Origin)[1]

    def hold_faces(self):
        """planes on a face of the wall. Locked to it, they go along when the wall is thicker."""
        for name, (word, _) in sorted(R.wall_faces(self.family, self.standards).items()):
            self.start(4, name)
            key = name + u"/face"
            self.allow(key, u"%s to the wall's %s face" % (key, word), lambda: self.lock_ways(u"Y", name, self.face_reference(word), key, self.plan))

    def make_opening(self):
        """cut the hole and lock its four sides to their planes, by the lines of its own sketch. Held by the faces it leaves in the
        wall it stays where it is (seen on 2026-12-28)."""
        sides = self.family.get("opening")
        if not sides:
            return
        self.start(7, u"the opening in the wall")
        goal = dict((word, self.at[sides[word]][1]) for word, _ in R.OPENING)
        corners = [self.xyz((goal[x], (self.face_at(u"exterior") + self.face_at(u"interior")) / 2.0, goal[z])) for x, z in (
            (u"left", u"bottom"), (u"right", u"bottom"), (u"right", u"top"), (u"left", u"top"))]

        def cut():
            loop = DB.CurveArray()
            for a, b in zip(corners, corners[1:] + corners[:1]):
                loop.Append(DB.Line.CreateBound(a, b))
            return self.make.NewOpening(self.wall, loop)
        self.opening = self.attempt(self.item, cut)
        if self.opening is None:
            return
        self.doc.Regenerate()
        self.note(u"Opening in the wall", u"Opening", **self.opening_now())
        for word, axis in R.OPENING:
            key = u"Opening/" + word
            self.start(8, key)
            self.allow(key, u"%s to %s" % (key, sides[word]), lambda: self.lock_ways(axis, sides[word], self.opening_line(axis, goal[word]), key, self.front))
        self.doc.Regenerate()
        self.check_planes(self.values, u"after the opening was cut")

    def opening_line(self, axis, goal):
        """the reference of the line of the opening's sketch that lies there."""
        i = R.AXES.index(axis)
        for e in [self.doc.GetElement(x) for x in self.doc.GetElement(self.opening.SketchId).GetAllElements()]:
            if isinstance(e, DB.CurveElement) and not [n for n in (0, 1) if abs(self.from_zero(e.GeometryCurve.GetEndPoint(n))[i] - goal) > NEAR]:
                return e.GeometryCurve.Reference
        raise BuildError(u"The opening's sketch has no line there.")

    def make_flip(self):
        """the arrow that turns a placed family round. It holds nothing, so a refusal is a hand step."""
        if not self.family.get("flip"):
            return
        shape, said = FLIPS[self.family["flip"]]
        self.start(7, u"the flip arrow")
        middle = (self.at[self.family["opening"]["left"]][1] + self.at[self.family["opening"]["right"]][1]) / 2.0
        at = self.xyz((middle, self.face_at(u"interior") - 300.0, 0.0))
        self.one_of(self.item, u"In the view '%s' click Create > Control, pick %s and click in front of the opening" % (name_of(self.plan), said), [
            (u"Flip arrow, " + said, lambda: self.make.NewControl(getattr(DB.ControlShape, shape), self.plan, at))])

    def preset(self):
        """sizes that the template brings and that have to start somewhere else, such as how high a placed family stands."""
        for name, v in sorted((self.standards["templates"][self.family["template"]].get("preset") or {}).items()):
            p = self.fm.get_Parameter(name)
            if p is not None:
                self.start(12, name)
                before = self.fm.CurrentType.AsDouble(p)
                self.one_of(name, u"Type %s mm for '%s' in Family Types" % (v, name), [
                    (u"The template's size, was %s mm" % (u"empty" if before is None else flat(before * MM)), lambda p=p: self.fm.Set(p, v / MM))])

    def in_a_thicker_wall(self):
        """the wall made thicker once, and undone: do the planes, the opening and the parts go where they should? A wall in a
        project is seldom as thick as the template's."""
        if self.wall is None or self.stopped:
            return
        self.start(13, u"in a wall of %d mm" % THICK)
        said, count, trial = [], 0, DB.SubTransaction(self.doc)
        trial.Start()
        try:
            more = (THICK - self.wall.Width * MM) / 2.0
            thicken(self.doc, self.wall, THICK)
            want = R.planes(self.family, self.standards, self.read_all(), more)
            spots = [(u"plane " + name, self.where(name), at) for name, (_, at) in sorted(want.items())]
            edges = self.opening_now() if self.opening is not None else {}
            spots += [(u"opening, " + word, edges[word], want[self.family["opening"][word]][1]) for word, _ in R.OPENING if word in edges]
            for n, part in self.in_order(self.nested, "nested"):
                now = self.nested_at(n, part)
                spots += [(u"%s/%s" % (n["name"], h["axis"]), now[R.AXES.index(h["axis"])], want[h["plane"]][1]) for h in n["holds"]]
            count, said = len(spots), [u"%s is at %.3f and should be at %.3f" % s for s in spots if abs(s[1] - s[2]) > NEAR]
            answer = u"; ".join(said) or u"all %d in place" % count
        except Exception as ex:
            if own_mistake(ex):
                raise
            answer = first_line(ex)
        finally:
            trial.RollBack()
        self.doc.Regenerate()
        self.learned.append({"settles": u"whether a family in a wall follows a thicker wall", "expected": u"all %d in place" % count, "answer": answer,
                             "asked": u"every plane, the opening and every part, with the wall %d thick" % THICK})
        if said:
            self.refused.append({"call": self.item, "error": answer, "line": None, "step": self.step,
                                 "why": u"Don't use this family in a wall of another thickness yet, and send the report"})

    def drops(self, what):
        """what this template brings that a finished family leaves out."""
        return (self.standards["templates"][self.family["template"]].get("drops") or {}).get(what) or []

    def style_of(self, line):
        try:
            return name_of(line.Subcategory.GraphicsStyleCategory)
        except Exception:                            # a line of a sketch has no subcategory
            return u""

    def list_template(self, planes, levels):
        """what the template holds, so a wrong name in the standards file can be put right from the report."""
        for p in sorted(planes, key=name_of):
            self.note(TEMPLATE + u"plane", name_of(p), **{"is reference": is_reference(p)})
        for l in sorted(levels, key=name_of):
            self.note(TEMPLATE + u"level", name_of(l), at=l.Elevation * MM)
        parts = self.doc.OwnerFamily.FamilyCategory.SubCategories
        self.note(TEMPLATE + u"subcategories", u", ".join(sorted(name_of(c) for c in parts)))
        for v in sorted(self.all(DB.View), key=name_of):
            if not v.IsTemplate:
                self.note(TEMPLATE + u"view, " + u"%s" % v.ViewType, name_of(v))

    def one_view(self, name, kind, looks_right):
        """a view by its name, or else the only one of its kind that looks the right way."""
        views = [v for v in self.all(DB.View) if v.ViewType == kind and not v.IsTemplate]
        hit = [v for v in views if name_of(v) == name] or [v for v in views if looks_right(v)]
        if len(hit) != 1:
            raise BuildError(u"The template's view '%s' was not found. The report lists what is there." % name)
        return hit[0]

    def set_switch(self, setting, want):
        """a family switch, such as Always vertical. If Revit refuses, it is a hand step and the report says so."""
        p = self.doc.OwnerFamily.get_Parameter(getattr(DB.BuiltInParameter, setting))
        now = p.AsInteger() if p is not None else None
        why = u""
        if now != want:
            try:
                if p is None and (not want or self.wall is not None):        # such as Work Plane-Based in a family that sits in a wall
                    self.note(u"Family switch that this kind of family doesn't have", setting)
                    return
                if p is None or not p.Set(want):
                    why = u"Revit doesn't let a script change it."
            except Exception as ex:
                why = first_line(ex)
        if why:
            self.refused.append({"call": setting, "error": why, "line": None, "step": self.step,
                                 "why": u"Set it to %s by hand in Family Category and Parameters, in a new family, and build "
                                        u"again" % (u"on" if want else u"off")})
        else:
            self.note(u"Family switch", setting, value=want)

    def symbol(self, nested):
        """the loaded type a placement needs, by its exact names. A person loads it by hand."""
        self.item = nested["family"]
        types = [s for s in self.all(DB.FamilySymbol) if name_of(s.Family) == nested["family"]]
        if not types:
            raise BuildError(u"'%s' is not loaded. Use Insert, Load Family, then run again." % nested["family"])
        flat = is_2d(types[0].Family)
        if self.family["kind"] == "3d" and flat != bool(nested.get("on")):
            raise BuildError(u"'%s' is a 2D family, and the recipe doesn't say which plane it lies on." % nested["family"] if flat else
                             u"'%s' is not a 2D family, so it can't be placed in a view." % nested["family"])
        for s in types:
            if name_of(s) == nested["type"]:
                return s
        raise BuildError(u"'%s' is loaded, but has no type called '%s'." % (nested["family"], nested["type"]))

    def find_choices(self):
        self.choices = dict((p["name"], [(c, self.symbol(c)) for c in p["choices"]]) for p in R.swaps(self.family))

    def chosen(self, name, what):
        """which of a family type parameter's choices has this id, from 1. 0 when it is none of them."""
        return ([i + 1 for i, (_, s) in enumerate(self.choices[name]) if s.Id == what] + [0])[0]

    def wanted(self, name, type_name, change=None):
        """the choice that the recipe wants in a type, from 1. change = what a test sets on top of it."""
        value = (change or {}).get(name) or R.values(self.recipe, self.family, type_name)[name]
        return [c for c, _ in self.choices[name]].index(value) + 1

    def choice_text(self, name, position):
        return R.short(self.choices[name][position - 1][0]) if position else u""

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
        group = lambda p: forge(rules["groups"][p["group"]]["revit"])
        kind = lambda p: forge(rules["kinds"][p["kind"]]["revit"])
        shared, ready = [p for p in self.family["parameters"] if p.get("shared")], {}
        book = office.SharedFile(self.doc.Application, self.say)
        try:
            if shared:
                self.start(3, u"the office's shared parameters")
                ready = book.open([(p["name"], p["guid"], kind(p), p["tooltip"]) for p in shared])
            for p in self.family["parameters"]:
                self.start(3, p["name"])
                if p["kind"] == u"family_type":      # its values are loaded types of one category
                    for symbol in [s for _, s in self.choices[p["name"]] if not s.IsActive]:
                        symbol.Activate()
                    new = self.fm.AddParameter(p["name"], group(p), self.choices[p["name"]][0][1].Category, False)
                    self.fm.SetDescription(new, p["tooltip"])
                elif p.get("shared"):
                    new = self.fm.AddParameter(ready[p["name"]][0], group(p), bool(p["instance"]))
                else:
                    new = self.fm.AddParameter(p["name"], group(p), kind(p), bool(p["instance"]))
                    self.fm.SetDescription(new, p["tooltip"])
                self.params[p["name"]], self.kinds[p["name"]] = new, p["kind"]
        finally:
            left = book.close()
            if left:
                self.refused.append({"call": u"Application.SharedParametersFilename", "error": left, "line": None, "step": self.step,
                                     "why": u"In Manage > Shared Parameters, pick your own file again: %s" % (book.before or u"none was set")})
        for p in shared:
            self.attempt(u"shared parameter " + p["name"], lambda p=p: self.check_shared(p, ready[p["name"]][1], kind(p)))
        self.values = R.values(self.recipe, self.family, self.family["types"][0]["name"])
        for p in self.family["parameters"]:
            if p["name"] in self.values:
                self.start(3, p["name"])
                self.set(p["name"], self.values[p["name"]])
        self.try_formulas()
        for p in self.family["parameters"]:
            if p["kind"] not in NO_NUMBER:
                self.note(u"Parameter", p["name"], value=self.values[p["name"]])
            else:
                self.note(u"Parameter", p["name"])
        about = self.family.get("description")
        if about:
            self.item = u"Description"
            self.fm.Set(self.fm.get_Parameter(DB.BuiltInParameter.ALL_MODEL_DESCRIPTION), about)

    def check_shared(self, p, mine, kind):
        """is the parameter in the family the office's own? A schedule reads it by its id."""
        off = office.differences(self.fm, p["name"], p["guid"], mine, kind)
        self.shared.append({"name": p["name"], "guid": p["guid"], "kind": p["kind"], "different": off})
        if off:
            raise BuildError(u"'%s' is not the shared parameter that the recipe names: %s." % (p["name"], u", ".join(off)))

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
        elif kind == u"family_type":
            self.fm.Set(p, [s for c, s in self.choices[name] if c == value][0].Id)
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
        return dict((n, self.read(n)) for n, kind in self.kinds.items() if kind not in NO_NUMBER)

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
                self.look_back(p, u"in the empty family")
            answers = dict((p["name"], self.read(p["name"])) for p in todo)
            self.ask_answers(todo)
        finally:
            trial.RollBack()
        for p in todo:
            self.item = p["name"]
            self.set(p["name"], answers[p["name"]])
        self.values.update(answers)

    def ask_answers(self, todo):
        """what every formula gives at every test size, before anything is drawn. The tests compare with it, so a
        formula that Revit drops later is noticed whatever Revit says about it. Asking must never stop a build: a size
        without its answers is marked in the tests, and then the result can't be PASS."""
        for case in R.cases(self.recipe, self.family):
            if case["skipped"]:
                continue
            self.item = u"answers for " + case["name"]
            sizes = R.values(self.recipe, self.family, case["type"])
            sizes.update(case["set"])
            try:
                for name in [p["name"] for p in self.family["parameters"] if p["name"] in sizes and p["kind"] not in NO_NUMBER]:
                    self.set(name, sizes[name])
                self.doc.Regenerate()
                got = dict((p["name"], self.read(p["name"])) for p in todo)
                if None not in got.values():
                    self.answers[case["name"]] = got
            except Exception as ex:
                self.note(u"No formula answers for " + case["name"], first_line(ex))

    def look_back(self, p, when):
        """write down what Revit gives back for a formula that has just gone in. False when Revit no longer has it.
        Looking must never stop a build: if it can't be read, the tests decide."""
        row = {"name": p["name"], "when": when, "asked": p["formula"], "text": u"", "determined": False, "value": None}
        self.formulas.append(row)
        try:
            row["value"] = rounded(self.read(p["name"]))
            now = self.fm.get_Parameter(p["name"])
            row["text"], row["determined"] = now.Formula or u"", bool(now.IsDeterminedByFormula)
        except Exception as ex:
            row["unread"] = first_line(ex)
            return True
        for word in ("CanAssignFormula", "IsReadOnly", "UserModifiable"):
            try:
                row[word] = bool(getattr(now, word))
            except Exception as ex:                  # nice to know, no more than that
                row[word] = first_line(ex)
        return bool(row["text"] or row["determined"])

    # -------------------------------------------------------------- 4 and 5. planes and dimensions
    def make_planes(self):
        self.at = R.planes(self.family, self.standards, self.values)
        reach = max([1500.0 if self.family["kind"] == "3d" else 300.0] + [1.5 * abs(p) for _, p in self.at.values()])
        given = R.given(self.family)
        if given:
            self.take_planes(given)
        for name, word in [r for r in R.references(self.family) if r[0] not in given]:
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
        self.hold_faces()

    def take_planes(self, given):
        """the planes at the sides of the template's own opening. The opening is locked to them, and they already have
        dimensions. Autodesk's reference says that what comes from a template can't be deleted by a script. So those
        dimensions stay: each is first brought to the recipe's size, and then gets the recipe's parameter as its label.
        Where Revit refuses that, the old one is left without a label or a lock and a new one does the work."""
        found, dims = self.all(DB.ReferencePlane), self.all(DB.Dimension)
        for name, word in sorted(given.items()):
            self.start(4, name)
            hit = [p for p in found if is_reference(p) == IS_REFERENCE[word]]
            if len(hit) != 1:
                raise BuildError(u"The template has %d planes whose Is Reference is %s. It should have one." % (len(hit), word))
            self.plane[name] = hit[0]
            self.rename(hit[0], name)
        origin = R.origin_planes(self.family, self.standards)
        for p in [p for p in self.family["planes"] if p.get("template_plane")]:
            names, size = p.get("pair") or [p["name"]], p["size"] if "pair" in p else p["distance"]
            self.start(4, u"%s, the template's own dimension" % size)
            if p.get("centred_on" if "pair" in p else "from") != origin[p["axis"]]:
                raise BuildError(u"The template measures %s from '%s', and the recipe doesn't." % (
                    u" and ".join(names), origin[p["axis"]]))
            ids = set(self.plane[n].Id.ToString() for n in names)
            if "pair" in p:
                middle = self.plane[p["centred_on"]].Id.ToString()
                equal = [d for d in dims if is_equal(d) and ids | set([middle]) == holds(d)]
                if len(equal) != 1:
                    raise BuildError(u"The template's own equal dimension across %s was not found." % u", ".join(names))
                self.kept.append((u"The template's equal dimension across " + u", ".join(names), equal[0], u"equal"))
            hit = [d for d in dims if label_of(d) is not None and ids <= holds(d)]
            if len(hit) != 1:
                raise BuildError(u"The template should have one dimension with a label for %s. It has %d." % (
                    u" and ".join(names), len(hit)))
            d, goal = hit[0], self.values[size]
            before = label_of(d).Definition.Name
            self.fm.Set(label_of(d), goal / MM)
            self.doc.Regenerate()
            self.planes_at(names, u"with the template's own %s at %.3f" % (before, goal))

            def relabel(clear):
                if clear:
                    d.FamilyLabel = None
                d.FamilyLabel = self.params[size]
                self.doc.Regenerate()
                if label_of(d) is None or label_of(d).Definition.Name != size:
                    raise BuildError(u"The template's dimension for %s didn't take the label '%s'." % (before, size))
                self.planes_at(names, u"after its dimension was labelled " + size)

            def replace():
                d.FamilyLabel = None
                if d.IsLocked:
                    d.IsLocked = False
                self.doc.Regenerate()
                self.one_dimension(p["axis"], names if "pair" in p else [p["from"]] + names, size, u"%s across %s" % (
                    size, u", ".join(names)))
                self.doc.Regenerate()
                self.planes_at(names, u"after a new dimension was labelled " + size)
            how, done, refused = self.first_of([(u"relabelled", lambda: relabel(False)), (u"cleared, then relabelled", lambda: relabel(True)),
                                                (u"left loose, with a new one beside it", replace)])
            if how < 2:
                self.kept.append((u"Dimension " + size, d, u"label"))
            self.note(u"The template's dimension '%s', %s%s" % (before, done, refused), size, value=goal)
        edges = self.opening_now()
        for name, word in sorted(given.items()):
            self.attempt(u"wall opening, " + word, lambda: self.followed(name, word, edges[word]))

    def followed(self, name, word, now):
        if abs(now - self.at[name][1]) > NEAR:
            raise BuildError(u"The %s of the template's wall opening is at %.3f mm. It should have followed '%s' to %.3f." % (
                word, now, name, self.at[name][1]))

    def planes_at(self, names, when):
        for n in names:
            if abs(self.where(n) - self.at[n][1]) > NEAR:
                raise BuildError(u"'%s' is at %.3f mm %s. It should be at %.3f." % (n, self.where(n), when, self.at[n][1]))

    def opening_now(self):
        """where the sides of the template's opening are, in mm."""
        o = self.opening or self.all(DB.Opening)[0]
        points = list(o.BoundaryRect) if o.IsRectBoundary else [c.GetEndPoint(i) for c in o.BoundaryCurves for i in (0, 1)]
        x, _, z = zip(*[self.from_zero(p) for p in points])
        out = {"left": min(x), "right": max(x), "top": max(z)}
        return out if self.opening is None else dict(out, bottom=min(z))

    def tidy(self):
        """what the template brings and this family doesn't use. None of it can cost the build: what Revit refuses is a
        hand step, and the report names it."""
        if not (R.given(self.family) or self.family.get("opening")):
            return
        self.start(12, u"what the template brings")
        for style, line in self.old_lines:
            self.one_of(u"a template line on " + style, u"Delete the lines on '%s' in the elevation views" % style, [
                (u"Deleted", lambda line=line: self.doc.Delete(line.Id)),
                (u"Hidden", lambda line=line: self.hide(line))])
        for name in self.drops("parameters"):
            p = self.fm.get_Parameter(name)
            if p is not None:
                self.one_of(name, u"Remove the parameter '%s' in Family Types" % name, [
                    (u"Template parameter removed", lambda p=p: self.fm.RemoveParameter(p))])
        for name in self.standards["templates"][self.family["template"]].get("zero") or []:
            p = self.fm.get_Parameter(name)
            if p is not None:                        # a formula, so nobody types a size that moves nothing
                self.one_of(name, u"Type 0 mm in the formula of '%s' in Family Types" % name, [
                    (u"Built-in size, formula 0 mm", lambda p=p: self.fm.SetFormula(p, u"0 mm")),
                    (u"Built-in size, set to 0", lambda p=p: self.fm.Set(p, 0.0))])

    def hide(self, line):
        p = line.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM)
        if p is None:
            raise BuildError(u"It has no Visible setting.")
        if not p.Set(0):
            raise BuildError(u"Revit doesn't let a script change its Visible setting.")

    def one_of(self, item, by_hand, ways):
        """do something that doesn't matter to the shape, one way or another, or make it a hand step."""
        self.item = item
        try:
            _, done, refused = self.first_of(ways)
            self.note(done + refused, item)
        except BuildError as ex:
            self.refused.append({"call": item, "error": first_line(ex), "line": None, "step": self.step, "why": by_hand})

    def first_of(self, ways):
        """(which one, its name, what was refused before it) of the first way that Revit takes. The others are undone.
        When Revit takes none, the error holds what it said to each."""
        said = []
        for i, (done, work) in enumerate(ways):
            trial = DB.SubTransaction(self.doc)
            trial.Start()
            try:
                work()
                self.doc.Regenerate()
                trial.Commit()
                return i, done, u". Refused before that: " + u" ".join(said) if said else u""
            except Exception as ex:
                if trial.GetStatus() == DB.TransactionStatus.Started:
                    trial.RollBack()
                if own_mistake(ex):
                    raise
                said.append(u"%s: %s" % (done, first_line(ex)))
        raise BuildError(u"Every way was refused. " + u" ".join(said))

    def make_dimensions(self):
        for p in self.family["planes"]:
            if p.get("template_plane") or p.get("template_face"):        # the template's own dimensions hold it, or the wall
                continue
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
        self.attempt(what, lambda: self.one_dimension(axis, names, label, what))

    def one_dimension(self, axis, names, label, what):
        self.dim_count[axis] += 1
        off = -(400.0 + 60.0 * self.dim_count[axis])
        a, b = self.at[names[0]][1], self.at[names[-1]][1]
        ends = {u"X": ((a, off, 0), (b, off, 0)), u"Y": ((off, a, 0), (off, b, 0)), u"Z": ((off, 0, a), (off, 0, b))}[axis]
        line = DB.Line.CreateBound(self.xyz(ends[0]), self.xyz(ends[1]))

        def across():
            refs = DB.ReferenceArray()
            for n in names:
                refs.Append(self.reference(n))
            return self.make.NewDimension(self.view(axis), line, refs)
        d = self.with_level(names, across)
        if label:
            d.FamilyLabel = self.params[label]
        else:
            d.AreSegmentsEqual = True
        self.kept.append((u"Dimension " + what, d, u"label" if label else u"equal"))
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
        for name in sorted(set(s["subcategory"] for s in self.family.get("solids", []) + self.family.get("lines", [])) | set(
                name for f in self.family.get("fills", []) for _, _, name in R.side_lines(f) if name)):
            self.start(6, name)
            style = styles[name]
            c = self.sub[name] = have.get(name) or self.new_subcategory(parent, name)
            self.pens(c, style)
            if style["cut"]:
                c.SetLineWeight(style["cut"], cut)
            if c.GetLineWeight(seen) != style["seen"] or style["cut"] and c.GetLineWeight(cut) != style["cut"]:
                raise BuildError(u"The pens of '%s' read back different from what was set." % name)
            self.note(u"Subcategory", name, seen=style["seen"], cut=style["cut"] or 0)
        for name in sorted(set(name for f in self.family.get("fills", []) for _, _, name in R.side_lines(f) if name)):
            self.start(6, name)
            try:
                self.first_of([(u"Line style for outlines", lambda: self.outline_style(name, styles[name]))])
                self.note(u"Line style for outlines", name, seen=styles[name]["seen"])
            except BuildError as ex:                 # drawing the outline tells the person what to do
                self.outline_styles.pop(name, None)
                self.note(first_line(ex), name)
                self.learn(u"whether a script can make a line style in a family", u"making %s under Lines" % name, first_line(ex))

    def type_planes(self):
        """give every reference plane the subcategory and colour of its type, so a person sees what it is for. Nothing hangs on it:
        what Revit refuses is written down, and never costs the build anything."""
        styles = (self.standards["object_styles"].get("reference_planes") or {}).get("types")
        if not styles:
            return
        self.start(6, u"the types of the reference planes")
        made, refused, new = {}, {}, []
        for name, kind in R.plane_types(self.family, self.standards):
            if kind not in styles or isinstance(self.plane[name], DB.Level):        # a level has no subcategory
                continue
            if kind not in made and kind not in refused:
                try:
                    self.first_of([(styles[kind]["subcategory"], lambda: made.update({kind: self.plane_style(styles[kind], new)}))])
                except BuildError as ex:
                    made.pop(kind, None)
                    refused[kind] = first_line(ex).split(u": ", 1)[-1]
            read = refused.get(kind)
            if read is None:
                try:
                    self.first_of([(u"Subcategory", lambda: self.type_plane(self.plane[name], made[kind]))])
                    read = styles[kind]["subcategory"]
                except BuildError as ex:
                    read = first_line(ex).split(u": ", 1)[-1]
            self.plane_types.append({"plane": name, "type": kind, "wanted": styles[kind]["subcategory"], "read": read})
        for kind in sorted(made):
            if not [p for p in self.plane_types if p["type"] == kind and p["read"] == p["wanted"]]:
                if styles[kind]["subcategory"] in new:         # no plane took it, so it has no use here nor in a project
                    try:
                        self.first_of([(u"taking it out again", lambda: self.doc.Delete(made[kind].Id))])
                    except BuildError:
                        pass
                made.pop(kind)
        looks = dict((kind, self.look_of(made[kind])) for kind in made)
        for p in self.plane_types:
            p.update(looks.get(p["type"]) or {})
        kept = []
        for kind in sorted(made):
            dashes = styles[kind].get("pattern")
            if dashes and DB.LinePatternElement.GetLinePatternElementByName(self.doc, dashes) is None:
                kept.append(u"%s keeps the dashes Revit gives it: this file has no line pattern called '%s'." % (styles[kind]["subcategory"], dashes))
            elif dashes and looks[kind] and looks[kind]["pattern"] != dashes:
                kept.append(u"%s was given the dashes '%s' and reads back %s." % (styles[kind]["subcategory"], dashes, looks[kind]["pattern"] or u"none"))
        said = sorted(set(p["read"] for p in self.plane_types if p["read"] != p["wanted"]))
        wanted = u"set, and read back the same."
        self.learn(u"whether a script can give a reference plane its subcategory", u"the subcategory of %d planes" % len(self.plane_types),
                   u" ".join([u" ".join(said) or wanted] + kept), wanted)

    def look_of(self, c):
        """the colour and the dashes as Revit gives them back."""
        try:
            dash = self.doc.GetElement(c.GetLinePatternId(DB.GraphicsStyleType.Projection))
            return {"colour": [int(c.LineColor.Red), int(c.LineColor.Green), int(c.LineColor.Blue)], "pattern": None if dash is None else name_of(dash)}
        except Exception as ex:
            if own_mistake(ex):
                raise
            return {}

    def plane_style(self, style, new):
        parent = DB.Category.GetCategory(self.doc, DB.BuiltInCategory.OST_CLines)
        if parent is None:
            raise BuildError(u"This family has no Reference Planes category.")
        c = ([s for s in parent.SubCategories if name_of(s) == style["subcategory"]] or [None])[0]
        if c is None:
            c = self.new_subcategory(parent, style["subcategory"])
            new.append(style["subcategory"])
        c.LineColor = DB.Color(*style["colour"])
        dash = DB.LinePatternElement.GetLinePatternElementByName(self.doc, style["pattern"]) if style.get("pattern") else None
        if dash is not None:                         # without it the plane keeps Revit's own dashes, and its colour is what counts
            c.SetLinePatternId(dash.Id, DB.GraphicsStyleType.Projection)
        if style.get("seen"):
            c.SetLineWeight(style["seen"], DB.GraphicsStyleType.Projection)
        return c

    def type_plane(self, plane, c):
        p = plane.get_Parameter(DB.BuiltInParameter.CLINE_SUBCATEGORY) or plane.LookupParameter("Subcategory")
        if p is None or p.IsReadOnly:
            raise BuildError(u"The plane has no Subcategory setting that a script can change.")
        p.Set(c.Id)
        if not p.AsElementId() == c.Id:
            raise BuildError(u"It was set to '%s' and reads back as something else." % name_of(c))

    def outline_style(self, name, style):
        """the same name under Lines. Revit offers a fill's outline only the names there (seen on 2026-12-28)."""
        lines = DB.Category.GetCategory(self.doc, DB.BuiltInCategory.OST_Lines)
        if lines is None:
            raise BuildError(u"This family has no Lines category.")
        c = ([s for s in lines.SubCategories if name_of(s) == name] or [None])[0] or self.new_subcategory(lines, name)
        self.pens(c, style)
        self.outline_styles[name] = c

    def pens(self, c, style):
        c.SetLineWeight(style["seen"], DB.GraphicsStyleType.Projection)
        c.LineColor = DB.Color(*style["colour"])
        c.SetLinePatternId(self.pattern(style["pattern"]), DB.GraphicsStyleType.Projection)

    def new_subcategory(self, parent, name):
        """a category may have one built in that wasn't listed. Then making it is refused, and it is there after all."""
        try:
            return self.doc.Settings.Categories.NewSubcategory(parent, name)
        except Exception as ex:
            hit = [] if own_mistake(ex) else [c for c in parent.SubCategories if name_of(c) == name]
            if not hit:
                raise
            return hit[0]

    def pattern(self, name):
        if name == u"Solid":
            return DB.LinePatternElement.GetSolidPatternId()
        hit = DB.LinePatternElement.GetLinePatternElementByName(self.doc, name)
        if hit is None:
            sub = self.item
            if u"The line pattern of " + sub not in [x["call"] for x in self.refused]:      # said once, for a fill's own line style too
                self.refused.append({"call": u"The line pattern of " + sub, "error": u"This template has no line pattern called '%s'." % name,
                                     "line": None, "step": self.step, "why": u"'%s' was drawn solid. In Manage > Object Styles, set its "
                                     u"line pattern to %s" % (sub, name)})
            return DB.LinePatternElement.GetSolidPatternId()
        return hit.Id

    def make_fill_types(self):
        """a hatch for every fill. The template has no hatch of its own, so its lines come from the standards."""
        named = self.standards["object_styles"]["categories"][self.family["category"]].get("fill_types", {})
        for name in sorted(set(f["fill_type"] for f in self.family.get("fills", []))):
            self.start(6, name)
            if name not in named:
                raise BuildError(u"The standards have no fill type called '%s'." % name)
            have = dict((name_of(t), t) for t in self.all(DB.FilledRegionType))
            if not have:
                raise BuildError(u"This template has no filled region type to copy.")
            if named[name].get("pattern", u"<Solid fill>") != u"<Solid fill>" and not named[name].get("grids"):
                raise BuildError(u"The standards name the pattern '%s' for %s, but don't say how to draw it." % (named[name]["pattern"], name))
            t = have.get(name) or have[sorted(have)[0]].Duplicate(name)
            self.fill_types[name] = t
            self.attempt(name, lambda: self.colour_in(t, name, named[name]))

    def colour_in(self, t, name, style):
        if not t.IsMasking and t.IsValidMasking(True):       # first: without it a family's type takes no solid pattern
            t.IsMasking = True                       # in a project a family's fill always hides what lies behind it
        t.ForegroundPatternId = self.hatch(name, style)
        t.ForegroundPatternColor = DB.Color(*style.get("colour") or [0, 0, 0])
        tone = style.get("background")               # a light tone behind the hatch. Without one it is white
        t.BackgroundPatternId = self.hatch(name, {}) if tone else DB.ElementId.InvalidElementId
        if tone:
            t.BackgroundPatternColor = DB.Color(*tone)
        t.LineWeight = style.get("pen") or 1
        self.note(u"Fill type", name, pen=style.get("pen") or 1)

    def hatch(self, name, style):
        """the id of the fill type's own pattern, under the name the standards give. A type without lines is solid."""
        there = self.all(DB.FillPatternElement)
        name = style.get("pattern") or name
        hit = [e for e in there if (name_of(e) == name if style.get("grids") else e.GetFillPattern().IsSolidFill)]
        if hit:
            return hit[0].Id
        if not style.get("grids"):
            raise BuildError(u"This template has no solid fill.")
        lines = []
        for g in style["grids"]:                     # radians: so Autodesk's own example passes them, and so Revit gives them back
            turn, by = math.radians(g["angle"]), g.get("across", 0) / MM
            line = DB.FillGrid(turn, g["spacing"] / MM)
            line.Origin = DB.UV(-by * math.sin(turn), by * math.cos(turn))
            lines.append(line)
        p = DB.FillPattern(name, DB.FillPatternTarget.Drafting, DB.FillPatternHostOrientation.ToView)
        p.SetFillGrids(lines)
        made = DB.FillPatternElement.Create(self.doc, p)
        got = [(g.Angle, g.Offset * MM) for g in made.GetFillPattern().GetFillGrids()]
        if len(got) != len(lines) or max(max(abs(a - math.radians(g["angle"])), abs(gap - g["spacing"]))
                                         for (a, gap), g in zip(got, style["grids"])) > 0.001:
            raise BuildError(u"The hatch reads back as %s, not as it was made." % [(rounded(a), rounded(gap)) for a, gap in got])
        self.note(u"Pattern", name, sets=len(lines), **{"angle in Revit": rounded(got[0][0])})
        return made.Id

    # -------------------------------------------------------------- 7. solids
    def make_solids(self):
        for s in self.family.get("solids", []):
            self.start(7, s["name"])
            shape = R.outline(s, self.recipe["sizes"])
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
            self.solids[s["name"]] = (s, shape, solid)
            self.attempt(u"%s, material %s" % (s["name"], s["material"]), lambda: self.link(
                solid.get_Parameter(DB.BuiltInParameter.MATERIAL_ID_PARAM), s["material"], u"its material"))
        self.start(7, u"measuring the new solids")
        self.doc.Regenerate()
        for s in self.family.get("solids", []):
            self.item = s["name"]
            size = self.solid_box(s["name"], self.look_at(s["name"]))
            want = self.wanted_box(self.solids[s["name"]][1], self.at)
            if off_by(size, want) > NEAR:
                raise BuildError(u"'%s' came out at %s. It should be at %s." % (
                    s["name"], [rounded(v) for v in size], [rounded(v) for v in want]))
            self.check_hollow(s["name"], self.solids[s["name"]][1])
            self.note(u"Solid", s["name"], **dict((k, v) for k, v in zip(
                ("min x", "max x", "min y", "max y", "min z", "max z"), size)))

    def make_fills(self):
        """2D: before the lines, so the lines lie on top."""
        for f in self.here("fills"):
            self.start(7, f["name"])
            shape, loops = R.region(f, self.recipe["sizes"]), []
            for loop in shape["loops"]:
                loops.append(DB.CurveLoop())
                for c in self.curves(loop, shape):
                    loops[-1].Append(c)
            region = DB.FilledRegion.Create(self.doc, self.fill_types[f["fill_type"]].Id, self.plan.Id, loops)
            self.fills[f["name"]] = (f, shape, region)
        if self.here("fills"):
            self.doc.Regenerate()
        for f, shape, region in self.in_layer(self.fills, "fills"):
            self.start(7, f["name"])
            faults = []
            self.fill_now(f, shape, region, self.at, {}, faults)
            if faults:
                raise BuildError(faults[0])
            self.note(u"Fill of " + f["fill_type"], f["name"], sides=sum(len(l["sides"]) for l in shape["loops"]))

    def draw_outline(self, f, shape, region):
        """a fill draws its own outline. Revit has one call, for all its sides. A side on another line is changed in the
        fill's sketch, which nobody has seen Revit take in a family."""
        main = None if f.get("subcategory") in (None, u"none") else f["subcategory"]
        by_hand, called = OUTLINE_BY_HAND, lambda name: name or u"<Invisible lines>"
        self.one_of(f["name"] + u", outline", by_hand % (f["name"], u"its lines", called(main)), [
            (u"Outline drawn as " + called(main), lambda: region.SetLineStyleId(self.line_style(main, True))),
            (u"Outline drawn side by side as " + called(main), lambda: [
                self.draw_side(f, shape["loops"][hole], i, region, main) for hole, i, _ in R.side_lines(f)])])
        for hole, i, name in R.side_lines(f):
            if name != main:
                loop, before = shape["loops"][hole], len(self.refused)
                side = loop["sides"][i]["id"].split(u"/")[1]
                self.one_of(u"%s/%s, outline" % (f["name"], side), by_hand % (f["name"], side, called(name)), [
                    (u"Side drawn as " + called(name), lambda: self.draw_side(f, loop, i, region, name))])
                if name is None and len(self.refused) > before:      # a line too many is only a remark, not work for a person
                    self.outlines.append(u"%s, %s keeps its line. Revit refused to hide it: %s" % (f["name"], side, self.refused.pop()["error"]))

    def learn(self, settles, asked, answer, expected=None):
        self.learned.append({"settles": settles, "expected": expected, "asked": asked, "answer": answer})

    def learn_lines(self, f, region):
        """only to learn from, when an outline didn't take its line: what does one line of the fill's sketch accept?"""
        why = u"which line a person or a script can give the outline of a fill"
        if why in [q["settles"] for q in self.learned]:
            return

        def subcategory(line):
            p = line.LookupParameter("Subcategory")
            return u"no such setting" if p is None else u"%s%s" % (p.AsValueString() or u"nothing", u", read only" if p.IsReadOnly else u"")
        for asked, look in ((u"the lines it accepts", lambda line: u", ".join(sorted(name_of(self.doc.GetElement(i)) for i in line.GetLineStyleIds()))),
                            (u"its Subcategory in Properties", subcategory)):
            try:
                answer = look(self.sketch_lines(f["name"], region)[0])
            except Exception as ex:                  # an answer too, whatever it is
                answer = first_line(ex)
            self.learn(why, u"one line in the sketch of %s: %s" % (f["name"], asked), answer or u"nothing")

    def draw_side(self, f, loop, i, region, name):
        line = self.side_line(f, loop, i, region)
        line.LineStyle = self.doc.GetElement(self.line_style(name))
        if name and name_of(line.LineStyle) != name:
            raise BuildError(u"Revit said nothing, but kept the line on %s." % name_of(line.LineStyle))

    def side_line(self, f, loop, i, region):
        """the line in a fill's sketch that draws one side."""
        points = R.corner_points(loop, self.at)
        ends, bent = (points[i], points[(i + 1) % len(points)]), loop["corners"][i]["arc"] is not None
        for line in self.sketch_lines(f["name"], region):
            c = line.GeometryCurve
            if isinstance(c, DB.Arc) == bent and same_ends([(p.X * MM, p.Y * MM) for p in (c.GetEndPoint(0), c.GetEndPoint(1))], ends):
                return line
        raise BuildError(u"Its sketch gives no line for it.")

    def line_style(self, name, whole=False):
        """the id of a line name's style, or of Revit's invisible one. whole = for a fill's whole outline: it has to be one
        that Revit offers for that."""
        offered = [self.doc.GetElement(i) for i in DB.FilledRegion.GetValidLineStyleIdsForFilledRegion(self.doc)]
        if name:
            style = self.outline_styles.get(name, self.sub[name]).GetGraphicsStyle(DB.GraphicsStyleType.Projection)
            if style is None:
                raise BuildError(u"Revit gives no line style for %s." % name)
            hit = [s for s in offered if s.Id == style.Id] or [s for s in offered if name_of(s) == name]
            if whole and not hit:
                raise BuildError(u"Revit doesn't offer %s for a fill's outline. It offers: %s." % (
                    name, u", ".join(sorted(name_of(s) for s in offered)) or u"nothing"))
            return hit[0].Id if hit else style.Id
        for style in offered:
            c = style.GraphicsStyleCategory
            if name_of(style) == u"<Invisible lines>" or c is not None and c.Id == DB.ElementId(DB.BuiltInCategory.OST_InvisibleLines):
                return style.Id
        raise BuildError(u"This template doesn't offer invisible lines for a fill.")

    def fill_now(self, f, shape, region, want, numbers, faults):
        """writes where every corner of a fill is, and gives {lock id: mm} for its sides."""
        name, points, bends, count = f["name"], set(), [], 0
        for loop in region.GetBoundaries():
            for c in loop:
                count += 1
                points.update(tuple(rounded(v * MM) for v in (p.X, p.Y)) for p in (c.GetEndPoint(0), c.GetEndPoint(1)))
                if isinstance(c, DB.Arc):
                    m = c.Evaluate(0.5, True)
                    bends.append((m.X * MM, m.Y * MM, c.Center.X * MM, c.Center.Y * MM, c.Radius * MM))
        goal = sum(len(l["sides"]) for l in shape["loops"])
        if count != goal:
            faults.append(u"%s has %d sides. It should have %d." % (name, count, goal))
            return {}
        out = self.pair_corners(name, shape, [points], want, numbers, faults)
        arcs = [(loop, i, R.side_middle(loop, i, shape["flat"], want)) for loop in shape["loops"] if out
                for i, c in enumerate(loop["corners"]) if c["arc"]]
        off, used, done = lambda p, m: max(abs(p[0] - m[0]), abs(p[1] - m[1])), set(), set()
        for miss, n, j in sorted((off(p, m), n, j) for n, (_, _, m) in enumerate(arcs) for j, p in enumerate(bends)):
            if n in done or j in used:               # each arc has its own measured one, the nearest that is left
                continue
            done.add(n)
            used.add(j)
            (loop, i, _), now = arcs[n], bends[j]
            key = loop["sides"][i]["id"]
            out[key] = max(miss, out[key])           # as far off as its ends, or as the middle of the curve
            if R.about(loop["corners"][i]["arc"]):
                out.update((u"%s centre %s" % (key, axis), v) for axis, v in zip(shape["flat"], now[2:4]))
                numbers[u"circle:%s:%s%s:radius" % (name, u"hole %d:" % loop["hole"] if loop["hole"] else u"", u"side %d" % (i + 1))] = rounded(now[4])
        for n, (loop, i, m) in enumerate(arcs):
            if n not in done:                        # Revit drew something straight there
                a, b = [R.corner_points(loop, want)[k % len(loop["corners"])] for k in (i, i + 1)]
                out[loop["sides"][i]["id"]] = max(off([(a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0], m), out[loop["sides"][i]["id"]])
        return out

    def make_lines(self):
        """a line or an arc runs between two crossings of planes. A circle sits on one. In a 3D family they are symbolic
        lines: Revit shows one only in the views that look straight at its plane."""
        if not self.here("lines"):
            return
        self.doc.Regenerate()                        # the new subcategories need a line style first
        for l in self.here("lines"):
            self.start(7, l["name"])
            curve = self.curve_of(l, R.line_shape(l, self.at, self.recipe["sizes"]))
            style = self.sub[l["subcategory"]].GetGraphicsStyle(DB.GraphicsStyleType.Projection)
            if l.get("on"):
                line = self.make.NewSymbolicCurve(curve, self.sketch_on(l))
                line.Subcategory = style
            else:
                line = self.make.NewDetailCurve(self.plan, curve)
                line.LineStyle = style
                now = line.LineStyle
                if now is None or now.Id != style.Id and name_of(now) != l["subcategory"]:
                    self.refused.append({"call": l["name"] + u", line", "line": None, "step": self.step,
                                         "error": u"Revit took %s without a word, but reads %s." % (l["subcategory"], u"nothing" if now is None else name_of(now)),
                                         "why": u"Select '%s' and set its Subcategory to %s in Properties" % (l["name"], l["subcategory"])})
            self.lines[l["name"]] = (l, line)
        self.start(7, u"measuring the new lines")
        self.doc.Regenerate()
        for l, line in self.in_layer(self.lines, "lines"):
            self.item = l["name"]
            want = R.line_shape(l, self.at, self.recipe["sizes"])
            if l.get("arc"):
                a, b = [max(abs(v - w) for v, w in zip(p, want["ends"][0])) for p in self.ends_of(l, line)]
                if b < a:
                    self.reversed.add(l["name"])
                    self.note(u"Revit runs this arc the other way round", l["name"])
            spots = self.line_now(l, line)
            for key, plane, _, _ in R.line_holds(l):
                if max(abs(v - self.at[plane][1]) for v in spots[key]) > NEAR:
                    raise BuildError(u"'%s' came out at %s mm. It should be at %.3f, on '%s'." % (
                        key, [rounded(v) for v in spots[key]], self.at[plane][1], plane))
            if l.get("on") and abs(self.depth_now(l, line, self.at) - self.at[l["on"]][1]) > NEAR:
                raise BuildError(u"'%s' came out at %.3f mm. It should be at %.3f, on '%s'." % (
                    l["name"], self.depth_now(l, line, self.at), self.at[l["on"]][1], l["on"]))
            radius, bent = self.bend_now(l, line, want)
            if want["radius"] and max(abs(radius - want["radius"]), bent) > NEAR:
                raise BuildError(u"'%s' came out with a radius of %.3f mm, %.3f mm from its curve. The radius should be %s." % (
                    l["name"], radius, bent, flat(want["radius"])))
            told = dict(radius=rounded(radius)) if want["radius"] else {}
            for word, p in zip((u"from", u"to"), self.ends_of(l, line)) if want["ends"] else [(u"centre", want["centre"])]:
                told.update(zip([word + u" " + a.lower() for a in R.line_axes(l)], p))
            self.note(u"Circle" if want["centre"] else u"Arc" if l.get("arc") else u"Line", l["name"], **told)

    def sketch_on(self, l):
        """a sketch plane made from the plane or the level itself, so the line should stay on it when it moves."""
        axis = self.at[l["on"]][0]
        if axis in R.line_axes(l):
            raise BuildError(u"The points of '%s' use %s, but '%s' is square to %s." % (l["name"], axis, l["on"], axis))
        return DB.SketchPlane.Create(self.doc, self.plane[l["on"]].Id)

    def depth_now(self, l, line, at):
        """where a line of a 3D family lies along the axis of the plane it is drawn on, in mm. Of its two ends, the worse."""
        c, (axis, goal) = line.GeometryCurve, at[l["on"]]
        spots = [c.Center] if l.get("circle") else [c.GetEndPoint(0), c.GetEndPoint(1)]
        return max([{u"X": p.X, u"Y": p.Y, u"Z": p.Z}[axis] * MM for p in spots], key=lambda v: abs(v - goal))

    def flat_spot(self, l, p):
        """a point of Revit's in mm, in the line's own two axes."""
        return tuple({u"X": p.X, u"Y": p.Y, u"Z": p.Z}[a] * MM for a in R.line_axes(l))

    def curve_of(self, l, shape):
        """the line, arc or circle, for Revit."""
        both = R.line_axes(l)

        def spot(pair):
            p = dict(zip(both, pair))
            if l.get("on"):
                p[self.at[l["on"]][0]] = self.at[l["on"]][1]
            return self.xyz([p.get(a, 0.0) for a in R.AXES])
        if shape["centre"]:
            x, y = [{u"X": DB.XYZ.BasisX, u"Y": DB.XYZ.BasisY, u"Z": DB.XYZ.BasisZ}[a] for a in both]
            return DB.Arc.Create(spot(shape["centre"]), shape["radius"] / MM, 0.0, 2 * math.pi, x, y)
        a, b = shape["ends"]
        if shape["middle"]:
            return DB.Arc.Create(spot(a), spot(b), spot(shape["middle"]))
        return DB.Line.CreateBound(spot(a), spot(b))

    def ends_of(self, l, line):
        """its two ends in mm, in the recipe's order."""
        c = line.GeometryCurve
        ends = [self.flat_spot(l, p) for p in (c.GetEndPoint(0), c.GetEndPoint(1))]
        return ends[::-1] if l["name"] in self.reversed else ends

    def bend_now(self, l, line, want):
        """(radius, how far the middle of an arc is from where it should be), in mm. A straight line has neither."""
        if not want["radius"]:
            return None, 0.0
        c = line.GeometryCurve
        if want["centre"]:
            return c.Radius * MM, 0.0
        return c.Radius * MM, max(abs(v - w) for v, w in zip(self.flat_spot(l, c.Evaluate(0.5, True)), want["middle"]))

    def line_now(self, l, line):
        """{lock id: where what it holds is now, in mm}. A whole line has two places, one for each end."""
        both = R.line_axes(l)
        if l.get("circle"):
            c = self.flat_spot(l, line.GeometryCurve.Center)
            return dict((key, [c[both.index(axis)]]) for key, _, _, axis in R.line_holds(l))
        ends, out = self.ends_of(l, line), {}
        c = line.GeometryCurve.Center if l.get("arc") and l["arc"].get("about") else None
        for key, _, _, axis in R.line_holds(l):
            part = key.split(u"/")[-1].split(u" ")[0]
            if part == u"centre":
                out[key] = [self.flat_spot(l, c)[both.index(axis)]]
                continue
            out[key] = [p[both.index(axis)] for p in {u"line": ends, u"start": ends[:1], u"end": ends[1:]}[part]]
        return out

    def check_hollow(self, name, shape):
        """an inner outline has to make a hole. Its volume shows it, whatever the faces look like."""
        if len(shape["loops"]) < 2 or [1 for loop in shape["loops"] for c in loop["corners"] if c["arc"]]:
            return
        areas = [abs(area_of(R.corner_points(loop, self.at))) if loop["circle"] is None else math.pi * loop["circle"] ** 2
                 for loop in shape["loops"]]
        long = self.at[shape["between"][1]][1] - self.at[shape["between"][0]][1]
        want, now = (areas[0] - sum(areas[1:])) * long, self.look_at(name)["volume"]
        if abs(now - want) > 0.001 * want:
            raise BuildError(u"The inner outline of '%s' didn't make a hole: its volume is %.0f mm3, not %.0f." % (name, now, want))
        self.note(u"Hollow", name, volume=now)

    def profile(self, shape):
        """the outline as Revit's list of lines, on the sketch plane through the origin."""
        loops = DB.CurveArrArray()
        for loop in shape["loops"]:
            lines = DB.CurveArray()
            for c in self.curves(loop, shape):
                lines.Append(c)
            loops.Append(lines)
        return loops

    def curves(self, loop, shape):
        flat_axes = [R.AXES.index(a) for a in shape["flat"]]

        def on_sketch(pair):
            p = [0.0, 0.0, 0.0]
            p[flat_axes[0]], p[flat_axes[1]] = pair
            return self.xyz(p)
        if loop["circle"] is not None:               # one full circle. Revit makes two round faces of it
            a, b = [[DB.XYZ.BasisX, DB.XYZ.BasisY, DB.XYZ.BasisZ][i] for i in flat_axes]
            return [DB.Arc.Create(on_sketch(R.centre(loop, self.at)), loop["circle"] / MM, 0.0, 2 * math.pi, a, b)]
        points, out = R.corner_points(loop, self.at), []
        for i, c in enumerate(loop["corners"]):
            a, b = points[i], points[(i + 1) % len(points)]
            if c["arc"]:
                out.append(DB.Arc.Create(on_sketch(a), on_sketch(b), on_sketch(R.side_middle(loop, i, shape["flat"], self.at))))
            else:
                out.append(DB.Line.CreateBound(on_sketch(a), on_sketch(b)))
        return out

    def wanted_box(self, shape, at):
        """[min x, max x, min y, max y, min z, max z] in mm, from the planes."""
        out = dict(zip(shape["flat"], R.reach(shape, at)))
        out[shape["along"]] = [at[n][1] for n in shape["between"]]
        return out[u"X"] + out[u"Y"] + out[u"Z"]

    def look_at(self, name):
        """what Revit draws for a solid. If it draws nothing, as it may for a part that is hidden or shows only in finer
        views, it is asked for hidden shapes too."""
        look = self.shape_of(name, False)
        if look["volume"]:
            return look
        look = self.shape_of(name, True)
        if look["volume"]:
            self.found_hidden.add(name)
        return look

    def shape_of(self, name, hidden):
        """{"faces": [(axis, direction, mm, reference)], "points": [[x, y, z] mm] at the ends of every edge, "bulge": the
        same for the furthest points of every arc, "circles": [(mm along the solid, [centre, centre], radius)], "volume"}.
        The two points where Revit cuts a circle are not corners."""
        s, shape, element = self.solids[name]
        k, flat_axes = R.AXES.index(shape["along"]), [R.AXES.index(a) for a in shape["flat"]]
        options = DB.Options()
        options.ComputeReferences = True
        options.IncludeNonVisibleObjects = hidden
        options.DetailLevel = getattr(DB.ViewDetailLevel, str((s.get("detail") or [u"fine"])[-1]).capitalize())
        out = {"faces": [], "points": [], "bulge": [], "circles": [], "volume": 0.0}
        rounds, cuts = {}, set()
        for g in element.get_Geometry(options) or []:
            if not isinstance(g, DB.Solid) or g.Volume <= 0:
                continue
            out["volume"] += g.Volume * MM ** 3
            for f in g.Faces:
                if not isinstance(f, DB.PlanarFace):
                    continue
                n, o = f.FaceNormal, f.Origin
                for axis, along, mm in zip(R.AXES, (n.X, n.Y, n.Z), (o.X, o.Y, o.Z)):
                    if abs(along) > 0.999999:
                        out["faces"].append((axis, 1 if along > 0 else -1, mm * MM, f.Reference))
            for e in g.Edges:
                c = e.AsCurve()
                if isinstance(c, DB.Arc):
                    m = c.Center
                    m = [m.X * MM, m.Y * MM, m.Z * MM]
                    key = tuple(rounded(v) for v in [m[k]] + [m[i] for i in flat_axes] + [c.Radius * MM])
                    rounds.setdefault(key, []).append(c)
                    if not c.IsBound:                # a whole circle in one edge has no ends
                        continue
                a, b = [[p.X * MM, p.Y * MM, p.Z * MM] for p in (c.GetEndPoint(0), c.GetEndPoint(1))]
                out["points"] += [a, b]
                if isinstance(c, DB.Arc):
                    m = c.Evaluate(0.5, True)
                    m = (m.X * MM, m.Y * MM, m.Z * MM)
                    for pair in R.arc_reach(*[[p[i] for i in flat_axes] for p in (a, m, b)]):
                        p = [a[k]] * 3
                        p[flat_axes[0]], p[flat_axes[1]] = pair
                        out["bulge"].append(p)
        for (along, u, v, radius), arcs in sorted(rounds.items()):
            if not arcs[0].IsBound or sum(c.Length for c in arcs) * MM > 2 * math.pi * radius - NEAR:
                out["circles"].append((along, [u, v], radius))
                for du, dv in ((radius, radius), (-radius, -radius)):
                    p = [along] * 3
                    p[flat_axes[0]], p[flat_axes[1]] = u + du, v + dv
                    out["bulge"].append(p)
                cuts.update(tuple(rounded(v * MM) for v in (p.X, p.Y, p.Z)) for c in arcs if c.IsBound
                            for p in (c.GetEndPoint(0), c.GetEndPoint(1)))
        out["points"] = [p for p in out["points"] if tuple(rounded(v) for v in p) not in cuts]
        return out

    def solid_box(self, name, look):
        if not look["volume"]:
            raise BuildError(u"Revit gave no shape for '%s', so it can't be measured." % name)
        out, every = [], look["points"] + look["bulge"]
        for i in (0, 1, 2):
            out += [min(p[i] for p in every), max(p[i] for p in every)]
        return out

    # -------------------------------------------------------------- 8. locks
    def facing(self, name, at):
        """[(lock id, axis, direction the face looks, where it should be in mm, plane)] for both ends and every side
        that is square to an axis. A side that no plane holds has None as its id, but its face still has to be counted."""
        _, shape, _ = self.solids[name]
        out = [(u"%s/%s" % (name, side), shape["along"], way, at[plane][1], plane)
               for side, way, plane in zip(R.SIDES[shape["along"]], (-1, 1), shape["between"])]
        for loop in [l for l in shape["loops"] if l["circle"] is None]:
            points = R.corner_points(loop, at)
            n, area = len(points), area_of(points)
            if loop["hole"]:
                area = -area                         # the faces of a hole look into it
            for i, side in enumerate(loop["sides"]):
                a, b, k = points[i], points[(i + 1) % n], side["k"]
                if side["plane"] is None:
                    level = [j for j in (0, 1) if abs(a[j] - b[j]) < 1e-6]
                    if side["held_by"] == u"arc" or not level:
                        continue
                    k = level[0]
                way = (b[1] - a[1]) if k == 0 else (a[0] - b[0])
                out.append((side["plane"] and side["id"], shape["flat"][k], 1 if way * area > 0 else -1, a[k], side["plane"]))
        return out

    def make_locks(self):
        for s in self.family.get("solids", []) if self.layer == self.layers[0] else []:
            self.start(8, s["name"])
            self.doc.Regenerate()                    # the locks of the solid before this one
            faces = self.look_at(s["name"])["faces"]
            for key, axis, way, _, plane in sorted(f for f in self.facing(s["name"], self.at) if f[0]):
                self.attempt(u"%s to %s" % (key, plane), lambda: self.lock_face(faces, key, axis, way, plane))
            _, shape, solid = self.solids[s["name"]]
            for loop in [l for l in shape["loops"] if l["circle"] is not None]:
                spots = self.allow(loop["sides"][0]["id"], loop["sides"][0]["id"], lambda: self.centres_of(loop, shape, solid))
                for side in loop["sides"] if spots else []:
                    self.allow(side["id"], u"%s to %s" % (side["id"], side["plane"]), lambda: self.lock_centre(shape, side, spots))
            self.hold_slants(s, shape, solid)
        for f, shape, region in self.in_layer(self.fills, "fills"):
            self.start(8, f["name"])
            self.doc.Regenerate()
            edges = self.edges_of(region)
            for loop in shape["loops"]:
                points = R.corner_points(loop, self.at)
                for i, side in enumerate(loop["sides"]):
                    if side["held_by"] == u"fill_edge":
                        ends = points[i], points[(i + 1) % len(points)]
                        self.attempt(u"%s to %s" % (side["id"], side["plane"]), lambda: self.lock_edge(edges, ends, side))
            self.hold_ends(f, shape, region, edges)
            self.hold_rounds(f, shape, region)
            refused = len(self.refused)
            self.draw_outline(f, shape, region)
            after, drawn = -1, []
            try:                                     # only to learn from: the locks are in
                now = self.edges_of(region)
                after = len([e for e in now if e[2] is not None])
                drawn = [self.doc.GetElement(e[3].GraphicsStyleId) for e in now]
            except Exception as ex:
                if own_mistake(ex):
                    raise
            if f.get("subcategory"):
                self.outlines.append(u"%s, drawn as %s" % (f["name"], u", ".join(sorted(set(
                    u"nothing" if s is None else name_of(s) for s in drawn))) or u"something Revit can't name"))
            read = sorted(set(name_of(s) for s in drawn if s is not None))
            lost = sorted(set(name for _, _, name in R.side_lines(f) if name and name not in read))
            if lost and read and None not in drawn and len(self.refused) == refused:     # Revit raised nothing, and kept its own line
                self.refused.append({"call": f["name"] + u", outline", "line": None, "step": self.step,
                                     "error": u"Revit took %s without a word, but draws %s." % (u", ".join(lost), u", ".join(read)),
                                     "why": OUTLINE_BY_HAND % (f["name"], u"its lines", u", ".join(lost))})
            if len(self.refused) > refused:
                self.learn_lines(f, region)
            self.note(u"Edges that can be locked", f["name"], after=after, before=len([e for e in edges if e[2] is not None]))
        for l, line in self.in_layer(self.lines, "lines"):
            self.start(8, l["name"])
            self.doc.Regenerate()
            before = len(self.without)
            for key, plane, how, axis in R.line_holds(l):
                if l.get("circle") or how != u"centre":
                    self.allow(key, u"%s to %s" % (key, plane), lambda: self.lock_line(l, line, key, plane, axis), l.get("on"))
            if l.get("arc") and l["arc"].get("about"):
                self.hold_centre(l, line)
            if l.get("on") and [w for w in self.without[before:] if l.get("circle") or not R.is_open(self.family, w["id"])]:
                self.leave_out(l, line, before)
        self.start(8, u"checking that nothing moved")
        self.doc.Regenerate()
        self.check_planes(self.values, u"after the locks")

    def lock_face(self, faces, key, axis, way, plane):
        hit = [f for f in faces if f[:2] == (axis, way) and abs(f[2] - self.at[plane][1]) <= NEAR]
        if not hit:
            raise BuildError(u"No face of '%s' lies on '%s', so it can't be locked." % (key.split(u"/")[0], plane))
        faces.remove(hit[0])
        self.lock(axis, plane, hit[0][3], key)

    def edges_of(self, region):
        """[(end, end, reference, edge)] of a fill's sides, the way that held one in Revit on 2026-12-25."""
        o = DB.Options()
        o.ComputeReferences = True
        o.View = self.plan
        return self.edges_in(region, o)              # nobody has seen what a fill with an invisible border gives

    def edges_in(self, element, options, flat=(0, 1)):
        out = []
        for g in element.get_Geometry(options) or []:
            for e in g.Edges if isinstance(g, DB.Solid) else []:
                c = e.AsCurve()
                out.append(self.ends_flat(c, flat) + [e.Reference, e])
        return out

    def ends_flat(self, c, flat=(0, 1)):
        return [tuple([p.X * MM, p.Y * MM, p.Z * MM][i] for i in flat) for p in (c.GetEndPoint(0), c.GetEndPoint(1))]

    def lock_edge(self, edges, ends, side):
        hit = [e for e in edges if same_ends(e, ends)]
        if not hit or hit[0][2] is None:
            raise BuildError(u"Revit gives no edge for it." if not hit else u"Revit gives no reference for it.")
        self.lock_ways(u"XY"[side["k"]], side["plane"], hit[0][2], side["id"])

    def hold_ends(self, f, shape, region, edges):
        """the ends of a fill's arcs and slanted sides, held by the end of an edge or of a line in its sketch. Nobody has
        seen Revit take either, so a refusal is only noted: the tests show whether the corner follows without it."""
        for loop, i, k in [(loop, i, k) for loop in shape["loops"] for i, k in R.loose_ends(loop)]:
            curves = lambda: [e.GeometryCurve for e in self.sketch_lines(f["name"], region)]
            self.hold_corner(f["name"], shape, loop, i, k, [BY_EDGE, BY_SKETCH], curves, lambda: edges)

    def hold_slants(self, s, shape, solid):
        """each end of a slanted side of a solid, on the plane that no straight side holds it to. A circle's centre in a solid's
        sketch took such a lock in Revit on 2026-12-25. Nobody has seen it take the end of a line there."""
        flat = [R.AXES.index(a) for a in shape["flat"]]
        facing = {u"X": self.side, u"Y": self.front, u"Z": self.plan}[shape["along"]]

        def curves():
            return [e.GeometryCurve for e in [self.doc.GetElement(i) for i in solid.Sketch.GetAllElements()] if isinstance(e, DB.CurveElement)]

        def edges():
            o = DB.Options()
            o.ComputeReferences = True
            o.IncludeNonVisibleObjects = True
            o.DetailLevel = DB.ViewDetailLevel.Fine
            return self.edges_in(solid, o, flat)
        for loop, i, k in [(loop, i, k) for loop in shape["loops"] for i, k in R.slant_ends(loop)]:
            self.item = u"%s, %s" % (R.corner_id(s["name"], loop["hole"], i), shape["flat"][k])
            self.hold_corner(s["name"], shape, loop, i, k, [BY_SKETCH, BY_EDGE], curves, edges, [facing, None] if facing is not None else [None])

    def hold_corner(self, name, shape, loop, i, k, ways, curves, edges, views=(None,)):
        """one corner on one plane, by the first way that Revit takes. A refusal is only noted: the tests show if it follows."""
        axis, flat = shape["flat"][k], [R.AXES.index(a) for a in shape["flat"]]
        key, want = u"%s, %s" % (R.corner_id(name, loop["hole"], i), axis), R.corner_points(loop, self.at)[i]
        meets = lambda ends: [n for n in (0, 1) if max(abs(v - w) for v, w in zip(ends[n], want)) <= NEAR]
        for how, view in [(how, view) for how in ways for view in views]:
            try:
                if how == BY_EDGE:
                    spots = [e[3].GetEndPointReference(n) for e in edges() for n in meets(e) if not same_ends(e, (e[0], e[0]))]
                else:
                    spots = [c.GetEndPointReference(n) for c in curves() for n in meets(self.ends_flat(c, flat))]
                spots = [r for r in spots if r is not None]
                if not spots:
                    raise BuildError(u"Revit gives no reference for it.")
                self.lock_ways(axis, loop["corners"][i]["at"][k], spots[0], key, view)
                return self.note(u"Extra hold taken by " + how, key)
            except Exception as ex:
                self.not_held(ex, key, how)

    def hold_rounds(self, f, shape, region):
        """the centre of an arc that runs round a point, on one of its two planes, as for a drawn arc. With both ends held that
        gives it its radius. The first fill with one shows whether Revit takes it."""
        for loop, i, planes in [(loop, i, R.about(c["arc"])) for loop in shape["loops"] for i, c in enumerate(loop["corners"])]:
            for k in (0, 1) if planes else ():
                key = u"%s centre %s" % (loop["sides"][i]["id"], u"XY"[k])
                try:
                    self.lock_ways(u"XY"[k], planes[k], self.centre_mark(self.side_line(f, loop, i, region), key), key)
                    self.note(u"One of the two holds of its centre is enough", key)
                    break
                except Exception as ex:
                    self.not_held(ex, key)

    def not_held(self, ex, key, how=u"its centre"):
        if own_mistake(ex):
            raise ex
        self.note(u"Extra hold refused, by %s: %s" % (how, first_line(ex)), key)

    def sketch_lines(self, name, region):
        lines = [e for i in region.GetDependentElements(DB.ElementClassFilter(DB.Sketch))
                 for e in [self.doc.GetElement(k) for k in self.doc.GetElement(i).GetAllElements()] if isinstance(e, DB.CurveElement)]
        self.sketched.update((e.Id.ToString(), name + u", a line of its sketch") for e in lines)
        return lines

    def hold_centre(self, l, line):
        """the centre of an arc that runs round a point. With both ends held, one of its two planes pins it, and a second
        could be one too many. Where Revit refuses the first, the other is tried."""
        (ax, ay), (bx, by) = R.line_shape(l, self.at, self.recipe["sizes"])["ends"]
        holds = sorted((h for h in R.line_holds(l) if h[2] == u"centre"), key=lambda h: (h[3] == u"Y") == (abs(by - ay) > abs(bx - ax)))
        for key, plane, _, axis in holds:
            try:
                self.lock_line(l, line, key, plane, axis)
                return self.note(u"One of the two holds of its centre is enough", key)
            except Exception as ex:
                self.not_held(ex, key)

    def lock_line(self, l, line, key, plane, axis):
        """the whole line, one of its ends, or the centre of a circle. The script that locked lines in Revit on
        2026-12-25 tried both orders of the two references, with two kinds of reference to the plane, and didn't say
        which one Revit took."""
        c, part = line.GeometryCurve, key.split(u"/")[-1].split(u" ")[0]
        first = part == (u"end" if l["name"] in self.reversed else u"start")
        spot = self.centre_mark(line, key) if part == u"centre" else c.Reference if part == u"line" else c.GetEndPointReference(0 if first else 1)
        if spot is None:
            raise BuildError(u"Revit gives no reference for it.")
        if not l.get("on"):
            return self.lock_ways(axis, plane, spot, key)
        self.lock_ways(axis, plane, spot, key, self.facing_view(l["on"]))      # it shows in no other view

    def leave_out(self, l, line, before):
        """a drawn line of a 3D family that Revit won't lock would stay behind and spoil every size. The family can do without
        the drawing of it, so it is taken out and becomes a step for a person. The solids are built and tested as always."""
        why, self.without = self.without[before:], self.without[:before]
        self.doc.Delete(line.Id)
        self.kept = [k for k in self.kept if not k[0].startswith(u"Lock %s/" % l["name"])]
        del self.lines[l["name"]]
        cross = lambda spot: u" and ".join(spot[a.lower()] for a in R.line_axes(l))
        bend = l.get("circle") or l.get("arc")
        radius = u" with a radius of %s mm" % R.short(self.recipe["sizes"][bend["radius"]]["value"]) if bend and bend.get("radius") else u""
        kind = u"circle" if l.get("circle") else u"arc" if bend else u"line"
        where = (u"with its centre where %s cross. Lock the centre to both" % cross(bend["centre"]) if l.get("circle") else
                 u"from where %s cross to where %s cross. Lock each end to its two" % (cross(l["from"]), cross(l["to"])))
        self.refused.append({"call": u"The lock on %s%s" % (u"the centre of " if l.get("circle") else u"", l["name"]), "error": why[0]["why"],
                             "line": None, "step": self.step,
                             "why": u"Revit wouldn't lock the %s '%s', so it was left out. To add it, draw a symbolic %s%s on '%s', %s, and set its "
                                    u"subcategory to %s%s%s" % (
                                        kind, l["name"], kind, radius, l["on"], where, l["subcategory"],
                                        u" and its detail level to " + u", ".join(l["detail"]) if l.get("detail") else u"",
                                        u". Then click the small box beside Visible and pick " + l["visible"] if l.get("visible") else u"")})

    def lock_ways(self, axis, plane, spot, key, view=None):
        first = None
        for how, turned, whole in ((u"the plane first", False, False), (u"the line first", True, False),
                                   (u"the whole plane first", False, True), (u"the line first and the whole plane", True, True)):
            try:
                self.lock(axis, plane, spot, key, view, turned, whole)
                if first:
                    self.note(u"Locked with %s. The usual way was refused: %s" % (how, first), key)
                return
            except Exception as ex:
                if own_mistake(ex):
                    raise
                first = first or first_line(ex)
        raise BuildError(u"All four ways were refused. The first: " + first)

    def centres_of(self, loop, shape, solid):
        """the references of a circle's centre, found through the circle in the solid's sketch. On 2026-12-25 Revit listed two
        arcs for one circle, and the hole followed its plane with both of them locked."""
        flat_axes, want = [R.AXES.index(a) for a in shape["flat"]], R.centre(loop, self.at)
        hit = []
        for e in [self.doc.GetElement(i) for i in solid.Sketch.GetAllElements()]:
            c = e.GeometryCurve if isinstance(e, DB.CurveElement) else None
            if isinstance(c, DB.Arc) and abs(c.Radius * MM - loop["circle"]) <= NEAR:
                m = [v * MM for v in (c.Center.X, c.Center.Y, c.Center.Z)]
                if max(abs(m[i] - v) for i, v in zip(flat_axes, want)) <= NEAR:
                    hit.append(e)
        if not hit:
            raise BuildError(u"The circle was not found in the sketch, so its centre can't be locked.")
        return [self.centre_mark(e, loop["sides"][0]["id"]) for e in hit]

    def centre_mark(self, circle, key):
        """the reference of the centre of a circle, drawn as a line or in a sketch."""
        spot = circle.CenterPointReference
        mark = circle.get_Parameter(DB.BuiltInParameter.ARC_CENTER_MARK) if spot is None else None
        if mark is not None:                         # by hand this is Center Mark Visible
            mark.Set(1)
            self.doc.Regenerate()
            spot = circle.CenterPointReference
            self.note(u"Center Mark Visible had to be turned on", key)
        if spot is None:
            raise BuildError(u"Revit gives no reference for the centre of the circle.")
        return spot

    def lock_centre(self, shape, side, spots):
        """every reference of one centre. The hold counts when Revit takes one of them."""
        refused = []
        for spot in spots:
            try:
                self.lock_in_view(shape, side, spot)
            except Exception as ex:
                if own_mistake(ex):
                    raise
                refused.append(whole_text(ex))
        if len(refused) == len(spots):
            raise BuildError(refused[0])
        for why in refused:
            self.note(u"One of the circle's %d arcs was refused: %s" % (len(spots), why), side["id"])

    def lock_in_view(self, shape, side, spot):
        """in the view that looks at the circle, as a person would. Where Revit refuses, in the usual view."""
        axis = shape["flat"][side["k"]]
        facing = {u"X": self.side, u"Y": self.front, u"Z": self.plan}[shape["along"]]
        if facing is not None:
            try:
                return self.lock(axis, side["plane"], spot, side["id"], facing)
            except Exception as ex:
                if own_mistake(ex):
                    raise
                first = first_line(ex)
        try:
            self.lock(axis, side["plane"], spot, side["id"])
        except Exception as ex:
            if own_mistake(ex) or facing is None:
                raise
            raise BuildError(u"In the usual view: %s In the view of the circle: %s" % (first_line(ex), first))
        self.note(u"Locked in the usual view. " + (u"The view of the circle was refused: " + first if facing is not None
                                                   else u"The template has no side view"), side["id"])

    def lock(self, axis, plane, other, key, view=None, turned=False, whole=False):
        def line_up():
            pair = [DB.Reference(self.plane[plane]) if whole else self.reference(plane), other]
            return self.make.NewAlignment(view or self.view(axis), *(pair[::-1] if turned else pair))
        d = self.with_level([plane], line_up)
        if not d.IsLocked:                           # the reference says an alignment is made locked
            d.IsLocked = True
        if not d.IsLocked:
            self.doc.Delete(d.Id)
            raise BuildError(u"Revit made the alignment for '%s' but didn't keep the lock." % key)
        self.kept.append((u"Lock " + key, d, u"lock"))
        self.note(u"Lock", key, at=self.at[plane][1])

    # -------------------------------------------------------------- 9. nested parts and links
    def make_nested(self):
        for n in self.here("nested"):
            self.start(9, n["name"])
            held = dict((h["axis"], self.at[h["plane"]][1]) for h in n["holds"])
            if n.get("on"):
                held[self.at[n["on"]][0]] = self.at[n["on"]][1]
            goal = [held.get(a, 0.0) for a in R.AXES]                  # a part in a 2D family has no height
            if n.get("on") or self.family["kind"] == "2d":
                self.attempt(n["name"], lambda: self.place_in_view(n, goal))
                continue
            part = self.attempt(n["name"], lambda: self.place(n, goal))
            if part is None:
                continue
            self.nested[n["name"]] = (n, part)
            self.doc.Regenerate()
            self.item = n["name"]
            self.check_loaded(n, part)
            if n.get("swap") and n is R.swapped(self.family, n["swap"])[0]:
                self.try_choices(n, part)
                self.item = n["name"]
            for l in n.get("links", []):
                self.attempt(u"%s, %s" % (n["name"], l["nested"]), lambda: self.link_part(n, part, l))
            self.follow_links()
            self.doc.Regenerate()
            self.attempt(u"%s, moved to its planes" % n["name"], lambda: self.move_to(n, part, goal))
            for h in n["holds"]:
                key = u"%s/%s" % (n["name"], h["axis"])
                self.attempt(u"%s to %s" % (key, h["plane"]), lambda: self.lock_part(n, part, h, key))
        if self.in_layer(self.nested, "nested"):
            self.start(9, u"checking that nothing moved")
            self.doc.Regenerate()
            self.check_planes(self.values, u"after the nested parts")

    def place(self, n, goal):
        """the nested part, placed by its point. Revit may ask for the level too."""
        symbol, flat_type = self.ready(n), DB.Structure.StructuralType.NonStructural
        try:
            part, how = self.make.NewFamilyInstance(self.xyz(goal), symbol, flat_type), u"without a level"
        except Exception as ex:
            if own_mistake(ex):
                raise
            level = self.plane[R.origin_planes(self.family, self.standards)[u"Z"]]
            part, how = self.make.NewFamilyInstance(self.xyz(goal), symbol, level, flat_type), u"on the level"
        self.note(u"Nested part, placed " + how, n["name"])
        return part

    def ready(self, n):
        symbol = self.symbols[n["name"]]
        if not symbol.IsActive:
            symbol.Activate()
            self.doc.Regenerate()
        return symbol

    def place_in_view(self, n, goal):
        """a 2D part in a view of a 3D family or in a 2D family, linked and held to its planes. A way counts only when the part lies
        in the view and takes its locks, so each is tried whole and undone when it doesn't. When Revit takes no way, a person
        places it. In a 2D family it may not lie mirrored: most parts there have a left and a right, and the tests can't see it."""
        symbol, on, tried = self.ready(n), self.plane.get(n.get("on")), []
        view = self.facing_view(n["on"]) if on else self.plan
        middle = not [h for h in n["holds"] if h["ref"] not in MIDDLE]
        if not on and n["family"] not in self.asked_way:
            self.asked_way.add(n["family"])
            try:
                self.learn(u"how a script can place a 2D part in a 2D family", u"the placement type of " + n["family"], u"%s" % symbol.Family.FamilyPlacementType)
            except Exception as ex:                  # only to learn from
                if own_mistake(ex):
                    raise
        for how, put in ways_in(self.doc, symbol, self.xyz(goal), view, on, self.plane.get(R.origin_planes(self.family, self.standards).get(u"Z"))):
            before, old = [(l, len(l)) for l in (self.kept, self.log, self.to_link, self.learned)], None
            trial = DB.SubTransaction(self.doc)
            trial.Start()
            try:
                part = put_down(self.doc, put)
                if how == IN_VIEW:                   # it lies in the view, whatever it says of its own directions
                    for h in n["holds"]:
                        try:
                            self.own_way(n, part, h)
                        except BuildError as ex:     # held by its middle it needs no direction, and Revit won't line up the wrong one
                            if h["ref"] not in MIDDLE:
                                raise
                            self.note(first_line(ex), n["name"])
                    if not on and turned(part):
                        raise BuildError(u"It is turned or mirrored there, so its own left is on the wrong side.")
                else:
                    upright(self.doc, part, view)
                    if mirrored(part, view):
                        if not (on and middle):
                            raise BuildError(u"It is mirrored there, so its own left is on the wrong side.")
                        self.note(u"It lies mirrored in the view '%s'" % name_of(view), n["name"])
                self.nested[n["name"]] = (n, part)
                try:
                    self.check_loaded(n, part)
                    for l in n.get("links", []):
                        self.link_part(n, part, l)
                except Exception as ex:              # an older family, or a size it doesn't have, is no reason to try another way
                    old = ex
                    raise
                if n.get("links"):
                    self.follow_links()
                    self.doc.Regenerate()
                self.move_to(n, part, goal)
                self.depth_of(n, part, goal)
                for h in n["holds"]:
                    self.lock_part(n, part, h, u"%s/%s" % (n["name"], h["axis"]))
                trial.Commit()
            except Exception as ex:
                trial.RollBack()                     # before anything else: the whole build can't be undone while this is open
                if own_mistake(ex):
                    raise
                for l, had in before:
                    del l[had:]
                self.nested.pop(n["name"], None)
                self.adrift.discard(n["name"])
                if old:
                    raise old
                tried.append([how, first_line(ex)])
                continue
            self.note(u"2D part, placed " + how + u"".join(u". Refused %s: %s" % (h, words) for h, words in tried), n["name"])
            return
        self.learned += [{"settles": u"whether a script can place a 2D part in a view of a 3D family" if on else u"how a script can place a 2D part in a 2D family",
                          "expected": u"placed", "asked": u"%s, placed %s" % (n["name"], how), "answer": words} for how, words in tried]
        self.to_place.append(self.by_a_person(n, view))
        self.to_link += [{"part": n["name"], "nested": l["nested"], "host": l["host"]} for l in n.get("links", [])]
        self.item = n["name"]

    def by_a_person(self, n, view):
        """what a person needs to place it: also what the page and the report say."""
        words = {u"centre_lr": u"upright centre line", u"centre_fb": u"level centre line"}
        return {"part": n["name"], "family": n["family"], "type": n["type"], "view": name_of(view),
                "on": n.get("on") and u"%s : %s" % (u"Level" if isinstance(self.plane[n["on"]], DB.Level) else u"Reference Plane", n["on"]),
                "holds": [{"plane": h["plane"], "by": words.get(h["ref"], h["ref"] + u" side")} for h in n["holds"]],
                "detail": list(n["detail"]) if len(n.get("detail") or LEVELS) < len(LEVELS) else None, "visible": n.get("visible")}

    def depth_of(self, n, part, goal):
        """how far along its view a 2D part lies. Where Revit gives it another place there than the recipe, it is written down and
        not judged: in the only view that shows the part, it makes no difference."""
        if not n.get("on"):                          # a 2D family has no depth
            return
        k = R.AXES.index(self.at[n["on"]][0])
        now = self.nested_at(n, part)[k]
        if abs(now - goal[k]) > NEAR:
            self.adrift.add(n["name"])
            self.note(u"Revit keeps it at another depth in its view", n["name"], at=now, asked=goal[k])

    def facing_view(self, plane):
        """the view that looks straight at a plane."""
        view = {u"X": self.side, u"Y": self.front, u"Z": self.plan}[self.at[plane][0]]
        if view is None:
            raise BuildError(u"The template has no view that looks at '%s'." % plane)
        return view

    def own_way(self, n, part, h):
        """1 or -1: which way the 2D part's own X or Y, the one its reference sits across, runs along the hold's axis."""
        ways = part.GetTransform()
        v = ways.BasisX if h["ref"] in (u"left", u"right", u"centre_lr") else ways.BasisY
        along = (v.X, v.Y, v.Z)[R.AXES.index(h["axis"])]
        if abs(abs(along) - 1) > 1e-6:
            raise BuildError(u"'%s' can't be held along %s by %s: in this view that reference runs the other way." % (
                n["family"], h["axis"], h["ref"]))
        return 1 if along > 0 else -1

    def move_to(self, n, part, goal):
        now = self.nested_at(n, part)
        move = [goal[i] - now[i] for i in (0, 1, 2)]
        if n.get("on"):                              # it was asked for the right depth, and may not leave its view
            move[R.AXES.index(self.at[n["on"]][0])] = 0.0
        elif self.family["kind"] == "2d":
            move[2] = 0.0
        if max(abs(m) for m in move) > 1e-6:
            DB.ElementTransformUtils.MoveElement(self.doc, part.Id, DB.XYZ(*[m / MM for m in move]))
            self.doc.Regenerate()

    def try_choices(self, n, part):
        """every family that the swap can put here goes in for a moment: is it the one the recipe describes, and does it
        have what holds and links the part? Undone before the part gets its links and locks."""
        trial = DB.SubTransaction(self.doc)
        trial.Start()
        try:
            for choice, symbol in self.choices[n["swap"]]:
                self.item = R.short(choice)
                if not symbol.Id == part.Symbol.Id:
                    part.Symbol = symbol
                    self.doc.Regenerate()
                self.check_loaded(n, part)
                for h in n["holds"]:
                    self.part_reference(n, part, h)
                for l in n.get("links", []):
                    if part.LookupParameter(l["nested"]) is None:
                        raise BuildError(u"'%s' has no instance parameter '%s', so it can't take the place of '%s'." % (
                            choice["family"], l["nested"], n["family"]))
        finally:
            trial.RollBack()
        self.doc.Regenerate()

    def part_reference(self, n, part, h):
        refs = list(part.GetReferences(getattr(DB.FamilyInstanceReferenceType, NESTED_REF[h["ref"]])))
        if len(refs) != 1:
            raise BuildError(u"'%s' gives %d references for %s. It should give one." % (self.inside(n, part), len(refs), h["ref"]))
        return refs[0]

    def lock_part(self, n, part, h, key):
        if n.get("on"):                              # it shows in no other view
            return self.lock_ways(h["axis"], h["plane"], self.part_reference(n, part, h), key, self.facing_view(n["on"]))
        self.lock_ways(h["axis"], h["plane"], self.part_reference(n, part, h), key)

    def link_part(self, n, part, l):
        """tie a size inside a placed part to a size of this family. A person can do that too, so where Revit refuses a script it
        becomes a step by hand. Until then the tests type the size into the part themselves, see follow_links."""
        setting = part.LookupParameter(l["nested"])
        try:
            self.link(setting, l["host"], u"'%s' inside it" % l["nested"])
        except Exception as ex:
            if own_mistake(ex) or setting is None or setting.IsReadOnly:       # not there, or worked out by a formula: no person can link that
                raise
            self.to_link.append({"part": n["name"], "nested": l["nested"], "host": l["host"]})
            self.learned.append({"settles": u"whether a script can link a size inside a placed part", "expected": u"linked",
                                 "asked": u"%s inside %s, to %s" % (l["nested"], n["name"], l["host"]), "answer": first_line(ex)})

    def follow_links(self):
        """type into the parts what their links would give them, as long as a person still has to make those."""
        for l in [l for l in self.to_link if l["part"] in self.nested]:
            kind, now, host = self.kinds[l["host"]], self.fm.CurrentType, self.params[l["host"]]
            value = (now.AsElementId(host) if kind == u"material" else now.AsString(host) or u"" if kind == u"text" else
                     now.AsDouble(host) if kind in (u"length", u"angle", u"number") else now.AsInteger(host))
            inner = self.nested[l["part"]][1].LookupParameter(l["nested"])
            if not inner.IsReadOnly:
                inner.Set(value)

    def not_linked(self):
        """the links that a person still has to make: a size of this family changes, and the part doesn't follow. A link whose
        size never changes in the tests can't be told apart, and counts as made."""
        left = self.stray(self.to_link)
        self.doc.Regenerate()
        for l in self.to_link:
            kind = self.kinds[l["host"]]
            if kind in NO_NUMBER:
                continue
            inner = self.nested[l["part"]][1].LookupParameter(l["nested"])
            usual, follows = self.read(l["host"]), lambda: abs(self.read(l["host"]) - value_of(inner, kind)) <= NEAR
            if not follows():
                left.append(l)
                continue
            for case in [c for c in R.cases(self.recipe, self.family) if not c["skipped"]]:
                trial = DB.SubTransaction(self.doc)
                trial.Start()
                try:
                    self.fm.CurrentType = [t for t in self.fm.Types if name_of(t) == case["type"]][0]
                    for name in self.set_first([(p["name"], case["set"][p["name"]]) for p in self.family["parameters"]
                                                if p["name"] in case["set"] and not p.get("locked")]):
                        self.set(name, case["set"][name])
                    self.doc.Regenerate()
                    moved, same = abs(self.read(l["host"]) - usual) > NEAR, follows()
                finally:
                    trial.RollBack()
                if moved:                            # one size that changes it is enough to know
                    left += [] if same else [l]
                    break
        return left

    def stray(self, links):
        """the links of a material or a text that don't reach their part. No test size changes one, so all are given a new value at once,
        every part is read, and that is undone. A link that Revit names itself counts too, and so does one that couldn't be tried."""
        links = [l for l in links if self.kinds[l["host"]] in (u"material", u"text") and l["part"] in self.nested]
        if not links:
            return []
        inner = lambda l: self.nested[l["part"]][1].LookupParameter(l["nested"])
        left, said, trial = [], None, DB.SubTransaction(self.doc)
        trial.Start()
        try:
            new = {u"material": DB.Material.Create(self.doc, u"Poche test"), u"text": u"Poche test"}
            for name in sorted(set(l["host"] for l in links)):
                if not self.params[name].Formula:        # nobody has seen yet whether Revit says None or an empty text
                    self.fm.Set(self.params[name], new[self.kinds[name]])
            self.doc.Regenerate()
            for l in links:
                kind = self.kinds[l["host"]]
                now = inner(l).AsElementId() if kind == u"material" else inner(l).AsString()
                if not self.params[l["host"]].Formula and not now == new[kind]:
                    left.append(l)
        except Exception as ex:
            if own_mistake(ex):
                raise
            left, said = [], first_line(ex)
        finally:
            trial.RollBack()
        self.doc.Regenerate()
        self.learn(u"whether a material set in a family reaches the parts placed in it", u"a new material or text here, and the parts that took it",
                   said or u"%d of %d" % (len(links) - len(left), len(links)), u"%d of %d" % (len(links), len(links)))
        tied = lambda l: self.fm.GetAssociatedFamilyParameter(inner(l))
        return [l for l in left if tied(l) is None or tied(l).Definition.Name != l["host"]]

    def link(self, setting, name, what):
        """tie a setting of a part to a family parameter."""
        if setting is None:
            raise BuildError(u"'%s' can't be linked: %s was not found. In a nested family it must be an instance "
                             u"parameter." % (name, what))
        if not self.fm.CanElementParameterBeAssociated(setting):
            raise BuildError(u"Revit says %s can't be linked to '%s'." % (what, name))
        self.fm.AssociateElementParameterToFamilyParameter(setting, self.params[name])

    def inside(self, n, part):
        """the name of the family that is in a placement now. Only a swap can make it another than the recipe's."""
        return name_of(part.Symbol.Family) if n.get("swap") else n["family"]

    def nested_values(self, n, part):
        """{name: value} read from a placed part, for every parameter its recipe names."""
        out = {}
        for p in R.family_of(self.recipe, self.inside(n, part))["parameters"]:
            if p["kind"] in NO_NUMBER:
                continue
            q = part.LookupParameter(p["name"]) or part.Symbol.LookupParameter(p["name"])
            if q is None:
                raise BuildError(u"The loaded '%s' has no parameter '%s'. Build and load its latest version." % (
                    self.inside(n, part), p["name"]))
            out[p["name"]] = value_of(q, p["kind"])
        return out

    def known(self, n, part):
        return [f for f in self.recipe["families"] if f["name"] == self.inside(n, part)]

    def check_loaded(self, n, part, linked=False):
        """the loaded family must be the one this recipe describes, not an older build. linked = its links are made already,
        so the parameters they drive have other values by now."""
        inner = self.known(n, part)
        if not inner:
            return
        now = self.nested_values(n, part)
        want = R.values(self.recipe, inner[0], name_of(part.Symbol) if n.get("swap") else n["type"])
        for name in sorted(set(want) - set(l["nested"] for l in n.get("links", []) if linked)):
            if name in now and abs(now[name] - want[name]) > NEAR:
                raise BuildError(u"The loaded '%s' has %s at %s. The recipe says %s. Build and load its latest version." % (
                    self.inside(n, part), name, flat(now[name]), flat(want[name])))

    def nested_at(self, n, part):
        """[x, y, z] in mm of the three references that hold a nested part."""
        out = self.from_zero(part.Location.Point)
        inner = self.known(n, part)
        at = R.planes(inner[0], self.standards, self.nested_values(n, part)) if inner else {}
        for h in n["holds"]:
            if inner:
                away = at[R.reference_plane(inner[0], self.standards, h["ref"])][1]
                out[R.AXES.index(h["axis"])] += away * (self.own_way(n, part, h) if n.get("on") and away else 1)
            elif h["ref"] not in (u"centre_lr", u"centre_fb"):
                raise BuildError(u"'%s' is not in this recipe, so only its two centre planes can hold it, not %s." % (
                    self.inside(n, part), h["ref"]))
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
        fills = [(f, region) for f, _, region in self.in_order(self.fills, "fills")]
        for entry, element in fills + self.in_order(self.lines, "lines") + self.in_order(self.nested, "nested"):
            self.start(10, entry["name"])
            drawn = entry.get("on") and "family" not in entry         # a symbolic line. The other kind with "on" is a placed 2D part
            if drawn:
                self.in_front(element, entry)
            elif entry.get("on"):
                self.part_in_front(element, entry)
            if entry.get("detail") and len(entry["detail"]) < len(LEVELS) and not (drawn and self.set_levels(element, entry)):
                self.show_at(element, entry)
            self.link_visible(element, entry)

    def in_front(self, line, entry):
        """a line inside a solid shows only when Revit draws it at the family's outer edge: "Draw in Foreground"."""
        before, why = None, u""
        try:
            before = line.IsDrawnInForeground
            if not before:
                line.IsDrawnInForeground = True
            if not line.IsDrawnInForeground:
                why = u"It still reads off."
        except Exception as ex:
            if own_mistake(ex):
                raise
            why = first_line(ex)
        if why:
            self.refused.append({"call": u"Draw in Foreground of " + entry["name"], "error": why, "line": None, "step": self.step,
                                 "why": u"Select the line '%s' and tick Draw in Foreground in its Properties" % entry["name"]})
        else:
            self.note(u"Drawn in the foreground" + (u". It was already" if before else u""), entry["name"])

    def part_in_front(self, part, entry):
        """the same for a placed 2D part. Revit's reference has no call for it, only the setting in its Properties."""
        name, why, before = FRONT, u"", None
        try:
            p = part.LookupParameter(name)
            if p is None:
                why = u"It has no setting with that name."
            else:
                before = p.AsInteger()
                if before != 1:
                    p.Set(1)
                    self.doc.Regenerate()
                if p.AsInteger() != 1:
                    why = u"It still reads off."
        except Exception as ex:
            if own_mistake(ex):
                raise
            why = first_line(ex)
        if why:
            self.refused.append({"call": u"%s of %s" % (name, entry["name"]), "error": why, "line": None, "step": self.step,
                                 "why": u"Select the 2D part '%s' and tick Draw in Foreground in its Properties" % entry["name"]})
        else:
            self.note(u"Drawn in the foreground" + (u". It was already" if before == 1 else u""), entry["name"], before=before)

    def set_levels(self, line, entry):
        """detail levels of a symbolic line, by the call Revit's reference has for it. True when it reads back as set."""
        levels = [u"coarse" in entry["detail"], u"medium" in entry["detail"], u"fine" in entry["detail"]]
        try:
            show = DB.FamilyElementVisibility(DB.FamilyElementVisibilityType.ViewSpecific)
            show.IsShownInCoarse, show.IsShownInMedium, show.IsShownInFine = levels
            line.SetVisibility(show)
            now = line.GetVisibility()
            took = [now.IsShownInCoarse, now.IsShownInMedium, now.IsShownInFine] == levels
            why = u"" if took else u"It reads back different from what was set."
        except Exception as ex:
            if own_mistake(ex):
                raise
            took, why = False, first_line(ex)
        self.note(u"Detail levels: " + u", ".join(entry["detail"]) if took else u"SetVisibility didn't do it: " + why, entry["name"])
        return took

    def show_at(self, element, entry):
        """detail levels of a 2D line, a fill or a nested part. Revit has no call for them, only the number behind its Visibility
        Settings. Where that doesn't take, it is a hand step and the report says so."""
        want, every = sum(LEVELS[l] for l in entry["detail"]), sum(LEVELS.values())
        levels, why = u", ".join(entry["detail"]), u""
        try:
            p = element.get_Parameter(DB.BuiltInParameter.GEOM_VISIBILITY_PARAM)
            before = p.AsInteger()
            if before & every != every:              # a new part shows at all three, so this number means something else here
                raise BuildError(u"The number behind it is %s, which isn't known." % before)
            tries = switch_levels(self.doc, p, want)
            if tries[-1][1] & every != want:
                why = u"It was %s. %s" % (before, u" ".join(u"Set to %s, it reads %s." % t for t in tries))
        except Exception as ex:
            why = first_line(ex)
        if why:
            self.refused.append({"call": u"Visibility Settings of " + entry["name"], "error": why, "line": None, "step": self.step,
                                 "why": u"Select '%s', click Visibility Settings and tick only %s" % (entry["name"], levels)})
        else:
            self.note(u"Detail levels: " + levels, entry["name"], before=before, reads=tries[-1][1])

    def link_visible(self, element, entry):
        if entry.get("visible") and entry.get("on") and "family" not in entry:       # a drawn line: no reason to lose the solids
            before = len(self.refused)
            self.one_of(entry["name"] + u", Visible", u"Select the line '%s', click the small box beside Visible in its Properties and pick %s" % (
                entry["name"], entry["visible"]), [(u"Visible tied", lambda: self.follow(element, entry))])
            if len(self.refused) > before:
                self.untied_lines.append(entry["name"])
        elif entry.get("visible"):
            self.attempt(u"%s, Visible" % entry["name"], lambda: self.follow(element, entry))

    def follow(self, element, entry):
        self.link(element.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM), entry["visible"], u"its Visible setting")
        self.note(u"Visible follows " + entry["visible"], entry["name"])

    def here(self, key):
        """the 2D parts of the layer that is being made. Revit's reference has no draw order for a 2D family, so what lies
        in front is made later."""
        return [x for x in self.family.get(key, []) if x.get("front", 0) == self.layer]

    def in_layer(self, made, key):
        return [made[x["name"]] for x in self.here(key) if x["name"] in made]

    def in_order(self, made, key):
        return [made[x["name"]] for x in self.family.get(key, []) if x["name"] in made]

    # -------------------------------------------------------------- 11 and 12. formulas and types
    def make_formulas(self):
        for p in R.formulas(self.family):
            self.start(11, u"%s = %s" % (p["name"], p["formula"]))
            self.attempt(self.item, lambda: self.put_formula(p))
        self.start(11, u"checking that nothing moved")
        self.doc.Regenerate()
        self.attempt(self.item, lambda: self.check_planes(self.read_all(), u"after the formulas"))

    def put_formula(self, p):
        """Revit doesn't call every formula 'determined by formula': "Plate Height / 2" went in on 2026-12-25 and that
        flag stayed off. So the text of the formula counts too, and the tests compare what it gives at every size."""
        self.fm.SetFormula(self.params[p["name"]], p["formula"])
        if not self.look_back(p, u"in the built family"):
            self.doc.Regenerate()
            self.fm.SetFormula(self.fm.get_Parameter(p["name"]), p["formula"])
            if not self.look_back(p, u"in the built family, set again"):
                raise BuildError(u"Revit took the formula of '%s' twice but didn't keep it. Its text is empty and its value is "
                                 u"%s." % (p["name"], flat(self.read(p["name"]))))
        self.note(u"Formula", p["name"], value=self.read(p["name"]))

    def make_types(self):
        self.tidy()
        self.preset()
        first, own = self.fm.CurrentType, self.family["types"][0]["set"]
        for t in self.family["types"][1:]:
            self.start(12, t["name"])
            self.fm.CurrentType = first              # a new type starts as a copy of the current one
            self.fm.NewType(t["name"])
            values = R.values(self.recipe, self.family, t["name"])
            for name in self.set_first([(name, values[name]) for name in sorted(set(own) | set(t["set"]))]):
                self.attempt(u"%s, %s" % (t["name"], name), lambda name=name: self.set(name, values[name]))
            self.note(u"Type", t["name"])
        self.fm.CurrentType = first
        self.item = u"checking the list of types"
        have, want = sorted(name_of(t) for t in self.fm.Types), sorted(t["name"] for t in self.family["types"])
        if have != want:
            raise BuildError(u"The family has the types %s. It should have %s." % (u", ".join(have), u", ".join(want)))
        self.doc.Regenerate()
        wrong = self.read_choices() + self.wrong_sizes(u"")
        if wrong and not self.stopped:               # after a refusal it is only what follows from that
            raise BuildError(u" ".join(wrong))

    def set_first(self, pairs):
        """sets (name, value) pairs one by one, and gives the names that Revit refused. On the way to a size it can pass one that
        can't be drawn, such as a small tube with a thick wall, so those are set again after the others."""
        later = []
        for name, value in pairs:
            try:
                self.set(name, value)
            except Exception as ex:
                if own_mistake(ex):
                    raise
                later.append(name)
                self.note(u"Set after the others. Revit refused it at first: " + first_line(ex), u"%s, %s" % (self.item, name))
        return later

    def wrong_sizes(self, advice):
        """what is typed in a type and isn't what the recipe says."""
        types, now, wrong = dict((name_of(t), t) for t in self.fm.Types), self.fm.CurrentType, []
        for t in [t["name"] for t in self.family["types"]]:
            self.fm.CurrentType = types[t]
            for name, v in sorted(R.values(self.recipe, self.family, t).items()):
                if self.kinds[name] not in NO_NUMBER and abs(self.read(name) - v) > NEAR:
                    wrong.append(u"%s is %s in the type %s. The recipe says %s.%s" % (name, flat(self.read(name)), t, flat(v), advice))
        self.fm.CurrentType = now
        return wrong

    def read_choices(self):
        """what every type has picked in each family type parameter, for the report. Gives what is off."""
        types, wrong = dict((name_of(t), t) for t in self.fm.Types), []
        for name in [p["name"] for p in R.swaps(self.family)]:
            for t in [t["name"] for t in self.family["types"]]:
                want, now = self.wanted(name, t), self.chosen(name, types[t].AsElementId(self.params[name]))
                self.choices_read.append({"parameter": name, "type": t, "now": self.choice_text(name, now), "wanted": self.choice_text(name, want)})
                if now != want:
                    wrong.append(u"%s is %s in the type %s. It should be %s." % (
                        name, self.choice_text(name, now) or u"something else", t, self.choice_text(name, want)))
        return wrong

    # -------------------------------------------------------------- 13. tests
    def test(self, fixed=()):
        types = dict((name_of(t), t) for t in self.fm.Types)
        table = self.lock_table()
        self.held = dict((l["id"], {"id": l["id"], "plane": l["plane"], "held_by": l["held_by"], "tests": 0, "held": 0,
                                    "moved": 0, "worst": 0.0}) for l in table)
        self.try_sizes(types, table, self.cases, fixed)
        self.start(13, u"putting the normal size back")
        self.doc.Regenerate()
        self.attempt(self.item, lambda: self.check_planes(self.values, u"after the tests"))

    def test_again(self, gone):
        """every size once more after Revit kept the family, and undone. Revit may take locks out then. In the 2D family where
        that was seen (2026-12-25) they look like doubles: its lines met at their corners, so the other locks already held each
        corner. A lock that never has to move can't be judged this way, so it is named apart. Gives the faults."""
        first, rows = self.held, []
        self.after_commit = True
        change = DB.Transaction(self.doc, "Poche: test again")
        change.Start()
        try:
            types = dict((name_of(t), t) for t in self.fm.Types)
            table = self.lock_table()
            self.held = dict((l["id"], dict(first[l["id"]], tests=0, held=0, moved=0, worst=0.0)) for l in table)
            self.try_sizes(types, table, rows, self.free_fixed_sizes())
            still = [u"Lock " + l for l, row in self.held.items() if not row["moved"]]
        finally:
            self.held = first
            left = change.GetStatus() == DB.TransactionStatus.Started and not undo(change)
        if left:
            raise BuildError(u"The last test could not be undone.")
        self.dropped = {"locks": [what for what, _ in gone], "not judged": [what for what, _ in gone if what in still],
                        "doubles": self.doubles, "sizes": len([c for c in rows if not c.get("skipped")]), "of": len(rows)}
        for l in self.late:                          # a person looks at those too
            if l["name"] in [c["name"] for c in rows if c.get("skipped")]:
                l["kept"] = l["untested"] = True
        known = dict((c["name"], c["faults"]) for c in self.cases)       # what was off before doesn't have to be said twice
        return [u"%s: %s" % (c["name"], f) for c in rows for f in c["faults"] if f not in known.get(c["name"], [])]

    def free_fixed_sizes(self):
        """fixed sizes are formulas by now. Taken off for the last test, so it can change them too. Gives those that stay fixed."""
        stay = []
        for p in self.family["parameters"]:
            if p.get("locked"):
                try:
                    self.fm.SetFormula(self.params[p["name"]], None)
                except Exception as ex:
                    if own_mistake(ex):
                        raise
                    stay.append(p["name"])
        return stay

    def try_sizes(self, types, table, rows, fixed=()):
        for case in R.cases(self.recipe, self.family):
            self.start(13, case["name"])
            row = {"name": case["name"], "numbers": {}, "faults": []}
            rows.append(row)
            if [n for n in fixed if n in case["set"]]:
                row["skipped"] = u"it changes a size that is fixed by now"
                continue
            if case["skipped"]:
                row["skipped"] = case["skipped"]
                continue
            began = time.time()
            trial = DB.SubTransaction(self.doc)
            trial.Start()
            try:
                self.fm.CurrentType = types[case["type"]]
                for name in self.set_first([(p["name"], case["set"][p["name"]]) for p in self.family["parameters"] if p["name"] in case["set"]]):
                    self.set(name, case["set"][name])
                if not self.by_hand:
                    self.swap_parts()
                    if self.to_link:                 # the formulas first: a link may start at one
                        self.doc.Regenerate()
                        self.follow_links()
                self.doc.Regenerate()
                before = copy.deepcopy(self.held)
                self.measure(case, row, table)
                if row["faults"] and len([c for c in rows if c["faults"]]) <= LOOK_AGAIN:
                    try:
                        self.look_again(case, row, table, before)
                    except Exception as ex:          # the size was built and measured: its faults stand
                        if own_mistake(ex):
                            raise
                        row["faults"].append(u"Looking at this size a second time failed: " + first_line(ex))
            except Exception as ex:
                if own_mistake(ex):
                    raise
                row["faults"].append(u"Revit couldn't build this size: " + first_line(ex))
            finally:
                trial.RollBack()
                row["seconds"] = round(time.time() - began, 2)

    def swap_parts(self):
        """put in every swapped place what its parameter picks now, as Revit does once a person has tied them."""
        for n, part in [x for x in self.in_order(self.nested, "nested") if x[0].get("swap")]:
            want = self.fm.CurrentType.AsElementId(self.params[n["swap"]])
            if not part.Symbol.Id == want:
                part.Symbol = self.doc.GetElement(want)

    def look_again(self, case, row, table, before):
        """a size with faults is measured again after asking Revit twice, then after going there in two steps. On 2026-12-26 a
        nested part stayed behind when its Y plane moved alone, and followed when X, Y and Z moved together. Right after asking
        twice is no fault, but it is named, see came_late(). Right only in two steps from the usual size stays a fault, because
        a person types a size in one step."""
        def try_now():
            self.doc.Regenerate()
            now, first = {"name": case["name"], "numbers": {}, "faults": []}, self.held
            self.held = after = copy.deepcopy(before)
            try:
                self.measure(case, now, table)
            finally:
                self.held = first
            return now, after
        now, after = try_now()
        if not now["faults"]:
            self.came_late(case, row["faults"][0])
            row.update(now)
            self.held = after
            return
        usual = R.values(self.recipe, self.family, case["type"])
        moved = [n for n in sorted(case["set"]) if self.kinds[n] in (u"length", u"angle") and n in usual]
        if not moved:
            return
        for part in (0.0, 0.5, 1.0):                 # the usual size first, as when a person types it
            for name in moved:
                self.set(name, usual[name] + (case["set"][name] - usual[name]) * part)
            if part < 1:
                self.doc.Regenerate()
        if not try_now()[0]["faults"]:
            row["faults"].append(u"It came right when the size was reached in two steps.")

    def came_late(self, case, first):
        """write down a size that was right only when Revit was asked twice, and what a person types to see it. The sizes are
        tested before and after Revit keeps the family. "kept" = it was late in the kept family too, and then nobody but a
        person can say what typing it does."""
        for l in self.late:
            if l["name"] == case["name"]:
                l["kept"] = l["kept"] or self.after_commit
                return
        usual, own = R.values(self.recipe, self.family, case["type"]), dict((p["name"], p) for p in self.family["parameters"])
        self.late.append({"name": case["name"], "first": first, "kept": self.after_commit, "type": case["type"], "sizes": [
            {"parameter": n, "kind": self.kinds[n], "value": case["set"][n], "usual": usual.get(n), "fixed": bool(own[n].get("locked"))}
            for n in sorted(case["set"])]})

    def measure(self, case, row, table):
        """every number the format names for one case, and a fault for each that is off."""
        numbers, faults = row["numbers"], row["faults"]
        params = self.read_all()
        for name, v in params.items():
            numbers[u"param:" + name] = rounded(v)
        for name, v in [x for x in sorted(case["set"].items()) if x[0] in params]:
            if abs(params[name] - v) > NEAR:
                faults.append(u"%s was set to %s but is %s." % (name, flat(v), flat(params[name])))
        if R.formulas(self.family) and case["name"] not in self.answers:
            row["no_answers"] = True
        for name, v in sorted(self.answers.get(case["name"], {}).items()):
            if abs(params[name] - v) > NEAR:
                faults.append(u"%s is %s. Its formula gives %s at this size." % (name, flat(params[name]), flat(v)))
        want = R.planes(self.family, self.standards, params)
        for name in sorted(want):
            now = self.where(name)
            numbers[u"plane:" + name] = rounded(now)
            if abs(now - want[name][1]) > NEAR:
                faults.append(u"Plane %s is at %.3f. It should be at %.3f." % (name, now, want[name][1]))
        given = R.given(self.family)
        edges = self.opening_now() if given else {}
        for name, word in sorted(given.items()):
            numbers[u"opening:" + word] = rounded(edges[word])
            if abs(edges[word] - want[name][1]) > NEAR:
                faults.append(u"The %s of the wall opening is at %.3f. It should be at %.3f, on %s." % (
                    word, edges[word], want[name][1], name))
        spots, hidden = {}, []
        if self.opening is not None:
            for word, v in sorted(self.opening_now().items()):
                numbers[u"opening:" + word], spots[u"Opening/" + word] = rounded(v), v
        for name, (word, _) in R.wall_faces(self.family, self.standards).items():
            spots[name + u"/face"] = self.face_at(word)
        for s, shape, solid in self.in_order(self.solids, "solids"):
            shown = self.is_shown(solid)
            self.check_visible(s, shown, params, numbers, faults)
            look = self.look_at(s["name"])
            if not look["volume"] and not shown:
                hidden.append(s["name"])             # Revit may give no shape for a hidden part
                continue
            size = self.solid_box(s["name"], look)
            for i, axis in enumerate(u"xyz"):
                numbers[u"solid:%s:%s" % (s["name"], axis)] = rounded(size[2 * i + 1] - size[2 * i])
                numbers[u"solid:%s:min %s" % (s["name"], axis)] = rounded(size[2 * i])
            spots.update(self.faces_now(s["name"], look, want, faults))
            spots.update(self.corners_now(s, shape, look, want, numbers, faults))
            spots.update(self.circles_now(s["name"], shape, look, want, numbers, faults))
            goal = self.wanted_box(shape, want)
            if [1 for l in shape["loops"] for side in l["sides"] if side["held_by"] != u"align"] and off_by(size, goal) > NEAR:
                faults.append(u"%s reaches %s. It should reach %s." % (
                    s["name"], [rounded(v) for v in size], [rounded(v) for v in goal]))
        for f, shape, region in self.in_order(self.fills, "fills"):
            self.check_visible(f, self.is_shown(region), params, numbers, faults)
            spots.update(self.fill_now(f, shape, region, want, numbers, faults))
        for l, line in self.in_order(self.lines, "lines"):
            self.check_visible(l, self.is_shown(line), params, numbers, faults)
            if l.get("on"):
                spots[l["name"] + u"/on"] = self.depth_now(l, line, want)
            goal = dict((key, want[plane][1]) for key, plane, _, _ in R.line_holds(l))
            for key, at in self.line_now(l, line).items():
                spots[key] = max(at, key=lambda v: abs(v - goal[key]))
            shape = R.line_shape(l, want, self.recipe["sizes"])
            radius, bent = self.bend_now(l, line, shape)
            if l.get("circle") or l.get("arc") and l["arc"].get("about"):
                numbers[u"circle:%s:radius" % l["name"]] = rounded(radius)
            if l.get("arc"):                         # held by nothing of its own: judged by its ends and its middle
                spots[l["name"] + u"/arc"] = max([bent] + [abs(v - w) for p, q in zip(self.ends_of(l, line), shape["ends"])
                                                           for v, w in zip(p, q)])
            if shape["radius"] and abs(radius - shape["radius"]) > NEAR:
                faults.append(u"%s has a radius of %.3f mm. It should be %s." % (l["name"], radius, flat(shape["radius"])))
        for n, part in self.in_order(self.nested, "nested"):
            shown = self.is_shown(part)
            self.check_visible(n, shown, params, numbers, faults)
            if n.get("swap"):
                goal, now = self.wanted(n["swap"], case["type"], case["set"]), self.chosen(n["swap"], part.Symbol.Id)
                numbers[u"swap:" + n["name"]] = now
                if now != goal:
                    faults.append(u"%s holds %s. %s asks for %s." % (
                        n["name"], self.inside(n, part), n["swap"], self.choice_text(n["swap"], goal)))
            for axis, v in zip(self.axes.lower(), self.from_zero(part.Location.Point)):
                if n["name"] in self.adrift and self.at[n["on"]][0].lower() == axis:
                    continue
                numbers[u"nested:%s:%s" % (n["name"], axis)] = rounded(v)
            for axis, v in zip(self.axes, self.nested_at(n, part)):
                spots[u"%s/%s" % (n["name"], axis)] = v
                if n.get("on") and self.at[n["on"]][0] == axis:
                    spots[n["name"] + u"/on"] = v
            for l in n.get("links", []):
                kind = self.kinds[l["host"]]
                if kind in NO_NUMBER:
                    continue
                now = value_of(part.LookupParameter(l["nested"]), kind)
                numbers[u"link:%s:%s" % (n["name"], l["nested"])] = rounded(now)
                if abs(now - params[l["host"]]) > NEAR:
                    faults.append(u"%s inside %s is %s. %s is %s." % (
                        l["nested"], n["name"], flat(now), l["host"], flat(params[l["host"]])))
        self.check_locks(table, spots, hidden, want, numbers, faults, self.goals(want))
        for name, v in sorted(case["expect"].items()):
            if name not in numbers or abs(numbers[name] - v) > NEAR:
                faults.append(u"%s should be %s. It is %s." % (name, flat(v), flat(numbers.get(name, u"not measured"))))
        if hidden:
            row["not_measured"] = hidden

    def is_shown(self, element):
        p = element.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM)
        return 1 if p is None else p.AsInteger()     # with no such setting nothing can hide it, and a tick was refused before

    def check_visible(self, entry, shown, params, numbers, faults):
        numbers[u"visible:" + entry["name"]] = shown
        want = params[entry["visible"]] if entry.get("visible") and entry["name"] not in self.untied_lines else 1
        if shown != want:
            faults.append(u"%s is %s. It should be %s." % (
                entry["name"], u"shown" if shown else u"hidden", u"shown" if want else u"hidden"))

    def faces_now(self, name, look, want, faults):
        """{lock id: mm}. A face is known by the way it looks. Where several look the same way, they are taken
        in order along the axis, so one that stayed behind still shows."""
        groups, out = {}, {}
        for key, axis, way, mm, _ in self.facing(name, want):
            groups.setdefault((axis, way), []).append((mm, key or u""))
        for (axis, way), keys in sorted(groups.items()):
            found = sorted(f[2] for f in look["faces"] if f[:2] == (axis, way))
            if len(found) != len(keys):
                faults.append(u"%s has %d flat faces looking along %s%s. It should have %d." % (
                    name, len(found), u"+" if way > 0 else u"-", axis, len(keys)))
                continue
            for (_, key), v in zip(sorted(keys), found):
                if key:
                    out[key] = v
        return out

    def corners_now(self, s, shape, look, want, numbers, faults):
        """writes where every corner of an extrusion is, and gives {lock id: mm off} for the sides and corners that
        no plane holds."""
        if s["kind"] != "extrusion":
            return {}
        k, flat_axes = R.AXES.index(shape["along"]), [R.AXES.index(a) for a in shape["flat"]]
        middle = sum(self.solid_box(s["name"], look)[2 * k:2 * k + 2]) / 2.0
        return self.pair_corners(s["name"], shape, [
            set(tuple(rounded(p[i]) for i in flat_axes) for p in look["points"] if (p[k] > middle) == upper)
            for upper in (False, True)], want, numbers, faults)

    def pair_corners(self, name, shape, both, want, numbers, faults):
        """both = the measured corners at each end of a solid, or the corners of a fill once. Each corner is paired with
        the nearest measured one, and no measured corner is used twice."""
        corners = [(loop["hole"], i, p) for loop in shape["loops"] for i, p in enumerate(R.corner_points(loop, want))]
        worst = {}                                   # {(hole, corner): (mm off, [mm, mm])}, the worse of its two ends
        for ends in both:
            pairs = sorted((math.sqrt((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2), hole, i, q) for hole, i, p in corners for q in ends)
            done, used = set(), set()
            for miss, hole, i, q in pairs:
                if (hole, i) not in done and q not in used:
                    done.add((hole, i))
                    used.add(q)
                    worst[(hole, i)] = max(worst.get((hole, i), (0.0, q)), (miss, q))
            for hole, i, _ in corners:
                if (hole, i) not in done:
                    faults.append(u"%s has no corner left for %s." % (name, R.corner_id(name, hole, i)))
                    worst[(hole, i)] = None
            if None in worst.values():
                return {}
        out = {}
        for loop in shape["loops"]:
            hole, n = loop["hole"], len(loop["corners"])
            for i, (c, side) in enumerate(zip(loop["corners"], loop["sides"])):
                miss, spot = worst[(hole, i)]
                for axis, v in zip(shape["flat"], spot):
                    numbers[u"corner:%s:%s%d:%s" % (name, u"hole %d:" % hole if hole else u"", i + 1, axis.lower())] = v
                if c["loose"]:
                    out[R.corner_id(name, hole, i)] = miss
                if side["plane"] is None:
                    out[side["id"]] = max(miss, worst[(hole, (i + 1) % n)][0])
                elif side["held_by"] == u"fill_edge":
                    out[side["id"]] = max((spot[side["k"]], worst[(hole, (i + 1) % n)][1][side["k"]]),
                                          key=lambda v: abs(v - want[side["plane"]][1]))
        return out

    def circles_now(self, name, shape, look, want, numbers, faults):
        """{lock id: mm} for the centre of every round outline, and its radius. Each circle is paired with the nearest
        measured one at both ends of the solid, and the worse end counts."""
        out, loops = {}, [l for l in shape["loops"] if l["circle"] is not None]
        middle = sum(self.solid_box(name, look)[2 * R.AXES.index(shape["along"]):][:2]) / 2.0
        for upper in (False, True):
            left = [(spot, radius) for along, spot, radius in look["circles"] if (along > middle) == upper]
            if len(left) != len(loops):
                faults.append(u"%s has %d circles at one end. It should have %d." % (name, len(left), len(loops)))
                return {}
            miss = lambda loop, c: max([abs(a - b) for a, b in zip(R.centre(loop, want), c[0])] + [abs(c[1] - loop["circle"])])
            for _, i, c in sorted((miss(l, c), i, c) for i, l in enumerate(loops) for c in left):
                if c not in left or (upper, i) in out:
                    continue
                left.remove(c)
                out[(upper, i)] = c
        spots = {}
        for i, loop in enumerate(loops):
            ends = [out[(upper, i)] for upper in (False, True)]
            radius = max((c[1] for c in ends), key=lambda r: abs(r - loop["circle"]))
            numbers[u"circle:%s:%sradius" % (name, u"hole %d:" % loop["hole"] if loop["hole"] else u"")] = rounded(radius)
            if abs(radius - loop["circle"]) > NEAR:
                faults.append(u"A circle of %s has a radius of %.3f mm. It should be %s." % (name, radius, flat(loop["circle"])))
            for side in loop["sides"]:
                goal = want[side["plane"]][1]
                spots[side["id"]] = max((c[0][side["k"]] for c in ends), key=lambda v: abs(v - goal))
        return spots

    def lock_table(self):
        """what is judged at every size. The depth of a 2D part is left out where Revit has its own, and so is a part that
        a person still has to place."""
        later = [p["part"] for p in self.to_place]
        return [l for l in R.locks(self.family) if l["id"] not in [name + u"/on" for name in self.adrift] and l["id"].split(u"/")[0] not in later]

    def goals(self, at):
        """{lock id: where the thing it holds should be}, to tell the tests that moved it from those that didn't."""
        out = dict((l["id"], at[l["plane"]][1]) for l in R.locks(self.family) if l["plane"] != u"-")
        for s, shape, _ in self.in_order(self.solids, "solids") + self.in_order(self.fills, "fills"):
            for loop in [l for l in shape["loops"] if l["circle"] is None]:
                points = [[rounded(v) for v in p] for p in R.corner_points(loop, at)]
                for i, side in enumerate(loop["sides"]):
                    out[R.corner_id(s["name"], loop["hole"], i)] = points[i]
                    out.setdefault(side["id"], [points[i], points[(i + 1) % len(points)]])
        for l in [l for l in self.family.get("lines", []) if l.get("arc")]:
            ends = R.line_shape(l, at, self.recipe["sizes"])["ends"]
            out[l["name"] + u"/arc"] = [[rounded(v) for v in p] for p in ends]
        return out

    def check_locks(self, table, spots, hidden, want, numbers, faults, goals):
        normal, out = self.goals(self.at), [l["name"] for l in self.family.get("lines", []) if l["name"] not in self.lines]
        for l in table:
            key, line = l["id"], self.held[l["id"]]
            if key.split(u"/")[0] in hidden + out:
                continue
            line["tests"] += 1
            if goals[key] != normal[key]:
                line["moved"] += 1
            if key not in spots:
                faults.append(u"%s, held to a plane, could not be measured." % key)
                continue
            if l["held_by"] in R.OPEN:
                miss = spots[key]                    # already the distance from where it should be
            else:
                numbers[u"lock:" + key] = rounded(spots[key])
                miss = abs(spots[key] - want[l["plane"]][1])
            line["worst"] = max(line["worst"], rounded(miss))
            if miss <= NEAR:
                line["held"] += 1
            else:
                faults.append(u"%s NOT HELD to its plane: it is %.3f mm from %s." % (
                    key, miss, l["plane"] if l["plane"] != u"-" else u"where it should be"))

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

    def to_tie(self, names=None):
        """what a person has to do for each family type parameter: {"parameter", "families", "parts", "ids"}."""
        out = []
        for p in R.swaps(self.family):
            parts = [(n["name"], self.nested[n["name"]][1]) for n in R.swapped(self.family, p["name"]) if names is None or n["name"] in names]
            if parts:
                out.append({"parameter": p["name"], "families": sorted(set(name_of(e.Symbol.Family) for _, e in parts)),
                            "parts": [name for name, _ in parts], "ids": [e.UniqueId for _, e in parts]})
        return out

    # -------------------------------------------------------------- the open family once more, after a person tied its parts
    def made(self):
        """what check() needs to know its way round this family later on, also after it was saved and opened again. A lock
        that Revit took out, and that the tests didn't miss, isn't looked for again."""
        ids, gone = lambda made: dict((n, e.UniqueId) for n, e in made), self.dropped["locks"] if self.dropped else []
        return {"planes": ids(self.plane.items()), "solids": ids((n, x[2]) for n, x in self.solids.items()),
                "nested": ids((n, x[1]) for n, x in self.nested.items()), "lines": ids((n, x[1]) for n, x in self.lines.items()),
                "to_place": self.to_place, "to_link": self.to_link, "untied_lines": self.untied_lines, "reversed": sorted(self.reversed), "values": self.values, "answers": self.answers,
                "facts": self.facts(), "refused": self.refused, "kept": [[what, e.UniqueId, how] for what, e, how in self.kept if what not in gone]}

    def facts(self):
        """what the tests don't measure, read back: how much there is of everything, and every setting that is made once.
        {what: how it reads}. What can't be read never stops anything, because the family is built by now: it isn't
        compared, and the report says why."""
        out, setting = {}, lambda e, key: e.get_Parameter(getattr(DB.BuiltInParameter, key))

        def read(what, get):
            try:
                out[what] = u"%s" % get()
            except Exception as ex:
                out[what] = NOT_READABLE
                self.learned.append({"settles": u"whether the check can compare every setting", "expected": u"a value",
                                     "asked": what, "answer": u"not readable: %s" % first_line(ex)})

        def levels(solid):
            v = solid.GetVisibility()
            return u", ".join(l for l, on in ((u"coarse", v.IsShownInCoarse), (u"medium", v.IsShownInMedium), (u"fine", v.IsShownInFine)) if on) or u"none"

        def material(solid):
            p = self.fm.GetAssociatedFamilyParameter(setting(solid, "MATERIAL_ID_PARAM"))
            return u"not linked" if p is None else p.Definition.Name
        read(u"The number of solids", lambda: len(self.all(DB.GenericForm)))
        read(u"The number of placed parts", lambda: len(self.all(DB.FamilyInstance)) - len(self.by_person))
        read(u"The number of reference planes", lambda: len(self.all(DB.ReferencePlane)))
        read(u"The number of parameters", lambda: len(list(self.fm.Parameters)))
        for name, p in self.params.items():
            read(u"The kind of the parameter %s" % name, lambda: u"instance" if p.IsInstance else u"type")
            read(u"The group of the parameter %s" % name, lambda: p.Definition.GetGroupTypeId().TypeId)
        for name, p in self.plane.items():
            if not isinstance(p, DB.Level):
                read(u"Is Reference of the plane %s" % name, lambda: is_reference(p))
        for name, (_, _, solid) in self.solids.items():
            read(u"The subcategory of %s" % name, lambda: name_of(solid.Subcategory))
            read(u"The material of %s" % name, lambda: material(solid))
            read(u"The detail levels of %s" % name, lambda: levels(solid))
        for name, (_, part) in self.nested.items():
            read(u"The visibility setting of %s" % name, lambda: setting(part, "GEOM_VISIBILITY_PARAM").AsInteger())
        return out

    def check_parts(self):
        """is every loaded family still the one this recipe describes? Another version may have been loaded since the build."""
        for n, part in self.in_order(self.nested, "nested"):
            if not n.get("swap"):
                self.item = n["name"]
                self.check_loaded(n, part, True)
        for name in sorted(self.choices):
            n, part = self.nested[R.swapped(self.family, name)[0]["name"]]
            for choice, _ in self.choices[name]:
                self.item = R.short(choice)
                trial = DB.SubTransaction(self.doc)
                trial.Start()
                try:
                    self.set(name, choice)
                    self.doc.Regenerate()
                    self.check_loaded(n, part, True)
                finally:
                    trial.RollBack()

    def take_over(self, made):
        """find everything again. Gives the locks and dimensions that are gone, as lost() does."""
        self.after_commit = True
        self.start(1, u"the open family")
        for p in self.family["parameters"]:
            self.params[p["name"]], self.kinds[p["name"]] = self.fm.get_Parameter(p["name"]), p["kind"]
        self.plane = dict((n, self.doc.GetElement(i)) for n, i in made["planes"].items())
        for s in self.family.get("solids", []):
            self.solids[s["name"]] = (s, R.outline(s, self.recipe["sizes"]), self.doc.GetElement(made["solids"][s["name"]]))
        self.to_place, self.untied_lines = list(made.get("to_place") or []), list(made.get("untied_lines") or [])
        self.to_link = list(made.get("to_link") or [])
        for n in self.family.get("nested", []):
            if n["name"] in made["nested"]:
                self.nested[n["name"]] = (n, self.doc.GetElement(made["nested"][n["name"]]))
        self.lines = dict((l["name"], (l, self.doc.GetElement(made["lines"][l["name"]]))) for l in self.family.get("lines", []) if l["name"] in made["lines"])
        self.reversed = set(made["reversed"])
        lose = [n for n, e in list(self.params.items()) + list(self.plane.items()) + [(n, x[2]) for n, x in self.solids.items()] + [
            (n, x[1]) for n, x in list(self.nested.items()) + list(self.lines.items())] if e is None]
        if lose:
            raise BuildError(u"These are gone from the open family, so it can't be checked: %s." % u", ".join(sorted(lose)))
        self.find_choices()
        self.values, self.answers, self.refused = made["values"], made["answers"], list(made["refused"])
        self.before = made["facts"]
        self.at = R.planes(self.family, self.standards, self.values)
        self.find_wall()
        self.opening = (self.all(DB.Opening) or [None])[0] if self.family.get("opening") else None
        self.find_placed()
        locks, rest = [], []
        for what, i, how in made["kept"]:
            e = self.doc.GetElement(i)
            if e is not None:
                self.kept.append((what, e, how))
            elif how == u"lock":
                locks.append((what, u"%s is gone." % what))
            else:
                rest.append(u"%s is gone." % what)
        more = self.lost()
        there = [what for what, _, _ in self.kept]
        self.doubles += [what for what, _ in locks if what in there]
        return [x for x in locks if x[0] not in there] + more[0], rest + more[1]

    def find_placed(self):
        """the 2D parts that a person has placed since the build: each is the one nearest to where the recipe has it."""
        mine, far = [part.Id for _, part in self.nested.values()], []
        found = [e for e in self.all(DB.FamilyInstance) if e.Id not in mine]
        for n in [n for n in self.family.get("nested", []) if n["name"] in [p["part"] for p in self.to_place]]:
            for i, e in enumerate(found):
                if name_of(e.Symbol.Family) == n["family"]:
                    now = self.nested_at(n, e)
                    far.append((max(abs(now[R.AXES.index(h["axis"])] - self.at[h["plane"]][1]) for h in n["holds"]), i, n))
        used = []
        for _, i, n in sorted(far, key=lambda f: f[:2]):
            if i not in used and n["name"] not in self.nested:
                used.append(i)
                self.nested[n["name"]] = (n, found[i])
                self.by_person.append(n["name"])
                self.depth_of(n, found[i], [self.at[n["on"]][1] if n.get("on") else 0.0] * 3)
        self.to_place = [p for p in self.to_place if p["part"] not in self.by_person]

    def wrong_settings(self):
        """what a person still has to set on the 2D parts they placed."""
        out = []
        for name in self.by_person:
            n, part = self.nested[name]
            if name_of(part.Symbol) != n["type"]:
                out.append(u"%s has the type %s. Pick %s in the Type Selector." % (name, name_of(part.Symbol), n["type"]))
            if not n.get("on") and turned(part):
                out.append(u"%s is turned or mirrored. Delete it and place it again as it comes, without turning it." % name)
            front = part.LookupParameter(FRONT)
            if n.get("on") and front is not None and front.AsInteger() != 1:
                out.append(u"%s isn't drawn in front. Select it and tick %s in its Properties." % (name, FRONT))
            want, levels = n.get("detail") or list(LEVELS), part.get_Parameter(DB.BuiltInParameter.GEOM_VISIBILITY_PARAM)
            now = [l for l in (u"coarse", u"medium", u"fine") if levels.AsInteger() & LEVELS[l]] if levels is not None else want
            if sorted(now) != sorted(want):
                out.append(u"%s shows at %s. Select it, click Edit next to Visibility/Graphics Overrides and tick only %s." % (
                    name, u", ".join(now) or u"no detail level", u" and ".join(want)))
        return out

    def lost(self):
        """what is gone, as lost() gives it. A circle's centre has a lock on each of its arcs: one that is gone while another
        still holds is no loss. It is named in the report and not looked for again."""
        locks, rest = lost(self.kept)
        gone = [what for what, _ in locks]
        held = set(what for what, _, how in self.kept if how == u"lock" and gone.count(what) < len([k for k in self.kept if k[0] == what]))
        self.doubles += [what for what in gone if what in held]
        self.kept = [k for k in self.kept if k[0] not in held or not lost([k])[0]]
        return [x for x in locks if x[0] not in held], rest

    def untied(self):
        """names of the placed parts that stay as they are when their parameter picks another family."""
        out = []
        for name in sorted(self.choices):
            for i, (choice, _) in enumerate(self.choices[name]):
                self.start(13, u"%s, %s" % (name, R.short(choice)))
                trial = DB.SubTransaction(self.doc)
                trial.Start()
                try:
                    self.set(name, choice)
                    self.doc.Regenerate()
                    out += [n["name"] for n in R.swapped(self.family, name) if self.chosen(name, self.nested[n["name"]][1].Symbol.Id) != i + 1]
                finally:
                    trial.RollBack()
        for n, part in [x for x in self.in_order(self.nested, "nested") if x[0].get("swap")]:
            try:                                     # nice to know: Revit said "nothing" for three tied parts (2026-12-26), so only a real swap shows it
                p = self.fm.GetAssociatedFamilyParameter(part.get_Parameter(DB.BuiltInParameter.ELEM_TYPE_PARAM))
                says = u"nothing" if p is None else p.Definition.Name
            except Exception as ex:
                says = first_line(ex)
            self.learned.append({"settles": u"whether a script can see that a part was tied by hand", "expected": None,
                                 "asked": u"what the type of %s is tied to, according to Revit. It may say nothing for a part that is tied, and the tests show the "
                                          u"real swap" % n["name"], "answer": says})
        return out

    def check_open(self, gone, rest):
        """everything the recipe says about the open family, then every test size, with Revit doing the swapping."""
        wrong = self.wrong_settings()                # first: another type would look like an older family
        if not wrong:
            self.check_parts()
        now, first = self.facts(), self.family["types"][0]["name"]
        faults = list(rest) + wrong + [u"%s was %s when it was built, and is now %s." % (
            what, was, now.get(what)) for what, was in sorted(self.before.items()) if now.get(what) != was != NOT_READABLE]
        types = dict((name_of(t), t) for t in self.fm.Types)
        want = sorted(t["name"] for t in self.family["types"])
        if sorted(types) != want:
            raise BuildError(u"The family has the types %s. It should have %s." % (u", ".join(sorted(types)), u", ".join(want)))
        faults += self.read_choices() + self.wrong_sizes(u" Type that in and check again.")      # it would make every test wrong
        self.fm.CurrentType = types[first]
        self.doc.Regenerate()
        if not faults:
            self.test(self.free_fixed_sizes())
            still = [u"Lock " + l for l, row in self.held.items() if not row["moved"]]
            if gone or self.doubles:
                self.dropped = {"locks": [what for what, _ in gone], "not judged": [what for what, _ in gone if what in still],
                                "doubles": self.doubles, "sizes": len([c for c in self.cases if not c.get("skipped")]), "of": len(self.cases)}
        if faults or gone and [c for c in self.cases if c["faults"]]:
            self.cases = self.cases + [{"name": u"the open family", "numbers": {}, "faults": faults + [wrong for _, wrong in gone]}]

    def run(self):
        self.check_template()
        self.make_type()
        self.make_parameters()
        self.make_planes()
        self.make_dimensions()
        self.make_subcategories()
        self.type_planes()
        self.make_fill_types()
        self.make_opening()
        self.make_flip()
        self.make_solids()
        for self.layer in self.layers:
            self.make_fills()
            self.make_lines()
            self.make_locks()
            self.make_nested()
        if len(self.layers) > 1:
            self.note(u"Made last, to lie in front. Look whether they do", u", ".join(
                x["name"] for layer in self.layers[1:] for key in ("fills", "lines", "nested")
                for x in self.family.get(key, []) if x.get("front", 0) == layer))
        self.make_visibility()
        self.make_formulas()
        self.make_types()
        waits = [(l["part"], l["nested"]) for l in self.to_link]
        self.to_link += self.stray([{"part": n["name"], "nested": l["nested"], "host": l["host"]} for n in self.family.get("nested", [])
                                    for l in n.get("links", []) if (n["name"], l["nested"]) not in waits])
        self.test()
        self.in_a_thicker_wall()
        self.lock_fixed_sizes()
        self.version_line()

    def version_line(self):
        """the family says which recipe it comes from, in a text that nobody types over. Last of all, so nothing measured depends on it.
        Without it the family is as good, so a refusal is only told."""
        line, new, got = R.version_line(self.recipe, self.family), None, None
        self.start(12, VERSION_LINE)
        try:
            new = self.fm.AddParameter(VERSION_LINE, DB.GroupTypeId.IdentityData, DB.SpecTypeId.String.Text, False)
            self.fm.SetFormula(new, u'"%s"' % line)
            got = self.fm.get_Parameter(VERSION_LINE).Formula or u"no formula"
        except Exception as ex:
            got = first_line(ex)
            if new is not None:
                try:
                    self.fm.RemoveParameter(new)
                except Exception:                    # an empty line that stays harms nothing
                    got += u" The empty parameter stayed."
        self.learned.append({"settles": u"a line in the family that says which recipe it comes from", "asked": VERSION_LINE,
                             "expected": line, "answer": got.strip(u'"')})

def thicken(doc, wall, mm):
    """the wall gets a copy of its type with one thicker layer."""
    other = wall.WallType.Duplicate("Poche Test")
    layers = other.GetCompoundStructure()
    layers.SetLayerWidth(0, mm / MM - wall.Width + layers.GetLayerWidth(0))
    other.SetCompoundStructure(layers)
    wall.WallType = other
    doc.Regenerate()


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


def angle_names(b):
    """which of the measured numbers are angles. They are compared more closely than lengths."""
    links = [(n["name"], l) for n in b.family.get("nested", []) for l in n.get("links", [])]
    return [u"param:" + n for n, kind in sorted(b.kinds.items()) if kind == u"angle"] + [
        u"link:%s:%s" % (name, l["nested"]) for name, l in links if b.kinds.get(l["host"]) == u"angle"]


def lost(kept):
    """what the build made to hold the family, and Revit no longer has: ([(lock, what is wrong)], [what is wrong with the rest])."""
    locks, rest = [], []
    for what, d, how in kept:
        wrong = None
        try:
            if not d.IsValidObject:
                wrong = u"%s is gone." % what
            elif how == u"lock" and not d.IsLocked:
                wrong = u"%s is no longer locked." % what
            elif how == u"label" and d.FamilyLabel is None:
                wrong = u"%s has lost its parameter." % what
            elif how == u"equal" and not d.AreSegmentsEqual:
                wrong = u"%s is no longer equal." % what
        except Exception as ex:
            if own_mistake(ex):
                raise
            wrong = u"%s can't be read any more: %s" % (what, first_line(ex))
        if wrong and how == u"lock":
            locks.append((what, wrong))
        elif wrong:
            rest.append(wrong)
    return locks, rest


def already_there(planes, solids, parts):
    """what a family has that has to be empty before a build, in words."""
    out = [u"%s %s" % (u"the plane" if len(planes) == 1 else u"the planes", u", ".join(sorted(planes)))] if planes else []
    if solids:
        out.append(u"1 extrusion" if len(solids) == 1 else u"%d extrusions" % len(solids))
    names = [name_of(e.Symbol.Family) for e in parts]
    return out + [u"%d placed %s" % (names.count(n), n) for n in sorted(set(names))]


def is_2d(family):
    """is a loaded family a detail item or an annotation? Not asked by its FamilyPlacementType: in a 3D family Revit gives a detail
    item another one than ViewBased (2026-12-26)."""
    c = family.FamilyCategory
    return c is not None and c.Id in [DB.ElementId(k) for k in (DB.BuiltInCategory.OST_DetailComponents, DB.BuiltInCategory.OST_GenericAnnotation)]


def ways_in(doc, symbol, spot, view, on, level):
    """[(words, call)]: every way a script has to put a loaded 2D family in a view of a 3D family. Revit refused the first on
    2026-12-26 ("its FamilyPlacementType is not ViewBased"): there a detail item is WorkPlaneBased. It took the second, and the fourth. The
    third and sixth came out mirrored, the last two lay on the floor. Its own words about each way are kept. on = the plane or level that
    the view looks at. A 2D family has none, and no level."""
    make, right, plain = doc.FamilyCreate, view.RightDirection, DB.Structure.StructuralType.NonStructural
    facing = lambda: DB.SketchPlane.Create(doc, DB.Plane.CreateByOriginAndBasis(spot, right, view.UpDirection))
    named = lambda: DB.SketchPlane.Create(doc, on.Id)
    whole = lambda: on.GetPlaneReference() if isinstance(on, DB.Level) else on.GetReference()
    ways = [(IN_VIEW, lambda: make.NewFamilyInstance(spot, symbol, view)),
            (u"on a work plane that faces the view", lambda: make.NewFamilyInstance(spot, symbol, facing(), plain)),
            on and (u"on the plane as its work plane", lambda: make.NewFamilyInstance(spot, symbol, named(), plain)),
            (u"on a work plane, with a direction", lambda: make.NewFamilyInstance(spot, symbol, right, facing(), plain)),
            (u"on that work plane as on a face", lambda: make.NewFamilyInstance(facing().GetPlaneReference(), spot, right, symbol)),
            on and (u"on the plane as on a face", lambda: make.NewFamilyInstance(whole(), spot, right, symbol)),
            (u"at a point", lambda: make.NewFamilyInstance(spot, symbol, plain)),
            level and (u"on the level", lambda: make.NewFamilyInstance(spot, symbol, level, plain))]
    return [w for w in ways if w]


def put_down(doc, put):
    """place a part. Whatever goes wrong is Revit's answer to this way: IronPython shows a call it can't match as a mistake of ours."""
    try:
        part = put()
        doc.Regenerate()
    except Exception as ex:
        raise BuildError(first_line(ex))
    if part is None or not part.IsValidObject:
        raise BuildError(u"Revit gave nothing back.")
    return part


def upright(doc, part, view):
    """turn a placed 2D part until its own Y runs up in the view. An error when it doesn't lie in the view."""
    out, up, ways = view.ViewDirection, view.UpDirection, part.GetTransform()
    if max(abs(ways.BasisX.DotProduct(out)), abs(ways.BasisY.DotProduct(out))) > 1e-6:
        raise BuildError(u"It doesn't lie in the view '%s'." % name_of(view))
    turn = math.atan2(ways.BasisY.CrossProduct(up).DotProduct(out), ways.BasisY.DotProduct(up))
    if abs(turn) > 1e-6:
        at = part.Location.Point
        DB.ElementTransformUtils.RotateElement(doc, part.Id, DB.Line.CreateBound(at, at.Add(out)), turn)
        doc.Regenerate()


def mirrored(part, view):
    return part.GetTransform().BasisX.DotProduct(view.RightDirection) < 0


def turned(part):
    """does a part in a 2D family lie any other way than it was drawn? The space bar turns it a quarter."""
    ways = part.GetTransform()
    return ways.BasisX.X < 1 - 1e-6 or ways.BasisY.Y < 1 - 1e-6


def switch_levels(doc, p, want):
    """tick only the wanted detail levels in the number behind Visibility Settings: [(number set, number read)]. Revit answered -1
    with one level taken off by ticking all three (2026-12-26), so a negative number is never set. A second try starts from
    what Revit made of the first."""
    every, tries = sum(LEVELS.values()), []
    while len(tries) < 2 and (not tries or tries[-1][1] & every != want):
        now = p.AsInteger()
        number = ((ALL_ON if now < 0 else now) & ~every) | want
        p.Set(number)
        doc.Regenerate()
        tries.append((number, p.AsInteger()))
    return tries


def undo(change):
    """undo a whole transaction without Revit showing what went wrong in it. False if it is still there."""
    try:
        status = change.RollBack(change.GetFailureHandlingOptions().SetClearAfterRollback(True))
    except Exception:
        if change.GetStatus() != DB.TransactionStatus.Started:
            raise
        status = change.RollBack()
    return status == DB.TransactionStatus.RolledBack


def build(doc, recipe, standards, name, where=u"revit", when=u"", versions=None, listen=None, trial=False, say=None,
          stop=None, also=None):
    """build one family and return its report (poche_family_report). Never raises for a failed build.
    listen(transaction, list, names) writes Revit's own messages into the list (poche_family_listen). Without it Revit
    shows them in its own window. trial = build and test it, then undo it whatever happened. say(text) is told each
    step as it starts. stop = why it must not be built: only the report is made. also(build) runs after a trial's tests,
    before it is undone."""
    b, broke, by_hand, made = None, None, [], None
    about = about_it(recipe, name)
    change = DB.Transaction(doc, "Poche: build " + name)
    try:
        b = Build(doc, recipe, standards, name)
        b.say = say
        if stop:
            raise BuildError(stop)
        missing = R.not_built_yet(b.family)
        if missing:
            raise BuildError(u"The engine can't build these yet: %s." % u", ".join(missing))
        change.Start()
        if listen:
            listen(change, b.said, b.names)
        b.run()
        if b.stopped:
            raise Refusals(u"%d things were refused. The first: %s" % (len(b.stopped), b.stopped[0]["error"]))
        if trial:
            if also:
                b.start(13, u"more to try")
                also(b)
            b.start(13, u"undoing the trial")
            if not undo(change):
                raise BuildError(u"The trial could not be undone.")
        else:
            b.start(13, u"keeping the changes")
            if change.Commit() != DB.TransactionStatus.Committed:
                raise BuildError(u"Revit didn't keep the changes. %s" % u" ".join(m["text"] for m in b.said if m["error"]))
            gone, rest = b.lost()
            after = {"name": u"after Revit kept the changes", "numbers": {}, "faults": [wrong for _, wrong in gone] + rest}
            before = b.cases
            if after["faults"]:                      # in the report already now, in case the last test stops
                b.cases = before + [after]
            off = b.test_again(gone)
            after["faults"] = after["faults"] + off if off else rest     # locks that went and are not missed are no fault
            b.cases = before + [after] if after["faults"] else before
            if not failed(b) and (R.swaps(b.family) or b.to_place or b.to_link):
                b.start(13, u"writing down what was made, for the check")
                by_hand, made = b.to_tie(), b.made()
    except Exception as ex:
        broke = why_it_stopped(ex, sys.exc_info()[2], b, change, stop)
    r = report_on(b, broke, where, name, when, versions, about, [] if broke else by_hand)
    r["made"] = made
    return r


def check(doc, recipe, standards, name, made, where=u"revit", when=u"", versions=None, listen=None, say=None):
    """test a family that build() made before, once a person has tied its swapped parts. Nothing is built and everything is
    undone. made = the "made" of the first report. When a part isn't tied yet, that is all the report says."""
    b, broke, loose = None, None, []
    about = about_it(recipe, name)
    change = DB.Transaction(doc, "Poche: check " + name)
    try:
        b = Build(doc, recipe, standards, name)
        b.say, b.by_hand = say, True
        change.Start()
        if listen:
            listen(change, b.said, b.names)
        gone, rest = b.take_over(made)
        loose = b.untied()
        if not b.to_place:
            b.to_link = b.not_linked()
        if not loose and not b.to_place and (b.wrong_settings() or not b.to_link):       # a part that lies wrong comes before its links
            b.check_open(gone, rest)
        if b.stopped:
            raise Refusals(u"%d things were refused. The first: %s" % (len(b.stopped), b.stopped[0]["error"]))
        loose = b.to_tie(loose)
        b.start(13, u"undoing the tests")
        if not undo(change):
            raise BuildError(u"The tests could not be undone.")
    except Exception as ex:
        broke, loose = why_it_stopped(ex, sys.exc_info()[2], b, change, None), []
    r = report_on(b, broke, where, name, when, versions, about, loose)
    r["checked"] = True
    return r


def about_it(recipe, name):
    """what was built. "part" is the family alone, so it is known again in another recipe or version. "whole" is
    the family with all that is inside it, and "line" is what its parameter Poche Version says."""
    own = [f for f in recipe.get("families", []) if f["name"] == name]
    return {"id": recipe.get("id"), "version": recipe.get("version"), "fingerprint": R.fingerprint(recipe), "family": name,
            "part": R.part_print(recipe, own[0]) if own else None, "whole": R.whole_print(recipe, own[0]) if own else None,
            "line": R.version_line(recipe, own[0]) if own else None}


def failed(b):
    return [c for c in b.cases if c.get("faults")]


def why_it_stopped(ex, trace, b, change, stop):
    """undo what is open, and give the report's "break"."""
    lines = lines_of(trace)
    if change.GetStatus() == DB.TransactionStatus.Started:
        undo(change)
    undone = not stop and change.GetStatus() in (DB.TransactionStatus.RolledBack, DB.TransactionStatus.Uninitialized)
    step, item, error, kind_of_error = b.step if b else STEPS[0], b.item if b else u"", first_line(ex), origin(ex)[0]
    first = b.stopped[0] if b and b.stopped else None
    if first:                                        # the break is the first thing refused, not what followed from it
        step, item, kind_of_error = first["step"], first["item"], first["error_type"]
        if not isinstance(ex, Refusals):
            error = u"%d things were refused. The first: %s It then stopped at: %s" % (len(b.stopped), first["error"], error)
    kind = u"script fault" if own_mistake(ex) else None
    return report.make_break(step, error, kind_of_error, None if isinstance(ex, (BuildError, R.RecipeError)) else kind, item=item,
                             lines=lines, made=b.log if b else [], undone=undone,
                             namespace=u"Autodesk" if kind is None else u"", words=whole_text(ex))


def report_on(b, broke, where, name, when, versions, about, by_hand):
    versions = dict(versions or {}, engine=VERSION)
    r = report.make_report(where, name, when, versions, broke, b.refused + b.stopped if b else [], b.log if b else [],
                           b.cases if b else [], recipe=about, locks=[b.held[l["id"]] for l in b.lock_table()]
                           if b and b.held else [], by_hand=by_hand, late=b.late if b else [],
                           to_place=b.to_place if b and not broke and not failed(b) else [],
                           to_link=b.to_link if b and not broke and not failed(b) else [])
    r["placed"] = b.by_person if b else []
    r["revit_said"] = b.said if b else []
    r["dropped"] = b.dropped if b else None
    r["without"] = b.without if b else []
    r["to_lock"] = [{"group": g, "names": names} for g, names in R.to_lock(b.family)] if b else []
    r["outlines"] = b.outlines if b else []
    r["formulas"] = b.formulas if b else []
    r["shared"] = b.shared if b else []
    r["plane_types"] = b.plane_types if b else []
    r["found_hidden"] = sorted(b.found_hidden) if b else []
    r["angles"] = angle_names(b) if b else []
    r["choices"] = b.choices_read if b else []
    r["learned"] = b.learned if b else []
    r["standards"] = {"written": b.recipe["standards"], "built": b.standards["version"]} if b else None
    return r
