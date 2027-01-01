# -*- coding: utf-8 -*-
"""Detail Starter without Revit: the detail file, finding notes, planning the sheet, both windows' XAML with stand-in
controls, and the whole button on a stand-in model that refuses what Revit refuses.
Run: python tests/test_details.py     A made-up detail set; pass a real one to check it: python tests/test_details.py set.json"""
from __future__ import print_function
import copy
import io
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "lib")]
import poche_details as P             # noqa: E402

VIEW = {u"title": u"Head", u"family": u"DET_08_Sample_Head", u"type": u"Standard", u"scale": 5, u"box": [-200, 0, -100, 200],
        u"notes": [{u"note": u"hss", u"at": [-150, 100], u"side": u"L", u"part": [u"DET_05_HSS", u"A"]},
                   {u"note": u"stone", u"at": [-10, 100], u"side": u"R", u"part": [u"DET_04_Stone", u"Standard"]},
                   {u"note": u"clip", u"at": [-60, 20], u"side": u"R"}, {u"note": u"seal", u"at": [-100, 190], u"side": u"TL", u"part": [u"DET_07_Seal", u"Standard"]}],
        u"sketch": [{u"d": u"F0 M0,0 40,0 40,60 0,60 Z", u"w": 0.25, u"fill": u"#F0F0F0"}, {u"d": u"M0,0 40,60", u"w": 0.1, u"dash": True}]}
PLAN = {u"title": u"Jamb, plan", u"family": u"DET_08_Sample_Jamb", u"type": u"Standard", u"scale": 2, u"box": [0, 300, 0, 100],
        u"notes": [{u"note": u"stone", u"at": [100, 10], u"side": u"BR", u"part": [u"DET_04_Stone", u"Standard"]}, {u"note": u"hss", u"at": [200, 90], u"side": u"TR", u"part": [u"DET_05_HSS", u"B"]}], u"sketch": []}
SET = {u"format": P.FORMAT, u"id": u"sample", u"name": u"Sample door", u"version": 1, u"views": [VIEW, PLAN], u"notes": {
    u"hss": {u"id": u"", u"text": u"STEEL HSS, REFER TO STRUCTURAL DRAWINGS", u"group": u"05"},
    u"stone": {u"id": u"", u"text": u"STONE VENEER", u"group": u"04"}, u"clip": {u"id": u"", u"text": u"STONE ANCHOR CLIP", u"group": u"05"},
    u"seal": {u"id": u"", u"text": u"SEALANT, CONTINUOUS", u"group": u"07"}}}
KEYS = [(u"Div 04", u"MASONRY", u""), (u"04007", u"Stone  veneer.", u"Div 04"), (u"Div 05", u"METALS", u""),
        (u"05020", u"STEEL HSS, REFER TO STRUCTURAL DRAWINGS", u"Div 05"), (u"05031", u"STONE ANCHOR CLIP, GALVANIZED", u"Div 05"),
        (u"05099", u"", u"Div 05")]


def changed(**kw):
    s = copy.deepcopy(SET)
    s[u"views"][0].update(kw)
    return s


# ---- the file --------------------------------------------------------------------------------
assert P.faults(SET) == [], P.faults(SET)
for bad, say in ((changed(scale=2.5), u"whole numbers"), (changed(box=[0, 0, 1, 2]), u"missing"), (changed(title=u"Jamb, plan"), u"same title"),
                 (changed(title=u"Head: a"), u"character"), ({u"format": u"x"}, u"isn't a detail file"), (changed(notes=[{u"note": u"no"}]), u"missing"),
                 (changed(notes=[{u"note": u"hss", u"at": [-900, 0], u"side": u"L"}]), u"outside"),
                 (changed(notes=[{u"note": u"hss", u"at": [-9, y], u"side": u"R"} for y in (0, 10)]), u"on each other"),
                 (changed(notes=[{u"note": u"hss", u"at": [-150, 100], u"side": u"R"}, {u"note": u"clip", u"at": [-60, 20], u"side": u"TR"}]), u"cross"),
                 (changed(notes=[{u"note": k, u"at": [-9, y], u"side": u"R", u"part": [u"F", u"T"]} for k, y in ((u"hss", 0), (u"clip", 50))]), u"two notes")):
    assert any(say in f for f in P.faults(bad)), (say, P.faults(bad))
for bad in (changed(scale=float("inf")), changed(scale=u"5"), changed(title=5), changed(box=[0, u"9", 0, 9]), changed(sketch=[{u"w": 1}]),
            changed(sketch=5), changed(notes=5), changed(family=[]), dict(SET, version=u"2"), dict(SET, views=None), dict(SET, name=None),
            dict(SET, notes=[]), changed(notes=[{u"note": u"hss", u"at": [u"1", 0], u"side": u"L"}]),
            changed(notes=[{u"note": u"hss", u"at": [-9, 0], u"side": u"L", u"part": [1, 2]}])):
    assert P.faults(bad), bad
# cut ends: the line sits inside the end, hides outwards, and may not hide a note
box_ = dict(SET[u"views"][0], notes=[], scale=5, box=[-100, 0, -50, 250], cuts=[
    {u"side": u"T", u"at": 250, u"from": -100, u"to": 0}, {u"side": u"L", u"at": -100, u"from": -50, u"to": 250}])
top_, left_ = P.breaks(box_)
assert (top_.at, top_.turn, top_.wide, top_.hides()) == ((-50, 235), 0, 130, (-115, 15, 235, 275))
assert (left_.at, left_.turn, left_.hides()) == ((-85, 100), 90, (-125, -85, -65, 265))
assert P.covered(dict(box_, notes=[{u"note": u"hss", u"at": [-50, 240], u"side": u"R"}])) and not P.covered(
    dict(box_, cuts=box_[u"cuts"][:1], notes=[{u"note": u"hss", u"at": [-50, 100], u"side": u"R"}]))
home = tempfile.mkdtemp()
older, newer = dict(SET, name=u"Old"), dict(SET, version=2)
for name, s in ((u"Poche details a.json", newer), (u"Poche details b.json", older), (u"Poche details c.json", {}), (u"other.json", older)):
    P.write_json(os.path.join(home, name), s)
sets, bad = P.read_sets([(home, u"Poche details "), (os.path.join(home, "none"), u"")])
assert [(s[u"name"], s[u"version"]) for s in sets] == [(u"Sample door", 2)] and [b[0] for b in bad] == [u"Poche details c.json"]
print("DETAIL FILE PASSED")

# ---- leaders: straight, or one square corner ------------------------------------------------------
for v in SET[u"views"]:
    for n in v[u"notes"]:
        a, c, b, m = P.leader(v, n)
        assert (a[1] == b[1] and c is None) or (c[0] == a[0] and c[1] == b[1]), n
        assert m[1] == b[1]
assert P.size(PLAN) == (150 + 0, 50 + 2 * (P.LEAD + P.ROW / 2)), P.size(PLAN)
print("LEADERS PASSED")

# ---- notes -------------------------------------------------------------------------------------
table = P.open_notes(KEYS)
assert [c for c, _ in table] == [u"04007", u"05020", u"05031"]            # no titles, no free codes
m = P.match(SET, P.keys_of(SET[u"views"]), table)
assert [(k, m[k].state, m[k].code) for k in (u"hss", u"stone", u"clip", u"seal")] == [
    (u"hss", P.FOUND, u"05020"), (u"stone", P.FOUND, u"04007"), (u"clip", P.MISSING, None), (u"seal", P.MISSING, None)]
assert m[u"clip"].near[0] == (u"05031", u"STONE ANCHOR CLIP, GALVANIZED")
memory = P.Memory(os.path.join(home, "sub", "words.json"))
memory.keep(u"model", SET, {u"clip": u"Stone anchor clip, galvanized", u"seal": u"", u"hss": SET[u"notes"][u"hss"][u"text"]})
memory = P.Memory(memory.path)
mine = memory.of(u"model", SET)
assert sorted(mine) == [u"clip", u"seal"] and memory.of(u"other", SET) == {}        # only what differs
got = P.match(SET, [u"clip", u"seal", u"hss"], table, mine)
assert (got[u"clip"].code, got[u"seal"].state, got[u"hss"].code) == (u"05031", P.OFF, u"05020")
memory.keep(u"model", SET, {u"clip": SET[u"notes"][u"clip"][u"text"]})
assert sorted(memory.of(u"model", SET)) == [u"seal"]
assert P.to_add(SET, m) == [{u"text": u"STONE ANCHOR CLIP", u"group": u"05", u"prefix": u""}, {u"text": u"SEALANT, CONTINUOUS", u"group": u"07", u"prefix": u""}]
same = P.match(SET, [u"clip", u"seal"], table, {u"clip": u"A new note.", u"seal": u"a  NEW note"})
assert len(P.to_add(SET, same)) == 1                                       # one wording, one note
# another project says the same in other words: its own are used, and quotes, titles and retired rows don't count
other = dict(SET, notes=dict((k, dict(n)) for k, n in SET[u"notes"].items()))
other[u"notes"][u"clip"][u"also"] = [u"CLIP, FOR STONE"]
sample = P.open_notes([(u"", u"How to use this", u""), (u"T", u"A title", u""), (u"05001", u'"CLIP, FOR STONE"', u"T"), (u"05002", u"X", u"T"), (u"05003", u"x ", u"T")])
assert sample == [(u"05001", u"CLIP, FOR STONE")], sample
got = P.match(other, [u"clip"], sample)[u"clip"]
assert (got.state, got.code, got.text) == (P.FOUND, u"05001", u"CLIP, FOR STONE") and P.faults(other) == P.faults(SET)
assert P.match(SET, [u"clip"], sample)[u"clip"].state == P.MISSING
print("NOTES PASSED")


# ---- the sheet -----------------------------------------------------------------------------------
def apart(boxes):
    return all(a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1] for i, a in enumerate(boxes) for b in boxes[i + 1:])


for sheet in ((432, 279), (610, 457), (914, 610), (200, 100)):
    for taken in ([], [(20, 20, 200, 250)], [(0, 0, sheet[0], sheet[1])]):
        p = P.Plan(SET, SET[u"views"], m, sheet, taken, False)
        spots = p.spots + [p.list_spot]
        assert len(p.spots) == 2 and apart([b[:4] for b in spots] + taken), (sheet, spots)
        for b in spots:
            assert (b[0] >= 0 and b[1] >= 0 and b[2] <= sheet[0] * (1 - P.STRIP) + .1 and b[3] <= sheet[1]) if b[4] else b[0] > sheet[0]
p = P.Plan(SET, SET[u"views"], m, (914, 610), [], True)
assert p.list_spot is None and p.codes == [u"04007", u"05020"] and p.tag_count() == 4 and p.beside() == []
assert P.Plan(SET, SET[u"views"], m, (200, 100), [], False).beside()
# columns of two, lined up on the drawings' left edge, tops level, in the title block's cells or with even gaps
CELLS = [(32 + 159 * i, y, 32 + 159 * i, y + 156) for i in range(6) for y in (12, 168, 324, 480)] + \
    [(32, 12 + 156 * j, 827, 12 + 156 * j) for j in range(5)] + [(827, 0, 827, 700), (900, 0, 900, 700), (0, 0, 40, 9)]
cells = P.grid(CELLS, (914, 640))
assert cells == (32, 636, 159, 156, 5, 4), cells
assert P.grid(CELLS[:4], (914, 640)) is None and P.grid([], (914, 640)) is None
four = [((-76, -72, 16, 54), -64, 5), ((-90, -70, 30, 70), -64, 5), ((-80, -60, 110, 80), -60, 5), ((-90, -30, 90, 30), -83, 2)]
got, rooms, units = P.arrange(four, (914, 640), [])
assert units is None and got[0][0] == got[1][0] and got[0][1] + four[0][0][1] > got[1][1] + four[1][0][3]          # above each other, same edge
assert abs(got[2][0] - 60 - got[3][0] + 83) < 1e-6 and got[0][1] + 54 == got[2][1] + 80 and got[2][0] - 80 > got[1][0] + 30
# in the boxes: header over base lined up and centred as one, and two flat details share a box, a bit over its right line
A0, A0_CELLS = (1189, 841), (42, 826, 206.2, 202, 5, 4)
door = [((-84, -64, 20, 52), -64, 5), ((-84, -62, 23, 68), -64, 5), ((-60, -69, 96, 74), -60, 5), ((-84, -24, 147, 46), -84, 2), ((-84, -27, 147, 46), -84, 2)]
got, rooms, units = P.arrange(door, A0, [(860, 640, 1060, 810)], A0_CELLS)
assert units == [[0, 1], [3, 4], [2]] and got[0][0] == got[1][0] and abs((got[0][0] - 84 + got[0][0] + 23) / 2 - (42 + 103.1)) < 1e-6, (got, units)
assert rooms[0] == (42, 624, 248.2, 826) and rooms[1] == (42, 422, 248.2, 624) and rooms[2] == (248.2, 624, 454.4, 826)
assert rooms[3][3] == 624 and rooms[3][1] == rooms[4][3] and abs(rooms[4][1] - 422) < 1e-6 and got[3][1] > got[4][1]
assert got[3][0] - 84 == got[4][0] - 84 == 248.2 + 6 and 454.4 < got[3][0] + 147 < 454.4 + 50
assert abs(got[2][0] + 18 - (248.2 + 103.1)) < 1e-6
for o, r, p in zip(got, rooms, door):                                         # clear of the title and the line above
    assert o[1] + p[0][1] + P.TITLE >= r[1] + P.HEAD - .01 and o[1] + p[0][3] <= r[3] - P.PAD + .01, (o, r, p)
assert P.aside([202.5, 40], [0, 206.2], -3) == -1.5 and P.aside([100], [0, 206.2], -3) == 0 and P.aside([204], [0, 206.2], 0) == 7.5
assert P.arrange(door[:3], A0, [], A0_CELLS)[1][2] == rooms[2]                 # the same place while the others aren't loaded
# a big sheet with 5 by 4 boxes, from three corners: a click on the first box that is a little off changes nothing
for off in (0, 3, -4):
    big = P.from_three((42, 826), (248.2 + off, 624 + off), (1073, 18), (1189, 841))
    assert big[:2] == (42, 826) and big[4:] == (5, 4) and abs(big[2] - 206.2) < 1e-6 and abs(big[3] - 202) < 1e-6, big
assert P.from_three((42, 826), (150, 500), (1073, 18), (1189, 841)) is None and P.from_three((42, 826), (50, 820), (1073, 18), (1189, 841)) is None
assert P.border([(42, 18, 42, 826), (1073, 18, 1073, 826), (42, 18, 1073, 18), (42, 826, 1073, 826)], (1189, 841)) == (42, 18, 1073, 826)
assert P.arrange(four[:2], (1189, 841), [], None, None, (42, 18, 1073, 826))[0][0] == (48 + 90 , 820 - 54)
one = P.arrange([None, four[1], None, None], (914, 640), [(30, 400, 300, 640)], cells)
assert one[0][0] is None and one[0][1][0] - 90 > 300                              # clear of what is there
assert P.arrange(four, (300, 200), [], None) is None
assert P.arrange(four[:2], (914, 640), [], None, (100, 500))[0][0] == (100 + 90, 500 - 54)      # where they were
print("SHEET PASSED")

if len(sys.argv) > 1:
    with io.open(sys.argv[1], encoding="utf-8") as f:
        real = json.load(f)
    assert P.faults(real) == [], P.faults(real)
    print("%s PASSED: %d details, %d notes" % (real[u"name"], len(real[u"views"]), len(P.keys_of(real[u"views"]))))
    SET = real
for v in SET[u"views"]:
    v.pop(u"cuts", None)                                          # their own test, and one below
if sys.version_info[0] == 2:                                                # IronPython: no stand-in windows there
    shutil.rmtree(home, ignore_errors=True)
    print("PASSED")
    sys.stdout.flush()
    os._exit(0)                                                             # sys.exit shows as an error in this console
import subprocess                     # noqa: E402
sys.path.insert(1, os.path.join(HERE, "simulator"))
import in_ironpython                  # noqa: E402
if in_ironpython.console() is None:
    print("IronPython skipped: no .NET here")
else:
    done = subprocess.run(["dotnet", in_ironpython.console(), os.path.abspath(__file__)] + sys.argv[1:], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, universal_newlines=True)
    print("\n".join("IronPython: " + x for x in done.stdout.strip().splitlines()))
    assert done.returncode == 0 and done.stdout.strip().endswith("PASSED")

# ---- a stand-in Revit ------------------------------------------------------------------------------
import test_dialogs as T              # noqa: E402   (runs its own tests first)
import poche_dialogs as D             # noqa: E402

TX = {"open": False, "undo": None}
ALL, WAYS = [], {"shared": True, "tag": True}


class EID(object):
    def __init__(self, v): self.v = v
    def ToString(self): return str(self.v)
    def __eq__(self, o): return isinstance(o, EID) and o.v == self.v
    def __ne__(self, o): return not self == o
    def __hash__(self): return hash(self.v)


NONE = EID(-1)


class XYZ(object):
    def __init__(self, x, y, z): self.X, self.Y, self.Z = x, y, z
    def DotProduct(self, o): return self.X * o.X + self.Y * o.Y + self.Z * o.Z
    def Subtract(self, o): return XYZ(self.X - o.X, self.Y - o.Y, self.Z - o.Z)


class Transform(object):
    """a move, with an optional mirror left to right."""
    def __init__(self, at, flip=1): self.at, self.flip, self.BasisX, self.BasisY = at, flip, XYZ(flip, 0, 0), XYZ(0, 1, 0)
    def OfPoint(self, p): return XYZ(self.at.X + self.flip * p.X, self.at.Y + p.Y, 0)
    @property
    def Inverse(self): return Transform(XYZ(-self.flip * self.at.X, -self.at.Y, 0), self.flip)


class Param(object):
    def __init__(self, value=u"", locked=False, then=None): self.value, self.IsReadOnly, self.then = value, locked, then
    def AsString(self): return self.value
    def AsValueString(self): return None
    def Set(self, v):
        assert TX["open"] and not self.IsReadOnly
        self.value = v
        if self.then:
            self.then(v)


class Element(object):
    category, GroupId = None, None
    def __init__(self, name=u"", quiet=False):
        assert quiet or TX["open"], "made outside a transaction"
        TX["id"] = TX.get("id", 100) + 1
        self.Id, self.Name, self.params = EID(TX["id"]), name, {}
        ALL.append(self)
    IsValidObject = property(lambda self: self in ALL)
    DesignOption = None
    def get_Parameter(self, k): return self.params.get(k)


class Family(Element): pass


class FamilySymbol(Element):
    def __init__(self, family, name, category, quiet=True):
        Element.__init__(self, name, quiet)
        self.Family, self.category, self.IsActive = family, category, False
        self.params["KEYNOTE_PARAM"] = Param()
    Document = property(lambda self: Doc())
    def Activate(self): assert TX["open"]; self.IsActive = True
    def Duplicate(self, name): return FamilySymbol(self.Family, name, self.category, False)


class View(Element):
    ViewType = "DraftingView"
    IsTemplate, RightDirection, UpDirection, Origin = False, XYZ(1, 0, 0), XYZ(0, 1, 0), XYZ(0, 0, 0)
    @property
    def Outline(self):
        """paper size, round the detail's zero, a bit off"""
        k = float(self.Scale)
        q = next(e for e in ALL if isinstance(e, Inst) and e.view is self and e.SuperComponent is None).Location.Point
        pair = lambda u, v: types.SimpleNamespace(U=u, V=v)
        return types.SimpleNamespace(Min=pair(q.X / k - .16, q.Y / k - .13), Max=pair(q.X / k + .14, q.Y / k + .17))
    def GetModelToProjectionTransforms(self):
        """the view's own zero is at the middle of its box, a bit off, as after keynotes are added"""
        if isinstance(self, ViewDrafting) or WAYS.get("no transforms"):
            raise Exception("The view does not return transforms.")
        k = float(self.Scale)
        q = next(e for e in ALL if isinstance(e, Inst) and e.view is self and e.SuperComponent is None).Location.Point
        flat = types.SimpleNamespace(OfPoint=lambda p: XYZ((p.X - q.X) / k + .01, (p.Y - q.Y) / k - .02, 0))
        return [types.SimpleNamespace(GetModelToProjectionTransform=lambda: flat)]


class ViewSheet(View):
    IsPlaceholder = False
    def __init__(self, number, name):
        View.__init__(self, name, True)
        self.SheetNumber = number
    def GetAllPlacedViews(self): return [v.view for v in ALL if isinstance(v, Viewport) and v.sheet == self.Id]
    def GetAllViewports(self): return [v.Id for v in ALL if isinstance(v, Viewport) and v.sheet == self.Id]


class ViewDrafting(View):
    @staticmethod
    def Create(doc, kind):
        v = ViewDrafting()
        v.ViewTemplateId, v.params["VIEW_DESCRIPTION"] = EID(7), Param()
        return v
    @property
    def Scale(self): return self._scale
    @Scale.setter
    def Scale(self, v):
        assert type(v) is int and self.ViewTemplateId == NONE, "a template holds the scale"
        self._scale = v
    def IsCategoryOverridable(self, c): return WAYS.get("grey", True)
    def SetCategoryOverrides(self, c, o):
        assert self.IsCategoryOverridable(c), "Category cannot be overridden"
        self.look = (c.v, o.colour)


class Inst(Element):
    """a placed detail also brings its shared parts, each where a note points, and one more of the first part far away."""
    category = "OST_DetailComponents"
    SuperComponent, flip = None, 1
    def GetTransform(self): return Transform(self.Location.Point, self.flip)
    def __init__(self, at, symbol, view, inside=False):
        assert symbol.IsActive or inside
        Element.__init__(self)
        self.OwnerViewId = view.Id
        self.Location, self.Symbol, self.view, self.subs, self.inside = types.SimpleNamespace(Point=at), symbol, view, [], inside
        mine = [v for v in SET[u"views"] if v[u"family"] == symbol.Family.Name] if WAYS["shared"] and not inside else []
        for note in mine[0][u"notes"] if mine else []:
            if note.get(u"part"):
                spots = [note[u"at"]] if self.subs else [[9999, 9999], note[u"at"]]
                self.subs += [Inst(XYZ(at.X + x / 304.8, at.Y + y / 304.8, 0), R.loaded(None)[tuple(note[u"part"])], view, True) for x, y in spots]
        for e in self.subs:
            e.SuperComponent = self
    def GetTypeId(self): return self.Symbol.Id
    def get_BoundingBox(self, view): return None
    def GetSubComponentIds(self): return [e.Id for e in self.subs]


class Tag(Element):
    """a real element keynote, as a copy of one is in Shadi's Revit: it follows its part. WAYS["tag"]: the source it gets."""
    category = "OST_KeynoteTags"
    LeaderEndCondition, HasLeader, TagOrientation = "Attached", False, "Vertical"
    def get_BoundingBox(self, view):
        assert not self.HasLeader
        w, h = [x * view.Scale / 304.8 for x in ((13, 4) if self.TagOrientation == "Horizontal" else (4, 13))]
        return types.SimpleNamespace(Min=XYZ(0, 0, 0), Max=XYZ(w, h, 0))
    TagText = property(lambda self: self.params["KEY_VALUE"].value if self.params["KEY_SOURCE_PARAM"].value else u"")
    def __init__(self, kind, view, ref):
        Element.__init__(self, quiet=isinstance(self, Seed))
        self.kind, self.view, self.OwnerViewId, self.elbow, self.end = kind, view, view, None, None
        self.params["KEY_SOURCE_PARAM"] = Param(u"Element" if WAYS["tag"] or isinstance(self, Seed) else u"", True)
        self._on([ref])
    def _on(self, refs):
        assert len(refs) > 0
        self.refs, self.ref, self.params["KEY_VALUE"] = refs, refs[0], refs[0].of.Symbol.params["KEYNOTE_PARAM"]
    def GetTaggedReferences(self): return list(self.refs)
    def AddReferences(self, new): assert not isinstance(self, Seed); self._on(self.refs + new)
    def RemoveReferences(self, old): self._on([x for x in self.refs if x not in old])
    def GetTypeId(self): return self.kind
    def IsValidType(self, k): return True
    def ChangeTypeId(self, k): assert TX["open"] and not isinstance(self, Seed); self.kind = k
    def GetTaggedLocalElementIds(self): return [x.of.Id for x in self.refs]
    def CanLeaderEndConditionBeAssigned(self, c): return True
    def SetLeaderEnd(self, ref, p): assert self.LeaderEndCondition == "Free" and self.HasLeader; self.end = p
    def SetLeaderElbow(self, ref, p): self.elbow = p


class Seed(Tag):
    """the one a person placed by hand. Nothing may change it."""


class Copies(object):
    @staticmethod
    def CopyElements(home, ids, view, move, options):
        """the detail with its parts, and the keynote on the same part of the copy. In its own view it needs a move."""
        assert TX["open"] and (move is None) == (home.Id != view.Id)
        one, tag = [Doc().GetElement(i) for i in ids]
        assert one.SuperComponent is None and tag.OwnerViewId == home.Id
        new = Inst(XYZ(50, 50, 0), one.Symbol, view)
        on = next(b for a, b in zip([one] + one.subs, [new] + new.subs) if a is tag.ref.of)
        return [new.Id, Tag(tag.kind, view.Id, Ref(on)).Id]


class Ref(object):
    def __init__(self, of): self.of = of


class Outline(object):
    def __init__(self, x, y, w, h): self.MinimumPoint, self.MaximumPoint = XYZ(x - w / 2, y - h / 2, 0), XYZ(x + w / 2, y + h / 2, 0)


class Viewport(Element):
    """as in Revit: a drafting view has no transforms, on the sheet neither"""
    @staticmethod
    def CanAddViewToSheet(doc, s, v): return not WAYS.get("refuse", lambda v: False)(v)
    @staticmethod
    def Create(doc, s, v, at):
        assert not WAYS.get("refuse", lambda v: False)(v), "viewId cannot be added"
        p = Viewport()
        p.sheet, p.view, p.at = s, v, at
        return p
    def SetBoxCenter(self, at): self.at = at
    ViewId = property(lambda self: self.view)
    def GetBoxOutline(self): return Outline(self.at.X, self.at.Y, .3, .3)
    def GetBoxCenter(self): return self.at
    LabelLineLength, LabelOffset = .2, XYZ(.02, -.02, 0)
    def GetLabelOutline(self):
        """the left end of its line is LabelOffset from the lower left corner of its box; its circle sticks out to the left"""
        x, y, w = self.at.X - .15 + self.LabelOffset.X - .01, self.at.Y - .15 + self.LabelOffset.Y - .02, self.LabelLineLength + .01
        return Outline(x + w / 2, y + .02, w, .04)
    def GetProjectionToSheetTransform(self): return Transform(self.at)


class ViewSchedule(View):
    IsInternalKeynoteSchedule = False
    @staticmethod
    def CreateKeynoteLegend(doc):
        s = ViewSchedule(u"Keynote Legend")
        s.Definition = types.SimpleNamespace(CategoryId=EID("OST_KeynoteTags"), IsFilteredBySheet=False)
        return s


class SheetSchedule(Element):
    IsTitleblockRevisionSchedule = False
    @staticmethod
    def Create(doc, sheet, schedule, at):
        s = SheetSchedule()
        s.sheet, s.ScheduleId, s.at = sheet, schedule, at
        return s
    Point = property(lambda self: self.at, lambda self, p: setattr(self, "at", p))
    def get_BoundingBox(self, view): return types.SimpleNamespace(Min=XYZ(self.at.X, self.at.Y - .2, 0), Max=XYZ(self.at.X + .2, self.at.Y, 0))


class TitleBlock(Element):
    category = "OST_TitleBlocks"
    def get_BoundingBox(self, view): return types.SimpleNamespace(Min=XYZ(-.1, -.1, 0), Max=XYZ(-.1 + 914 / 304.8, -.1 + 610 / 304.8, 0))


class Line(object):
    IsBound = True
    def __init__(self, *b): self.b = [x / 304.8 - .1 for x in b]
    def GetEndPoint(self, i): return XYZ(self.b[2 * i], self.b[2 * i + 1], 0)


class Curve(Element): IsBound = True


class TitleFamily(object):
    """the copy of the title block's family that is read, and closed again"""
    open = 0
    FamilyManager = types.SimpleNamespace(CurrentType=types.SimpleNamespace(Name=u"A"), Types=[types.SimpleNamespace(Name=u"A")])
    def Close(self, save): assert save is False; TitleFamily.open -= 1


class FamilyLines(object):
    def __init__(self, fam): pass
    def OfClass(self, c):
        return [types.SimpleNamespace(GeometryCurve=Line(*b), get_Parameter=lambda k: None) for b in WAYS.get("cells", [])] if c is Curve else []


class FamilyType(Element):
    ViewFamily = "Drafting"


class Collector(object):
    def __init__(self, doc, view=None, link=None): self.items, self.view = list(ALL) if link is None else SHOWS["in"], view
    def __iter__(self): return iter(self.items)
    def OfClass(self, c): self.items = [e for e in self.items if isinstance(e, c)]; return self._here()
    def OfCategory(self, c): self.items = [e for e in self.items if e.category == c]; return self._here()
    def WhereElementIsNotElementType(self): self.items = [e for e in self.items if not isinstance(e, FamilySymbol)]; return self
    def _here(self):
        if self.view is not None:
            self.items = [e for e in self.items if getattr(e, "sheet", None) == self.view or
                          getattr(getattr(e, "view", None), "Id", getattr(e, "view", None)) == self.view]
        return self


class Step(object):
    """what a transaction and a step inside one share: what was there before, to go back to."""
    def __init__(self, doc, name=None): self.on = False
    def Start(self): self.on = True; self.undo = (list(ALL), [(e, dict((k, p.value) for k, p in e.params.items())) for e in ALL])
    def HasStarted(self): return True
    def HasEnded(self): return not self.on
    def RollBack(self):
        ALL[:], was = self.undo
        for e, values in was:
            for k, v in values.items():
                e.params[k].value = v
        self.on = False


class Transaction(Step):
    def Start(self): assert not TX["open"]; TX["open"] = True; Step.Start(self)
    def Commit(self): TX["open"] = self.on = False; TX["done"] = TX.get("done", 0) + 1; return "Committed"
    def RollBack(self): Step.RollBack(self); TX["open"] = False


class Group(Step):
    def Start(self): assert not TX["open"]; Step.Start(self); self.was = [(e, e.refs) for e in ALL if isinstance(e, Tag)]
    def Assimilate(self): assert not TX["open"]; self.on = False
    def RollBack(self):
        assert not TX["open"]
        Step.RollBack(self)
        for e, x in self.was:
            e.refs, e.ref = x, x[0]


class SubTransaction(Step):
    def Start(self): assert TX["open"]; Step.Start(self)
    def Commit(self): self.on = False


class Look(object):
    def SetProjectionLineColor(self, c): self.colour = c


class Doc(object):
    IsFamilyDocument, IsModelInCloud, IsWorkshared, PathName, Title = False, False, False, u"C:\\Sample\\Sample: A.rvt", u"Sample: A"
    Create = types.SimpleNamespace(NewFamilyInstance=lambda at, symbol, view: Inst(at, symbol, view))
    def GetElement(self, i): return next((e for e in ALL if e.Id == i), None)
    def Delete(self, i):
        assert TX["open"]
        e = self.GetElement(i)
        for x in [e] + getattr(e, "subs", []):
            assert not any(isinstance(t, Tag) and [r.of for r in t.refs] == [x] for t in ALL if t is not e), "a keynote loses its part"
            ALL.remove(x)
    def Regenerate(self): assert TX["open"]
    def EditFamily(self, f): assert not TX["open"]; TitleFamily.open += 1; return TitleFamily()
    def GetDefaultFamilyTypeId(self, c): return getattr(self, "usual", NONE)


class Names(object):
    def __getattr__(self, k): return k


class ElementId(EID):
    InvalidElementId = NONE


entry = lambda k: types.SimpleNamespace(Key=k[0], KeynoteText=k[1], ParentKey=k[2])
NOTES, SHOWS = {"now": KEYS}, {"in": []}                                       # in: what shows of a link
DB = types.SimpleNamespace(
    XYZ=XYZ, ElementId=ElementId, FilteredElementCollector=Collector, FamilySymbol=FamilySymbol, View=View, ViewSheet=ViewSheet, ViewDrafting=ViewDrafting,
    ViewSchedule=ViewSchedule, Viewport=Viewport, ScheduleSheetInstance=SheetSchedule, ViewFamilyType=FamilyType, IndependentTag=Tag, Options=type("Options", (), {}), CurveElement=Curve, TransactionGroup=Group, Line=Line, ElementTransformUtils=Copies, CopyPasteOptions=lambda: None, Transform=types.SimpleNamespace(CreateTranslation=lambda v: v), Reference=Ref,
    Transaction=Transaction, SubTransaction=SubTransaction, FamilyInstance=Inst, OverrideGraphicSettings=Look, Color=lambda *c: c, BuiltInCategory=Names(), BuiltInParameter=Names(),
    ViewFamily=Names(), ViewDetailLevel=Names(), TagOrientation=Names(), LeaderEndCondition=Names(), TransactionStatus=Names(),
    KeynoteTable=types.SimpleNamespace(GetKeynoteTable=lambda d: types.SimpleNamespace(GetKeyBasedTreeEntries=lambda: [entry(k) for k in NOTES["now"]])))
T.pyrevit.DB, T.pyrevit.revit = DB, types.SimpleNamespace(doc=Doc())
ADD = {"calls": [], "says": lambda notes: None}
sys.modules["poche_keynotes_add"] = types.SimpleNamespace(add=lambda doc, home, notes: ADD["calls"].append((home, notes)) or ADD["says"](notes))
sys.modules["System.Collections"] = types.SimpleNamespace(Generic=None)
sys.modules["System.Collections.Generic"] = types.SimpleNamespace(List=type("L", (), {"__getitem__": lambda self, k: list})())
import poche_details_revit as R       # noqa: E402
import poche_details_window as W      # noqa: E402

SCRIPT_FILE = os.path.join(HERE, "..", "Poche.tab", "Sheets.panel", "Detail Starter.pushbutton", "script.py")
FIRST = SET[u"views"][0]


def by_hand(kind=None):
    """an element keynote placed by hand, on a detail somewhere else in the model."""
    other = FamilySymbol(Family(u"Some detail", True), u"A", "OST_DetailComponents")
    other.params["KEYNOTE_PARAM"].value, other.IsActive = u"HAND", True
    elsewhere = View(u"Elsewhere", True)
    kind = kind or next(e for e in ALL if e.category == "OST_KeynoteTags" and isinstance(e, FamilySymbol))
    was, TX["open"] = TX["open"], True
    on = Inst(XYZ(0, 0, 0), other, elsewhere)
    TX["open"] = was
    return Seed(kind.Id, elsewhere.Id, Ref(on))


def model(families=None, point=False, tag=True):
    del ALL[:]
    TX.update(open=False, done=0)
    FamilyType(quiet=True)
    for f, t in families if families is not None else [(v[u"family"], v[u"type"]) for v in SET[u"views"]]:
        FamilySymbol(Family(f, True), t, "OST_DetailComponents")
    for part in sorted(set(tuple(x[u"part"]) for v in SET[u"views"] for x in v[u"notes"] if x.get(u"part"))):
        FamilySymbol(Family(part[0], True), part[1], "OST_DetailComponents")
    if point:
        FamilySymbol(Family(R.POINT_FAMILY, True), u"Standard", "OST_DetailComponents")
    if tag:
        FamilySymbol(Family(u"Keynote Tag", True), u"Number", "OST_KeynoteTags")
        by_hand()
    sheet = ViewSheet(u"A-801", u"Door details")
    TitleBlock(quiet=True).sheet = sheet.Id
    ViewSheet(u"A-802", u"Partitions")
    return sheet


def press(*steps, **more):
    """runs a button; each step answers one window. Returns the windows it showed."""
    script = more.get("script", SCRIPT_FILE)
    del T.SCRIPT[:], T.SHOWN[:]
    T.SCRIPT.extend(steps)
    with io.open(script, encoding="utf-8") as f:
        code = f.read()
    exec(compile(code, script, "exec"), {"__file__": script, "__name__": "__main__"})
    assert not T.SCRIPT and not TX["open"], "windows not shown: %d" % len(T.SCRIPT)
    return list(T.SHOWN)


def show(number):
    def step(w):
        w.search_tb.Text = number
        w.sheets_lb.SelectedItem = [i for i in w.sheets_lb.Items if i.Visibility == T.Vis.Visible][0]
        assert w.go_b.IsEnabled
        T.click(w.go_b)
    return step


def D_plain(xaml): return xaml.replace(u"&#x27;", u"'").replace(u"&apos;", u"'")


def esc(w): T.press(w, T.Key.Escape)


def on(name):
    return lambda w: T.click(getattr(w, name))


def made(kind):
    return [e for e in ALL if type(e) is kind]


work = tempfile.mkdtemp()
os.environ["POCHE_EXCHANGE"] = work
os.environ["HOME"] = os.environ["USERPROFILE"] = work
try:
    model()
    assert u"No details yet" in press(on("ok_b"))[0].xaml
    P.write_json(os.path.join(work, u"Downloads", u"Poche details sample.json"), SET)
    from poche_sheetcheck_revit import model_key, model_path
    LOCK, KEY = os.path.join(work, u"details", u"words", u"may write.json"), model_key(model_path(Doc()))
    P.write_json(LOCK, {KEY: True})                                               # this model's keynote file may get new notes

    # everything loaded and shared: a keynote on each part, the keynote point where there is no part
    allnotes = [(u"C%02d" % i, n[u"text"], u"") for i, (_, n) in enumerate(sorted(SET[u"notes"].items()))]
    codes = dict((P.plain(t), c) for c, t, _ in allnotes)
    NOTES["now"] = allnotes
    n, want = len(SET[u"views"]), [(v, x) for v in SET[u"views"] for x in v[u"notes"]]
    own = [x for _, x in want if x.get(u"part")]
    model(point=True)
    shown = press(show(u"a-801"), on("go_b"), on("make_b"), on("ok_b"))
    assert u"The details are on A-801" in shown[-1].xaml, shown[-1].xaml[-1500:]
    assert shown[1].go_b.Content == u"Show preview" and shown[1].skip_b.Visibility == T.Vis.Collapsed
    assert len(made(ViewDrafting)) == len(made(Viewport)) == n and TX["done"] == 1                          # one undo step
    tags = made(Tag)
    assert len(tags) == len(want)
    for t, (v, x) in zip(tags, want):
        a, c, b, m = P.leader(v, x)
        assert t.params["KEY_VALUE"].value == codes[P.plain(SET[u"notes"][x[u"note"]][u"text"])]
        assert (round(t.end.X * 304.8, 6), round(t.end.Y * 304.8, 6)) == tuple(a) and t.elbow.Y == (c or b)[1] / 304.8
        assert abs(t.TagHeadPosition.X * 304.8 - b[0]) - 6.5 * v[u"scale"] < 1e-6 and t.TagOrientation == "Horizontal"      # by its own size
        e = t.ref.of
        assert (e.Symbol.Family.Name, e.Symbol.Name) == tuple(x[u"part"]) if x.get(u"part") else e.Symbol.Family.Name == R.POINT_FAMILY
        assert abs(e.Location.Point.X * 304.8 - a[0]) < 1e-6                    # the part under the note, not the one far away
    for d, v in zip(made(ViewDrafting), SET[u"views"]):
        assert (d.Scale, d.DetailLevel, d.Name) == (v[u"scale"], "Fine", u"%s - %s" % (SET[u"name"], v[u"title"]))
        assert d.params["VIEW_DESCRIPTION"].value == v[u"title"].upper() and d.look == ("OST_KeynoteTags", R.GREY)
    assert len(made(SheetSchedule)) == 1 and made(ViewSchedule)[0].Definition.IsFilteredBySheet
    for vp in made(Viewport):                                                  # inside the frame, whose corner isn't at zero
        assert -.1 < vp.at.X < 2.9 and -.1 < vp.at.Y < 1.9
    shown = press(lambda w: (T.click(w.go_b) if w.go_b.IsEnabled else None, esc(w)))        # again: the views are there
    assert shown[0].xaml.count(u"Already in this model") == n and not shown[0].go_b.IsEnabled and TX["done"] == 1
    print("MADE ON THE SHEET PASSED")

    # without the keynote point: only the notes with a part, and the others are named
    model()
    shown = press(show(u"A-801"), on("go_b"), on("make_b"), on("ok_b"))
    assert len(made(Tag)) == len(own) and u"No part of their own to point at: " in D_plain(shown[-1].xaml)
    # parts not shared yet: the preview names them, and the point takes over when it is there
    WAYS["shared"] = False
    model()
    shown = press(show(u"A-801"), on("go_b"), on("make_b"), on("ok_b"))
    assert u"%s isn't a shared family yet" % own[0][u"part"][0] in D_plain(shown[-1].xaml) and u"left out" in shown[2].xaml
    assert u"family yet. %s isn't loaded" % R.POINT_FAMILY in D_plain(shown[-1].xaml)                # both reasons
    with io.open(os.path.join(work, u"details", u"report", u"last run.txt"), encoding="utf-8") as f:
        told = f.read()
    assert u"last run.txt" in shown[2].xaml and u"Copied from: HAND in Elsewhere, Keynote Tag" in told and u"left out: %d" % len(want) in told
    assert len(told.splitlines()) == 5 + len(want)
    assert not made(Tag) and not made(ViewSchedule) and len(made(Viewport)) == n
    model(point=True)
    press(show(u"A-801"), on("go_b"), on("make_b"), on("ok_b"))
    assert len(made(Tag)) == len(want) and all(t.ref.of.Symbol.Family.Name == R.POINT_FAMILY for t in made(Tag))
    WAYS["shared"] = True
    # a part's type that has another code keeps it; one with the right code is used as it is
    model()
    taken = R.loaded(None)[tuple(own[0][u"part"])]
    taken.params["KEYNOTE_PARAM"].value = u"OLD"
    shown = press(show(u"A-801"), on("go_b"), on("make_b"), on("ok_b"))
    assert taken.params["KEYNOTE_PARAM"].value == u"OLD" and u"has keynote OLD already" in shown[-1].xaml
    assert len(made(Tag)) == sum(1 for x in own if x[u"part"] != own[0][u"part"])
    # Revit shows another code than asked: nothing is placed on trust. Esc in the preview goes back, and nothing stays
    WAYS["tag"] = False
    model(point=True)
    size = len(ALL)
    shown = press(show(u"A-801"), on("go_b"), esc, on("back_b"), esc)
    assert u"the source empty" in shown[2].xaml and len(ALL) == size and TX["done"] == 0
    assert not any(e.params["KEYNOTE_PARAM"].value not in (u"", u"HAND") for e in ALL if isinstance(e, FamilySymbol) and e.category == "OST_DetailComponents")
    WAYS["tag"] = True
    model(tag=False)
    assert u"Place one keynote by hand first" in press(show(u"A-801"), on("go_b"), esc, esc, esc)[2].xaml
    print("WAYS OF PLACING A KEYNOTE PASSED")

    # Revit refuses one of them: the other is made. It refuses all: nothing stays
    model()
    size, keep = len(ALL), Viewport.Create
    calls = []

    def refuse(*a):
        calls.append(1)
        if len(calls) == 2 or len(calls) > 9:
            raise Exception(u"sheet is borrowed")
        return keep(*a)
    Viewport.Create = staticmethod(refuse)
    shown = press(show(u"A-801"), on("go_b"), on("make_b"), on("ok_b"))
    assert u"Left out: %s." % SET[u"views"][1][u"title"] in D_plain(shown[3].xaml) and u"sheet is borrowed" in D_plain(shown[3].xaml) and len(made(Viewport)) == len(SET[u"views"]) - 1
    model()
    size, calls, TX["done"] = len(ALL), [1] * 9, 0
    shown = press(show(u"A-801"), on("go_b"), on("make_b"), on("ok_b"), esc, esc)
    Viewport.Create = staticmethod(keep)
    with io.open(os.path.join(work, u"details", u"report", u"last run.txt"), encoding="utf-8") as f:
        assert u"sheet is borrowed" in f.read()
    assert u"Nothing was changed" in shown[3].xaml and u"sheet is borrowed" in shown[3].xaml and len(ALL) == size and TX["done"] == 0
    print("ALL OR NOTHING PASSED")

    # a family that isn't loaded, or without its type
    model([(FIRST[u"family"], u"Other")])
    x = press(esc)[0]
    assert u"Load it again with its type %s" % FIRST[u"type"] in x.xaml and u"Load this family: %s" % SET[u"views"][1][u"family"] in x.xaml
    assert not any(i.IsEnabled or i.IsSelected for i in x.views_lb.Items) and not x.go_b.IsEnabled
    print("NOT LOADED PASSED")

    # the notes: one is close to the project's, one is reworded, one is cleared, the rest are added by the Keynotes tool
    keys = P.keys_of(SET[u"views"])
    first = SET[u"notes"][keys[0]][u"text"]
    NOTES["now"] = [(u"X1", first + u", TYPICAL", u"")]
    model(point=True)

    def write(w):
        assert w.c0_t.Text == u"New" and w.go_b.Content == u"Add %d notes" % len(keys)
        T.click(w.o0_b)
        assert w.w0_tb.Text == first + u", TYPICAL" and w.c0_t.Text == u"X1"
        w.w1_tb.Text, w.w2_tb.Text = u"MY OWN WORDS", u" "
        assert w.c2_t.Text == u"Left off" and w.go_b.Content == u"Add %d notes" % (len(keys) - 2)
        T.click(w.go_b)
    # its window is closed: back to the words, which are kept
    ADD["says"] = lambda notes: None
    shown = press(show(u"A-801"), write, lambda w: (T.click(w.back_b)), esc)
    assert shown[2].w1_tb.Text == u"MY OWN WORDS" and shown[2].k2_cb.IsChecked is False and shown[2].c2_t.Text == u"Left off" and TX["done"] == 0
    home_, sent = ADD["calls"][-1]
    assert home_ == os.path.join(work, u"keynotes") and len(sent) == len(keys) - 2 and u"MY OWN WORDS" in [x[u"text"] for x in sent]

    # it adds them, and one is reworded there: the detail follows the file
    def add(notes):
        NOTES["now"] = NOTES["now"] + [(u"N%02d" % i, u"REWORDED" if x[u"text"] == u"MY OWN WORDS" else x[u"text"], u"") for i, x in enumerate(notes)]
        return dict((x[u"text"], u"N%02d" % i) for i, x in enumerate(notes))
    ADD["says"] = add
    shown = press(show(u"A-801"), on("go_b"), on("make_b"), on("ok_b"))
    cleared = [x for _, x in want if x[u"note"] == keys[2]]
    assert shown[1].k2_cb.IsChecked is False and shown[1].w2_tb.Text == SET[u"notes"][keys[2]][u"text"]      # cleared: unticked, its words back
    assert len(made(Tag)) == len(want) - len(cleared) and u"left out" not in shown[2].xaml, shown[2].xaml[-2500:]
    with io.open(os.path.join(work, u"details", u"words", u"words.json"), encoding="utf-8") as f:
        kept = list(json.load(f).values())[0][SET[u"id"]]
    assert kept == {keys[0]: first + u", TYPICAL", keys[1]: u"REWORDED", P.UNTICKED: [keys[2]]}, kept

    # only some come back: it asks again, and goes on without the others
    os.remove(os.path.join(work, u"details", u"words", u"words.json"))
    NOTES["now"] = []
    ADD["says"] = lambda notes: add(notes[:1])
    model(point=True)
    shown = press(show(u"A-801"), on("go_b"), on("skip_b"), on("make_b"), on("ok_b"))
    assert u"aren't in the keynote file" in D_plain(shown[3].xaml) and set(t.params["KEY_VALUE"].value for t in made(Tag)) == {u"N00"}
    print("BUTTON PASSED")

    # ---- a detail that is on a sheet already: two buttons, on the open view -----------------------------------------
    KEYNOTES = os.path.join(HERE, "..", "Poche.tab", "Sheets.panel", "Detail Keynotes.pulldown")
    CHECK, PLACE = [os.path.join(KEYNOTES, x + ".pushbutton", "script.py") for x in ("Check Notes", "Place Keynotes")]
    os.remove(os.path.join(work, u"details", u"words", u"words.json"))
    uidoc = types.SimpleNamespace(Selection=types.SimpleNamespace(GetElementIds=lambda: PICKED))
    PICKED = []

    def placed(point=True, scale=None, times=1):
        """a model with the first detail in a view of its own on the sheet, away from zero. Returns (sheet, view, details)."""
        sheet = model(point=point)
        t = Transaction(None, u"by hand")
        t.Start()
        view = ViewDrafting.Create(None, None)
        view.Name, view.ViewTemplateId, view.sheet = u"3 / A-801", NONE, None
        view.Scale = scale or FIRST[u"scale"]
        symbol = R._ready(R.loaded(None)[(FIRST[u"family"], FIRST[u"type"])])
        details = [Inst(XYZ(7 + 3 * i, -2, 0), symbol, view) for i in range(times)]
        Viewport.Create(None, sheet.Id, view.Id, XYZ(0, 0, 0))
        t.Commit()
        TX["done"] = 0
        T.pyrevit.revit = types.SimpleNamespace(doc=Doc(), uidoc=uidoc)
        Doc.ActiveView = view
        return sheet, view, details

    # step 1: the notes, and the new ones through the Keynotes tool. Nothing is drawn
    first_keys = P.keys_of([FIRST])
    NOTES["now"] = [(u"Z9", SET[u"notes"][first_keys[0]][u"text"], u"")]
    ADD["says"] = add
    sheet, view, (detail,) = placed()

    def step1(w):
        assert w.go_b.Content == u"Add %d notes" % (len(first_keys) - 1) and w.skip_b.Visibility == T.Vis.Collapsed
        T.click(w.go_b)
    shown = press(step1, on("ok_b"), script=CHECK)
    assert u"%d notes are ready" % len(first_keys) in shown[-1].xaml and not made(Tag) and TX["done"] == 0
    assert len(ADD["calls"][-1][1]) == len(first_keys) - 1
    shown = press(on("go_b"), on("ok_b"), script=CHECK)                          # again: nothing new to add
    assert shown[0].go_b.Content == u"Done" and len(shown) == 2
    press(esc, script=CHECK)

    # an unticked note keeps its words, isn't added, and isn't placed. Ticked again, it comes back
    def untick(w):
        w.w0_tb.Text, w.k0_cb.IsChecked = u"NOT THIS ONE", False
        T.click(w.k0_cb)
        assert w.c0_t.Text == u"Left off" and w.go_b.Content == u"Done"
        T.click(w.go_b)
    shown = press(untick, on("ok_b"), script=CHECK)
    assert u"%d notes are ready" % (len(first_keys) - 1) in shown[-1].xaml and u"NOT THIS ONE" not in shown[-1].xaml
    shown = press(on("make_b"), on("ok_b"), script=PLACE)
    assert len(made(Tag)) == sum(1 for x in FIRST[u"notes"] if x[u"note"] != first_keys[0]) and u"aren't in the keynote file" not in D_plain(shown[0].xaml)
    sheet, view, (detail,) = placed()

    def tick(w):
        assert w.w0_tb.Text == u"NOT THIS ONE" and w.k0_cb.IsChecked is False and w.k1_cb.IsChecked is True
        w.w0_tb.Text, w.k0_cb.IsChecked = SET[u"notes"][first_keys[0]][u"text"], True
        T.click(w.k0_cb)
        assert w.c0_t.Text == u"Z9"
        T.click(w.go_b)
    press(tick, on("ok_b"), script=CHECK)

    # step 2: each keynote where its part is, also when the detail sits away from zero, and from the open sheet
    size = len(ALL)
    press(esc, script=PLACE)
    assert len(ALL) == size and TX["done"] == 0                                  # the trial left nothing
    Doc.ActiveView = sheet
    shown = press(on("make_b"), on("ok_b"), script=PLACE)
    assert u"Keynotes for 3 / A-801" in shown[0].xaml and u"%d keynotes placed" % len(FIRST[u"notes"]) in shown[-1].xaml
    tags, now = made(Tag), dict((P.plain(t), c) for c, t, _ in NOTES["now"])
    assert len(tags) == len(FIRST[u"notes"]) and TX["done"] == 1 and len(made(ViewDrafting)) == 1 and not made(ViewSchedule)
    for t, x in zip(tags, FIRST[u"notes"]):
        a, c, b, m = P.leader(FIRST, x)
        assert t.params["KEY_VALUE"].value == now[P.plain(SET[u"notes"][x[u"note"]][u"text"])]
        assert abs((t.end.X - 7) * 304.8 - a[0]) < 1e-6 and abs((t.end.Y + 2) * 304.8 - a[1]) < 1e-6
        assert abs(abs((t.TagHeadPosition.X - 7) * 304.8 - b[0]) - 6.5 * FIRST[u"scale"]) < 1e-6
        assert abs((t.ref.of.Location.Point.X - 7) * 304.8 - a[0]) < 1e-6        # not the part far away
    shown = press(lambda w: (T.click(w.make_b) if w.make_b.IsEnabled else None, esc(w)), script=PLACE)
    assert not shown[0].make_b.IsEnabled and u"there already" in shown[0].xaml and len(made(Tag)) == len(tags)
    # a note that now has another code: the old keynote isn't doubled
    old = NOTES["now"]
    NOTES["now"] = [(c + u"B", t, p) for c, t, p in old]
    held = lambda: sorted(e.params["KEYNOTE_PARAM"].value or u"" for e in made(FamilySymbol))
    was = held()
    shown = press(on("no_b"), esc, script=PLACE)
    assert u"Delete that one to place" in shown[1].xaml and not shown[1].make_b.IsEnabled and held() == was
    # codes from another project: shown first, replaced on the parts, and the keynotes that are there follow
    shown = press(on("ok_b"), esc, script=PLACE)
    assert u"Replace these codes" in shown[0].xaml and held() == was and not TX["open"]
    shown = press(on("ok_b"), on("make_b"), on("ok_b"), script=PLACE)
    tagged_ = [t.params["KEY_VALUE"].value for t in made(Tag) if t.ref.of.Symbol.Family.Name != R.POINT_FAMILY]
    assert tagged_ and all(c.endswith(u"B") for c in tagged_)
    NOTES["now"] = old

    # not shared, no point: every reason is named. Another scale: said. Flipped: refused. Two of them: it asks, or takes the picked one
    WAYS["shared"] = False
    placed(point=False)
    shown = press(esc, script=PLACE)
    assert u"isn't a shared family yet" in D_plain(shown[0].xaml) and not shown[0].make_b.IsEnabled
    WAYS["shared"] = True
    _, _, (detail,) = placed(scale=50)
    shown = press(esc, script=PLACE)
    assert u"This view is at 1 : 50" in shown[0].xaml or not P.clashes(dict(FIRST, scale=50))
    detail.flip = -1
    assert u"turned or flipped" in press(on("ok_b"), script=PLACE)[0].xaml and not made(Tag)
    _, _, details = placed(times=2)
    shown = press(on("opt_1"), on("make_b"), on("ok_b"), script=PLACE)
    assert abs(made(Tag)[0].end.X - 10) < 9 and all(t.end.X * 304.8 - 10 * 304.8 <= FIRST[u"box"][1] + 1 for t in made(Tag))
    PICKED.append(details[0].Id)
    press(on("make_b"), on("ok_b"), script=PLACE)
    assert len(made(Tag)) == 2 * len(FIRST[u"notes"])
    del PICKED[:]
    # a copy without a source is taken back
    WAYS["tag"] = False
    placed()
    size = len(ALL)
    shown = press(esc, script=PLACE)
    assert not shown[0].make_b.IsEnabled and u"the source empty" in D_plain(shown[0].xaml) and len(ALL) == size
    WAYS["tag"] = True
    # with one placed by hand in the view: that one is copied and stays, blank ones go, none is doubled, no copied detail stays
    _, view, (detail,) = placed()
    parts, first = R._parts(Doc(), detail), next(x for x in FIRST[u"notes"] if x.get(u"part"))
    near = R._nearest(parts, first, R.On(detail))
    code_of = dict((P.plain(t), c) for c, t, _ in NOTES["now"])
    near.Symbol.params["KEYNOTE_PARAM"].value = code_of[P.plain(SET[u"notes"][first[u"note"]][u"text"])]
    box = FamilySymbol(Family(u"Keynote Box", True), u"Box", "OST_KeynoteTags")
    hand = Seed(box.Id, view.Id, Ref(near))
    assert R.seed(Doc(), view) is hand and R.seed(Doc(), made(View)[0]) is not hand
    TX["open"] = True
    old_one = Tag(box.Id, view.Id, Ref(next(e for _, e in parts if e.Symbol is not near.Symbol)))
    old_one.params["KEY_SOURCE_PARAM"].value = u""
    TX["open"] = False
    insts = len(made(Inst))
    shown = press(on("make_b"), on("ok_b"), script=PLACE)
    points = sum(1 for x in made(Inst) if x.Symbol.Family.Name == R.POINT_FAMILY)
    assert u"blank box from an earlier run goes" in shown[0].xaml and old_one not in ALL
    assert len(made(Tag)) == len(FIRST[u"notes"]) - 1 and all(t.kind == box.Id and len(t.refs) == 1 and t.view == view.Id for t in made(Tag))
    assert hand in ALL and hand.ref.of is near and hand.end is None and len(made(Inst)) == insts + points
    with io.open(os.path.join(work, u"details", u"report", u"last run.txt"), encoding="utf-8") as f:
        assert f.read().count(u"key source [Element]") == len(made(Tag)) + 2       # after all of them, before only the first
    # the family was loaded again and its type lost its code: it comes back, and nothing is doubled
    keep = near.Symbol.params["KEYNOTE_PARAM"].value
    near.Symbol.params["KEYNOTE_PARAM"].value = u""
    count = len(made(Tag))
    shown = press(on("make_b"), on("ok_b"), script=PLACE)
    assert u"gets its lost code back" in shown[0].xaml and near.Symbol.params["KEYNOTE_PARAM"].value == keep and len(made(Tag)) == count

    # all details on the open sheet: the one that is there moves, the loaded ones are made, and again when more come in
    SHEET = os.path.join(KEYNOTES, "Place Details.pushbutton", "script.py")
    TitleBlock.Symbol = types.SimpleNamespace(Family=types.SimpleNamespace(Name=u"Title block"), Name=u"A")
    TitleBlock.GetTransform = lambda self: Transform(XYZ(0, 0, 0))
    plain_collector = DB.FilteredElementCollector
    DB.FilteredElementCollector = lambda d, *v: FamilyLines(d) if isinstance(d, TitleFamily) else plain_collector(d, *v)
    REPORT, KEPT = [os.path.join(work, u"details", *x) for x in ((u"report", u"last run.txt"), (u"sheets.json",))]

    def told():
        with io.open(REPORT, encoding="utf-8") as f:
            return f.read()

    def port_of(n):
        d = next(e for e in made(Inst) if e.Symbol.Family.Name == SET[u"views"][n][u"family"])
        return d, next(p for p in made(Viewport) if p.view == d.view.Id)

    def edge(n):
        """left and top of a detail's own zero on the sheet, in mm, minus its drawing's edge"""
        v, (d, port) = SET[u"views"][n], port_of(n)
        x, y = R._on_sheet(port, d.view, d.Location.Point)
        return x + v[u"box"][0] / float(v[u"scale"]), y
    for WAYS["cells"] in (CELLS, []):
        if os.path.exists(KEPT):
            os.remove(KEPT)
        ask = [] if WAYS["cells"] else [on("no_b")]                                  # no box is shown: even gaps
        sheet, view, (detail,) = placed()
        lists = len(made(SheetSchedule))
        late = R.loaded(None)[(SET[u"views"][1][u"family"], SET[u"views"][1][u"type"])]
        ALL.remove(late)
        press(on("ok_b"), script=SHEET)                                          # a view is open, not a sheet
        Doc.ActiveView = sheet
        more = len(SET[u"views"]) - 2
        size = len(ALL)
        shown = press(*ask + [on("go_b"), on("back_b")], script=SHEET)
        assert len(ALL) == size and u"Not found: %s" % SET[u"views"][1][u"title"] in D_plain(shown[-1].xaml)
        assert u"Keynotes also go on what is here already: %s" % SET[u"views"][0][u"title"] in D_plain(shown[-1].xaml)
        assert u"Not found: %s" % SET[u"views"][1][u"title"] in told() and TitleFamily.open == 0
        press(*ask + [on("go_b"), on("make_b"), on("ok_b")], script=SHEET)
        assert len(made(Viewport)) == 1 + more and len(made(Tag)) == sum(len(v[u"notes"]) for v in SET[u"views"][:1] + SET[u"views"][2:]), told()
        ALL.append(late)
        shown = press(*ask + [on("go_b"), on("make_b"), on("ok_b")], script=SHEET)
        assert len(made(Viewport)) == len(SET[u"views"]) and len(made(SheetSchedule)) == lists       # a list is left to the person
        assert u"The details are on A-801" in shown[-1].xaml and (u"5 by 4 boxes" in told()) == bool(WAYS["cells"]), told()
        assert len(made(Tag)) == sum(len(v[u"notes"]) for v in SET[u"views"])
        same = lambda a, b: SET[u"views"][a][u"scale"] == SET[u"views"][b][u"scale"] or not WAYS["cells"]
        assert (abs(edge(0)[0] - edge(1)[0]) < 1e-6 or not same(0, 1)) and edge(0)[1] > edge(1)[1]
        if more >= 2:
            assert (abs(edge(2)[0] - edge(3)[0]) < 1e-6 or not same(2, 3)) and edge(2)[1] > edge(3)[1] and edge(2)[0] > edge(1)[0]
        if WAYS["cells"]:                                                        # none lies across the border at the left or the top
            for n in range(len(SET[u"views"])):
                port = port_of(n)[1]
                b, o, line = R._port_box(port), port.GetLabelOutline(), port.GetBoxOutline()
                assert abs(o.MinimumPoint.X - line.MinimumPoint.X) < 1e-6 and abs(o.MaximumPoint.X - line.MaximumPoint.X) < 1e-6
                low = o.MinimumPoint.Y * 304.8 + 30.48 - P.PAD                   # at the bottom of its room
                assert min(abs(low - (636 - 156 * k / 2.0)) for k in range(1, 9)) < 1e-6, (n, low)
                assert b[0] + 30.48 > 32 and b[3] + 30.48 < 636, (n, b)
        press(*ask + [on("make_b"), on("ok_b")], script=SHEET)                   # now with the sizes that Revit gives
        # what only changes the look or the place never stops it: it is noted, and the rest is there
        size, WAYS["grey"] = len(made(Tag)), False
        sheet, view, _ = placed()
        Doc.ActiveView = sheet
        old_, R._settle = R._settle, lambda *a: 1 / 0
        shown = press(*ask + [on("go_b"), on("make_b"), on("ok_b")], script=SHEET)
        R._settle = old_
        del WAYS["grey"]
        assert len(made(Viewport)) == len(SET[u"views"]) and len(made(Tag)) == size
        assert u"grey" not in told() and told().count(u"Skipped: lining up") == len(SET[u"views"]) - 1 and u"Skipped: moving" in told()
        assert u"Skipped: lining up" in D_plain(shown[-1].xaml)
        press(*ask + [on("make_b"), on("ok_b")], script=SHEET)
        press(*ask + [on("make_b"), on("ok_b")], script=SHEET)
        spots_now = [(p.at.X, p.at.Y) for p in made(Viewport)]
        press(*ask + [on("make_b"), on("ok_b")], script=SHEET)                   # again: nothing new, and nothing walks away
        assert all(abs(a[0] - p.at.X) < 1e-6 and abs(a[1] - p.at.Y) < 1e-6 for a, p in zip(spots_now, made(Viewport)))
    # one box is shown, and is known the next time
    picks = [XYZ(x / 304.8 - .1, y / 304.8 - .1, 0) for x, y in ((32, 600), (193, 452), (827, 0.5))]
    sys.modules["Autodesk.Revit.UI.Selection"] = types.SimpleNamespace(ObjectSnapTypes=types.SimpleNamespace(Endpoints=1, Intersections=2))
    T.pyrevit.revit.uidoc = types.SimpleNamespace(Selection=types.SimpleNamespace(PickPoint=lambda snap, words: picks.pop(0)))
    shown = press(on("ok_b"), on("make_b"), on("ok_b"), script=SHEET)
    assert u"The boxes come from the corners you clicked" in told() and u"boxes" in told().split(u"Places: ")[1], told()
    press(on("make_b"), on("ok_b"), script=SHEET)
    assert u"known from an earlier run" in told()
    # Revit refuses half way: the keynotes on what was there go back too
    sheet, view, _ = placed()
    Doc.ActiveView = sheet
    size, old_, R.Made = len(ALL), R.Made, lambda: 1 / 0
    shown = press(on("go_b"), on("make_b"), on("ok_b"), script=SHEET)
    R.Made = old_
    assert u"Nothing was changed" in shown[-1].xaml and len(ALL) == size
    # a person's own view with the detail and the keynote to copy, on no sheet: it stays as it is, and a new view is made
    port = made(Viewport)[0]
    ALL.remove(port)
    ALL.remove(next(e for e in ALL if type(e) is Seed))
    on_ = next(e for e in made(Inst) if e.OwnerViewId == view.Id and e.SuperComponent)
    note_ = next(n for n in SET[u"views"][0][u"notes"] if n.get(u"part") == [on_.Symbol.Family.Name, on_.Symbol.Name])
    on_.Symbol.params["KEYNOTE_PARAM"].value = P.code_for(SET[u"notes"][note_[u"note"]][u"text"], P.open_notes(R.keynotes(Doc())))
    seed_ = Seed(plain_collector(None).OfCategory("OST_KeynoteTags").items[0].Id, view.Id, Ref(on_))
    views, size, was = len(made(ViewDrafting)), len(ALL), (view.Name, seed_.ref)
    shown = press(on("go_b"), on("make_b"), on("ok_b"), script=SHEET)
    assert len(made(ViewDrafting)) == views + len(SET[u"views"]) and not any(p.view == view.Id for p in made(Viewport)), told()
    assert (view.Name, seed_.ref) == was and not any(t.OwnerViewId == view.Id for t in made(Tag)) and u"found in" in told()
    # a view from an earlier run that is on no sheet is used, not made again, and gets its keynotes
    sheet, view, _ = placed()
    Doc.ActiveView = sheet
    ALL.remove(made(Viewport)[0])
    view.Name = u"%s - %s" % (SET[u"name"], SET[u"views"][0][u"title"])
    views = len(made(ViewDrafting))
    shown = press(on("go_b"), on("make_b"), on("ok_b"), script=SHEET)
    assert any(t.OwnerViewId == view.Id for t in made(Tag)) and u"uses its view from an earlier run" in D_plain(shown[1].xaml) and any(p.view == view.Id for p in made(Viewport))
    assert len(made(ViewDrafting)) == views + len(SET[u"views"]) - 1 and len(made(Viewport)) == len(SET[u"views"])
    # a view that Revit won't put on this sheet: a new one is made beside it, and nothing stops
    for _ in (1,):
        sheet, view, _ = placed()
        Doc.ActiveView = sheet
        ALL.remove(made(Viewport)[0])
        view.Name = u"%s - %s" % (SET[u"name"], SET[u"views"][0][u"title"])
        views, own = len(made(ViewDrafting)), view.Id
        WAYS["refuse"] = lambda v: v == own
        shown = press(on("go_b"), on("make_b"), on("ok_b"), script=SHEET)
        assert u"won't put that one on this sheet" in D_plain(shown[1].xaml) and u"won't put that one on this sheet" in told()
        assert len(made(Viewport)) == len(SET[u"views"]) and not any(p.view == own for p in made(Viewport))
        assert len(made(ViewDrafting)) == views + len(SET[u"views"])
    # one detail that is refused at the last moment is left out with its reason, and the others are there
    sheet, view, _ = placed()
    Doc.ActiveView = sheet
    bad = SET[u"views"][1][u"family"]
    WAYS["refuse"] = lambda v: any(e.OwnerViewId == v and e.Symbol.Family.Name == bad for e in made(Inst))
    shown = press(on("go_b"), on("make_b"), on("ok_b"), script=SHEET)
    assert u"made" in told() and u"can't go on this sheet" in told() and u"viewId cannot be added" in told(), told()
    # Revit's check says no, but the placing itself works: the placing decides
    del WAYS["refuse"]
    can, Viewport.CanAddViewToSheet = Viewport.CanAddViewToSheet, staticmethod(lambda *a: False)
    keep_all = list(ALL)
    sheet_, _, _ = placed()
    Doc.ActiveView = sheet_
    press(on("go_b"), on("make_b"), on("ok_b"), script=SHEET)
    assert len(made(Viewport)) == len(SET[u"views"]) and u"Left out" not in told() and u"found in" in told()
    ALL[:], Viewport.CanAddViewToSheet = keep_all, staticmethod(can)
    assert len(made(Viewport)) == len(SET[u"views"]) - 1 
    assert u"Left out: %s" % SET[u"views"][1][u"title"] in D_plain(shown[-1].xaml) and not any(e.Symbol.Family.Name == bad for e in made(Inst))
    # a model that nobody allowed: only matched, whatever is pressed, and what isn't there is named and left out
    def tick(name):
        return lambda w: (setattr(getattr(w, name), "IsChecked", not getattr(w, name).IsChecked), w._look())
    P.write_json(LOCK, {})
    CHECK, full, calls = os.path.join(KEYNOTES, "Check Notes.pushbutton", "script.py"), NOTES["now"], len(ADD["calls"])
    last = SET[u"notes"][SET[u"views"][1][u"notes"][-1][u"note"]][u"text"]
    NOTES["now"] = [x for x in full if P.plain(x[1]) != P.plain(last)]
    sheet, view, _ = placed()
    Doc.ActiveView = sheet
    shown = press(on("go_b"), on("make_b"), on("ok_b"), script=SHEET)
    assert last in D_plain(shown[1].xaml) and u"left out: %s" % last in told() and u"is only read" in told()
    assert len(ADD["calls"]) == calls and len(made(Viewport)) == len(SET[u"views"])
    d_, _ = port_of(1)
    Doc.ActiveView = d_.view
    press(on("go_b"), on("ok_b"), script=CHECK)
    assert len(ADD["calls"]) == calls and not P.Locks(LOCK).data

    def close_open(w):
        tick("lock_cb")(w)
        T.click(w.back_b)
    press(close_open, script=CHECK)                                               # opened and closed again: not allowed
    assert P.Locks(LOCK).locked(KEY)

    def allow(w):
        assert w.go_b.Content == u"Done"
        tick("lock_cb")(w)
        assert w.go_b.Content == u"Add 1 note"
        T.click(w.go_b)
    ADD["says"] = lambda notes: None
    press(allow, lambda w: T.click(w.back_b), script=CHECK)
    assert len(ADD["calls"]) == calls + 1 and not P.Locks(LOCK).locked(KEY)
    NOTES["now"] = full
    # the tag that the project uses most is copied, not the first one found
    placed()
    first = next(e for e in ALL if type(e) is Seed)
    other_ = FamilySymbol(Family(u"Office tag", True), u"Box", "OST_KeynoteTags")
    more_ = [Seed(other_.Id, first.OwnerViewId, first.ref) for _ in range(2)]
    assert R.seed(Doc()) in more_
    for e in more_:
        e.GroupId = EID(5)
    assert R.seed(Doc()) is first                                                 # never one in a group
    # a real project: other things in the keynote category, and keynotes that Revit can't read or that sit in an option
    TX["open"] = True
    odd_ = Inst(XYZ(0, 0, 0), next(e for e in ALL if isinstance(e, FamilySymbol) and e.IsActive), made(View)[0], True)
    TX["open"] = False
    odd_.category = "OST_KeynoteTags"
    for e in more_:
        e.GroupId = NONE
    more_[0].GetTaggedLocalElementIds = lambda: 1 / 0
    more_[1].DesignOption = 3
    assert R.seed(Doc()) is first and odd_ not in R._keynotes_in(Doc()) and R.what_is_there(Doc(), made(View)[0]) is not None
    # what another person holds is left alone, and an error nobody expected gets a window and the report
    Doc.IsWorkshared, held = True, set()
    DB.CheckoutStatus = types.SimpleNamespace(OwnedByOtherUser=1, OwnedByCurrentUser=2)
    DB.WorksharingUtils = types.SimpleNamespace(GetCheckoutStatus=lambda d, i: 1 if i in held else 0)
    placed()
    Doc.ActiveView, size = made(ViewSheet)[0], len(ALL)
    held.add(Doc.ActiveView.Id)
    assert u"Another person is working on this sheet" in press(on("ok_b"), script=SHEET)[0].xaml and len(ALL) == size
    held.clear()
    was_, R.seed = R.seed, lambda *a: 1 / 0
    shown = press(on("ok_b"), script=SHEET)
    assert u"Nothing was changed" in shown[0].xaml and u"ZeroDivisionError" in told() and len(ALL) == size and not TX["open"]
    R.seed, Doc.IsWorkshared = was_, False
    # pasted from another project. A part that other drawings use isn't ticked; a note without a code here is said
    sheet, view, _ = placed()
    Doc.ActiveView, table = sheet, P.open_notes(R.keynotes(Doc()))
    parts_ = [(tuple(x[u"part"]), P.code_for(SET[u"notes"][x[u"note"]][u"text"], table)) for v in SET[u"views"] for x in v[u"notes"] if x.get(u"part")]
    parts_ = sorted(dict(parts_).items())
    for part, _ in parts_:
        R.loaded(None)[part].params["KEYNOTE_PARAM"].value = u"T-" + part[1]
    TX["open"] = True
    Inst(XYZ(0, 0, 0), R.loaded(None)[parts_[0][0]], View(u"Another drawing", True), True)
    TX["open"] = False
    size = len(ALL)
    code_of = lambda i: R.loaded(None)[parts_[i][0]].params["KEYNOTE_PARAM"].value
    shown = press(on("go_b"), on("ok_b"), on("back_b"), script=SHEET)
    assert u"also used 1 time outside our details" in shown[1].xaml and len(ALL) == size and code_of(1) == u"T-" + parts_[1][0][1]
    press(on("go_b"), on("ok_b"), on("make_b"), on("ok_b"), script=SHEET)
    assert code_of(0) == u"T-" + parts_[0][0][1] and all(code_of(i) == parts_[i][1] for i in range(1, len(parts_))), told()
    assert u"kept" in told() and not TX["open"], told()
    swaps_, stale_ = R.wrong_codes(Doc(), SET, SET[u"views"], P.match(SET, P.keys_of(SET[u"views"]), []), [], set())
    assert not swaps_ and len(stale_) == len(parts_)
    # the project's own tag sits on no detail item: the copies get its type
    view = next(e for e in ALL if e.Name == u"Elsewhere")
    own_ = FamilySymbol(Family(u"Office tag", True), u"Box", "OST_KeynoteTags")
    lone = [Seed(own_.Id, made(ViewSheet)[1].Id, next(e for e in ALL if type(e) is Seed).ref) for _ in range(2)]
    for e in lone:
        e.params["KEY_SOURCE_PARAM"] = Param(u"User", True)
    sheet, first = made(ViewSheet)[0], next(e for e in ALL if type(e) is Seed)
    assert R.seed(Doc(), None, set(v.Id.ToString() for v in made(ViewDrafting))) is not None and R.LOOK["tag"] == own_.Id and u"Office tag" in R.where(Doc(), first)
    for e in made(Tag):
        ALL.remove(e)
    press(on("go_b"), on("no_b"), on("make_b"), on("ok_b"), script=SHEET)
    assert made(Tag) and all(t.kind == own_.Id for t in made(Tag))
    # the break line that the project uses most; an angle goes with the direction
    for n_, k_ in ((1, u"Break Line"), (2, u"Office Break"), (3, u"Circuit Breaker")):
        TX["open"], kind_ = True, FamilySymbol(Family(k_, True), u"A", "OST_DetailComponents")
        kind_.IsActive = True
        gone_ = [Inst(XYZ(0, 0, 0), kind_, made(View)[0]) for _ in range(n_)]
        TX["open"] = False
    assert [(R.name_of(k.Family), n) for k, n in R.break_lines(Doc())] == [(u"Office Break", 2), (u"Break Line", 1)]
    tilted = made(Tag)[0]
    tilted.TagOrientation, tilted.RotationAngle = "AnyModelDirection", 1.57
    assert R._upright(tilted) and R._level(tilted) and not R._upright(tilted) and tilted.RotationAngle == 0
    # upright ones that Poché placed are turned, a view that a person made is left; a detail with another family name is named
    for t in made(Tag):
        t.TagOrientation = "Vertical"
    theirs_ = made(ViewDrafting)[0]
    theirs_.Name = u"Mine"
    shown = press(on("no_b"), on("make_b"), on("ok_b"), script=SHEET)
    assert u"level." in shown[1].xaml and u"Turned level" in shown[-1].xaml
    assert set(t.TagOrientation for t in made(Tag) if t.OwnerViewId != theirs_.Id) == set(["Horizontal"])
    assert set(t.TagOrientation for t in made(Tag) if t.OwnerViewId == theirs_.Id) == set(["Vertical"])
    last_ = SET[u"views"][1][u"family"]
    next(k for k in made(FamilySymbol) if k.Family.Name == last_).Family.Name = last_[:-1]
    shown = press(on("no_b"), on("back_b"), script=SHEET)
    assert u"Poché looks for the family %s. This project has %s." % (last_, last_[:-1]) in D_plain(shown[1].xaml)
    # break lines: which one is asked when none is placed, all of it is one step, and the choice is kept
    sheet, view, _ = placed()
    x0_, x1_, y0_, y1_ = FIRST[u"box"]
    for side_, at_, a_, b_ in ((u"T", y1_, x0_, x1_), (u"B", y0_, x0_, x1_), (u"L", x0_, y0_, y1_), (u"R", x1_, y0_, y1_)):
        FIRST[u"cuts"] = [{u"side": side_, u"at": at_, u"from": a_, u"to": b_}]
        if not P.covered(FIRST):
            break
    assert P.faults(SET) == [], P.faults(SET)
    Doc.ActiveView = sheet
    P.write_json(os.path.join(work, u"Downloads", u"Poche details sample.json"), SET)
    import poche_details_breaks as B
    got_, old_, DB.FilledRegion = [], B.place, type("Region", (Element,), {})
    B.place = lambda doc, views, s, pick, side, said: got_.append((pick, len(views))) or 1
    shown = press(on("go_b"), on("opt_0"), on("make_b"), on("ok_b"), script=SHEET)
    assert u"Cut ends that need one: 1." in shown[1].xaml and u"break line, on a cut end" in shown[2].xaml and u"Break lines: 1 of 1" in shown[-1].xaml
    assert got_ == [(B.DRAWN, len(SET[u"views"]))]
    with io.open(os.path.join(work, u"details", u"break lines.json"), encoding="utf-8") as f:
        assert list(json.load(f).values()) == [B.DRAWN]
    sheet, view, _ = placed()
    Doc.ActiveView = sheet
    TX["open"], kind_ = True, FamilySymbol(Family(u"Office Break", True), u"A", "OST_DetailComponents")
    kind_.IsActive = True
    Inst(XYZ(0, 0, 0), kind_, view)
    TX["open"] = False
    press(on("go_b"), on("make_b"), on("ok_b"), script=SHEET)                     # a person placed one: that is the one, nothing is asked
    assert got_[-1][0] is kind_
    B.place = old_
    del SET[u"views"][0][u"cuts"]
    P.write_json(os.path.join(work, u"Downloads", u"Poche details sample.json"), SET)
    # no keynote to copy: that is said first, and stopping there changes nothing
    placed()
    ALL.remove(next(e for e in ALL if isinstance(e, Seed)))
    Doc.ActiveView, size = made(ViewSheet)[0], len(ALL)
    assert u"Place one keynote by hand first" in press(on("no_b"), script=SHEET)[0].xaml and len(ALL) == size
    # the trial: a linked part, reached from keynotes placed by hand. Each way is read after a commit, and nothing stays
    sheet, view, _ = placed()
    TRIAL = os.path.join(KEYNOTES, "Keynote Trial.pushbutton", "script.py")
    keep_doc = Doc.GetElement
    links = types.SimpleNamespace(all={})
    links.GetElement = lambda i: links.all.get(i)
    wall_type = types.SimpleNamespace(params={"KEYNOTE_PARAM": Param(u"")}, get_Parameter=lambda k: wall_type.params.get(k))
    wall = types.SimpleNamespace(Id=EID(9001), Category=types.SimpleNamespace(Name=u"Walls"), Symbol=wall_type, GetTypeId=lambda: EID(9002))
    links.all = {wall.Id: wall, EID(9002): wall_type}
    class Link(Element):
        Name, IsLoaded = u"Structure", True
        def GetLinkDocument(self): return links if self.IsLoaded else None
    DB.RevitLinkInstance, DB.CategoryType, DB.ExternalFileUtils = Link, Names(), None
    wall.Category.CategoryType = "Model"
    other = types.SimpleNamespace(Id=EID(9003), Category=wall.Category, GetTypeId=lambda: EID(9002), Symbol=wall_type)
    links.all[other.Id] = other
    link = Link(u"Structure", quiet=True)
    Doc.GetElement = lambda self, i: link if i == link.Id else keep_doc(self, i)

    class LinkRef(Ref):
        ElementId, LinkedElementId, GlobalPoint = link.Id, wall.Id, XYZ(1, 2, 3)

    class User(Seed):
        """a user keynote: its code is its own"""
        def __init__(self, kind, view, ref, code):
            Element.__init__(self, quiet=True)
            self.kind, self.view, self.OwnerViewId, self.refs, self.ref = kind, view, view, [ref], ref
            self.params.update(KEY_SOURCE_PARAM=Param(u"User", True), KEY_VALUE=Param(code))
        def _on(self, refs): assert TX["open"] and refs; self.refs, self.ref = refs, refs[0]
        def AddReferences(self, new): assert LINKS["taggable"], "can't be tagged"; self._on(self.refs + new)

    def ids_of(self):
        return [types.SimpleNamespace(LinkInstanceId=link.Id, LinkedElementId=r.LinkedElementId, HostElementId=NONE) if isinstance(r, LinkRef) else
                types.SimpleNamespace(LinkInstanceId=NONE, LinkedElementId=NONE, HostElementId=r.of.Id) for r in self.refs]

    class CopyUser(object):
        @staticmethod
        def CopyElements(home, ids, to, move, options):
            assert TX["open"]
            tag = Doc().GetElement(ids[-1])
            if not isinstance(tag, User):
                return Copies.CopyElements(home, ids, to, move, options)
            if len(ids) == 1:
                return [User(tag.kind, to.Id, tag.ref, tag.params["KEY_VALUE"].value).Id]
            new = Inst(XYZ(50, 50, 0), Doc().GetElement(ids[0]).Symbol, to)
            return [new.Id, User(tag.kind, to.Id, Ref(new), tag.params["KEY_VALUE"].value).Id]
    LINKS = {"taggable": True}
    Tag.GetTaggedElementIds, Ref.CreateLinkReference = ids_of, lambda self, to: LinkRef(self.of)
    DB.ElementTransformUtils, DB.ViewType = CopyUser, Names()
    names = {"Autodesk": {}, "Autodesk.Revit": {}, "Autodesk.Revit.Exceptions": {"OperationCanceledException": KeyboardInterrupt},
             "Autodesk.Revit.UI": {}, "Autodesk.Revit.UI.Selection": {"ObjectType": Names()}}
    for k in names:
        sys.modules[k] = types.SimpleNamespace(**names[k])
    old_ui = getattr(T.pyrevit.revit, "uidoc", None)
    T.pyrevit.revit.uidoc = types.SimpleNamespace(Selection=types.SimpleNamespace(PickObject=lambda k, words: LinkRef(wall)))
    home_view = made(ViewDrafting)[0] if made(ViewDrafting) else view
    live = View(u"Section", True)
    live.ViewType = "Section"
    Doc.ActiveView = home_view
    assert u"Open the section" in press(on("ok_b"), script=TRIAL)[0].xaml
    Doc.ActiveView = live
    link.view = live.Id
    assert u"No linked parts in this view" in press(on("ok_b"), script=TRIAL)[0].xaml
    SHOWS["in"] = [wall]
    assert u"User Keynote" in press(on("ok_b"), script=TRIAL)[0].xaml
    first = next(e for e in ALL if type(e) is Seed)
    codes = [c for c, _ in P.open_notes(R.keynotes(Doc()))]
    mine = User(first.kind, first.OwnerViewId, first.ref, codes[0])
    size = len(ALL)

    def tried(count):
        shown = press(on("ok_b"), on("ok_b"), script=TRIAL)
        with io.open(os.path.join(work, u"details", u"report", u"keynote trial.txt"), encoding="utf-8") as f:
            said = f.read()
        assert u"%d of 6 ways worked" % count in shown[1].xaml, said
        assert len(ALL) == size and mine.ref is first.ref and mine.params["KEY_VALUE"].value == codes[0], said
        return said
    said = tried(3)
    assert u"can't be judged" in said and said.count(u"not tried: no user keynote sits on a linked part") == 2 and u"Its link: Structure" in said and u"Left in the model: nothing" in said and u"at the end: source [User]" in said, said
    there = User(first.kind, live.Id, LinkRef(wall), codes[0])
    size, wall_type.params["KEYNOTE_PARAM"] = len(ALL), Param(u"LINK")
    said = tried(5)
    assert u"you clicked the part that has the keynote already" in said, said
    there.ref.LinkedElementId = other.Id                                         # it sits on another linked part than the clicked one
    tried(6)
    Doc.IsWorkshared = True                                                      # not ours to write on: it is copied, never changed
    assert u"isn't yours to change" in tried(5)
    Doc.IsWorkshared = False
    LINKS["taggable"] = False
    said = tried(3)
    assert said.count(u"add the linked part: refused") == 2 and u"add the clicked part: refused" in said, said
    old_text, User.TagText = Tag.TagText, u""                                    # reads back, but the box stays blank: that is no
    User.TagText = property(lambda self: u"Z" if self in ALL[:size] else u"")
    assert u"RESULT: it works" not in tried(1).split(u"4. ")[0]
    del User.TagText
    press(on("no_b"), script=TRIAL)
    Doc.GetElement, DB.ElementTransformUtils, T.pyrevit.revit.uidoc = keep_doc, Copies, old_ui
    del Tag.GetTaggedElementIds, Ref.CreateLinkReference
    # the marks that point at the details: in the right view, at the clicked place, never twice, and the work plane is taken back
    MARKS = os.path.join(KEYNOTES, "Place Marks.pushbutton", "script.py")
    sheet, view, _ = placed()
    was_marks = [dict(v) for v in SET[u"views"]]

    class Viewer(Element):
        category = "OST_Viewers"
        def __init__(self, view, target, tool, a, b):
            Element.__init__(self)
            self.view, self.target, self.tool, self.a, self.b = view, target, tool, a, b

    def refer(tool):
        def go(doc, parent, target, a, b):
            assert TX["open"] and parent != target and tool != WAYS.get("no mark")
            Viewer(parent, target, tool, a, b)
        return go

    def referred(doc, i):
        e = doc.GetElement(i)
        assert isinstance(e, Viewer), "not a valid reference view"
        return e.target
    DB.ViewSection = types.SimpleNamespace(CreateReferenceCallout=refer(u"callout"), CreateReferenceSection=refer(u"section"))
    DB.ReferenceableViewUtils = types.SimpleNamespace(GetReferencedViewId=referred)
    DB.SketchPlane = types.SimpleNamespace(Create=lambda d, p: TX["open"] and p)
    DB.Plane = types.SimpleNamespace(CreateByNormalAndOrigin=lambda n, o: (n, o))
    names["Autodesk.Revit.UI.Selection"]["ObjectSnapTypes"] = types.SimpleNamespace(Endpoints=1, Midpoints=2, Intersections=4, Nearest=8)
    sys.modules["Autodesk.Revit.UI.Selection"] = types.SimpleNamespace(**names["Autodesk.Revit.UI.Selection"])
    plan_ = View(u"Level 1", True)
    plan_.ViewType, plan_.ViewDirection, plan_.Scale = "FloorPlan", XYZ(0, 0, 1), 20
    spots_, asked = {u"the jamb": XYZ(1, 2, 0), u"the gap": XYZ(1, 9, 0), u"the floor": XYZ(5, 0, 0)}, []

    def click(snap, words):
        assert not TX["open"]
        asked.append(words)
        if WAYS.get("esc"):
            raise KeyboardInterrupt()
        return spots_[words[6:]]
    T.pyrevit.revit.uidoc = types.SimpleNamespace(Selection=types.SimpleNamespace(PickPoint=click))
    FILE = os.path.join(work, u"Downloads", u"Poche details sample.json")

    def marks(*specs):
        for v, x in zip(SET[u"views"], specs):
            v[u"marks"] = x
        P.write_json(FILE, SET)
    Doc.ActiveView = sheet
    assert u"Open a plan" in press(on("ok_b"), script=MARKS)[0].xaml
    Doc.ActiveView = plan_
    assert u"no marks yet" in press(on("ok_b"), script=MARKS)[0].xaml
    marks([dict([(u"in", u"plan"), (u"tool", u"callout"), (u"click", u"the jamb")]), dict([(u"in", u"elevation"), (u"tool", u"section"), (u"click", u"the floor"), (u"height", 1300)])],
          [dict([(u"in", u"plan"), (u"tool", u"callout"), (u"click", u"the gap")]), dict([(u"in", u"elevation"), (u"tool", u"section"), (u"click", u"the floor"), (u"height", 1000)])])
    import poche_details_marks as M
    found = M.homes(Doc(), SET)
    titles_ = [v[u"title"] for v in SET[u"views"][:2]]
    for v in SET[u"views"][:2]:                                                  # a view for each detail, as Place Details makes them
        if v[u"title"] not in found:
            h = ViewDrafting(u"%s - %s" % (SET[u"name"], v[u"title"]), True)
            kind = next(e for e in ALL if isinstance(e, FamilySymbol) and e.Family.Name == v[u"family"])
            TX["open"] = kind.IsActive = True
            Inst(XYZ(0, 0, 0), kind, h)
            TX["open"] = False
    found, size = M.homes(Doc(), SET), len(ALL)
    assert set(titles_) <= set(found)
    WAYS["esc"] = True
    assert u"Nothing was changed" in press(on("ok_b"), on("ok_b"), script=MARKS)[1].xaml and len(ALL) == size
    WAYS["esc"] = False
    del asked[:]
    shown = press(on("ok_b"), on("ok_b"), script=MARKS)
    mine = [e for e in ALL if isinstance(e, Viewer)]
    assert u"2 marks placed" in shown[1].xaml and len(mine) == 2 and asked == [u"Click the jamb", u"Click the gap"], shown[1].xaml
    for e, v, p in zip(mine, SET[u"views"], (XYZ(1, 2, 0), XYZ(1, 9, 0))):       # the wall runs up the page, so the box is turned
        wide, high = [max((v[u"box"][k + 1] - v[u"box"][k]) * 1.15, 300) / 304.8 for k in (0, 2)]
        assert e.target == found[v[u"title"]].Id and e.tool == u"callout"
        assert abs(e.b.X - e.a.X - high) < 1e-6 and abs(e.a.Y - e.b.Y - wide) < 1e-6 and abs((e.a.X + e.b.X) / 2 - p.X) < 1e-6
    size = len(ALL)
    assert u"Nothing to mark" in press(on("ok_b"), script=MARKS)[0].xaml and len(ALL) == size                # never twice
    front = View(u"Door elevation", True)
    front.ViewType, front.ViewDirection, front.Scale = "Section", XYZ(0, 0, 1), 20                       # made with the section tool
    Doc.ActiveView = front
    del asked[:]
    shown = press(on("ok_b"), on("ok_b"), script=MARKS)
    mine = [e for e in ALL if isinstance(e, Viewer) and e.view == front.Id]
    assert asked == [u"Click the floor"] and [round(e.a.Y * 304.8) for e in mine] == [1300, 1000] and all(e.a.Y == e.b.Y and e.a.X > 5 > e.b.X for e in mine)
    assert u"flip arrows" in shown[1].xaml
    # one that Revit refuses, and a detail without a view
    for e in mine:
        ALL.remove(e)
    WAYS["no mark"], size = u"section", len(ALL)
    assert u"Nothing was changed" in press(on("ok_b"), on("ok_b"), script=MARKS)[1].xaml and len(ALL) == size
    WAYS["no mark"] = None
    for e in [e for e in ALL if isinstance(e, Inst) and e.SuperComponent is None and e.Symbol.Family.Name == SET[u"views"][1][u"family"]]:
        ALL.remove(e)
    shown = press(on("ok_b"), on("ok_b"), script=MARKS)
    assert u"1 mark placed" in shown[1].xaml and u"Not found: a view with" in shown[0].xaml
    SET[u"views"][:] = was_marks
    P.write_json(FILE, SET)
    T.pyrevit.revit.uidoc = old_ui
    print("MARKS PASSED")
    # none placed by hand: it says so in one step, and nothing changes
    placed()
    ALL.remove(next(e for e in ALL if isinstance(e, Seed)))
    assert u"Place one keynote by hand first" in press(on("ok_b"), script=PLACE)[0].xaml and not made(Tag)
    # nothing it knows, no notes yet, and a view that Revit refuses half way
    sheet, view, _ = placed()
    Doc.ActiveView = made(ViewSheet)[1]
    assert u"No detail Poch" in press(on("ok_b"), script=PLACE)[0].xaml
    Doc.ActiveView, NOTES["now"] = view, []
    assert u"Check the notes first" in press(on("ok_b"), script=PLACE)[0].xaml
    NOTES["now"] = old
    keep, size = Transaction.Commit, len(ALL)
    Transaction.Commit = lambda self: "RolledBack"
    shown = press(on("make_b"), on("ok_b"), script=PLACE)
    Transaction.Commit = keep
    assert u"Nothing was changed" in shown[-1].xaml and len(ALL) == size
    print("DETAIL KEYNOTES PASSED")
finally:
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(home, ignore_errors=True)
print("DETAIL STARTER PASSED")
