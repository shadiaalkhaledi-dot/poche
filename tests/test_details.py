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
        u"notes": [{u"note": u"hss", u"at": [-150, 100], u"side": u"L"}, {u"note": u"stone", u"at": [-10, 100], u"side": u"R"},
                   {u"note": u"clip", u"at": [-60, 20], u"side": u"R"}, {u"note": u"seal", u"at": [-100, 190], u"side": u"TL"}],
        u"sketch": [{u"d": u"F0 M0,0 40,0 40,60 0,60 Z", u"w": 0.25, u"fill": u"#F0F0F0"}, {u"d": u"M0,0 40,60", u"w": 0.1, u"dash": True}]}
PLAN = {u"title": u"Jamb, plan", u"family": u"DET_08_Sample_Jamb", u"type": u"Standard", u"scale": 2, u"box": [0, 300, 0, 100],
        u"notes": [{u"note": u"stone", u"at": [100, 10], u"side": u"BR"}, {u"note": u"hss", u"at": [200, 90], u"side": u"TR"}], u"sketch": []}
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
                 (changed(notes=[{u"note": u"hss", u"at": [-150, 100], u"side": u"R"}, {u"note": u"clip", u"at": [-60, 20], u"side": u"TR"}]), u"cross")):
    assert any(say in f for f in P.faults(bad)), (say, P.faults(bad))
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
    (u"hss", P.FOUND, u"05020"), (u"stone", P.FOUND, u"04007"), (u"clip", P.CLOSE, None), (u"seal", P.MISSING, None)]
assert m[u"clip"].near[0] == (u"05031", u"STONE ANCHOR CLIP, GALVANIZED")
memory = P.Memory(os.path.join(home, "sub", "answers.json"))
memory.keep(u"model", u"STONE ANCHOR CLIP", u"05031", u"STONE ANCHOR CLIP, GALVANIZED")
memory.keep(u"other", u"STONE ANCHOR CLIP", u"", None)
memory = P.Memory(memory.path)
assert P.match(SET, [u"clip"], table, memory.of(u"model"))[u"clip"].code == u"05031"
assert P.match(SET, [u"clip"], table, memory.of(u"other"))[u"clip"].state == P.MISSING
moved = [(c, u"BENT PLATE" if c == u"05031" else t) for c, t in table]     # the code now says something else
assert P.match(SET, [u"clip"], moved, memory.of(u"model"))[u"clip"].code is None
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
print("SHEET PASSED")

if len(sys.argv) > 1:
    with io.open(sys.argv[1], encoding="utf-8") as f:
        real = json.load(f)
    assert P.faults(real) == [], P.faults(real)
    print("%s PASSED: %d details, %d notes" % (real[u"name"], len(real[u"views"]), len(P.keys_of(real[u"views"]))))
    SET = real
if sys.version_info[0] == 2:                                                # IronPython: no stand-in windows there
    sys.exit(0)

# ---- a stand-in Revit ------------------------------------------------------------------------------
import test_dialogs as T              # noqa: E402   (runs its own tests first)
import poche_dialogs as D             # noqa: E402

TX = {"open": False, "undo": None}
ALL, WAYS = [], {"own": True, "point": True}


class EID(object):
    def __init__(self, v): self.v = v
    def ToString(self): return str(self.v)
    def __eq__(self, o): return isinstance(o, EID) and o.v == self.v
    def __ne__(self, o): return not self == o
    def __hash__(self): return hash(self.v)


NONE = EID(-1)


class XYZ(object):
    def __init__(self, x, y, z): self.X, self.Y, self.Z = x, y, z


class Param(object):
    def __init__(self, value=u"", locked=False, then=None): self.value, self.IsReadOnly, self.then = value, locked, then
    def AsString(self): return self.value
    def Set(self, v):
        assert TX["open"] and not self.IsReadOnly
        self.value = v
        if self.then:
            self.then(v)


class Element(object):
    category = None
    def __init__(self, name=u"", quiet=False):
        assert quiet or TX["open"], "made outside a transaction"
        self.Id, self.Name, self.params = EID(100 + len(ALL)), name, {}
        ALL.append(self)
    def get_Parameter(self, k): return self.params.get(k)


class Family(Element): pass


class FamilySymbol(Element):
    def __init__(self, family, name, category, quiet=True):
        Element.__init__(self, name, quiet)
        self.Family, self.category, self.IsActive = family, category, False
        self.params["KEYNOTE_PARAM"] = Param()
    def Activate(self): assert TX["open"]; self.IsActive = True
    def Duplicate(self, name): return FamilySymbol(self.Family, name, self.category, False)


class View(Element):
    IsTemplate = False


class ViewSheet(View):
    IsPlaceholder = False
    def __init__(self, number, name):
        View.__init__(self, name, True)
        self.SheetNumber = number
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
    def SetCategoryOverrides(self, c, o): self.look = (c.v, o.colour)


class Inst(Element):
    category = "OST_DetailComponents"
    def __init__(self, at, symbol, view):
        assert symbol.IsActive
        Element.__init__(self)
        self.at, self.symbol, self.view = at, symbol, view


class Tag(Element):
    category = "OST_KeynoteTags"
    LeaderEndCondition = "Attached"
    @staticmethod
    def Create(doc, kind, view, ref, leader, way, at):
        t = Tag()
        t.kind, t.view, t.ref, t.elbow, t.end = kind, view, ref, None, None
        symbol = ref.of.symbol
        if WAYS["own"] == "type":                                              # the code goes to the family's type
            t.params["KEY_VALUE"] = symbol.params["KEYNOTE_PARAM"]
        elif symbol.Family.Name == u"DET_01_Keynote Point":
            t.params["KEY_VALUE"] = Param(symbol.params["KEYNOTE_PARAM"].value if WAYS["point"] else u"?")
        else:
            t.params["KEY_VALUE"] = Param(u"", locked=not WAYS["own"])
        return t
    def GetTypeId(self): return self.kind
    def CanLeaderEndConditionBeAssigned(self, c): return True
    def SetLeaderEnd(self, ref, p): assert self.LeaderEndCondition == "Free"; self.end = p
    def SetLeaderElbow(self, ref, p): self.elbow = p


class Ref(object):
    def __init__(self, of): self.of = of


class Outline(object):
    def __init__(self, x, y, w, h): self.MinimumPoint, self.MaximumPoint = XYZ(x - w / 2, y - h / 2, 0), XYZ(x + w / 2, y + h / 2, 0)


class Viewport(Element):
    @staticmethod
    def CanAddViewToSheet(doc, s, v): return True
    @staticmethod
    def Create(doc, s, v, at):
        p = Viewport()
        p.sheet, p.view, p.at = s, v, at
        return p
    def SetBoxCenter(self, at): self.at = at
    def GetBoxOutline(self): return Outline(self.at.X, self.at.Y, .3, .3)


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
    def get_BoundingBox(self, view): return types.SimpleNamespace(Min=XYZ(self.at.X, self.at.Y - .2, 0), Max=XYZ(self.at.X + .2, self.at.Y, 0))


class TitleBlock(Element):
    category = "OST_TitleBlocks"
    def get_BoundingBox(self, view): return types.SimpleNamespace(Min=XYZ(-.1, -.1, 0), Max=XYZ(-.1 + 914 / 304.8, -.1 + 610 / 304.8, 0))


class FamilyType(Element):
    ViewFamily = "Drafting"


class Collector(object):
    def __init__(self, doc, view=None): self.items, self.view = list(ALL), view
    def __iter__(self): return iter(self.items)
    def OfClass(self, c): self.items = [e for e in self.items if isinstance(e, c)]; return self._here()
    def OfCategory(self, c): self.items = [e for e in self.items if e.category == c]; return self._here()
    def WhereElementIsNotElementType(self): self.items = [e for e in self.items if not isinstance(e, FamilySymbol)]; return self
    def _here(self):
        if self.view is not None:
            self.items = [e for e in self.items if getattr(e, "sheet", None) == self.view]
        return self


class Transaction(object):
    def __init__(self, doc, name): self.name, self.on = name, False
    def Start(self): assert not TX["open"]; TX["open"] = self.on = True; TX["undo"] = (len(ALL), [(e, dict((k, p.value) for k, p in e.params.items())) for e in ALL])
    def Commit(self): TX["open"] = self.on = False; TX["done"] = TX.get("done", 0) + 1; return "Committed"
    def HasStarted(self): return True
    def HasEnded(self): return not self.on
    def RollBack(self):
        n, was = TX["undo"]
        del ALL[n:]
        for e, values in was:
            for k, v in values.items():
                e.params[k].value = v
        TX["open"] = self.on = False


class Look(object):
    def SetProjectionLineColor(self, c): self.colour = c


class Doc(object):
    IsFamilyDocument, IsModelInCloud, IsWorkshared, PathName, Title = False, False, False, u"C:\\Sample\\Sample: A.rvt", u"Sample: A"
    Create = types.SimpleNamespace(NewFamilyInstance=lambda at, symbol, view: Inst(at, symbol, view))
    def GetElement(self, i): return next((e for e in ALL if e.Id == i), None)
    def Regenerate(self): assert TX["open"]
    def GetDefaultFamilyTypeId(self, c): return NONE


class Names(object):
    def __getattr__(self, k): return k


class ElementId(EID):
    InvalidElementId = NONE


entry = lambda k: types.SimpleNamespace(Key=k[0], KeynoteText=k[1], ParentKey=k[2])
NOTES = {"now": KEYS}
DB = types.SimpleNamespace(
    XYZ=XYZ, ElementId=ElementId, FilteredElementCollector=Collector, FamilySymbol=FamilySymbol, View=View, ViewSheet=ViewSheet, ViewDrafting=ViewDrafting,
    ViewSchedule=ViewSchedule, Viewport=Viewport, ScheduleSheetInstance=SheetSchedule, ViewFamilyType=FamilyType, IndependentTag=Tag, Reference=Ref,
    Transaction=Transaction, OverrideGraphicSettings=Look, Color=lambda *c: c, BuiltInCategory=Names(), BuiltInParameter=Names(),
    ViewFamily=Names(), ViewDetailLevel=Names(), TagOrientation=Names(), LeaderEndCondition=Names(), TransactionStatus=Names(),
    KeynoteTable=types.SimpleNamespace(GetKeynoteTable=lambda d: types.SimpleNamespace(GetKeyBasedTreeEntries=lambda: [entry(k) for k in NOTES["now"]])))
T.pyrevit.DB, T.pyrevit.revit = DB, types.SimpleNamespace(doc=Doc())
import poche_details_revit as R       # noqa: E402
import poche_details_window as W      # noqa: E402

SCRIPT_FILE = os.path.join(HERE, "..", "Poche.tab", "Sheets.panel", "Detail Starter.pushbutton", "script.py")
FIRST = SET[u"views"][0]


def model(families=None, point=False, tag=True):
    del ALL[:]
    TX.update(open=False, done=0)
    FamilyType(quiet=True)
    for f, t in families if families is not None else [(v[u"family"], v[u"type"]) for v in SET[u"views"]]:
        FamilySymbol(Family(f, True), t, "OST_DetailComponents")
    if point:
        FamilySymbol(Family(R.POINT_FAMILY, True), u"Standard", "OST_DetailComponents")
    if tag:
        FamilySymbol(Family(u"Keynote Tag", True), u"Number", "OST_KeynoteTags")
    sheet = ViewSheet(u"A-801", u"Door details")
    TitleBlock(quiet=True).sheet = sheet.Id
    ViewSheet(u"A-802", u"Partitions")
    return sheet


def press(*steps):
    """runs the button; each step answers one window. Returns the windows it showed."""
    del T.SCRIPT[:], T.SHOWN[:]
    T.SCRIPT.extend(steps)
    with io.open(SCRIPT_FILE, encoding="utf-8") as f:
        code = f.read()
    exec(compile(code, SCRIPT_FILE, "exec"), {"__file__": SCRIPT_FILE, "__name__": "__main__"})
    assert not T.SCRIPT and not TX["open"], "windows not shown: %d" % len(T.SCRIPT)
    return list(T.SHOWN)


def show(number):
    def step(w):
        w.search_tb.Text = number
        w.sheets_lb.SelectedItem = [i for i in w.sheets_lb.Items if i.Visibility == T.Vis.Visible][0]
        assert w.go_b.IsEnabled
        T.click(w.go_b)
    return step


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

    # everything loaded, codes on the keynotes themselves
    allnotes = [(u"C%02d" % i, n[u"text"], u"") for i, (_, n) in enumerate(sorted(SET[u"notes"].items()))]
    codes = dict((P.plain(t), c) for c, t, _ in allnotes)
    NOTES["now"] = allnotes
    sheet = model()
    shown = press(show(u"a-801"), on("make_b"), on("ok_b"))
    assert u"The details are on A-801" in shown[-1].xaml, shown[-1].xaml[-1500:]
    n = len(SET[u"views"])
    assert len(made(ViewDrafting)) == len(made(Viewport)) == len(made(Inst)) == n and TX["done"] == 1      # one undo step
    tags = made(Tag)
    want = [(v, x) for v in SET[u"views"] for x in v[u"notes"]]
    assert len(tags) == len(want)
    for t, (v, x) in zip(tags, want):
        a, c, b, m = P.leader(v, x)
        assert t.params["KEY_VALUE"].value == codes[P.plain(SET[u"notes"][x[u"note"]][u"text"])]
        assert (round(t.end.X * 304.8, 6), round(t.end.Y * 304.8, 6)) == tuple(a) and t.elbow.Y == (c or b)[1] / 304.8
        assert t.TagHeadPosition.X == m[0] / 304.8
    for d, v in zip(made(ViewDrafting), SET[u"views"]):
        assert (d.Scale, d.DetailLevel, d.Name) == (v[u"scale"], "Fine", u"%s - %s" % (SET[u"name"], v[u"title"]))
        assert d.params["VIEW_DESCRIPTION"].value == v[u"title"].upper() and d.look == ("OST_KeynoteTags", R.GREY)
    assert len(made(SheetSchedule)) == 1 and made(ViewSchedule)[0].Definition.IsFilteredBySheet
    for vp in made(Viewport):                                                  # inside the frame, whose corner isn't at zero
        assert -.1 < vp.at.X < 2.9 and -.1 < vp.at.Y < 1.9
    # again: the views are there, so nothing can be made
    shown = press(lambda w: (T.click(w.go_b) if w.go_b.IsEnabled else None, T.press(w, T.Key.Escape)))
    assert shown[0].xaml.count(u"Already in this model") == n and not shown[0].go_b.IsEnabled and TX["done"] == 1
    print("MADE ON THE SHEET PASSED")

    # the code would go to the family: noticed, taken back, and the keynote point is used
    WAYS["own"] = "type"
    model(point=True)
    before = len(ALL)
    WAYS["own"] = False
    shown = press(show(u"A-801"), on("make_b"), on("ok_b"))
    assert u"with the keynote point" in shown[-1].xaml and len(made(Tag)) == len(want)
    points = [e for e in made(Inst) if e.symbol.Family.Name == R.POINT_FAMILY]
    assert len(points) == len(want) and all(e.symbol.Name == e.symbol.params["KEYNOTE_PARAM"].value for e in points)
    WAYS["own"] = "type"
    symbol = model()
    detail = R.loaded(None)[(FIRST[u"family"], FIRST[u"type"])]
    size = len(ALL)
    way, said = R.way_of_notes(Doc(), detail, R.tag_type(Doc()), [u"A1", u"B2"])
    assert way is None and len(ALL) == size and detail.params["KEYNOTE_PARAM"].value == u"" and len(said) == 2, said
    way, said = R.way_of_notes(Doc(), detail, R.tag_type(Doc()), [u"A1"])      # one code alone would look right
    assert way is None and u"family" in said[0] and len(ALL) == size
    # neither way: the rest is made, and the preview says which family to load
    WAYS["own"] = False
    model()
    shown = press(show(u"A-801"), on("make_b"), on("ok_b"))
    assert R.POINT_FAMILY in shown[1].xaml and len(made(Viewport)) == n and not made(Tag) and not made(ViewSchedule)
    model(tag=False)
    assert u"no keynote tag" in press(show(u"A-801"), T.press_escape if hasattr(T, "press_escape") else (lambda w: T.press(w, T.Key.Escape)),
                                      lambda w: T.press(w, T.Key.Escape))[1].xaml
    assert not made(ViewDrafting) and TX["done"] == 0                           # Back and Esc make nothing
    WAYS["own"] = True
    print("WAYS OF WRITING A KEYNOTE PASSED")

    # Revit refuses half way: nothing stays
    model()
    size, keep = len(ALL), Viewport.Create
    calls = []

    def refuse(*a):
        calls.append(1)
        if len(calls) == 2:
            raise Exception(u"sheet is borrowed")
        return keep(*a)
    Viewport.Create = staticmethod(refuse)
    shown = press(show(u"A-801"), on("make_b"), on("ok_b"), lambda w: T.press(w, T.Key.Escape))
    Viewport.Create = staticmethod(keep)
    assert u"Nothing was changed" in shown[2].xaml and u"sheet is borrowed" in shown[2].xaml and len(ALL) == size and TX["done"] == 0
    print("ALL OR NOTHING PASSED")

    # a family that isn't loaded, or without its type
    model([(FIRST[u"family"], u"Other")])
    x = press(lambda w: T.press(w, T.Key.Escape))[0]
    assert u"Load it again with its type %s" % FIRST[u"type"] in x.xaml and u"Load this family: %s" % SET[u"views"][1][u"family"] in x.xaml
    assert not any(i.IsEnabled or i.IsSelected for i in x.views_lb.Items) and not x.go_b.IsEnabled

    # one close note, the others missing
    words = SET[u"notes"][FIRST[u"notes"][0][u"note"]][u"text"]
    NOTES["now"] = [(u"X1", words + u", TYPICAL", u"")]
    model()
    shown = press(on("settle_b"), on("opt_0"), lambda w: T.press(w, T.Key.Escape))
    assert u"The detail says: " + D.esc(words) in shown[1].xaml and u'1 note found' in shown[2].xaml
    shown = press(on("send_b"), on("ok_b"), lambda w: T.press(w, T.Key.Escape))
    with io.open(os.path.join(work, u"keynotes", u"Poche wanted notes Sample A.json"), encoding="utf-8") as f:
        sent = json.load(f)
    assert sent[u"format"] == u"poche-keynotes" and sent[u"model"] == u"c:/sample/sample: a.rvt" and words not in [x[u"text"] for x in sent[u"notes"]]
    assert len(sent[u"notes"]) == len(P.keys_of(SET[u"views"])) - 1 and TX["done"] == 0
    shown = press(show(u"A-801"), on("make_b"), on("ok_b"))
    assert set(t.params["KEY_VALUE"].value for t in made(Tag)) == {u"X1"}
    print("BUTTON PASSED")
finally:
    shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(home, ignore_errors=True)
print("DETAIL STARTER PASSED")
