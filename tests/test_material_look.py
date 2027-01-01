# -*- coding: utf-8 -*-
"""Material Look, end to end on two fake models that refuse what Revit refuses. Every name here is invented.
Run: python tests/test_material_look.py . It runs in IronPython 2.7 too, with the same command."""
from __future__ import print_function
import io, os, shutil, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))


class Plain(object):
    def __init__(s, **k): s.__dict__.update(k)
class EID(object):
    def __init__(s, v): s.v = v
    def ToString(s): return str(s.v)
    def __eq__(s, o): return isinstance(o, EID) and o.v == s.v
    def __ne__(s, o): return not s == o
    def __hash__(s): return hash(s.v)
NONE = EID.InvalidElementId = EID(-1)
class Color(object):
    def __init__(s, r=None, g=None, b=None): s.c, s.IsValid = (r, g, b), r is not None
    def channel(i):
        def read(s):
            if not s.IsValid: raise Exception("invalid colour")
            return s.c[i]
        return property(read)
    Red, Green, Blue = channel(0), channel(1), channel(2)
class Kind(object):
    def __init__(s, n): s.n = n
    def ToString(s): return s.n
MODEL, DRAFT, VIEW = Kind("Model"), Kind("Drafting"), Kind("ToView")
def grid(angle, offset, shift=0.0, dashes=(), u=0.0, v=0.0):
    return Plain(Angle=angle, Origin=Plain(U=u, V=v), Offset=offset, Shift=shift, GetSegments=lambda: list(dashes))
class Fill(object):
    def __init__(s, name, target=None, grids=(), solid=False):
        if isinstance(name, Fill): name, target, grids, solid = name.Name, name.Target, name.grids, name.IsSolidFill
        s.Name, s.Target, s.grids, s.IsSolidFill, s.HostOrientation = name, target, grids, solid, VIEW
    def GetFillGrids(s): return s.grids
class Thing(object):
    def __init__(s, doc, i, name): s.doc, s.Id, s.Name = doc, EID(i), name; doc.all[i] = s
    def GetTypeId(s): return s.type
class FillElement(Thing):
    def GetFillPattern(s): return Fill(s.fill)
    @staticmethod
    def Create(doc, fill):
        assert TX["open"] and not fill.IsSolidFill
        assert (fill.Name, fill.Target) not in [(e.Name, e.fill.Target) for e in doc.of(FillElement)], "The name already exists"
        e = FillElement(doc, max(doc.all) + 1, fill.Name); e.fill = fill
        return e
class Keynote(object):
    IsReadOnly = False
    def __init__(s, m): s.m = m
    def AsString(s): return s.m.code
    def Set(s, v): assert TX["open"]; s.m.code = v
class Material(Thing):
    LOOK = ["Color", "Transparency", "UseRenderAppearanceForShading"] + [a + b + "Pattern" + c for a in ("Surface", "Cut")
            for b in ("Foreground", "Background") for c in ("Id", "Color")]
    def __init__(s, doc, i, name, code=None, **look):
        for n in s.LOOK: s.__dict__[n] = NONE if n.endswith("Id") else 0 if n == "Transparency" else False if n[0] == "U" else Color(0, 0, 0)
        s.__dict__.update(look); s.__dict__["code"] = code
        Thing.__init__(s, doc, i, name)
    def __setattr__(s, n, v):
        if n in s.LOOK:
            assert TX["open"] and s.doc is HOST, "only the open model changes, in a transaction"
            assert n not in TX.get("refuse", ()), "refused"
            if n.endswith("Id") and v == NONE and TX.get("no clearing"): raise Exception("must be a valid FillPatternElement")
            if n.endswith("Id") and v != NONE:
                assert isinstance(HOST.all[v.v], FillElement)
                assert n.startswith("SurfaceF") or HOST.all[v.v].fill.Target is DRAFT, "must be a drafting pattern"
            if n == "Color": assert not s.UseRenderAppearanceForShading
        s.__dict__[n] = v
    def get_Parameter(s, b): return Keynote(s)
class Canceled(Exception): pass
for n in ("Autodesk", "Autodesk.Revit", "Autodesk.Revit.Exceptions", "Autodesk.Revit.UI", "Autodesk.Revit.UI.Selection"): sys.modules[n] = types.ModuleType(n)
sys.modules["Autodesk.Revit.Exceptions"].OperationCanceledException = Canceled
sys.modules["Autodesk.Revit.UI.Selection"].ObjectType = Plain(LinkedElement="linked")
class Link(Thing):
    def GetLinkDocument(s): return s.there
class WallType(Thing):
    def GetCompoundStructure(s): return Plain(GetLayers=lambda: [Plain(MaterialId=EID(1))]) if s.layered else None
class Wall(Thing): pass
class Doc(object):
    IsFamilyDocument = IsReadOnly = False
    IsWorkshared = True
    def __init__(s, title, notes): s.all, s.Title, s.PathName, s.notes = {}, title, "", notes
    def of(s, cls): return [s.all[k] for k in sorted(s.all) if type(s.all[k]) is cls]
    def GetElement(s, i): return s.all.get(i.v)
class Collector(object):
    def __init__(s, d): s.d = d
    def OfClass(s, cls): return s.d.of(cls)
    def OfCategory(s, c): return Plain(WhereElementIsNotElementType=lambda: s.d.of(Wall) if c == "walls" else [])
TX = {}
class Transaction(object):
    def __init__(s, d, n): s.d = d
    def Start(s):
        TX.update(open=True, count=TX["count"] + 1)
        s.before = dict(s.d.all), dict((e, dict(e.__dict__)) for e in s.d.all.values())
    def Commit(s):
        if TX.get("rolls back"): s.RollBack(); return "rolled back"
        TX["open"] = False; return "ok"
    def HasStarted(s): return True
    def HasEnded(s): return not TX["open"]
    def RollBack(s):
        TX["open"] = False
        s.d.all = s.before[0]
        for e, v in s.before[1].items(): e.__dict__.clear(); e.__dict__.update(v)
class Other(object): pass
STATE = Plain(OwnedByOtherUser="theirs")
UPDATES = Plain(UpdatedInCentral="newer", DeletedInCentral="gone")
DB = Plain(ElementId=EID, Color=Color, FillPatternTarget=Plain(Model=MODEL), FillPattern=Fill, FillPatternElement=FillElement, Material=Material,
           RevitLinkInstance=Link, WallType=WallType, FloorType=Other, CeilingType=Other, RoofType=Other, Transaction=Transaction,
           FilteredElementCollector=Collector, TransactionStatus=Plain(Committed="ok"), CheckoutStatus=STATE, ModelUpdatesStatus=UPDATES,
           BuiltInParameter=Plain(KEYNOTE_PARAM="k"), BuiltInCategory=Plain(OST_Walls="walls", OST_Floors=1, OST_Ceilings=2, OST_Roofs=3),
           KeynoteTable=Plain(GetKeynoteTable=lambda d: Plain(GetKeyBasedTreeEntries=lambda: [Plain(Key=k, KeynoteText=t) for k, t in d.notes])),
           WorksharingUtils=Plain(GetCheckoutStatus=lambda d, i: TX.get("owner", "free"), GetModelUpdatesStatus=lambda d, i: TX.get("updates", "ok")))
CLICK = u"Click it in the model"
HTML, SAID, ASKED, ANSWERS = [], [], [], []
pr = types.ModuleType("pyrevit")
pr.DB = DB
pr.revit = Plain(doc=None)
pr.script = Plain(get_output=lambda: Plain(print_html=HTML.append, clear=lambda: None, set_title=lambda t: None, set_width=lambda w: None,
                  inject_to_head=lambda *a: None, add_style=lambda c: None))
D = types.ModuleType("poche_dialogs")
def answer(rows, title):
    ASKED.append(title)
    if title == u"Where is the look you want?" and ANSWERS[0] != CLICK: ASKED.pop(); return u"list"
    if title.startswith(u"The linked material has no") and u"keynote" not in title and u"Keep mine" not in ANSWERS: ASKED.pop(); return u"clear"
    want = ANSWERS.pop(0)
    return [r[0] for r in rows if want in r[1:] or want in [x for x in r if x]][0] if want is not None else None
D.pick = lambda rows, title, **k: answer(rows, title)
D.choose = lambda title, options, **k: answer(options, title)
D.notice = lambda title, message=None, detail=None, **k: SAID.append((title, message, detail))
def confirm(title, message=None, detail=None, **k): SAID.append((title, message, detail)); return not TX.get("say no")
D.confirm = confirm
sys.modules.update({"pyrevit": pr, "poche_dialogs": D})
import poche_material_look as L
import poche_material_look_run as R
home = tempfile.mkdtemp()
os.environ["POCHE_EXCHANGE"] = home

MM = 304.8
def brick(high): return [grid(0, high / MM), grid(1.5707963, 400 / MM, high / MM, (high / MM, -high / MM))]
def fill(doc, i, name, target, grids=(), solid=False): FillElement(doc, i, name).fill = Fill(name, target, grids, solid)


def models(mine=(), code=u"AB1", notes=((u"AB1", u"Stone veneer."), (u"CD2", u"PAINT")), **look):
    """a linked model and ours. mine: [(id, name, kind, lines)] of our own patterns."""
    global HOST, LINK, OURS
    TX.clear(); TX.update(open=False, count=0)
    LINK, HOST = Doc(u"Linked", [(u"AB1", u"STONE VENEER")]), Doc(u"Ours", list(notes))
    fill(LINK, 20, u"Solid fill", DRAFT, solid=True); fill(LINK, 21, u"Courses", MODEL, brick(200.0)); fill(LINK, 22, u"Fine", DRAFT, [grid(0.785398, 1 / MM)])
    how = dict(Color=Color(200, 190, 170), Transparency=5, SurfaceForegroundPatternId=EID(21), SurfaceForegroundPatternColor=Color(90, 90, 90),
               SurfaceBackgroundPatternId=EID(20), SurfaceBackgroundPatternColor=Color(230, 220, 200),
               CutForegroundPatternId=EID(22), CutForegroundPatternColor=Color(1, 2, 3))
    how.update(look)
    Material(LINK, 1, u"AB1_Stone", code, **how)
    Material(HOST, 1, u"My stone", u"CD2", UseRenderAppearanceForShading=True, CutBackgroundPatternId=EID(30)); Material(HOST, 2, u"Other")
    fill(HOST, 30, u"<Solid fill>", DRAFT, solid=True)
    for i, name, kind, lines in mine: fill(HOST, i, name, kind, lines)
    Link(HOST, 50, u"link").there = LINK
    t = WallType(HOST, 60, u"W1"); t.layered = True
    WallType(HOST, 61, u"Curtain").layered = False
    for i, k in ((70, 60), (71, 60), (72, 61)): Wall(HOST, i, u"wall").type = EID(k)
    OURS = HOST.all[1]


def press(*answers, **tx):
    del SAID[:], HTML[:], ASKED[:]
    TX.update(tx)
    ANSWERS[:] = list(answers)
    pr.revit.doc = HOST
    before = dict((k, dict(e.__dict__)) for k, e in LINK.all.items())
    R.run(__file__)
    assert not TX["open"] and not ANSWERS, (ANSWERS, SAID)
    assert before == dict((k, dict(e.__dict__)) for k, e in LINK.all.items()), "the linked model never changes"
def report():
    folder = os.path.join(home, "materials")
    texts = [io.open(os.path.join(folder, f), encoding="utf-8").read() for f in sorted(os.listdir(folder))]
    shutil.rmtree(folder)
    return texts[-1]
def name(slot): e = HOST.GetElement(getattr(OURS, slot + "PatternId")); return e and e.Name
PAIR = (u"AB1_Stone", u"My stone")

# the look and the keynote, and nothing else. One pattern is here under its name, one is added, solid is solid in any language
models([(31, u"Fine", DRAFT, [grid(0.785398, 1 / MM)])])
untouched = dict(HOST.all[2].__dict__)
press(*PAIR)
assert ASKED == [u"Which material has the look?", u"Which of your materials gets it?"], ASKED
assert (OURS.Name, OURS.code, L.rgb(OURS.Color), OURS.Transparency, OURS.UseRenderAppearanceForShading) == (u"My stone", u"AB1", (200, 190, 170), 5, False)
assert [name(s) for s, t in L.SLOTS] == [u"Courses", u"<Solid fill>", u"Fine", None] and OURS.CutForegroundPatternId.v == 31
assert L.rgb(OURS.SurfaceForegroundPatternColor) == (90, 90, 90) and TX["count"] == 1
assert untouched == HOST.all[2].__dict__ and len(HOST.of(FillElement)) == 3
text = report()
assert u"result     DONE" in text and u"Keynote: CD2, PAINT  ->  AB1, Stone veneer." in text, text
assert u"1 wall, floor, ceiling and roof types have this material in a layer, 2 placed" in text, text
assert SAID[0][0] == u"Give My stone this look?" and SAID[-1][0] == u"My stone has the new look" and len(HTML) == 2
if len(sys.argv) > 1:
    import poche_ui as ui
    with io.open(sys.argv[1], "w", encoding="utf-8") as f: f.write(u"<style>%s</style>%s" % (ui.CSS.replace(u"ACCENT", u"#2a8c7e"), HTML[0]))

# pressed again: nothing to do
press(*PAIR)
assert SAID[-1][0] == u"Nothing to change" and TX["count"] == 1

# the name is taken by other lines: ours is never changed
for choice, got in ((u"Bring the linked one in", u"Courses (linked)"), (u"Use this project's own", u"Courses")):
    models([(31, u"Fine", DRAFT, [grid(0.785398, 1 / MM)]), (32, u"Courses", MODEL, brick(90.0))])
    press(*(PAIR + (choice,)))
    assert name("SurfaceForeground") == got and HOST.all[32].fill.grids[0].Offset == 90 / MM and u"DONE" in report(), SAID
    assert ASKED[-1] == u"Two patterns are called Courses"
# the same lines under another name are used, and a drafting pattern of that name isn't a clash with a model one
models([(31, u"Thin", DRAFT, [grid(0.785398, 1 / MM)]), (32, u"Courses", DRAFT, brick(90.0))])
press(*PAIR)
assert name("CutForeground") == u"Thin" and name("SurfaceForeground") == u"Courses" and OURS.SurfaceForegroundPatternId.v != 32
assert u"Fine is called Thin here" in report()

# keynotes: missing, other words, the same words under another code, none but a code in the name, closed
models(notes=((u"CD2", u"PAINT"), (u"ST9", u"stone veneer")))
press(*(PAIR + (u"Use ST9",)))
assert OURS.code == u"ST9" and ASKED[-1] == u"AB1 isn't in this project's keynotes"
models(notes=((u"CD2", u"PAINT"),))
press(*(PAIR + (u"Copy AB1 anyway",)))
assert OURS.code == u"AB1" and u"AB1, not in this project's keynotes" in report()
models(notes=((u"AB1", u"CARPET"), (u"CD2", u"PAINT")))
press(*(PAIR + (u"Leave my keynote as it is",)))
assert OURS.code == u"CD2" and ASKED[-1] == u"AB1 says something else here" and name("SurfaceForeground") == u"Courses"
models(code=None)
press(*(PAIR + (u"Use AB1",)))
assert OURS.code == u"AB1"
models(code=None)
press(*(PAIR + (u"Pick another keynote", u"PAINT")))
assert OURS.code == u"CD2"
models(code=None)
press(*(PAIR + (None,)))
assert TX["count"] == 0

# shading from the rendered look is told, an invalid colour leaves ours
models(UseRenderAppearanceForShading=True)
press(*PAIR)
assert L.rgb(OURS.Color) == (200, 190, 170) and u"check it in a shaded view" in report()
models(Color=Color())
press(*PAIR)
assert L.rgb(OURS.Color) == (0, 0, 0) and u"no valid shading colour" in report()

# a pattern Revit won't take away is told. Any other refusal undoes all of it, the new patterns too. So does a no
models()
press(*PAIR, **{"no clearing": True})
text = report()
assert name("CutBackground") == u"<Solid fill>" and u"NOT SET: Cut background" in text and u"by hand" in text, text
for how in ({"refuse": ["CutForegroundPatternColor"]}, {"rolls back": True}, {"say no": True}):
    models()
    press(*PAIR, **how)
    assert OURS.code == u"CD2" and OURS.UseRenderAppearanceForShading and len(HOST.of(FillElement)) == 1 and len(HOST.of(Material)) == 2, how
    if "say no" not in how: assert SAID[-1][0] == u"Nothing was changed"

# where the linked one has no pattern, yours can stay
models()
press(*(PAIR + (u"Keep mine",)))
text = report()
assert name("CutBackground") == u"<Solid fill>" and u"DONE" in text and u"Cut background: linked None | to set Solid fill" in text, text

# a click on a linked wall lists what is on it, paint too, with the hatches
def click(own, paint, *answers):
    wall = Wall(LINK, 90, u"wall")
    wall.GetMaterialIds = lambda p: [EID(i) for i in (paint if p else own)]
    def pick(kind, words):
        if own is None: raise Canceled()
        return Plain(ElementId=EID(50), LinkedElementId=EID(90))
    pr.revit.uidoc = Plain(Selection=Plain(PickObject=pick))
    press(CLICK, *answers)
models(SurfaceForegroundPatternId=NONE)
Material(LINK, 2, u"AB1_Wavy", u"AB1", SurfaceForegroundPatternId=EID(21))
click([1], [2], u"Courses, painted", u"My stone")
text = report()
assert name("SurfaceForeground") == u"Courses" and u"Surface pattern: linked Courses (model), RGB 0, 0, 0 | to set Courses" in text, text
models(SurfaceForegroundPatternId=NONE)
press(*PAIR)
assert u"has no surface hatch" in report()
models()
click(None, [])
assert TX["count"] == 0 and not SAID
click([], [], *PAIR)
assert SAID[0][0] == u"No material on that" and OURS.code == u"AB1"

# another person has it, or changed it
for how, word in (({"owner": "theirs"}, u"working on"), ({"owner": ("theirs", "x")}, u"working on"), ({"updates": "newer"}, u"Reload Latest")):
    models()
    press(*PAIR, **how)
    assert word in SAID[-1][1] and TX["count"] == 0

# links: none loaded, and some
models()
HOST.all[50].there = None
Thing(HOST, 51, u"Away.rvt"); HOST.all[50].type = EID(51)
press()
assert SAID[-1][0] == u"No linked model is loaded" and SAID[-1][2] == u"Not loaded: Away.rvt"
two = Link(HOST, 52, u"link"); two.there = LINK
press(u"Linked", *PAIR)
assert OURS.code == u"AB1"

# an error before the change says nothing changed, one after it says the look is in
models()
keep, L.users = L.Patterns, L.users
L.Patterns = None
press(*PAIR)
assert SAID[-1][0] == u"Poch\u00e9 stopped" and u"Nothing was changed" in SAID[-1][1] and u"STOPPED" in report()
L.Patterns = keep
models()
keep, L.Pattern = L.Pattern, L.Pattern
made = FillElement.Create
def later(doc, f):
    L.Pattern = None
    return made(doc, f)
FillElement.Create = staticmethod(later)
press(*PAIR)
assert u"The new look is in" in SAID[-1][1], SAID[-1]
L.Pattern, FillElement.Create = keep, staticmethod(made)
# a very fine pattern doesn't flood the picture
fine = Plain(solid=False, model=True, lines=lambda: [(0.5, 0, 0, 1e-4, 1e-4, (1e-3, -1e-3))])
assert L.picture(fine, None).count(u"M") <= L.MOST + 2
shutil.rmtree(home)
print("MATERIAL LOOK PASSED")
if sys.version_info[0] > 2:
    import subprocess
    sys.path.insert(1, os.path.join(HERE, "simulator"))
    import in_ironpython
    if in_ironpython.console() is None:
        print("IronPython skipped: no .NET here")
    else:
        done = subprocess.run(["dotnet", in_ironpython.console(), os.path.abspath(__file__)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)
        print("\n".join("IronPython: " + x for x in done.stdout.strip().splitlines()))
        assert done.returncode == 0
