# -*- coding: utf-8 -*-
"""Family Materials: the choosing rules, and the button end to end on a fake project.
Run: python tests/test_family_materials.py . It runs in IronPython 2.7 too, with the same command."""
from __future__ import print_function
import copy, io, json, os, shutil, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_materials as M

LIST = {"format": M.FORMAT, "version": 3, "families": [u"Fin"],
        "parameters": {u"Panel": u"06_Sheet_Clear", u"Clamp": u"05_Metal_Satin", u"Bolt": u"05_Metal_Satin", u"Pad": u"07_Pad_Black"},
        "materials": {
            u"06_Sheet_Clear": {"color": [230, 240, 245], "transparency": 80, "class": u"Plastics", "category": u"Cat",
                                "description": u"CLEAR SHEET", "cut_pattern": u"Plastic cut", "look_from": [u"Gone", u"Glass look"]},
            u"05_Metal_Satin": {"near": [[u"metal", u"satin"]], "color": [190, 190, 185], "cut_pattern": u"Not here",
                                "look_from": [u"Old metal"]},
            u"07_Pad_Black": {"color": [30, 30, 30], "cut_pattern": M.SOLID, "look_from": [u"Gone"]}}}

# ---- the rules ----
assert M.faults(LIST) == [] and M.faults({"a": 1}) and M.faults([])
bad = copy.deepcopy(LIST)
bad["materials"][u"06_Sheet_Clear"]["color"] = [1, 2, 300]
bad["parameters"][u"Extra"] = u"99_None"
assert len(M.faults(bad)) == 2, M.faults(bad)
assert M.same(u"05_Metal_Satin", [u"05 metal-SATIN", u"x"]) == u"05 metal-SATIN"
assert M.same(u"05_Metal_Satin", [u"05_Metal_Satin_2"]) is None
assert M.near(u"05_Metal_Satin", LIST, [u"Satin old Metal", u"05_Metal_x_Satin", u"Metal"]) == [u"05_Metal_x_Satin", u"Satin old Metal"]
rows = M.plan([u"panel", u"Clamp", u"Bolt", u"Other"], LIST, [u"06_Sheet_Clear"])
assert M.covers(u"fin-Flat", LIST) and not M.covers(u"Door Fin", LIST) and M.covers(u"Door", {})
assert [r["do"] for r in rows] == [u"use", u"create", u"create", u"pick"] and M.to_create(rows) == [u"05_Metal_Satin"]


# ---- a fake project: refuses what Revit refuses ----
class EID(object):
    def __init__(s, v): s.v = v
    def ToString(s): return str(s.v)
    def __eq__(s, o): return isinstance(o, EID) and o.v == s.v
    def __ne__(s, o): return not s == o
    def __hash__(s): return hash(s.v)
EID.InvalidElementId = EID(-1)
class Kind(object):
    def __init__(s, n): s.n = n
    def NameEquals(s, o): return s.n == o.n
MATERIAL, LENGTH = Kind("material"), Kind("length")
class Definition(object):
    def __init__(s, name, kind, built): s.Name, s.kind, s.BuiltInParameter = name, kind, built
    def GetDataType(s): return s.kind
class Param(object):
    def __init__(s, i, name, value=EID(-1), kind=MATERIAL, ro=False, built="none"):
        s.Id, s.Definition, s.value, s.IsReadOnly = EID(i), Definition(name, kind, built), value, ro
    def AsElementId(s): return s.value
    def Set(s, v):
        assert TX["open"] and not s.IsReadOnly
        if TX.get("refuse"): raise Exception("refused")
        s.value = v
        return True
class Thing(object):
    def __init__(s, i, name, params=()):
        s.Id, s._name, s.Parameters, s.GroupId = EID(i), name, list(params), EID(-1)
        DOC.all[i] = s
    @property
    def Name(s): return s._name
class Color(object):
    def __init__(s, r, g, b): s.rgb = (r, g, b)
class Material(Thing):
    AppearanceAssetId = EID(-1)
    def __setattr__(s, n, v):
        assert n in ("Id", "_name", "Parameters", "GroupId", "text") or TX["open"], n
        object.__setattr__(s, n, v)
    def get_Parameter(s, b):
        return types.SimpleNamespace(IsReadOnly=False, Set=lambda v: setattr(s, "text", v)) if hasattr(types, "SimpleNamespace") else Text(s)
    @staticmethod
    def Create(doc, name):
        assert TX["open"] and name not in [m.Name for m in DOC.of(Material)], name
        return Material(DOC.free(), name).Id
class Text(object):
    IsReadOnly = False
    def __init__(s, m): s.m = m
    def Set(s, v): s.m.text = v
class Asset(Thing):
    def Duplicate(s, name):
        assert TX["open"] and name not in [a.Name for a in DOC.of(Asset)], name
        return Asset(DOC.free(), name)
    @staticmethod
    def GetAppearanceAssetElementByName(doc, name):
        return ([a for a in DOC.of(Asset) if a.Name == name] or [None])[0]
class Pattern(Thing):
    def GetFillPattern(s): return Plain(IsSolidFill=s.Name == M.SOLID)
    @staticmethod
    def GetFillPatternElementByName(doc, target, name):
        return ([a for a in DOC.of(Pattern) if a.Name == name] or [None])[0]
class Family(Thing):
    IsInPlace = False
    def GetFamilySymbolIds(s): return [t.Id for t in s.types]
class Symbol(Thing): pass
class Instance(Thing): pass
class Plain(object):
    def __init__(s, **k): s.__dict__.update(k)
class Doc(object):
    IsFamilyDocument = IsReadOnly = False
    IsWorkshared = True
    def __init__(s): s.all = {}
    def free(s): return max(s.all) + 1
    def of(s, cls): return [s.all[k] for k in sorted(s.all) if type(s.all[k]) is cls]
    def GetElement(s, i): return s.all.get(i.v)
class Collector(object):
    def __init__(s, d): pass
    def OfClass(s, cls): return DOC.of(cls)
    def WherePasses(s, f): return [i for i in DOC.of(Instance) if i.Symbol.Id == f]
TX = {"open": False, "count": 0}
class Transaction(object):
    def __init__(s, d, n): pass
    def Start(s):
        TX.update(open=True, count=TX["count"] + 1)
        s.before = dict(DOC.all), [(p, p.value) for e in DOC.all.values() for p in e.Parameters]
    def Commit(s): TX["open"] = False; return TX.get("status", "ok")
    def HasStarted(s): return True
    def HasEnded(s): return not TX["open"]
    def RollBack(s):
        TX["open"] = False
        DOC.all = s.before[0]
        for p, v in s.before[1]: p.value = v
DB = Plain(ElementId=EID, Material=Material, AppearanceAssetElement=Asset, FillPatternElement=Pattern, Family=Family, FamilyInstance=Instance,
           FilteredElementCollector=Collector, FamilyInstanceFilter=lambda d, i: i, Transaction=Transaction, Color=Color,
           TransactionStatus=Plain(Committed="ok"), CategoryType=Plain(Model="model"), FillPatternTarget=Plain(Drafting="drafting"),
           BuiltInParameter=Plain(INVALID="none", ALL_MODEL_DESCRIPTION="text"), CheckoutStatus=Plain(OwnedByOtherUser="other"),
           SpecTypeId=Plain(Reference=Plain(Material=MATERIAL)),
           WorksharingUtils=Plain(GetCheckoutStatus=lambda d, i: ("other", "x") if i.v == 41 else ("free", "")))


def project():
    """one family with two types. Type 12 has the Clamp chosen already."""
    global DOC
    DOC = Doc()
    for i, n in ((1, u"Glass"), (2, u"Chosen")): Material(i, n)
    TX["open"] = True
    Material(3, u"Old metal").AppearanceAssetId = EID(11)
    TX["open"] = False
    Asset(10, u"Glass look"); Asset(11, u"Old metal look")
    Pattern(20, u"Plastic cut"); Pattern(21, M.SOLID)
    f = Family(30, u"Fin")
    f.FamilyCategory = Plain(Name=u"Generic Models", CategoryType="model")
    f.types = [Symbol(31, u"12", [Param(101, u"Panel"), Param(102, u"Clamp", EID(2)), Param(103, u"Bolt"), Param(104, u"Pad"),
                                  Param(105, u"Width", kind=LENGTH), Param(-9, u"Structural Material", built="structure")]),
               Symbol(32, u"9", [Param(101, u"Panel"), Param(102, u"Clamp"), Param(103, u"Bolt"), Param(104, u"Pad", ro=True)])]
    for i, t in ((40, f.types[0]), (41, f.types[0]), (42, f.types[1])):
        one = Instance(i, u"Fin", [Param(110, u"Trim")])
        one.Symbol = t
        t.Family = f
    DOC.all[42].GroupId = EID(99)
    return f


class Exit(Exception): pass
def leave(): raise Exit()
home = tempfile.mkdtemp()
SAID, CHOSEN, HTML, SELECTED = [], [], [], []
pr = types.ModuleType("pyrevit")
pr.DB = DB
pr.script = Plain(exit=leave, get_output=lambda: Plain(print_html=HTML.append, clear=lambda: None, set_title=lambda t: None,
                  set_width=lambda w: None, inject_to_head=lambda *a: None, add_style=lambda c: None))
D = types.ModuleType("poche_dialogs")
D.notice = lambda *a, **k: SAID.append((a[0], k.get("detail")))
def confirm(title, message=None, **k):
    SAID.append((title, k.get("detail")))
    return title.startswith(u"Give") and not TX.get("say no")
def choose(title, options, **k):
    CHOSEN.append((title, [o[1] for o in options]))
    return options[ANSWER[0]][0] if ANSWER[0] is not None else None
D.confirm, D.choose, D.pick = confirm, choose, lambda rows, title, **k: rows[0][0]
sys.modules.update({"pyrevit": pr, "poche_dialogs": D})
PATH = os.path.join(HERE, "..", "Poche.tab", "Families.panel", "Family Builder.pulldown", "Family Materials.pushbutton", "script.py")
with io.open(PATH, encoding="utf-8") as f:
    CODE = compile(f.read().encode("utf-8"), PATH, "exec")
os.environ["POCHE_EXCHANGE"] = home
os.environ["HOME"] = os.environ["USERPROFILE"] = home
os.makedirs(os.path.join(home, "families"))
with io.open(os.path.join(home, "families", "poche materials.json"), "w", encoding="utf-8") as f:
    f.write(u"" + json.dumps(LIST))


def press(answer=None, **tx):
    del SAID[:], CHOSEN[:], HTML[:]
    TX.clear()
    TX.update(open=False, count=0, **tx)
    ANSWER[:] = [answer]
    pr.revit = Plain(doc=DOC, uidoc=Plain(Selection=Plain(GetElementIds=lambda: [EID(i) for i in SELECTED])))
    try:
        exec(CODE, {"__name__": "__main__", "__file__": PATH})
    except Exit:
        pass
    assert not TX["open"]
ANSWER = [None]


def names(): return [m.Name for m in DOC.of(Material)]
def value(e, name):
    p = [p for p in DOC.all[e].Parameters if p.Definition.Name == name][0]
    m = DOC.GetElement(p.value)
    return m and m.Name


# a first press: three created, one shared by two parameters, what was chosen stays. Trim isn't in the list: left empty
project()
press(1)
assert names() == [u"Glass", u"Chosen", u"Old metal", u"06_Sheet_Clear", u"05_Metal_Satin", u"07_Pad_Black"], names()
assert [value(31, n) for n in (u"Panel", u"Clamp", u"Bolt", u"Pad")] == [u"06_Sheet_Clear", u"Chosen", u"05_Metal_Satin", u"07_Pad_Black"]
assert [value(32, n) for n in (u"Panel", u"Clamp", u"Bolt", u"Pad")] == [u"06_Sheet_Clear", u"05_Metal_Satin", u"05_Metal_Satin", None]
assert value(31, u"Structural Material") is None and TX["count"] == 1
assert CHOSEN[0][0] == u"Which material for Trim?" and value(40, u"Trim") is None
sheet, metal, pad = DOC.of(Material)[3:]
assert (sheet.Color.rgb, sheet.Transparency, sheet.text, sheet.CutForegroundPatternId.v) == ((230, 240, 245), 80, u"CLEAR SHEET", 20)
assert DOC.GetElement(sheet.AppearanceAssetId).Name == u"06_Sheet_Clear" and sheet.AppearanceAssetId.v not in (10, 11)
assert DOC.GetElement(metal.AppearanceAssetId).Name == u"05_Metal_Satin" and pad.CutForegroundPatternId.v == 21
assert pad.AppearanceAssetId.v == -1 and u"by hand" in SAID[-1][1] and u"Not here" in SAID[-1][1]
report = io.open(os.path.join(home, "families", "reports", os.listdir(os.path.join(home, "families", "reports"))[0]), encoding="utf-8").read()
assert u"result     DONE" in report and u"Clamp: Chosen (1)" in report and u"Bolt: 05_Metal_Satin (created), 2 of 2 set" in report, report
assert u"a colleague is working on it" in report and u"it is in a group" in report and u"another parameter sets it" in report

# pressed again: nothing new, nothing to do but Trim
before = names()
press(1)
assert names() == before and TX["count"] == 0

# something close is in the project: it asks once for two parameters, and takes the answer
project()
Material(50, u"Metal - Satin")
press(0)
assert CHOSEN[0][1][:2] == [u"Use Metal - Satin", u"Create 05_Metal_Satin"] and len(CHOSEN) == 2, CHOSEN
assert u"05_Metal_Satin" not in names() and value(31, u"Bolt") == value(32, u"Clamp") == u"Metal - Satin"

# a refusal undoes everything, new materials too. So does saying no, or closing the question
for answer, more in ((1, {"refuse": True}), (1, {"say no": True}), (None, {})):
    project()
    press(answer, **more)
    assert names() == [u"Glass", u"Chosen", u"Old metal"] and value(31, u"Panel") is None, (answer, more)
project()
press(1, status="rolled back")
assert SAID[-1][0] == u"Nothing was changed"

# a family the list isn't for: it asks about every parameter and creates nothing by itself
project()._name = u"Door"
press(1)
assert [c[0] for c in CHOSEN] == [u"Which material for %s?" % n for n in (u"Panel", u"Clamp", u"Bolt", u"Pad", u"Trim")], CHOSEN
assert names() == [u"Glass", u"Chosen", u"Old metal"] and TX["count"] == 0

# never in a family, and never without a list
project()
DOC.IsFamilyDocument = True
press(1)
assert SAID == [(u"Open the project first", None)] and TX["count"] == 0
project()
SELECTED[:] = [40]
shutil.rmtree(os.path.join(home, "families"))
press(1)
assert SAID[-1][0] == u"The materials list is missing" and TX["count"] == 0
shutil.rmtree(home)
print("FAMILY MATERIALS PASSED")
