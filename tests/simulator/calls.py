# -*- coding: utf-8 -*-
"""Layer 1, step 2: look calls up in the list made by make_call_list.py and check their inputs."""
import io
import json

# Members the reference file leaves out, with where they were seen. dll2llm skips nested classes and
# doesn't print the inputs of indexed properties (get_Parameter, get_Geometry ...).
NESTED = {"SpecTypeId": {"Boolean": {"YesNo": "revit"}, "Int": {"Integer": "revit"}, "String": {"Text": "revit"},
                         "Reference": {"Material": "assumed"}}}
INDEXED = {
    ("Element", "Parameter"): [["BuiltInParameter"], ["Definition"], ["Guid"]],
    ("FamilyManager", "Parameter"): [["BuiltInParameter"], ["Definition"], ["Guid"], ["string"]],
    ("Element", "Geometry"): [["Options"]],
    ("Element", "BoundingBox"): [["View"]],
    ("Categories", "Item"): [["BuiltInCategory"], ["string"]],
    ("CategoryNameMap", "Item"): [["string"]],
    ("CurveArray", "Item"): [["int"]], ("CurveArrArray", "Item"): [["int"]], ("ReferenceArray", "Item"): [["int"]],
    ("FaceArray", "Item"): [["int"]], ("EdgeArray", "Item"): [["int"]],
}
VALUE_TYPES = ("double", "float", "int", "long", "short", "byte", "bool")
LISTS = ("IList", "IEnumerable", "IReadOnlyList")          # a Python list is accepted (project rule S2)
COLLECTIONS = ("ICollection", "ISet", "List", "IDictionary")   # a Python list is refused (project rule S2)

try:
    INTS, TEXTS = (int, long), (str, unicode)              # noqa: F821  IronPython / Python 2
except NameError:
    INTS, TEXTS = (int,), (str,)


class CallList(object):
    def __init__(self, path):
        with io.open(path, encoding="utf-8") as f:
            self.data = json.load(f)
        self.full = self.data["types"]
        self.names = {}
        for full in sorted(self.full, key=lambda n: (not n.startswith("Autodesk.Revit.DB."), n.count("."), n)):
            self.names.setdefault(self.full[full]["name"], full)
        self.elsewhere = self.data["names_only"]

    def type(self, name):
        return self.full.get(name) or self.full.get(self.names.get(name, ""))

    def namespace(self, name):
        """{short name: full name} for one namespace."""
        cut = len(name) + 1
        return dict((f[cut:], f) for f in self.full if f.startswith(name + ".") and "." not in f[cut:])

    def namespaces(self):
        out = set()
        for f in self.full:
            parts = f.split(".")[:-1]
            for i in range(1, len(parts) + 1):
                out.add(".".join(parts[:i]))
        return sorted(out)

    def chain(self, name):
        """the class and everything it inherits from, nearest first."""
        out = []
        while name:
            t = self.type(name)
            if t is None or t["name"] in out:
                break
            out.append(t["name"])
            name = t["base"]
        return out

    def is_a(self, name, wanted):
        for n in self.chain(name):
            if n == wanted or wanted in [i.split("<")[0] for i in self.type(n).get("implements", [])]:
                return True
        return False

    def members(self, full):
        """{name: ("prop"/"method"/"indexed", owner class, [versions])} with inherited ones."""
        t = self.full[full]
        out = {}
        for owner in reversed([t["name"]] + self.chain(t["base"])):
            o = t if owner == t["name"] else self.type(owner)
            for n, versions in o["props"].items():
                if (owner, n) in INDEXED:
                    out["get_" + n] = ("indexed", owner, [{"args": [[k, "key"] for k in kinds],
                                                           "returns": versions[0]["type"]} for kinds in INDEXED[(owner, n)]])
                else:
                    out[n] = ("prop", owner, versions)
            for n, versions in o["methods"].items():
                more = out[n][2] if n in out and out[n][0] == "method" else []
                mine = [[a[0] for a in v["args"]] for v in versions]
                out[n] = ("method", owner, versions + [v for v in more if [a[0] for a in v["args"]] not in mine])
        return out


# ------------------------------------------------------------------ do the inputs fit?
def _inner(kind):
    return kind[kind.index("<") + 1:-1] if "<" in kind else ""


def fit(calls, kind, value, host):
    """0 = exact, higher = needs converting, None = doesn't fit."""
    if kind.startswith("Nullable<"):
        return 0 if value is None else fit(calls, _inner(kind), value, host)
    if value is None:
        return None if kind in VALUE_TYPES or (calls.type(kind) or {}).get("kind") == "enum" else 1
    if kind == "object":
        return 5
    if kind == "Type":
        return 0 if isinstance(value, type) else None
    if kind == "bool":
        return 0 if isinstance(value, bool) else None
    if kind in ("int", "long", "short", "byte"):
        if isinstance(value, bool):
            return 3
        return (0 if kind == "int" else 1) if isinstance(value, INTS) else None
    if kind in ("double", "float"):
        if isinstance(value, bool):
            return None
        return 0 if isinstance(value, float) else 2 if isinstance(value, INTS) else None
    if kind == "string":
        return 0 if isinstance(value, TEXTS) else None
    outer = kind.split("<")[0]
    if outer in LISTS or outer in COLLECTIONS:
        net = getattr(value, "_sim_list", None)
        if net is None and not isinstance(value, (list, tuple)):
            return None
        if net is None and outer in COLLECTIONS or net == "ICollection" and outer in ("IList", "List"):
            return None
        item = _inner(kind)
        if "," in item or not item:
            return 1
        for v in value:
            if fit(calls, item, v, host) is None:
                return None
        return 1
    mine = getattr(value, "_sim_type", None)
    if mine is None:
        return None
    if mine == kind:
        return 0
    if calls.is_a(mine, kind):
        return 1
    return None


def choose(calls, versions, args, host):
    """the version of a call that takes these inputs, or None."""
    best = None
    for v in versions:
        want = v["args"]
        if len(args) != len(want):
            want = [a for a in want if len(a) < 3 or a[2] != "out"]
        if len(args) != len(want):
            continue
        costs = [fit(calls, w[0], a, host) for w, a in zip(want, args)]
        if None in costs:
            continue
        if best is None or sum(costs) < best[0]:
            best = (sum(costs), v)
    return best and best[1]


def kind_name(value):
    return getattr(value, "_sim_type", None) or type(value).__name__


def refuse_text(calls, name, versions, args, host):
    """the message the host's Python gives when no version of a call takes these inputs."""
    given = ", ".join("<class '%s'>" % kind_name(a) for a in args)
    if host == "dynamo":
        return "No method matches given arguments for %s: (%s)" % (name, given)
    if len(versions) == 1:
        want = versions[0]["args"]
        if len(want) != len(args):
            return "%s() takes exactly %d arguments (%d given)" % (name.split(".")[-1], len(want), len(args))
        for w, a in zip(want, args):
            if fit(calls, w[0], a, host) is None:
                return "expected %s, got %s" % (w[0].replace("<", "[").replace(">", "]"), kind_name(a))
    return "No overload of %s takes (%s)" % (name.split(".")[-1], given)
