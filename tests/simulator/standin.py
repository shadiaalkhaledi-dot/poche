# -*- coding: utf-8 -*-
"""Classes that look like Autodesk.Revit, built from the call list.

A name that isn't in the list can't be used, a call with the wrong inputs is refused, and a call
that is in the list but has no rule in behaviours.py stops the run with NotKnown. Nothing is
guessed silently. Rules register themselves with rule and carry a label:
  reference  Autodesk's reference says so
  revit      seen in a Revit 2025 report
  seen       seen by the person in Revit, no report on file
  assumed    nobody has shown it yet
"""
import collections
import sys

import calls as K
from formula import NotKnown

RULES = {"get": {}, "set": {}, "call": {}, "new": {}}
LABELS = ("reference", "revit", "seen", "assumed")

# which step of a family build a call belongs to, for the break report
STEP_OF = {
    "template and category": ("OwnerFamily", "FamilyCategory", "FamilyCreate", "Settings"),
    "family type": ("NewType", "CurrentType"),
    "parameters": ("AddParameter", "Set", "SetDescription", "RenameParameter", "RemoveParameter"),
    "reference planes": ("NewReferencePlane", "Name", "Pinned"),
    "dimensions and labels": ("NewDimension", "FamilyLabel", "AreSegmentsEqual"),
    "subcategories": ("NewSubcategory", "Subcategory", "SetLineWeight", "SetLinePatternId", "LineColor", "LineStyle",
                      "GetLinePatternElementByName", "Duplicate"),
    "solids": ("NewExtrusion", "NewRevolution", "NewDetailCurve", "SketchPlane.Create", "FilledRegion.Create",
               "CreateBound", "StartOffset", "EndOffset"),
    "locks": ("NewAlignment", "IsLocked", "SketchEditScope"),
    "nested parts and links": ("NewFamilyInstance", "Activate", "LinearArray.Create", "Label", "GetReferences",
                               "AssociateElementParameterToFamilyParameter", "LoadFamily", "EditFamily"),
    "visibility and detail levels": ("SetVisibility",),
    "formulas": ("SetFormula",),
}


def rule(kind, *names, **more):
    """rule("call", "FamilyManager.SetFormula", label="revit", edits=True)"""
    def keep(f):
        label = more.get("label", "assumed")
        assert label in LABELS, label
        for n in names:
            RULES[kind][n] = (f, label, more.get("edits", False))
        return f
    return keep


class Crash(BaseException):
    """Dynamo or Revit itself would stop here, so no script can catch it."""


class SimulatorFault(BaseException):
    """A mistake in the simulator itself. Never a finding about the script."""


def error_class(name, bases):
    return type(name, bases, {"_sim_type": name, "Message": property(lambda self: str(self))})


class Enum(object):
    _sim_type = None

    def __init__(self, name, value):
        self._name, self._value = name, value

    def __eq__(self, other):
        return isinstance(other, Enum) and (self._sim_type, self._value) == (other._sim_type, other._value)

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash((self._sim_type, self._value))

    def __int__(self):
        return self._value

    def __str__(self):
        return self._name
    __repr__ = ToString = __str__


class NetCollection(object):
    """ICollection, ISet or IEnumerable: can be walked through, has no [0]."""
    _sim_list = "ICollection"

    def __init__(self, items):
        self._items = list(items)

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)
    Count = Size = property(lambda self: len(self._items))


class NetList(NetCollection):
    """IList or List: also has [0] and Add."""
    _sim_list = "IList"

    def __init__(self, items=()):
        NetCollection.__init__(self, items)

    def __getitem__(self, i):
        return self._items[i]

    def Add(self, item):
        self._items.append(item)


class Net(object):
    """one .NET object."""
    _sim = None
    _sim_type = None
    _listed = ()

    def __init__(self, *args):
        cls = type(self)
        if cls._sim_type != cls.__name__ or "_full" not in cls.__dict__:
            return                                   # a class the script made itself
        self._sim.construct(self, args)

    def __setattr__(self, name, value):
        own_class = "_full" not in type(self).__dict__           # made by the script, so it may keep what it likes
        if not name.startswith("_") and not own_class and not isinstance(getattr(type(self), name, None), Prop):
            raise AttributeError("'%s' object has no attribute '%s'" % (self._sim_type, name))
        object.__setattr__(self, name, value)

    def __iter__(self):
        if "_items" not in self.__dict__:
            raise TypeError("'%s' object is not iterable" % self._sim_type)
        return iter(self._items)

    def _key(self):
        for k in ("_id", "_v", "_text", "_ref"):
            if k in self.__dict__:
                return (k, self.__dict__[k])
        return id(self)

    def __eq__(self, other):
        return isinstance(other, Net) and self._key() == other._key()

    def __ne__(self, other):
        return not self == other

    def __hash__(self):
        return hash(str(self._key()))

    def __str__(self):
        if "_v" in self.__dict__:
            return "(%s)" % ", ".join("%.9f" % c for c in self._v)
        if self._sim_type == "ElementId":
            return str(self._id)
        return self._text if self.__dict__.get("_text") else self.__class__._full
    __repr__ = ToString = __str__

    def Equals(self, other):
        return self == other

    def GetHashCode(self):
        return hash(self)

    def GetType(self):
        raise NotKnown("GetType()", "Use isinstance instead")

    # points add and multiply the way .NET operators do
    def _maths(self, other, f):
        if self._sim_type != "XYZ":
            return NotImplemented
        return self._sim.xyz([f(i) for i in range(3)])

    def __add__(self, o):
        return self._maths(o, lambda i: self._v[i] + o._v[i])

    def __sub__(self, o):
        return self._maths(o, lambda i: self._v[i] - o._v[i])

    def __mul__(self, k):
        return self._maths(k, lambda i: self._v[i] * k)
    __rmul__ = __mul__

    def __truediv__(self, k):
        return self._maths(k, lambda i: self._v[i] / float(k))
    __div__ = __truediv__

    def __neg__(self):
        return self._maths(None, lambda i: -self._v[i])


class Prop(object):
    """a property. A static one answers on the class; a write-only one can't be read."""

    def __init__(self, sim, owner, name, version):
        self.sim, self.owner, self.name, self.v = sim, owner, name, version

    def __get__(self, obj, cls=None):
        sim = self.sim
        if obj is None and not self.v.get("static"):
            return self
        if not self.v["get"]:
            old = sim.host == "pyrevit"
            sim.refused("%s.%s" % (sim.short(obj, cls), self.name), self.name if old else "property cannot be read",
                        "wrong call", "Revit only lets this property be set on a type, not read")
            if old:
                raise AttributeError(self.name)
            raise TypeError("property cannot be read")
        if obj is not None and "_items" in obj.__dict__ and self.name in ("Size", "Count", "IsEmpty"):
            return len(obj._items) == 0 if self.name == "IsEmpty" else len(obj._items)
        if obj is None and self.v["type"] == "ForgeTypeId":
            return sim.make("ForgeTypeId", _text="%s.%s" % (cls._sim_type, self.name))
        return sim.run("get", sim.short(obj, cls), self.name, self.v["type"], obj, ())

    def __set__(self, obj, value):
        sim, where = self.sim, "%s.%s" % (obj._sim_type, self.name)
        if not self.v["set"]:
            sim.refused(where, "property is read-only", "wrong call")
            if sim.host == "pyrevit":
                raise AttributeError("can't assign to read-only property %s of type '%s'" % (self.name, obj._sim_type))
            raise TypeError("property is read-only")
        if K.fit(sim.calls, self.v["type"], value, sim.host) is None:
            text = "%s value cannot be converted to %s" % (K.kind_name(value), self.v["type"])
            sim.refused(where, text, "wrong call")
            raise TypeError(text)
        sim.run("set", obj._sim_type, self.name, None, obj, (value,))

    def GetValue(self, obj):
        """Element.Name.GetValue(x), a known way round a write-only Name in CPython3."""
        if self.sim.host == "pyrevit":
            raise AttributeError("GetValue")
        self.sim.note("whether %s.%s.GetValue(x) reads a name" % (self.owner, self.name),
                      "Read the built-in type name parameter instead")
        return self.sim.run("get", obj._sim_type, "TypeName", "string", obj, ())


class Meth(object):
    """a method. Checks the inputs, then runs its rule."""

    def __init__(self, sim, owner, name, versions):
        self.sim, self.owner, self.name, self.versions = sim, owner, name, versions

    def __get__(self, obj, cls=None):
        def call(*args):
            sim, who = self.sim, sim_name(obj, cls)
            versions = [v for v in self.versions if obj is not None or v.get("static")]
            if not versions:
                raise TypeError("%s.%s needs an object, not the class" % (who, self.name))
            found = K.choose(sim.calls, versions, args, sim.host)
            if found and sim.host == "dynamo" and obj is not None and not found.get("static") and \
                    any(v.get("static") for v in versions):
                found = None      # seen with LinePatternElement.GetLinePattern: CPython3 only finds the class version
            if found is None:
                text = K.refuse_text(sim.calls, "%s.%s" % (who, self.name), versions, args, sim.host)
                sim.refused("%s.%s" % (who, self.name), text, "wrong call")
                raise TypeError(text)
            return sim.run("call", who, self.name, found["returns"], obj, args)
        call.__name__ = str(self.name)
        return call

    def __set__(self, obj, value):
        raise AttributeError("can't set " + self.name)


def sim_name(obj, cls):
    return (obj if obj is not None else cls)._sim_type


class Members(object):
    """a class nested in a class, such as SpecTypeId.Boolean."""

    def __init__(self, sim, path, names):
        for n in names:
            setattr(self, n, sim.make("ForgeTypeId", _text="%s.%s" % (path, n)))


class Sim(object):
    """one simulated Revit with one open family."""

    def __init__(self, call_list, state, host="dynamo"):
        self.calls, self.state, self.host = call_list, state, host
        self.classes, self.namespaces = {}, {}
        self.open = []                      # transactions, outermost first
        self.used = {}                      # {member: label}
        self.notes = collections.OrderedDict()
        self.refusals, self.breaks, self.made = [], [], []
        self.now, self.script, self.step = [], None, None
        self.dynamo_open = None
        # what a test makes Revit do: refuse a call, or have something to say when a change is kept
        self.template_files = {}            # {path: template} of what Application.NewFamilyDocument can open
        self.path, self.paths = "", []      # where the open file is saved, and the same for the files behind it
        self.no_picture = None              # why Revit won't export a picture
        self.also_open = {}                 # {title: path or ""} of the families a person has open behind the one on screen
        self.behind, self.saved = [], {}    # the states of the files that wait behind a new one, and {path: state} of what was saved
        self.category_switches = ("OST_Doors", "OST_GenericModel")    # what Revit lets a family in this template become
        self.category_stays = False         # Revit takes the new category without an error, and keeps the old one
        self.loose_links = ()               # family parameters that Revit says it linked, and didn't
        self.opening_at = None              # 0 = an opening is only cut when it is drawn in the middle of the wall, 0.5 = only on its exterior face
        self.wall_box = None                # (from, to, foot, head) of the template's wall in mm, when a test wants another one
        self.unread = None                  # the name of a family parameter whose value can't be read in words
        self.off_the_floor = False          # True = an opening that reaches the wall's foot is refused
        self.no_sketch_lines = False        # True = the lines of an opening's sketch give nothing to lock
        self.no_reveals = False             # True = a wall doesn't show the faces an opening leaves in it
        self.reload = {}                    # {family: what goes wrong when a script loads it over the old one}, see Document.LoadFamily
        self.no_save = None                 # what Revit says when it refuses to save
        self.unhideable = None              # "no" or "none" = a template's line can't be hidden, or has no Visible setting
        self.stuck = False                  # True = the opening in a template's wall stays where it is
        self.turned_arcs = False            # True = Revit runs a drawn arc from its second end to its first
        self.grid_turn = 1                  # what Revit makes of the angle of a hatch, as a factor
        self.one_outline = False            # True = a single side of a fill can't have its own line style
        self.not_offered = None             # a line name that Revit doesn't offer for the outline of a fill
        self.each_set = False               # True = Revit draws the family at every value that is set, and refuses one it can't
        self.silent_lines = False           # True = Revit takes a line style without a word, and keeps its own
        self.no_invisible = False           # True = a fill can't have an invisible border
        self.no_edges = None                # "ever" or "border" = a fill gives nothing to lock, or not once its border is set
        self.no_centre = None               # "mark" or "ever" = a circle gives no centre until its mark is on, or never
        self.own_depth = None               # mm: Revit puts a 2D part there along its view, whatever a script asks
        self.flat_in_flat = False           # True = a 2D family takes a nested 2D part only as a 3D family does, see flat_ways
        self.flat_ways = ("sketch", "datum", "direction", "face", "point", "level")      # how Revit took a 2D part in a 3D family on
                                            # 2026-12-26. It refused "view" and "own face". Point and level lay it on the floor
        self.mirrored_ways = ()             # the ways, "view" too, in which it comes out mirrored in a 2D family
        self.turned_2d = False              # True = it starts a quarter turn off
        self.stays_in_plan = False          # True = a solid's visibility in a view can't be changed
        self.stays_put = False              # True = a 2D part doesn't move with the reference plane that it was placed on
        self.no_lines = False               # True = a placed 2D part gives no lines to a script
        self.vanishes = None                # vanishes(state, element) = True for what a plan doesn't show, see behaviours.shows
        self.no_mirror = False              # True = Revit doesn't mirror a placed part
        self.mirror_reads = None            # what GetTransform gives for a mirrored part. None = a half turn
        self.locked_families, self.edited_families = (), ()      # names that Revit won't open for editing, or has open already
        self.can_flip = False               # True = a placed part's hand can be flipped
        self.odd_ways = False               # True = a 2D part in a side view gives directions that don't fit the view
        self.no_formula = None              # what a parameter without a formula says: None, or an empty text. Not seen in Revit yet
        self.all_ticked = None              # "first" or "always" = setting detail levels ticks all three, the first time or every time
        self.may_delete = False             # True = Revit lets a script delete what a template brought
        self.deny = None                    # deny(member, arguments) gives the text of a refusal, or None
        self.drops = None                   # drops(parameter) = "gone" or "keeps its text" when Revit drops a new formula
        self.unseen = None                  # unseen(element, hidden shapes asked for) = True when a solid gives no shape
        self.shared_file = u"X:\\made up\\office parameters.txt"      # Revit's own setting, one for the whole program
        self.shared_groups = {}             # {file: {group: {name: id}}}
        self.windows = []                   # what Revit showed in its own window
        self.posted = []                    # [(severity, text)] at the next Commit
        self.window = "cancel"              # what the person presses when nobody listens: cancel or remove constraints

    # -------------------------------------------------------------- classes
    def short(self, obj, cls):
        return sim_name(obj, cls)

    def cls(self, name):
        """the Python class for a type, by short or full name."""
        full = name if name in self.calls.full else self.calls.names.get(name)
        if full is None:
            raise KeyError(name)
        if full in self.classes:
            return self.classes[full]
        t = self.calls.full[full]
        short = str(t["name"])
        if t["kind"] == "enum":
            made = type(short, (Enum,), {"_sim_type": short})
            for n, v in t["values"].items():
                setattr(made, n, made(n, v))
        elif full.startswith("Autodesk.Revit.Exceptions."):
            base = t["base"] and self.calls.type(t["base"])
            made = error_class(short, (self.cls(t["base"]),) if base else (Exception,))
        else:
            base = self.cls(t["base"]) if t["base"] and self.calls.type(t["base"]) else Net
            body = {"_sim_type": short, "_full": full, "_sim": self}
            for n, (kind, owner, versions) in self.calls.members(full).items():
                body[str(n)] = Prop(self, owner, n, versions[0]) if kind == "prop" else Meth(self, owner, n, versions)
            made = type(short, (base,), body)
            for n, names in K.NESTED.get(short, {}).items():
                self.classes[full] = made
                setattr(made, n, Members(self, short + "." + n, names))
        self.classes[full] = made
        return made

    def make(self, name, **values):
        """an object Revit hands back, without going through a constructor."""
        cls = self.cls(name)
        obj = cls.__new__(cls)
        for k, v in values.items():
            object.__setattr__(obj, k, v)
        return obj

    def construct(self, obj, args):
        t = self.calls.full[obj._full]
        found = K.choose(self.calls, t["ctors"], args, self.host)
        if found is None:
            text = ("cannot create an instance of " + t["name"]) if t.get("abstract") else \
                K.refuse_text(self.calls, t["name"], t["ctors"], args, self.host)
            self.refused(t["name"], text, "wrong call")
            raise TypeError(text)
        self.run("new", t["name"], "", None, obj, args)

    # -------------------------------------------------------------- running a rule
    def run(self, kind, who, name, returns, obj, args):
        rules, hit = RULES[kind], None
        if kind == "new":
            hit, where = rules.get(who), who
        else:
            for c in self.calls.chain(who) or [who]:
                if "%s.%s" % (c, name) in rules:
                    hit = rules["%s.%s" % (c, name)]
                    break
            where = "%s.%s" % (who, name)
        if hit is None:
            raise NotKnown("%s%s" % (where, {"get": "", "set": " = ...", "call": "( )", "new": "( )"}[kind]),
                           "It is in Revit 2025, but the simulator has no rule for it yet")
        f, label, edits = hit
        self.now.append(where)
        try:
            if edits and not self.open:
                self.fail("ModificationOutsideTransactionException",
                          "Attempt to modify the model outside of transaction.")
            self.used.setdefault(where, label)
            text = self.deny and self.deny(where, args)
            if text:
                self.fail("InvalidOperationException", text)
            out = f(self, obj, *args)
        except Exception as ex:
            if self.is_revits(ex):
                raise
            raise SimulatorFault("%s: %s: %s" % (where, type(ex).__name__, ex))
        finally:
            self.now.pop()
        if returns and isinstance(out, list):
            outer = returns.split("<")[0]
            if outer in ("IList", "List"):
                return NetList(out)
            if outer in ("ICollection", "ISet", "IEnumerable"):
                return NetCollection(out)
            return self.make(outer, _items=list(out))
        return out

    def is_revits(self, ex):
        """an error the simulated Revit gave on purpose, not a mistake in a rule."""
        return hasattr(ex, "_sim_type")

    # -------------------------------------------------------------- what went wrong, and what isn't known
    def line(self):
        """line of the script that made the current call."""
        f = sys._getframe(1)
        while f is not None:
            if f.f_code.co_filename == self.script:
                return f.f_lineno
            f = f.f_back
        return None

    def step_now(self, where):
        if self.step:
            return self.step
        if [t for t in self.open if t["kind"] == "sub"]:
            return "tests"
        name = where.split(".")[-1]
        for step, names in STEP_OF.items():
            if where in names or name in names:
                return step
        return self.made[-1]["step"] if self.made else "template and category"

    def refused(self, where, text, kind, why=""):
        self.refusals.append({"call": where, "error": text, "kind": kind, "line": self.line(),
                              "step": self.step_now(where), "why": why})

    def fail(self, exception, text, kind="Revit refused it", why=""):
        """raise a Revit exception, and remember it even if the script swallows it."""
        where = self.now[-1] if self.now else "?"
        self.refused(where, text, kind, why)
        ex = self.cls("Autodesk.Revit.Exceptions." + exception)(text)
        ex._sim_refusal = self.refusals[-1]
        raise ex

    def note(self, what, settle="", label="assumed"):
        """the run goes on, but rests on something nobody has shown."""
        if what not in self.notes:
            self.notes[what] = {"what": what, "settle": settle, "label": label, "line": self.line(), "times": 0}
        self.notes[what]["times"] += 1

    def broke(self, ex):
        """the script's whole job is being undone because of ex."""
        if self.breaks and self.breaks[-1]["ex"] is ex:
            return
        hit = getattr(ex, "_sim_refusal", None)
        if hit is None and self.refusals and self.refusals[-1]["error"] == str(ex):
            hit = self.refusals[-1]
        lines, tb = [], ex.__traceback__ if hasattr(ex, "__traceback__") else sys.exc_info()[2]
        while tb is not None:
            if tb.tb_frame.f_code.co_filename == self.script:
                lines.append(tb.tb_lineno)
            tb = tb.tb_next
        self.breaks.append({"ex": ex, "error": str(ex).splitlines()[0] if str(ex) else type(ex).__name__,
                            "type": type(ex).__name__, "call": hit["call"] if hit else None, "lines": lines,
                            "step": hit["step"] if hit else self.step_now(""),
                            "kind": hit["kind"] if hit else "script fault",
                            "made": [dict(m) for m in self.made]})

    # -------------------------------------------------------------- handy
    def xyz(self, v):
        return self.make("XYZ", _v=tuple(float(c) for c in v))

    def eid(self, n):
        return self.make("ElementId", _id=n)

    def value(self, enum, name):
        return getattr(self.cls(enum), name)

    def proxy(self, rec):
        return None if rec is None else self.make(rec.cls, _id=rec.id)

    def rec(self, obj):
        """the stored thing behind an element object."""
        rec = self.state.elements.get(obj._id)
        if rec is None:
            self.fail("InvalidObjectException", "The referenced object is not valid, possibly because it has been "
                      "deleted from the database, or its creation was undone.")
        return rec

    def create(self, rec, name=""):
        rec.fresh = True
        self.state.add(rec)
        self.made.append({"step": self.step_now(self.now[-1] if self.now else ""), "what": rec.cls, "id": rec.id,
                          "name": name})
        return self.proxy(rec)

    # -------------------------------------------------------------- namespaces
    def module(self, name):
        """a stand-in for "from Autodesk.Revit.DB import ..."."""
        if name not in self.namespaces:
            self.namespaces[name] = Namespace(self, name)
        return self.namespaces[name]


class Namespace(object):
    def __init__(self, sim, name):
        self.__dict__.update(_sim=sim, _names=sim.calls.namespace(name), __name__=name, __path__=[])

    def __getattr__(self, name):
        full = self._names.get(name)
        if full:
            return self._sim.cls(full)
        if self.__name__ + "." + name in self._sim.calls.namespaces():
            return self._sim.module(self.__name__ + "." + name)
        if self._sim.calls.elsewhere.get(name, "").startswith(self.__name__):
            raise NotKnown("%s.%s" % (self.__name__, name), "It exists, but its details aren't in the call list")
        raise AttributeError("module '%s' has no attribute '%s' (not in Revit 2025)" % (self.__name__, name))
