# -*- coding: utf-8 -*-
"""Bring In Types, end to end between two fake projects, with every name made up. It borrows the fake Revit of
test_types.py, so that test runs first. Run: python tests/test_types_bring.py . IronPython 2.7 too, same command."""
from __future__ import print_function
import io, json, os, shutil, sys, tempfile, types
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_types as F
import poche_dialogs as D
import poche_types as T
import poche_types_library as L

F.BUTTON = os.path.join(F.ROOT, "Poche.tab", "Families.panel", "Wall and Ceiling.pulldown", "Bring In Types.pushbutton", "script.py")

# ---- the words ----
rated = lambda name, params=None, rating=u"": {"name": name, "params": params or {}, "fire_rating": rating}
assert T.no_listing(rated(u"X9zR1")) and T.no_listing(rated(u"X9zR0 smoke", {u"Note": u"60, ULC to come"}))
assert not T.no_listing(rated(u"X9zR1", {u"Note": u"ULC X123"})) and not T.no_listing(rated(u"X9zR1", None, u"60 ULC-X123"))
assert not T.no_listing(rated(u"X9z")) and not T.no_listing(rated(u"COLOR2")), "only the rated names"


# ---- what the fake Revit lacks ----
class List(list):
    def __class_getitem__(c, t): return c
    def Add(s, x): s.append(x)
class Lists(object):
    def __getitem__(s, t): return List
class Family(F.Thing): IsInPlace, IsEditable = False, True
class Copy(object):
    """what EditFamily opens"""
    def __init__(s, name): s.name = name
    def SaveAs(s, path):
        if TROUBLE[0] == "save": raise Exception("disk full")
        with io.open(path, "w") as f: f.write(u"" + s.name)
    def Close(s, keep): assert keep is False; OPEN.remove(s)
OPEN = []
class Options(object):
    def SetDuplicateTypeNamesHandler(s, h): s.handler = h
class Transaction(object):
    status = "Committed"
    def __init__(s, doc, name): s.doc, s.on, s.over = doc, False, False
    def Start(s): s.kept, s.on = dict(s.doc.all), True; s.doc.log.append("start")
    def RollBack(s): s.doc.all, s.over = s.kept, True; s.doc.log.append("undo")
    def Commit(s): s.over = True; s.doc.log.append("commit"); return s.status
    def HasStarted(s): return s.on
    def HasEnded(s): return s.over
TROUBLE = [None]
def copy(src, ids, dst, move, options):
    """as Revit: the type and its materials; a name that is here stays, and the handler is asked"""
    assert dst.log[-1] == "start", "outside a transaction"
    here = dict((type(e).__name__ + e._name, e) for e in dst.all.values())
    F.DOC = dst
    def bring_one(e):
        old = here.get(type(e).__name__ + e._name)
        if old is not None:
            assert options.handler.OnDuplicateTypeNamesFound(None) == "UseDestinationTypes"
            return old.Id
        kw = {}
        if getattr(e, "cs", None) is not None:
            kw["cs"] = F.Structure(*[(x.Function.w, bring_one(src.all[x.MaterialId.v]).v, x.Width / F.FT) for x in e.cs.rows])
            for r, x in zip(kw["cs"].rows, e.cs.rows): r.Width = x.Width
        new = type(e)(max(dst.all) + 1, e._name, e.Parameters, e.built, **kw)
        here[type(e).__name__ + e._name] = new
        return new.Id
    for i in ids: bring_one(src.all[i.v])
    if TROUBLE[0] == "family": Family(max(dst.all) + 1, u"Came along")
    if TROUBLE[0] == "error": raise Exception("Revit said no")
F.EID.InvalidElementId = F.NONE
F.Structure.HasStructuralDeck = False
F.DB.__dict__.update(
    IDuplicateTypeNamesHandler=object, DuplicateTypeAction=F.Names(), CopyPasteOptions=Options, Material=F.Material,
    ElementTransformUtils=F.Plain(CopyElements=copy), Transaction=Transaction, TransactionStatus=F.Names(),
    Transform=F.Plain(Identity=None), WallKind=F.Plain(Basic=F.WallType.Kind), WallSweepType=F.Names(), Family=Family)
# what making a type needs
class Layer(object):
    LayerCapFlag = True
    def __init__(s, width, function, material): s.Width, s.Function, s.MaterialId = width, function, material
class Made(F.Structure):
    OpeningWrapping = EndCap = None
    def __init__(s, rows): s.rows, s.shells = list(rows), {}
    CreateSimpleCompoundStructure = staticmethod(lambda rows: Made(rows))
    def SetNumberOfShellLayers(s, side, n): s.shells[side] = n
    def IsCoreLayer(s, i): return s.shells["Exterior"] <= i < len(s.rows) - s.shells["Interior"]
class Words(object):
    def __getattr__(s, n): return F.Word(n)
def writable(p):
    p.IsReadOnly = False
    return p
def set_value(p, v):
    if p.Definition.Name in (u"Refuses", u"Type Name") and not v: raise Exception("can't be empty")
    if p.Definition.Name != u"Sticks" or v: p.value, p.HasValue = v, True
F.Param.Set = set_value
def duplicate(t, name):
    F.DOC = HERE
    text = dict((n, writable(F.Param(w, None))) for n, w in (("FIRE_RATING", u"Fire Rating"), ("ALL_MODEL_TYPE_MARK", u"Type Mark"),
                ("ALL_MODEL_DESCRIPTION", u"Description"), ("ALL_MODEL_TYPE_COMMENTS", u"Type Comments")))
    own = [writable(F.Param(p.Definition.Name, p.value)) for p in t.Parameters]
    own.append(writable(F.Param(u"Type Name", name)))
    return type(t)(max(HERE.all) + 1, name, own + list(text.values()), text)
def set_structure(t, cs):
    if TROUBLE[0] == "make": raise Exception("Revit refused the layers")
    t.cs = cs
F.Layered.Duplicate, F.Layered.SetCompoundStructure = duplicate, set_structure
F.DB.__dict__.update(
    CompoundStructureLayer=Layer, CompoundStructure=Made, MaterialFunctionAssignment=Words(), ShellLayerType=F.Names(),
    OpeningWrappingCondition=Words(), EndCapCondition=Words(), WallFunction=Words())
names = ("System", "System.Collections", "System.Collections.Generic")
held = dict((n, sys.modules.get(n)) for n in names)
for n in names: sys.modules[n] = types.ModuleType(n)
sys.modules[names[2]].List = Lists()
import poche_types_bring, poche_types_make
for n in names:
    if held[n] is None: del sys.modules[n]
    else: sys.modules[n] = held[n]


def made(path, fill):
    F.DOC = d = F.Doc()
    d.IsReadOnly, d.IsLinked, d.log = False, False, []
    d.GetWorksharingCentralModelPath = lambda: path
    def edit(family):
        assert not d.log or d.log[-1] != "start", "a change is open"
        OPEN.append(Copy(family._name)); return OPEN[-1]
    d.EditFamily = edit
    fill()
    return d
PHASES = []
def later():
    """a second phase: one more wall type, the deck, and doors"""
    old, new, none = F.EID(1), F.EID(2), F.EID(3)
    F.DOC.Phases = [F.Thing(1, u"Before"), F.Thing(2, u"Now \u00e9"), F.Thing(3, u"Nothing in it")]
    F.WallType(26, u"X9a", cs=F.Structure((u"Structure", 11, 92)))
    F.Wall(41, cat="OST_Walls", type=26, CreatedPhaseId=new); F.Wall(42, cat="OST_Walls", type=22, CreatedPhaseId=new)
    F.FloorType(27, u"Not placed", cs=F.Structure((u"Structure", 11, 92)))
    F.Thing(43, cat="OST_Floors", type=25, CreatedPhaseId=new)
    there = F.DOC
    def door(i, family, kind, phase, subs=(), above=None):
        F.FamilyInstance(i, cat="OST_Doors", type=0, CreatedPhaseId=phase, SuperComponent=above, Symbol=F.Thing(1000 + i, kind, Family=family),
                         GetSubComponentIds=lambda: [F.EID(x) for x in subs])
    one, two, leaf, shared, odd = [Family(500 + i, n) for i, n in enumerate((u"Door 1/2", u"Door old", u"Leaf", u"Ours too", u"Odd"))]
    odd.IsInPlace = True
    door(60, one, u"T10", new, [62]); door(61, one, u"T2", new, [63]); door(62, leaf, u"Leaf", new, above=1); door(63, leaf, u"Leaf", new, above=1)
    door(64, two, u"T1", old); door(65, shared, u"T1", new); door(66, odd, u"T1", new)
    F.FamilyInstance(67, cat="OST_Doors", type=0, SuperComponent=None)      # no Symbol: can't be read
def theirs():
    F.Material(10, u"Board \u00e9"); F.Material(11, u"Stud"); F.Material(12, u"Only for the old one")
    two = lambda m=11: F.Structure((u"Finish1", 10, 15.9), (u"Structure", m, 92))
    F.WallType(20, u"X9zR1 \u00e9", [F.Param(u"Note", u"abc")], cs=two())
    F.WallType(21, u"Shared", cs=two()); F.WallType(22, u"Changed", cs=two(12))
    F.WallType(23, u"Two high", Kind=F.Word(u"Stacked"))
    sweep = two(); sweep.IsVerticallyCompound = True
    sweep.GetWallSweepsInfo = lambda k: [F.Plain(ProfileId=F.EID(5))] if k == "Sweep" else []
    F.WallType(24, u"With a sweep", cs=sweep)
    deck = two(); deck.HasStructuralDeck = True
    F.FloorType(25, u"Deck", cs=deck)
    F.CeilingType(30, u"C9", cs=two())
    F.Wall(40, cat="OST_Walls", type=20)
    if PHASES: later()
def ours():
    F.Material(50, u"Stud"); F.Material(51, u"Board \u00e9")
    two = lambda w=92: F.Structure((u"Finish1", 51, 15.9), (u"Structure", 50, w))
    F.WallType(60, u"Shared", cs=two()); F.WallType(61, u"Changed", cs=two(64))


ASKED = []
def pick(rows, title, **k):
    ASKED.append((title, rows)); return ANSWER.pop(0)(rows)
D.pick = pick
D.notice = lambda title, message, detail=None, **k: F.SAID.append((title, message, detail))
D.confirm = lambda title, message, **k: ASKED.append((title, message, k["detail"])) or ANSWER.pop(0)(None)
everything = lambda rows: [r[0] for r in rows]
every = lambda rows: rows[-1][0]
walls, yes, no = (lambda o: [u"Walls"]), (lambda _: True), (lambda _: None)


def press(answers, others=True, fill=ours, **change):
    global ANSWER, HERE
    ANSWER = list(answers)
    del ASKED[:]
    there, HERE = made(u"\\\\s\\There.rvt", theirs), made(u"\\\\s\\Here.rvt", fill)
    HERE.__dict__.update(change)
    HERE.Application = F.Plain(VersionNumber="2025", Documents=[HERE, F.Plain(IsFamilyDocument=True, PathName=u"f", IsWorkshared=False,
                               IsModelInCloud=False)] + ([there] if others else []))
    HERE.before = dict(HERE.all)
    done = F.press(HERE)
    assert not ANSWER, "a question was not asked"
    return done


F.work = os.environ["POCHE_EXCHANGE"] = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["USERPROFILE"] = F.work            # so its Downloads folder is empty
try:
    same = lambda: HERE.all == HERE.before
    assert not press([], others=False) and u"Nothing to bring from" in F.SAID[0][0] and same()
    assert not press([], IsReadOnly=True) and F.SAID and same()
    assert not press([no]) and not press([walls, no]) and same() and HERE.log == []
    assert not press([walls, everything, no]) and same() and HERE.log == [], "no to the preview changes nothing"
    assert ASKED[0][1] == [(g, None, g, u"1 new here") for g in (u"Walls", u"Ceilings")]
    assert [r[2] for r in ASKED[1][1]] == [u"X9zR1 \u00e9"] and u"1 placed \u00b7 no ULC number" in ASKED[1][1][0][3]

    assert press([walls, everything, yes]) and HERE.log == ["start", "commit"], HERE.log
    added = sorted(e._name for k, e in HERE.all.items() if k not in HERE.before)
    assert added == [u"X9zR1 \u00e9"], added
    assert all(HERE.all[k] is e for k, e in HERE.before.items()), "what was here is untouched"
    page = F.PAGES[0]
    assert u"same as the other project" in page and u"no ULC number on the type" in page
    assert u"Changed: already here, with different layers" in page and u"With a sweep: has a sweep" in page
    assert u"Deck: has a deck" in page and u"Two high: curtain or stacked" in page
    files = os.listdir(os.path.join(F.work, "types"))
    with io.open(os.path.join(F.work, "types", files[0]), encoding="utf-8") as f:
        got = json.loads(f.read())
    assert len(files) == 1 and got["types"] == [{"name": u"X9zR1 \u00e9", "wrong": []}] and got["from"] == u"There"

    for TROUBLE[0], words in (("family", u"A family came along"), ("error", u"Revit said no")):
        assert not press([walls, everything, yes]) and HERE.log == ["start", "undo"] and same(), HERE.log
        assert u"Nothing was changed" in F.SAID[0][0] and words in F.SAID[0][2]
    TROUBLE[0] = None

    # ---- one phase, with its doors ----
    PHASES.append(1)
    def with_door():
        ours(); Family(70, u"Ours too")
    phase_press = lambda answers: press(answers, fill=with_door)
    now = lambda rows: rows[0][0]
    assert not phase_press([now, no]) and same()
    assert [(r[2], r[3]) for r in ASKED[0][1]] == [
        (u"Now \u00e9", u"2 wall types \u00b7 0 ceiling types \u00b7 3 door families"),
        (u"Before", u"1 wall type \u00b7 0 ceiling types \u00b7 1 door family"), (u"Any phase", u"also what is not placed")], ASKED[0][1]
    assert ASKED[1][1] == [(u"Walls", None, u"Walls", u"1 new here"), (u"Doors", None, u"Doors", u"2 new here")]
    assert phase_press([now, everything, everything, everything, yes]) and HERE.log == ["start", "commit"] and not OPEN, F.SAID
    assert [r[2:] for r in ASKED[2][1]] == [(u"X9a", u"92 mm \u00b7 1 layer \u00b7 1 placed")]
    assert [r[2:] for r in ASKED[3][1]] == [(u"Door 1/2", u"2 placed \u00b7 T2, T10"), (u"Leaf", u"a part inside 2 doors")]
    assert ASKED[4][0] == u"Bring in 1 type, and save 2 door families?" and u"Door families to save:" in ASKED[4][2]
    assert sorted(e._name for k, e in HERE.all.items() if k not in HERE.before) == [u"X9a"], "no family goes in"
    base = os.path.join(F.work, "families", "from projects")
    where = os.listdir(base)
    assert len(where) == 1 and where[0].startswith(u"There, Now \u00e9 ") and sorted(os.listdir(os.path.join(base, where[0]))) == [u"Door 1_2.rfa", u"Leaf.rfa"]
    page = F.PAGES[0]
    assert where[0] in page and u"Insert &gt; Load Family" in page and u"saved, now load it" in page
    assert u"Ours too: a family with this name is already here." in page and u"Odd: made in place" in page
    assert u"Deck: has a deck" in page and u"With a sweep" not in page and u"Changed: already here" in page
    assert u"1 placed door could not be read" in page

    shutil.rmtree(base)
    assert phase_press([now, lambda rows: [u"Doors"], lambda rows: [rows[0][0]], yes]) and HERE.log == [] and same(), "only doors: no change at all"
    assert ASKED[-1][0] == u"Save 1 door family?" and u"One undo" not in F.PAGES[0]
    TROUBLE[0] = "save"
    assert phase_press([now, everything, everything, everything, yes]) and HERE.log == ["start", "commit"] and not OPEN
    assert u"disk full" in F.PAGES[0] and u"Load Family" not in F.PAGES[0], "the types stay when a door can't be saved"
    TROUBLE[0] = None
    assert phase_press([every, everything, everything, everything, everything, everything, yes]), "any phase"
    assert [r[0] for r in ASKED[1][1]] == [u"Walls", u"Ceilings", u"Floors", u"Doors"] and u"Door old" in [r[2] for r in ASKED[5][1]]
    del PHASES[:]

    # ---- from a list ----
    sheet = lambda **k: dict({"set": u"Rated", "group": u"Walls", "name": u"X9zR2", "function": u"Interior", "fire_rating": u"120",
                              "description": u"two and one", "comments": u"ULC X123", "layers": [
        {"function": u"Finish2", "material": u"Board  \u00c9", "mm": 16, "core": False},
        {"function": u"Structure", "material": u"Odd stud", "mm": 92, "core": True},
        {"function": u"Finish2", "material": u"Board  \u00c9", "mm": 16, "core": False}]}, **k)
    data = {"format": L.FORMAT, "version": 3, "name": u"The list", "held": [{"name": u"Z1", "why": u"no size given"}],
            "materials": {u"Board  \u00c9": {}, u"Odd stud": {"near": [[u"stud"]]}},
            "types": [sheet(), sheet(name=u"Shared"), sheet(name=u"M-1"), sheet(name=u"X9qR0", comments=u"", check=u"ask first"),
                      sheet(set=u"Tops", group=u"Ceilings", name=u"C8", fire_rating=u"")]}
    assert L.faults(data) == [] and L.faults({}) == [u"The list has no types."]
    bad = lambda **k: L.faults(dict(data, types=[sheet(**k)]))
    assert bad(name=u"a:b") and bad(group=u"Roofs") and bad(function=None) and bad(layers=[]) and L.faults(dict(data, materials={}))
    assert bad(layers=[{"function": u"Structure", "material": None, "mm": 0, "core": True}])
    assert L.faults(dict(data, types=[sheet(), sheet()])) == [u"X9zR2: it is in the list twice."]
    os.mkdir(os.path.join(F.work, "Downloads"))
    def save(version, d):
        with io.open(os.path.join(F.work, "Downloads", "list %s.json" % version), "w", encoding="utf-8") as f:
            f.write(u"" + json.dumps(dict(d, version=version), ensure_ascii=False))
    save(2, dict(data, types=[])); save(3, data)
    first = lambda rows: rows[0][0]

    STUBBORN = []
    def with_more():
        ours()
        F.WallType(66, u"Our own name", built={"ALL_MODEL_TYPE_MARK": F.Param(u"", u"M-1")}, cs=F.Structure((u"Structure", 50, 92)))
        old = F.Param(u"Note", u"left over"); old.IsReadOnly = False
        F.WallType(59, u"A start", [old] + STUBBORN, cs=F.Structure((u"Structure", 50, 92)))
        F.CeilingType(67, u"Any ceiling", cs=F.Structure((u"Structure", 50, 92)))
    list_press = lambda answers: press(answers, others=False, fill=with_more)

    assert not list_press([no]) and HERE.log == []
    assert [(r[0], r[3]) for r in ASKED[0][1]] == [(u"Rated", u"2 new here"), (u"Tops", u"1 new here")]
    assert not list_press([first, everything, no]) and HERE.log == [], "closing the material question changes nothing"
    assert ASKED[2][0] == u"What stands in for Odd stud?" and [r[0] for r in ASKED[2][1]][:2] == [u"Stud", u"(leave it without a material)"]
    assert u"to check \u00b7 no ULC number" in ASKED[1][1][1][3] and u"no ULC" not in ASKED[1][1][0][3]

    assert list_press([first, everything, first, yes]) and HERE.log == ["start", "commit"], (F.SAID, HERE.log)
    made_now = dict((e._name, e) for k, e in HERE.all.items() if k not in HERE.before)
    assert sorted(made_now) == [u"X9qR0", u"X9zR2"]
    e = made_now[u"X9zR2"]
    assert [(x.Function.w, x.MaterialId.v, round(x.Width / F.FT, 1)) for x in e.cs.rows] == [
        (u"Finish2", 51, 16.0), (u"Structure", 50, 92.0), (u"Finish2", 51, 16.0)] and e.cs.shells == {"Exterior": 1, "Interior": 1}
    assert e.built["FIRE_RATING"].value == u"120" and e.built["ALL_MODEL_TYPE_COMMENTS"].value == u"ULC X123"
    assert not [p for p in e.Parameters if p.value == u"left over"] and HERE.all[59].Parameters[0].value == u"left over"
    page = F.PAGES[0]
    assert page.count(u"as in the list") == 2, page
    assert u"M-1: already here, as Our own name" in page and u"Shared: already here." in page and u"Z1: no size given" in page
    assert u"X9qR0: ask first" in page and u"X9qR0: rated by its name, but no ULC number" in page and u"X9zR2: rated" not in page

    assert list_press([first, lambda rows: [rows[0][0]], lambda rows: rows[1][0], yes])
    assert u"No material on the layers that asked for: Odd stud" in F.PAGES[0]
    assert list_press([lambda rows: rows[1][0], everything, first, yes]) and u"as in the list" in F.PAGES[0]

    assert any(u"start as they are in Any ceiling." in a[2] for a in ASKED if len(a) == 3), "the preview names the start"
    STUBBORN[:] = [writable(F.Param(n, u"old")) for n in (u"Refuses", u"Sticks")] + [writable(F.Param(u"Workset", u"W"))]
    assert list_press([first, everything, first, yes]) and HERE.log == ["start", "commit"], F.SAID
    assert F.PAGES[0].count(u"Revit kept this from A start: Refuses, Sticks") == 2 and u"as in the list" not in F.PAGES[0]
    del STUBBORN[:]
    write = poche_types_make._write
    poche_types_make._write = lambda new, b, v: write(new, b, v + u"?" if v and b == "ALL_MODEL_TYPE_COMMENTS" else v)
    assert list_press([first, everything, first, yes])
    assert u"Type Comments says \u201cULC X123?\u201d, not \u201cULC X123\u201d" in F.PAGES[0]
    poche_types_make._write = write
    check, T.checked = T.checked, None
    assert list_press([first, everything, first, yes]) and HERE.log == ["start", "commit"] and not F.PAGES, "no exit after a commit"
    assert u"The types are in, but not checked" == F.SAID[0][0] and u"2 types came in" in F.SAID[0][1] and u"X9zR2" in F.SAID[0][2]
    T.checked = check
    TROUBLE[0] = "make"
    assert not list_press([first, everything, first, yes]) and HERE.log == ["start", "undo"] and same()
    assert F.SAID[0][2] == u"X9zR2: Revit refused the layers"
    save(4, dict(data, types=[]))
    assert not list_press([]) and u"mistakes" in F.SAID[0][0] and HERE.log == []
finally:
    shutil.rmtree(F.work)
print("BRING IN TYPES PASSED")
