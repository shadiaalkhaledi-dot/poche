# -*- coding: utf-8 -*-
"""Survey Types: the words on screen, and the button end to end on a fake project, with every name made up.
Run: python tests/test_types.py . It runs in IronPython 2.7 too, with the same command."""
from __future__ import print_function
import io, json, os, shutil, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "lib"))
import poche_types as T

BUTTON = os.path.join(ROOT, "Poche.tab", "Families.panel", "Wall and Ceiling.pulldown", "Survey Types.pushbutton", "script.py")
FT = 1 / 304.8

# ---- the words ----
assert sorted([u"W10", u"W2", u"w1", u"A"], key=T.natural) == [u"A", u"w1", u"W2", u"W10"]
assert T.layer_words({"mm": 15.9, "material": u"Board"}) == u"15.9 Board"
assert T.layer_words({"mm": 0, "material": None}) == u"membrane (by category)"
assert T.function_words({"function": u"Finish2"}) == u"Finish 2" and T.function_words({"function": u"Structure", "core": True}) == u"Structure, core"
assert T.file_name(u'A/B: "x"', u"1") == u"Types A_B_ _x_ 1.json" and T.file_name(u"", u"1") == u"Types model 1.json"


# ---- a fake project ----
class Plain(object):
    def __init__(s, **k): s.__dict__.update(k)
class Word(object):
    """an enum value"""
    def __init__(s, w): s.w = w
    def ToString(s): return s.w
class EID(object):
    def __init__(s, v): s.v = v
    def ToString(s): return str(s.v)
IDS = iter(range(100000, 999999))
NONE = EID(-1)
class Param(object):
    def __init__(s, name, value, text=None):
        s.Definition, s.value, s.text, s.HasValue = Plain(Name=name), value, text, value is not None
        s.Id = EID({u"Edited by": "EDITED_BY", u"Workset": "ELEM_PARTITION_PARAM",
                    u"Type Name": "SYMBOL_NAME_PARAM"}.get(name) or next(IDS))
        s.StorageType = "string" if text is None else "other"
    def AsString(s): return s.value
    def AsDouble(s): return s.value
    def AsValueString(s): return s.text
class Broken(object):
    Id, HasValue, Definition = EID(5), True, Plain(Name=u"Odd one")
    @property
    def StorageType(s): raise Exception("no storage")
class Thing(object):
    DesignOption = None
    CreatedPhaseId, DemolishedPhaseId = EID(1), NONE
    def __init__(s, i, name=u"", params=None, built=None, **k):
        s.Id, s.UniqueId, s._name, s.Parameters, s.built = EID(i), u"u%d" % i, name, params or [], built or {}
        s.__dict__.update(k)
        DOC.all[i] = s
    @property
    def Name(s):
        if isinstance(s, WallType): raise AttributeError("Name")      # as IronPython does on types
        return s._name
    def get_Parameter(s, b):
        if b == "ALL_MODEL_TYPE_NAME": return Param(b, s._name)
        return s.built.get(b)
    def GetTypeId(s): return EID(s.type)
class Layered(Thing):
    cs, FamilyName = None, u"Sample family"
    def GetCompoundStructure(s): return s.cs
class WallType(Layered):
    Kind, Function, Width = Word(u"Basic"), Word(u"Interior"), 100 * FT
class CeilingType(Layered): pass
class FloorType(Layered): pass
class RoofType(Layered): pass
class Material(Thing): pass
class Wall(Thing):
    IsStackedWall = IsStackedWallMember = False
class Ceiling(Thing): pass
class FamilyInstance(Thing): pass
class LinkInstance(Thing):
    def GetLinkDocument(s): return s.other
class Structure(object):
    VariableLayerIndex, StructuralMaterialIndex, IsVerticallyCompound = -1, 1, False
    OpeningWrapping, EndCap = Word(u"None"), Word(u"Exterior")
    def __init__(s, *layers):
        s.rows = [Plain(Function=Word(f), MaterialId=EID(m), Width=w * FT, LayerCapFlag=True) for f, m, w in layers]
    def GetLayers(s): return s.rows
    def IsCoreLayer(s, i): return i == 1
    def GetWidth(s): return sum(x.Width for x in s.rows)
class Doc(object):
    IsFamilyDocument = IsModelInCloud = False
    IsWorkshared = True
    Title, PathName = u"Sample_somebody", u"C:\\x\\Sample_somebody.rvt"
    Application = Plain(VersionNumber="2025")
    def __init__(s): s.all, s.Phases = {}, []
    def GetElement(s, i): return s.all.get(i.v)
    def GetWorksharingCentralModelPath(s): return u"\\\\server\\Sample \u00e9.rvt"
class Collector(list):
    def __init__(s, d): list.__init__(s, [d.all[k] for k in sorted(d.all)])
    def OfClass(s, c): s[:] = [e for e in s if type(e) is c]; return s
    def OfCategory(s, c): s[:] = [e for e in s if getattr(e, "cat", None) == c]; return s
    def WhereElementIsNotElementType(s): return s
    def GetElementCount(s): return len(s)
class Names(object):
    def __getattr__(s, n): return n
class Known(object):
    """only names seen in RevitAPI.dll 2025, so a wrong one fails here as it would in Revit"""
    names = ("ALL_MODEL_TYPE_NAME ALL_MODEL_TYPE_MARK ALL_MODEL_TYPE_COMMENTS ALL_MODEL_TYPE_IMAGE ALL_MODEL_DESCRIPTION "
             "SYMBOL_NAME_PARAM SYMBOL_FAMILY_NAME_PARAM ALL_MODEL_FAMILY_NAME FIRE_RATING EDITED_BY ELEM_PARTITION_PARAM IFC_TYPE_GUID HOST_AREA_COMPUTED CURVE_ELEM_LENGTH WALL_USER_HEIGHT_PARAM").split()
    def __getattr__(s, n):
        if n not in s.names: raise AttributeError(n)
        return n
DB = Plain(ElementId=EID, WallType=WallType, CeilingType=CeilingType, FloorType=FloorType, RoofType=RoofType,
           FamilyInstance=FamilyInstance, RevitLinkInstance=LinkInstance, FilteredElementCollector=Collector,
           BuiltInCategory=Names(), BuiltInParameter=Known(), StorageType=Plain(String="string"),
           ModelPathUtils=Plain(ConvertModelPathToUserVisiblePath=lambda p: p))


def project():
    global DOC
    linked = DOC = Doc()
    linked.GetWorksharingCentralModelPath = lambda: u"\\\\server\\Other.rvt"
    Wall(1, cat="OST_Walls", type=2)
    DOC = Doc()
    DOC.Phases = [Thing(1, u"Existing"), Thing(2, u"New")]
    Material(10, u"Board \u00e9", [Param(u"Description", u"BOARD")]); Material(11, u"Stud")
    WallType(20, u"P2 \u00e9", [Param(u"Note", u"abc"), Param(u"Note", u"abd"), Param(u"Edited by", u"somebody"), Param(u"Workset", u"W"), Param(u"Empty", u""), Param(u"Fire Rating", u"1 HR"), Broken()],
             {"FIRE_RATING": Param(u"", u"1 HR"), "ALL_MODEL_TYPE_MARK": Param(u"", u"P2")},
             cs=Structure((u"Finish1", 10, 15.9), (u"Structure", 11, 92), (u"Membrane", -1, 0)))
    WallType(21, u"Unused <x>", cs=Structure((u"Structure", 11, 92), (u"Structure", 11, 92)))
    WallType(22, u"Two high", Kind=Word(u"Stacked"))
    CeilingType(30, u"C1", cs=Structure((u"Finish1", 10, 15.9), (u"Structure", 11, 38)))
    area = lambda n: {"HOST_AREA_COMPUTED": Param(u"", n / 0.09290304), "CURVE_ELEM_LENGTH": Param(u"", 2000 * FT)}
    Wall(40, cat="OST_Walls", type=20, built=area(6))
    Wall(41, cat="OST_Walls", type=20, built=area(4), CreatedPhaseId=EID(2), DemolishedPhaseId=EID(2), DesignOption=1)
    Wall(42, cat="OST_Walls", type=22, IsStackedWall=True, GetStackedWallMemberIds=lambda: [EID(43)])
    Wall(43, cat="OST_Walls", type=20, IsStackedWallMember=True, built={"WALL_USER_HEIGHT_PARAM": Param(u"", 900 * FT)})
    Ceiling(44, cat="OST_Ceilings", type=30)
    FamilyInstance(45, cat="OST_Walls", type=99, Symbol=Plain(Family=Plain(IsInPlace=True)))
    LinkInstance(46, other=linked); LinkInstance(47, other=linked)
    LinkInstance(48, type=49, other=None); Thing(49, u"Gone.rvt")
    return DOC


class Stop(Exception): pass
def leave(): raise Stop()
SAID, PAGES = [], []
class Out(object):
    def print_html(s, h): PAGES.append(h)
    def __getattr__(s, n): return lambda *a, **k: None
pyrevit = types.ModuleType("pyrevit")
pyrevit.DB, pyrevit.revit = DB, Plain(doc=None)
pyrevit.script = Plain(get_output=Out, exit=leave)
pyrevit.forms = Plain(WPFWindow=object)
sys.modules["pyrevit"] = pyrevit
import poche_dialogs
poche_dialogs.notice = lambda *a, **k: SAID.append(a)
system, diagnostics = types.ModuleType("System"), types.ModuleType("System.Diagnostics")
OPENED = []
diagnostics.Process = Plain(Start=lambda *a: OPENED.append(a))
work = tempfile.mkdtemp()
os.environ["POCHE_EXCHANGE"] = work


def press(doc):
    pyrevit.revit.doc = doc
    del SAID[:], PAGES[:]
    held = dict((n, sys.modules.get(n)) for n in ("System", "System.Diagnostics"))
    sys.modules.update({"System": system, "System.Diagnostics": diagnostics})
    try:
        with io.open(BUTTON, encoding="utf-8") as f:
            code = f.read().replace(u"# -*- coding: utf-8 -*-", u"", 1)
        exec(compile(code, BUTTON, "exec"), {"__file__": BUTTON, "__name__": "__main__"})
    except Stop:
        return False
    finally:
        for n, m in held.items():
            if m is None: del sys.modules[n]
            else: sys.modules[n] = m
    return True


try:
    assert not press(Plain(IsFamilyDocument=True)) and SAID and not os.listdir(work), "a family is not a project"
    assert not press(None) and SAID
    assert press(project()) and not SAID
    files = os.listdir(os.path.join(work, "types"))
    assert len(files) == 1 and files[0].startswith(u"Types Sample \u00e9 ") and u"somebody" not in files[0], files
    with io.open(os.path.join(work, "types", files[0]), encoding="utf-8") as f:
        got = json.loads(f.read())
    by = dict((t["name"], t) for t in got["types"])
    p2 = by[u"P2 \u00e9"]
    assert got["model"] == u"Sample \u00e9" and len(by) == 4 and got["problems"] == []
    assert [(x["function"], x["material"], x["mm"], x["core"], x["structural"]) for x in p2["layers"]] == [
        (u"Finish1", u"Board \u00e9", 15.9, False, False), (u"Structure", u"Stud", 92.0, True, True), (u"Membrane", None, 0.0, False, False)]
    assert p2["width"] == 107.9 and p2["fire_rating"] == u"1 HR" and p2["type_mark"] == u"P2" and p2["function"] == u"Interior"
    assert p2["params"] == {u"Note": u"abc", u"Note (2)": u"abd", u"Fire Rating": u"1 HR"} and p2["problems"] == [u"parameter Odd one: no storage"]
    assert p2["texts"] == [u"Note", u"Note (2)", u"Fire Rating"]
    assert p2["used"] == {"count": 2, "in_stacked": 1, "area_m2": 10.0, "length_m": 4.0, "phases": {u"Existing": 1, u"New": 1},
                          "demolished": 1, "in_options": 1}, p2["used"]
    assert by[u"Two high"]["stack"] == [{"type": u"P2 \u00e9", "height": 900.0}] and by[u"Two high"]["layers"] == []
    assert by[u"Unused <x>"]["used"] == {"count": 0} and got["in_place"] == {u"Walls": 1}
    assert got["materials"] == {u"Board \u00e9": {u"Description": u"BOARD"}, u"Stud": {}}
    assert got["links"] == [{"name": u"Other", "loaded": True, u"Walls": 1, u"Ceilings": 0}, {"name": u"Gone.rvt", "loaded": False}]
    assert T.totals(got) == [(u"Walls", 3, 2), (u"Ceilings", 1, 1)]
    page = PAGES[0]
    assert u"somebody" not in page and u"somebody" not in json.dumps(got, ensure_ascii=False), "no person's name"
    assert u"Unused &lt;x&gt;" in page and u"15.9 Board \u00e9" in page and u"rating 1 HR" in page and u"Odd one" in page
    for left, text in ((u"Finish 1", u"15.9 Board \u00e9"), (u"Structure, core", u"92 Stud"), (u"Wall function", u"Interior"), (u"Note", u"abc")):
        assert u">%s</span>%s</div>" % (left, text) in page, left
    assert page.index(u"P2 \u00e9</div>") < page.index(u"Unused"), "used ones first"
    assert u"Other: 1 walls" in page and files[0] in page and files[0] in OPENED[-1][1]
    if os.environ.get("POCHE_KEEP_PAGE"):
        with io.open(os.environ["POCHE_KEEP_PAGE"], "w", encoding="utf-8") as f:
            f.write(page)
finally:
    shutil.rmtree(work)
source = u"".join(io.open(os.path.join(ROOT, "lib", n), encoding="utf-8").read() for n in ("poche_types.py", "poche_types_revit.py"))
assert u"Transaction(" not in source and u".Set(" not in source, "the survey is read only"
print("SURVEY TYPES PASSED")
