# -*- coding: utf-8 -*-
"""Survey Doors: the words on screen, and the button end to end on a fake project, with every name made up.
Run: python tests/test_survey_doors.py . It runs in IronPython 2.7 too, with the same command."""
from __future__ import print_function
import io, json, os, shutil, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "lib"))
import poche_doortypes as T

BUTTON = os.path.join(ROOT, "Poche.tab", "Families.panel", "Survey Doors.pushbutton", "script.py")

# ---- the words ----
assert T.one_name(u"A", u"A") == u"A" and T.one_name(u"A", u"B") == u"A : B" and T.one_name(u"A", u"") == u"A"
assert T.file_name(u"Types/x", u"1") == u"Doors Types_x 1.json", "only the first word changes"


def made_up(i, wide, leaf=u"Leaf A", **more):
    d = {"family": u"Door", "type": u"T", "wall": u"W", "picks": {u"Leaf": leaf}, "parts": [leaf, u"Frame", leaf],
         "params": {u"Mark": u"%d" % i, u"Wide": wide, u"Leaf": leaf}}
    d["params"].update(more)
    return d
some = T.makeups([made_up(i, u"900" if i < 8 else u"1000") for i in range(10)] + [made_up(99, u"900", u"Leaf B", Note=u"x")])
assert [(len(m["doors"]), T.made_of(m)) for m in some] == [(10, u"Leaf Leaf A"), (1, u"Leaf Leaf B")]
assert T.values(some[0]) == [(u"Inside", u"Leaf A \u00d7 2, Frame"), (u"In wall", u"W"), (u"Mark", u"10 different values"),
                             (u"Wide", u"900 (8), 1000 (2)")]
assert (u"Note", u"x") in T.values(some[1])
assert T.made_of({"picks": [], "parts": [(u"P", 2), (u"Q", 1)]}) == u"P \u00d7 2 \u00b7 Q"
assert T.made_of({"picks": [], "parts": []}) == u"no parts of its own"
many = T.makeups([made_up(i, u"%d" % (i % 8)) for i in range(40)])[0]
assert dict(T.values(many))[u"Wide"] == u"0 (5), 1 (5), 2 (5), 3 (5), 4 (5), 5 (5) and 2 more"


# ---- a fake project ----
class Plain(object):
    def __init__(s, **k): s.__dict__.update(k)
class Word(object):
    def __init__(s, w): s.w = w
    def ToString(s): return s.w
BUILT = {"EDITED_BY": -7, "OST_Doors": -2000023}
class EID(object):
    def __init__(s, v): s.v = BUILT[v] if v in BUILT else v
    def ToString(s): return str(s.v)
NONE = EID(-1)
class Param(object):
    def __init__(s, i, name, value, kind="string", shared=None):
        s.Id, s.Definition, s.value, s.StorageType, s.HasValue = EID(i), Plain(Name=name), value, kind, value is not None
        s.IsShared, s.GUID = shared is not None, Word(shared)
    def AsString(s): return s.value
    def AsInteger(s): return s.value
    def AsElementId(s): return s.value
    def AsValueString(s): return u"%s" % (s.value.ToString() if s.StorageType == "id" else s.value)
class Broken(object):
    Id, Definition, IsShared = EID(5), Plain(Name=u"Odd one"), False
    @property
    def StorageType(s): raise Exception("no storage")
class Thing(object):
    DesignOption, CreatedPhaseId, DemolishedPhaseId = None, EID(1), NONE
    def __init__(s, i, name=u"", params=None, **k):
        s.Id, s.UniqueId, s._name, s.Parameters = EID(i), u"u%d" % i, name, params or []
        s.__dict__.update(k)
        DOC.all[i] = s
    @property
    def Name(s):
        if isinstance(s, FamilySymbol): raise AttributeError("Name")          # as IronPython does on types
        return s._name
    def get_Parameter(s, b):
        if b == "ALL_MODEL_TYPE_NAME": return Param(-3, b, s._name)
        if b == "FAMILY_SHARED": return Param(-4, b, getattr(s, "shared", 0), "int")
    def GetTypeId(s): return EID(s.type)
class Family(Thing):
    IsInPlace, FamilyPlacementType = False, Word(u"OneLevelBasedHosted")
    def GetFamilySymbolIds(s): return [EID(i) for i in s.symbols]
class FamilySymbol(Thing): pass
class Nested(Thing): pass
class Wall(Thing): pass
class ViewSchedule(Thing): IsTemplate = False
class LinkInstance(Thing):
    def GetLinkDocument(s): return s.other
class FamilyInstance(Thing):
    cat, SuperComponent, Host, subs = "OST_Doors", None, None, ()
    @property
    def Symbol(s): return DOC.all[s.type]
    def GetSubComponentIds(s): return [EID(i) for i in s.subs]
class Bad(FamilyInstance):
    @property
    def Host(s): raise Exception("no host")
class Doc(object):
    IsFamilyDocument = IsModelInCloud = False
    IsWorkshared = True
    Title, PathName = u"Sample_somebody", u"C:\\x\\Sample_somebody.rvt"
    Application = Plain(VersionNumber="2025")
    central = u"\\\\server\\Sample \u00e9.rvt"
    def __init__(s): s.all, s.Phases = {}, []
    def GetElement(s, i): return s.all.get(i.v)
    def GetWorksharingCentralModelPath(s): return s.central
class Collector(list):
    def __init__(s, d): list.__init__(s, [d.all[k] for k in sorted(d.all)])
    def OfClass(s, c): s[:] = [e for e in s if isinstance(e, c)]; return s
    def OfCategory(s, c): s[:] = [e for e in s if getattr(e, "cat", None) == c]; return s
    def WhereElementIsNotElementType(s): return s
    def GetElementCount(s): return len(s)
class Names(object):
    def __getattr__(s, n): return n
DB = Plain(ElementId=EID, Family=Family, FamilySymbol=FamilySymbol, FamilyInstance=FamilyInstance, Wall=Wall,
           NestedFamilyTypeReference=Nested, ViewSchedule=ViewSchedule, RevitLinkInstance=LinkInstance,
           FilteredElementCollector=Collector, BuiltInCategory=Names(), BuiltInParameter=Names(),
           StorageType=Plain(String="string", ElementId="id"),
           ModelPathUtils=Plain(ConvertModelPathToUserVisiblePath=lambda p: p))


def project():
    global DOC
    linked = DOC = Doc()
    linked.central = u"\\\\server\\Other.rvt"
    FamilyInstance(1)
    DOC = Doc()
    DOC.Phases = [Thing(1, u"New")]
    doors, other = Plain(Id=EID("OST_Doors")), Plain(Id=EID(-9))
    Family(10, u"Door <A>", FamilyCategory=doors, symbols=[20, 21])
    Family(11, u"Leaf \u00e9", FamilyCategory=doors, symbols=[22], shared=1)
    Family(12, u"Chair", FamilyCategory=other, symbols=[])
    Family(13, u"No category", FamilyCategory=None, symbols=[])
    FamilySymbol(20, u"One", [Param(-50, u"Fire Rating", u"90"), Param(-7, u"Edited by", u"somebody")], FamilyName=u"Door <A>")
    FamilySymbol(21, u"Spare", FamilyName=u"Door <A>")
    FamilySymbol(22, u"Leaf \u00e9", FamilyName=u"Leaf \u00e9")
    Nested(30, FamilyName=u"Frame", TypeName=u"Steel")
    Thing(31, u"Paint")
    Wall(40, type=41); Thing(41, u"Sample wall")
    mine = lambda mark: [Param(60, u"Leaf", EID(22), "id", u"id-leaf"), Param(61, u"Frame", EID(30), "id"),
                         Param(62, u"Finish", EID(31), "id"), Param(63, u"Leaf width", u"900 mm"), Param(64, u"Empty", None), Param(65, u"Leaf width", u"36 in"),
                         Param(-8, u"Mark", mark), Param(-9, u"Type", EID(20), "id"), Param(-7, u"Edited by", u"somebody"), Broken()]
    a = FamilyInstance(50, u"", mine(u"D1"), type=20, Host=DOC.all[40], subs=[52])
    FamilyInstance(51, u"", mine(u"D2"), type=20, DemolishedPhaseId=EID(1), DesignOption=1, subs=[53])
    FamilyInstance(52, type=22, SuperComponent=a); FamilyInstance(53, type=22, SuperComponent=a)
    Bad(54, type=20)
    Thing(55, cat="OST_Doors")
    field = lambda h, n: Plain(ColumnHeading=h, GetName=lambda: n, FieldType=Word(u"Instance"))
    fields = [field(u"NO", u"Mark"), field(u"W", u"Leaf width")]
    ViewSchedule(70, u"Doors", Definition=Plain(CategoryId=EID("OST_Doors"), IsKeySchedule=False,
                 GetFieldOrder=lambda: [0, 1], GetField=lambda i: fields[i]))
    ViewSchedule(71, u"Walls", Definition=Plain(CategoryId=EID(-9), IsKeySchedule=False))
    ViewSchedule(72, u"Odd", Definition=Plain(CategoryId=EID("OST_Doors"), IsKeySchedule=False))
    LinkInstance(80, other=linked); LinkInstance(81, other=linked)
    LinkInstance(82, type=83, other=None); Thing(83, u"Gone.rvt")
    return DOC


class Stop(Exception): pass
def leave(): raise Stop()
SAID, PAGES, OPENED = [], [], []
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
    files = os.listdir(os.path.join(work, "doors"))
    assert len(files) == 1 and files[0].startswith(u"Doors Sample \u00e9 "), files
    with io.open(os.path.join(work, "doors", files[0]), encoding="utf-8") as f:
        text = f.read()
    assert u"somebody" not in text and u"somebody" not in PAGES[0], "no people's names"
    got = json.loads(text)
    by = dict((f["name"], f) for f in got["families"])
    assert sorted(by) == [u"Door <A>", u"Leaf \u00e9"] and by[u"Leaf \u00e9"]["shared"] and not by[u"Door <A>"]["shared"]
    assert [(t["name"], t["count"], t["inside"]) for t in by[u"Door <A>"]["types"]] == [(u"One", 3, 0), (u"Spare", 0, 0)]
    assert by[u"Leaf \u00e9"]["types"][0]["inside"] == 2 and by[u"Door <A>"]["types"][0]["params"] == {u"Fire Rating": u"90"}
    a, b = got["doors"]
    assert a["picks"] == {u"Leaf": u"Leaf \u00e9", u"Frame": u"Frame : Steel"} and a["parts"] == [u"Leaf \u00e9"], a
    assert a["wall"] == u"Sample wall" and b["wall"] == u"" and b["demolished"] and b["option"] and not a["demolished"]
    assert a["params"][u"Leaf width"] == u"900 mm" and a["params"][u"Leaf width (2)"] == u"36 in" and a["params"][u"Finish"] == u"31" and u"Empty" not in a["params"]
    assert got["parameters"][u"Leaf"] == {"instance": True, "shared": u"id-leaf"} and u"Mark" not in got["parameters"]
    assert got["schedules"] == [{"name": u"Doors", "columns": [[u"NO", u"Mark", u"Instance"], [u"W", u"Leaf width", u"Instance"]]}]
    assert got["links"] == [{"name": u"Other", "loaded": True, "doors": 1}, {"name": u"Gone.rvt", "loaded": False, "doors": 0}]
    assert got["problems"][:2] == [u"parameter Odd one: no storage", u"a placed door: no host"] and got["not_read"] == 1
    assert len(got["problems"]) == 3 and got["problems"][2].startswith(u"schedule Odd: "), "one odd schedule keeps the others"
    page = PAGES[0]
    assert u"Door &lt;A&gt; : One" in page and u"Frame Frame : Steel" in page and u"D1 (1), D2 (1)" in page
    assert u"Other: 1 doors" in page and files[0] in page and files[0] in OPENED[-1][1]
    assert u"1 door couldn&#39;t be read" in page or u"1 door couldn't be read" in page
    if os.environ.get("POCHE_KEEP_PAGE"):
        with io.open(os.environ["POCHE_KEEP_PAGE"], "w", encoding="utf-8") as f:
            f.write(page)
    opened = len(OPENED)
    with io.open(os.path.join(work, "a file"), "w") as f:
        f.write(u"")
    os.environ["POCHE_EXCHANGE"] = os.path.join(work, "a file")
    assert press(project()) and len(OPENED) == opened, "a folder that can't be written still gives the page"
    assert u"The file couldn" in PAGES[0] and u"2 placed" in PAGES[0]
finally:
    shutil.rmtree(work)
source = u"".join(io.open(os.path.join(ROOT, "lib", n), encoding="utf-8").read() for n in ("poche_doortypes.py", "poche_doortypes_revit.py"))
assert not [w for w in (u"Transaction(", u".Set(", u"LoadFamily(", u"EditFamily(") if w in source], "the survey is read only"
print("SURVEY DOORS PASSED")
