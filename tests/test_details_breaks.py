# -*- coding: utf-8 -*-
"""Break lines: a stand-in family that behaves like a break line in Revit, with lengths on the instance and on the type."""
import math
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
MM = 304.8
NEXT, ALL, WAYS = [100], [], {"lines": True}


class V(object):
    def __init__(self, x, y, z=0.0): self.X, self.Y, self.Z = x, y, z
    def DotProduct(self, o): return self.X * o.X + self.Y * o.Y + self.Z * o.Z
    def CrossProduct(self, o): return V(self.Y * o.Z - self.Z * o.Y, self.Z * o.X - self.X * o.Z, self.X * o.Y - self.Y * o.X)


class Id(object):
    def __init__(self): NEXT[0] += 1; self.v = NEXT[0]
    def __eq__(self, o): return isinstance(o, Id) and self.v == o.v
    def __ne__(self, o): return not self == o
    def __hash__(self): return self.v
    def ToString(self): return u"%d" % self.v


class Thing(object):
    category = "OST_DetailComponents"
    SuperComponent = DesignOption = None
    def __init__(self): self.Id = Id(); ALL.append(self)


class Length(object):
    IsReadOnly, StorageType = False, "Double"
    def __init__(self, home, name): self.home, self.Definition = home, types.SimpleNamespace(Name=name, GetDataType=lambda: "Length")
    def AsDouble(self): return self.home[self.Definition.Name] / MM
    def Set(self, v):
        if v <= 0: raise Exception("not a size")
        self.home[self.Definition.Name] = v * MM


class Family(object):
    def __init__(self, name, way="ViewBased", up=True, fixed=False):
        self.Id, self.Name, self.FamilyPlacementType, self.up, self.fixed, self.kinds = Id(), name, way, up, fixed, []
    def GetFamilySymbolIds(self): return [k.Id for k in self.kinds]


class Symbol(Thing):
    IsActive = True
    def __init__(self, family, name, **sizes):
        Thing.__init__(self); self.Family, self.Name, self.sizes = family, name, sizes; family.kinds.append(self)
    Parameters = property(lambda self: [] if self.Family.fixed else [Length(self.sizes, n) for n in sorted(self.sizes)])
    def Duplicate(self, name): assert name not in [k.Name for k in self.Family.kinds]; return Symbol(self.Family, name, **self.sizes)


class Instance(Thing):
    def __init__(self, at, symbol, view):
        Thing.__init__(self)
        self.at, self.Symbol, self.view, self.angle, self.sizes = at, symbol, view, 0.0, {"Left": 150.0, "Right": 150.0, "Masking depth": 200.0}
        if isinstance(at, Line):
            a, b = at.GetEndPoint(0), at.GetEndPoint(1)
            half = (b.X - a.X) * MM / 2
            self.at, self.sizes = V((a.X + b.X) / 2, a.Y), {"Left": half, "Right": half, "Masking depth": 200.0}
    Location = property(lambda self: types.SimpleNamespace(Point=self.at))
    Parameters = property(lambda self: [Length(self.sizes, n) for n in sorted(self.sizes)])
    def ChangeTypeId(self, i): self.Symbol = next(k for k in ALL if k.Id == i)
    def turned(self, x, y):
        c, s = math.cos(self.angle), math.sin(self.angle)
        return V(self.at.X + (x * c - y * s) / MM, self.at.Y + (x * s + y * c) / MM)
    def points(self):
        l, r, d, h, w = -self.sizes["Left"], self.sizes["Right"], self.sizes["Masking depth"], self.Symbol.sizes["Jag Depth"] / 2, self.Symbol.sizes["Jag Width"] / 2
        way = 1 if self.Symbol.Family.up else -1
        return [(l, 0), (-w, 0), (-w / 3, h), (w / 3, -h), (w, 0), (r, 0)], [(l, 0), (r, 0), (r, way * d), (l, way * d)]
    def get_Geometry(self, o): return [Line(self.turned(*a), self.turned(*b)) for a, b in zip(self.points()[0], self.points()[0][1:])] if WAYS["lines"] else None
    def get_BoundingBox(self, view):
        ps = [self.turned(*p) for part in self.points() for p in part]
        return types.SimpleNamespace(Min=V(min(p.X for p in ps), min(p.Y for p in ps)), Max=V(max(p.X for p in ps), max(p.Y for p in ps)))
    def GetTransform(self): c, s = math.cos(self.angle), math.sin(self.angle); return types.SimpleNamespace(BasisX=V(c, s), BasisY=V(-s, c))


class Region(Thing):
    category, line = None, None
    def __init__(self, view, loop): Thing.__init__(self); self.view, self.loop = view, loop
    @staticmethod
    def CreateMaskingRegion(doc, vid, loops): return Region(VIEW, loops[0].lines)
    @staticmethod
    def GetValidLineStyleIdsForFilledRegion(doc): return [HIDDEN]
    def SetLineStyleId(self, i): self.line = i
    def get_BoundingBox(self, view):
        ps = [l.GetEndPoint(0) for l in self.loop]
        return types.SimpleNamespace(Min=V(min(p.X for p in ps), min(p.Y for p in ps)), Max=V(max(p.X for p in ps), max(p.Y for p in ps)))


class Curve(object): pass


class Line(Curve):
    IsBound = True
    def __init__(self, a, b): self.e = a, b
    @staticmethod
    def CreateBound(a, b): return Line(a, b)
    def GetEndPoint(self, i): return self.e[i]


class Loop(object):
    def __init__(self): self.lines = []
    def Append(self, l): self.lines.append(l)


class Step(object):
    def __init__(self, doc, name=None): self.on = False
    def Start(self): self.on, self.was = True, (list(ALL), [(e, dict(e.__dict__), dict(getattr(e, "sizes", {}))) for e in ALL])
    def HasStarted(self): return True
    def HasEnded(self): return not self.on
    def Commit(self): self.on = False; return "Committed"
    def RollBack(self):
        ALL[:], old = self.was
        for e, d, sizes in old:
            e.__dict__.update(d)
            if sizes: e.sizes.clear(); e.sizes.update(sizes)
        for e in ALL:
            if isinstance(e, Symbol): e.Family.kinds[:] = [k for k in e.Family.kinds if k in ALL]
        self.on = False


class Found(list):
    def OfClass(self, c): return Found(e for e in self if isinstance(e, c))
    def OfCategory(self, c): return Found(e for e in self if e.category == c)
    def WhereElementIsNotElementType(self): return Found(e for e in self if not isinstance(e, Symbol))


class Doc(object):
    IsWorkshared = False
    Create = types.SimpleNamespace(NewFamilyInstance=lambda at, k, v: Instance(at, k, v), NewDetailCurve=lambda v, l: Drawn(v, l))
    def Regenerate(self): pass
    def GetElement(self, i): return next(e for e in ALL if e.Id == i)
    def Delete(self, i): ALL[:] = [e for e in ALL if e.Id != i]


class Drawn(Thing):
    category = None
    def __init__(self, view, line): Thing.__init__(self); self.line = line


def move(doc, i, v): e = doc.GetElement(i); e.at = V(e.at.X + v.X, e.at.Y + v.Y)


def rotate(doc, i, axis, a):
    e, p = doc.GetElement(i), axis.GetEndPoint(0)
    x, y = e.at.X - p.X, e.at.Y - p.Y
    e.at, e.angle = V(p.X + x * math.cos(a) - y * math.sin(a), p.Y + x * math.sin(a) + y * math.cos(a)), e.angle + a


class Names(object):
    def __getattr__(self, k): return k


HIDDEN = Id()
FRONT = []
DB = types.SimpleNamespace(
    XYZ=V, Line=Line, Curve=Curve, PolyLine=type("PolyLine", (), {}), GeometryInstance=type("G", (), {}), Options=type("O", (), {}), FamilyInstance=Instance,
    FilledRegion=Region, CurveLoop=Loop, SubTransaction=Step, Transaction=Step, TransactionStatus=Names(), StorageType=Names(), SpecTypeId=Names(),
    FamilyPlacementType=Names(), BuiltInCategory=Names(), BuiltInParameter=Names(), GraphicsStyleType=Names(), CurveElement=type("C", (), {}),
    FilteredElementCollector=lambda d, v=None: Found(ALL), DetailElementOrderUtils=types.SimpleNamespace(BringToFront=lambda d, v, i: FRONT.append(i)),
    ElementTransformUtils=types.SimpleNamespace(MoveElement=move, RotateElement=rotate),
    Category=types.SimpleNamespace(GetCategory=lambda d, c: types.SimpleNamespace(GetGraphicsStyle=lambda k: types.SimpleNamespace(Id=HIDDEN))))
sys.modules["pyrevit"] = types.SimpleNamespace(DB=DB)
sys.modules["System"] = types.SimpleNamespace()
sys.modules["System.Collections"] = types.SimpleNamespace()
sys.modules["System.Collections.Generic"] = types.SimpleNamespace(List=type("L", (), {"__getitem__": lambda self, k: list})())
import poche_details as P             # noqa: E402
import poche_details_breaks as B      # noqa: E402
import poche_details_revit as R       # noqa: E402
R._ready = lambda k: k

VIEW = types.SimpleNamespace(Id=Id(), Scale=5, RightDirection=V(1, 0), UpDirection=V(0, 1))
SET = {u"views": [{u"family": u"D", u"scale": 5, u"box": [-321, 0, -248, 260], u"notes": [], u"cuts": [
    {u"side": k, u"at": a, u"from": f, u"to": t} for k, a, f, t in ((u"T", 260, -321, 0), (u"B", -248, -321, 0), (u"L", -321, -248, 260), (u"R", 0, -248, 260))]}]}


def spot(scale=5):
    VIEW.Scale = scale
    d = types.SimpleNamespace(GetTransform=lambda: types.SimpleNamespace(
        BasisX=V(1, 0), BasisY=V(0, 1), OfPoint=lambda p: V(p.X + 3, p.Y - 2), Inverse=types.SimpleNamespace(OfPoint=lambda p: V(p.X - 3, p.Y + 2))))
    return [types.SimpleNamespace(view=VIEW, detail=d, family=u"D")]


def run(family, side=None, only=None, scale=5, before=None):
    del ALL[:], FRONT[:], family.kinds[:]
    kind, said = Symbol(family, u"1 to 10", **{"Jag Depth": 60.0, "Jag Width": 30.0}), []
    s = {u"views": [dict(SET[u"views"][0], cuts=[c for c in SET[u"views"][0][u"cuts"] if only is None or c[u"side"] == only])]}
    old = before(kind) if before else None
    n = B.place(Doc(), spot(scale), s, kind, side, said)
    placed = [e for e in ALL if isinstance(e, Instance)]
    assert kind.sizes == {"Jag Depth": 60.0, "Jag Width": 30.0}, "a type that others use is never changed"
    assert u"Poch\u00e9 trial" not in [k.Name for k in family.kinds]
    again = B.place(Doc(), spot(scale), s, kind, side, [])
    assert again == 0 and len([e for e in ALL if isinstance(e, Instance)]) == len(placed), "never doubled"
    return n, placed, said, old


def right(e, b, scale):
    """the box of what was placed, against the end it hides"""
    box, place = e.get_BoundingBox(VIEW), R.On(spot(scale)[0].detail)
    (x0, y0), (x1, y1) = place.back(box.Min), place.back(box.Max)
    jag, want = B.JAG * scale / 2, b.hides()
    want = {u"T": (want[0], want[1], want[2] - jag, want[3]), u"B": (want[0], want[1], want[2], want[3] + jag),
            u"L": (want[0], want[1] + jag, want[2], want[3]), u"R": (want[0] - jag, want[1], want[2], want[3])}[b.side]
    assert all(abs(p - q) < 0.2 for p, q in zip((x0, x1, y0, y1), want)), (b.side, (x0, x1, y0, y1), want)
    assert abs(e.Symbol.sizes["Jag Depth"] - B.JAG * scale) < 0.1 and abs(e.Symbol.sizes["Jag Width"] - B.JAG * scale / 2) < 0.1


# every side, both scales, a mask above or below its line, by a point or by a line, with and without lines from Revit
for WAYS["lines"] in (True, False):
    for scale in (5, 2):
        for up in (True, False):
            for way in ("ViewBased", "CurveBasedDetail"):
                n, placed, said, _ = run(Family(u"Break", way, up), None, None, scale)
                assert n == 4 and len(placed) == 4 and not any(isinstance(e, Region) for e in ALL), u"\n".join(said)
                for e, b in zip(placed, P.breaks(dict(SET[u"views"][0], scale=scale))):
                    right(e, b, scale)
                assert len(FRONT) >= 4 and any(u"asked" in x and u"got" in x for x in said) and any(u"Masking depth" in x for x in said)
    print("EVERY END PASSED")

    # one that a person placed, too short and turned: it is sized, and no second one comes
    def by_hand(kind):
        e = Instance(V(3 - 170 / MM, -2 - 230 / MM), kind, VIEW)
        e.angle = math.pi
        return e
    n, placed, said, old = run(Family(u"Break"), None, u"B", 5, by_hand)
    assert n == 1 and placed == [old] and u"the one that was there" in said[-1], said
    right(old, P.breaks(SET[u"views"][0])[1], 5)

    # one that hides the whole end stays as a person made it
    def long_one(kind):
        e = by_hand(kind)
        e.sizes.update({"Left": 190.0, "Right": 190.0})
        return e
    n, placed, said, old = run(Family(u"Break"), None, u"B", 5, long_one)
    assert n == 0 and old.sizes["Left"] == 190.0
    print("ONE THAT IS THERE PASSED")

# a zigzag that can't be sized, and isn't right: drawn by Poché, and never twice
WAYS["lines"] = True
n, placed, said, _ = run(Family(u"Break", fixed=True), None, u"T", 5)
assert n == 1 and not placed and u"zigzag is 12.0 mm on paper" in u"\n".join(said) and len([e for e in ALL if isinstance(e, Drawn)]) == 5
region = next(e for e in ALL if isinstance(e, Region))
assert region.line == HIDDEN and len(region.loop) == 8
fam = Family(u"Break")
del ALL[:]
said = []
assert B.place(Doc(), spot(), SET, B.DRAWN, None, said) == 4 and B.place(Doc(), spot(), SET, B.DRAWN, None, said) == 0
assert [b.side for _, _, b, _ in B.ends(Doc(), spot(), SET)] == []
# a family without a mask gets a region behind it
n, placed, said, _ = run(Family(u"Break"), None, u"T", 5, None)
class NoMask(Instance):
    def points(self): return Instance.points(self)[0], []
keep, Doc.Create.NewFamilyInstance = Doc.Create.NewFamilyInstance, lambda at, k, v: NoMask(at, k, v)
n, placed, said, _ = run(Family(u"Break"), None, u"T", 5)
assert n == 1 and len(placed) == 1 and len([e for e in ALL if isinstance(e, Region)]) == 1 and u"masking region behind it" in u"\n".join(said), said
print("BREAK LINES PASSED")
