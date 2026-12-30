# -*- coding: utf-8 -*-
"""Study Schedule: what a filter says, and the button end to end on a fake project, with every name and id made up.
Run: python tests/test_study_schedule.py . It runs in IronPython 2.7 too, with the same command."""
from __future__ import print_function
import io, json, os, shutil, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "lib"))
import poche_fields as F

BUTTON = os.path.join(ROOT, "Poche.tab", "Families.panel", "Study Schedule.pushbutton", "script.py")

# ---- one filter, one element ----
P = F.passes
assert P("HasParameter", True, None, None) is True and P("HasParameter", False, None, None) is False
assert P("Equal", False, None, u"A") is None and P("NotContains", True, None, u"EX") is None, "never sure about an empty one"
assert P("NotContains", True, u"D1", u"EX") is True and P("NotContains", True, u"EX1", u"EX") is False
assert P("Contains", True, u"ex1", u"EX") is None, "only the capitals differ"
assert P("EndsWith", True, u"D1", u"") is True and P("BeginsWith", True, u"D1", u"X") is False
assert P("NotEqual", True, 0, 1) is True and P("NotEqual", True, 1, 1) is False and P("Equal", True, u"1", 1) is None
assert P("GreaterThan", True, 3.0, 3.0) is False and P("LessThanOrEqual", True, 3.0, 3.0) is True
assert P("Equal", True, ("id", "5"), ("id", "5")) is True and P("Contains", True, ("id", "5"), ("id", "5")) is None
assert P("HasValue", True, None, None) is False and P("HasNoValue", True, None, None) is True and P("HasValue", True, u"", None) is None
assert P("IsAssociatedWithGlobalParameter", True, 1, 1) is None
assert F.file_name(u"A/B", u"1") == u"Schedule A_B 1.json"


# ---- a fake project ----
class Plain(object):
    def __init__(s, **k): s.__dict__.update(k)
class Word(object):
    def __init__(s, w): s.w = w
    def ToString(s): return s.w
class EID(object):
    InvalidElementId = None
    def __init__(s, v): s.Value = {"OST_Doors": -2000023}.get(v, v)
    def ToString(s): return str(s.Value)
    def __eq__(s, o): return isinstance(o, EID) and s.Value == o.Value
    def __ne__(s, o): return not s == o
    __hash__ = None
NONE = EID.InvalidElementId = EID(-1)
MARK, EDITED = Word("ALL_MODEL_MARK"), Word("EDITED_BY")
Kind = lambda t: Plain(TypeId=t)
class Definition(object):
    def __init__(s, i, kind=u"autodesk.spec:spec.string-2.0.0"): s.Id, s.kind = EID(i), kind
    def GetDataType(s): return Kind(s.kind)
    def GetGroupTypeId(s): return Kind(u"group")
class Thing(object):
    DesignOption, DemolishedPhaseId, SuperComponent, status = None, NONE, None, "New"
    def __init__(s, i, name=u"", **k):
        s.Id, s.UniqueId, s.Name, s.has = EID(i), u"u%d" % i, name, {}
        s.__dict__.update(k)
        DOC.all[i] = s
    def get_Parameter(s, key): return s.has.get(key)
    def GetParameters(s, name): return [p for p in s.has.values() if p.name == name]
    def GetTypeId(s): return EID(s.type)
    def GetPhaseStatus(s, i): return Word(s.status)
class ParameterElement(Thing):
    def GetDefinition(s): return s.d
class SharedParameterElement(ParameterElement): pass
class FamilySymbol(Thing): pass
class Nested(Thing): pass
class ViewSchedule(Thing): IsTemplate = IsTitleblockRevisionSchedule = False
class Param(object):
    HasValue = property(lambda s: s.v is not None)
    def __init__(s, name, v, kind="string", guid=None):
        s.name, s.v, s.StorageType, s.IsShared, s.GUID = name, v, kind, guid is not None, Word(guid)
    def AsString(s): return s.v
    def AsInteger(s): return s.v
    def AsElementId(s): return s.v
    def AsValueString(s): return u"%s" % s.v
class Bindings(object):
    def __init__(s, rows): s.rows, s.i = rows, -1
    def ForwardIterator(s): return s
    def MoveNext(s): s.i += 1; return s.i < len(s.rows)
    Key, Current = property(lambda s: s.rows[s.i][0]), property(lambda s: s.rows[s.i][1])
class InstanceBinding(Plain): pass
class Doc(object):
    IsFamilyDocument = IsModelInCloud = IsWorkshared = False
    Title, PathName, Application, ActiveView = u"Sample", u"C:\\x\\Sample.rvt", Plain(VersionNumber="2025"), None
    def __init__(s): s.all, s.Phases = {}, []
    def GetElement(s, i): return s.all.get(int(i[1:]) if isinstance(i, type(u"")) else i.Value)
class Collector(list):
    def __init__(s, d, view=None):
        list.__init__(s, [d.all[k] for k in sorted(d.all) if view is None or k in d.all[view.Value].lists])
    def OfClass(s, c): s[:] = [e for e in s if isinstance(e, c)]; return s
    def OfCategoryId(s, c): s[:] = [e for e in s if getattr(e, "cat", None) == c]; return s
    def WhereElementIsNotElementType(s): return s
def value(**k):
    got = dict.fromkeys(("IsStringValue", "IsIntegerValue", "IsDoubleValue", "IsElementIdValue"), False)
    got.update(k); return Plain(**got)
def field(i, name, of="Instance", pid=NONE, hidden=False, heading=None, calc=False, parts=None):
    return Plain(FieldId=Word("f%d" % i), FieldType=Word(of), ParameterId=pid, IsHidden=hidden, ColumnHeading=heading, GetName=lambda: name,
                 IsCalculatedField=calc, IsCombinedParameterField=parts is not None, GetCombinedParameters=lambda: parts,
                 GetSpecTypeId=lambda: Kind(u"number"))
def label(t):
    if t.TypeId == u"group": raise Exception("no label")
    return {u"autodesk.revit.category.family:doors-1.0.0": u"Family Type: Doors"}.get(t.TypeId, u"Words")
DB = Plain(ElementId=EID, ViewSchedule=ViewSchedule, ParameterElement=ParameterElement, SharedParameterElement=SharedParameterElement,
           FamilySymbol=FamilySymbol, NestedFamilyTypeReference=Nested, InstanceBinding=InstanceBinding, FilteredElementCollector=Collector,
           StorageType=Plain(String="string", ElementId="id", Integer="int", Double="double"),
           BuiltInParameter=Plain(EDITED_BY=EDITED, VIEW_PHASE="phase", VIEW_PHASE_FILTER="filter"),
           PhaseStatusPresentation=Plain(DontShow=0),
           Category=Plain(GetCategory=lambda d, i: Plain(Name=u"Doors")),
           LabelUtils=Plain(GetLabelForSpec=label, GetLabelForGroup=label))


def project():
    """a door that fits, one with nothing, one with only the same names, and a leaf inside the first"""
    global DOC
    DOC = Doc()
    doors, picked = EID("OST_Doors"), u"autodesk.revit.category.family:doors-1.0.0"
    leaf, group = SharedParameterElement(60, u"Leaf", d=Definition(60, picked), GuidValue=Word("id-leaf")), ParameterElement(61, u"Set", d=Definition(61))
    glass = SharedParameterElement(62, u"Glass", d=Definition(62, u"autodesk.spec:spec.bool-1.0.0"), GuidValue=Word("id-glass"))
    DOC.ParameterBindings = Bindings([(group.d, InstanceBinding(Categories=[Plain(Name=u"Doors")])),
                                      (glass.d, Plain(Categories=[Plain(Name=u"Windows"), Plain(Name=u"Doors")]))])
    FamilySymbol(20, u"One", FamilyName=u"Door <A>"); FamilySymbol(21, u"Two", FamilyName=u"Door \u00e9"); FamilySymbol(22, u"Old", FamilyName=u"Door O")
    Nested(23, FamilyName=u"Leaf", TypeName=u"Steel")
    good = Thing(50, cat=doors, type=20, has={leaf.d: Param(u"Leaf", EID(23), "id", "id-leaf"), MARK: Param(u"Mark", u"D1"), EDITED: Param(u"Edited by", u"somebody")})
    Thing(51, cat=doors, type=21, has={MARK: Param(u"Mark", u"D2"), group.d: Param(u"Set", u"")})
    Thing(52, cat=doors, type=22, has={MARK: Param(u"Mark", u"EX3"), "x": Param(u"Leaf", 5, "string", "other-id"), "y": Param(u"Leaf", 5)})
    Thing(53, cat=doors, type=20, SuperComponent=good)
    Thing(54, cat=doors, type=99, Bad=1, DesignOption=Plain(IsPrimary=False), status="Future", has={leaf.d: Param(u"Leaf", None, "id")})
    fields = [field(0, u"Mark", pid=EID(-5), heading=u"NO"), field(1, u"Leaf", pid=EID(60)), field(2, u"Set", pid=EID(61)),
              field(3, u"Glass", "ElementType", EID(62), hidden=True), field(4, u"Sum", "Formula", calc=True), field(5, u"Editor", pid=EID(-6)),
              field(6, u"Room: Name", "FromRoom", EID(-7)), field(7, u"Both", parts=[Plain(ParamId=EID(60), Prefix=u"(", Suffix=None, Separator=u"-")]),
              field(8, u"Gone", pid=EID(999))]
    asks = [Plain(FieldId=Word("f1"), FilterType=Word("HasParameter"), **value().__dict__),
            Plain(FieldId=Word("f3"), FilterType=Word("NotEqual"), **value(IsIntegerValue=True, GetIntegerValue=lambda: 1).__dict__),
            Plain(FieldId=Word("f0"), FilterType=Word("NotContains"), **value(IsStringValue=True, GetStringValue=lambda: u"EX").__dict__),
            Plain(FieldId=Word("f99"), FilterType=Word("HasValue"), **value().__dict__)]
    spec = dict(CategoryId=doors, IsItemized=True, IsKeySchedule=False, IsMaterialTakeoff=False, IncludeLinkedFiles=False,
                IsFilteredBySheet=False, GetFieldOrder=lambda: range(9), GetField=lambda i: fields[i], GetFilters=lambda: asks,
                GetSortGroupFields=lambda: [Plain(FieldId=Word("f0"), SortOrder=Word("Ascending"), ShowHeader=False, ShowFooter=False, ShowBlankLine=False)])
    phase = Thing(2, u"New Work")
    ViewSchedule(70, u"Door list", Definition=Plain(**spec), lists=[50], has={"phase": Plain(AsElementId=lambda: phase.Id)})
    spec["CategoryId"] = NONE
    ViewSchedule(71, u"All kinds", Definition=Plain(**spec), lists=[])
    DOC.Phases = [phase]
    return DOC


class Stop(Exception): pass
def leave(): raise Stop()
SAID, PAGES, ASKED = [], [], []
class Out(object):
    def print_html(s, h): PAGES.append(h)
    def __getattr__(s, n): return lambda *a, **k: None
pyrevit = types.ModuleType("pyrevit")
pyrevit.DB, pyrevit.revit = DB, Plain(doc=None)
pyrevit.script, pyrevit.forms = Plain(get_output=Out, exit=leave), Plain(WPFWindow=object)
sys.modules["pyrevit"] = pyrevit
pyrevit.HOST_APP = None
import poche_dialogs
import poche_doors_revit
poche_dialogs.notice = lambda *a, **k: SAID.append(a)
poche_doors_revit.built_in = lambda i: {-5: MARK, -6: EDITED, -7: Word("ROOM_NAME")}.get(i.Value)
system, diagnostics = types.ModuleType("System"), types.ModuleType("System.Diagnostics")
diagnostics.Process = Plain(Start=lambda *a: None)
work = tempfile.mkdtemp()
os.environ["POCHE_EXCHANGE"] = work


def press(doc, choice=None):
    pyrevit.revit.doc = doc
    del SAID[:], PAGES[:], ASKED[:]
    poche_dialogs.pick = lambda rows, *a, **k: ASKED.append(rows) or choice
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


def saved():
    folder = os.path.join(work, "schedules")
    name = os.listdir(folder)[0]
    with io.open(os.path.join(folder, name), encoding="utf-8") as f:
        text = f.read()
    os.remove(os.path.join(folder, name))
    return name, text


try:
    assert not press(None) and SAID
    assert not press(project()) and [r[2:] for r in ASKED[0]] == [(u"All kinds", u"More than one category"), (u"Door list", u"Doors")]
    assert not os.listdir(work), "closing the list saves nothing"
    d = project()
    d.ActiveView = d.all[70]
    assert press(d) and not ASKED, "the open schedule is taken without asking"
    name, text = saved()
    page, got = PAGES[0], json.loads(text)
    assert name.startswith(u"Schedule Door list ") and u"somebody" not in text and u"somebody" not in page, "no people's names"
    f = dict((x["name"], x) for x in got["fields"])
    assert [x["source"] for x in got["fields"]] == ["built-in", "shared", "project", "shared", "calculated", "built-in", "built-in", "combined", "unknown"]
    assert f[u"Leaf"]["guid"] == "id-leaf" and f[u"Leaf"]["kind"] == u"Family Type: Doors" and f[u"Leaf"]["bound"] == [] and f[u"Leaf"]["group"] == u"group"
    assert f[u"Set"]["bound"] == [u"Doors"] and f[u"Set"]["bound_to"] == u"instance" and f[u"Glass"]["bound_to"] == u"type" and f[u"Glass"]["hidden"]
    assert f[u"Both"]["parts"] == [{"name": u"Leaf", "source": "shared", "guid": "id-leaf", "prefix": u"(", "suffix": u"", "separator": u"-"}]
    assert [F.filter_words(x) for x in got["filters"]] == [u"Leaf parameter exists", u"Glass does not equal Yes", u"Mark does not contain EX"]
    assert got["problems"][0].startswith(u"a filter: ") and got["phase"] == u"New Work" and got["sorting"][0]["field"] == u"Mark"
    fam = dict(((g["family"], g["inside"]), g) for g in got["families"])
    assert sorted(fam) == [(u"(no family)", False), (u"Door <A>", False), (u"Door <A>", True), (u"Door O", False), (u"Door \u00e9", False)]
    a, bare, old, late = [fam[(n, False)] for n in (u"Door <A>", u"Door \u00e9", u"Door O", u"(no family)")]
    assert a["shown"] == 1 and F.why(got, a) == [] and a["fields"]["f1"]["values"] == [[u"Leaf : Steel", 1]] and a["unsure"] == [0, 1, 0]
    assert F.why(got, bare) == [u"The filter \u201cLeaf parameter exists\u201d keeps out all of them."] and bare["fields"]["f2"]["empty"] == 1
    assert [x["name"] for x, _ in F.missing(got, bare)] == [u"Leaf", u"Glass", u"Editor"], "what a filter needs comes first"
    assert old["fields"]["f1"]["namesake"] and sorted(old["fields"]["f1"]["namesake"]) == [u"not shared, instance", u"shared other-id, instance"]
    assert len(F.why(got, old)) == 2 and late["other_phase"] == 1 and late["other_option"] == 1 and len(F.why(got, late)) == 2
    assert not got["disagree"] and not got["not_read"] and "f6" not in a["fields"], "a room's field isn't the family's"
    assert u"Door &lt;A&gt;" in page and u"Shared parameter \u00b7 the family has to bring it" in page and u"id-leaf" in page and u"1 of 5" in page
    if os.environ.get("POCHE_KEEP_PAGE"):
        with io.open(os.environ["POCHE_KEEP_PAGE"], "w", encoding="utf-8") as out:
            out.write(page)
    d = project()
    d.all[70].lists, d.ActiveView = [50, 51], d.all[70]
    d.all[53].GetTypeId = lambda: 1 // 0
    assert press(d)
    got = json.loads(saved()[1])
    assert got["disagree"] == 1 and got["not_read"] == 1 and u"Trust Revit" in PAGES[0], "Revit's own list wins"
    assert press(project(), u"u71") and json.loads(saved()[1])["families"] == [] and u"nothing to compare" in PAGES[0]

    # in an open family: the button's own steps. What it does to the family is tested in test_fields_family.py
    import poche_fields_family as A
    door, said = Plain(IsFamilyDocument=True, Title=u"Door.rfa"), []
    assert press(door) and u"Study the schedule first" in SAID[0][0]
    d = project()
    d.ActiveView = d.all[70]
    assert press(d)                                      # the study it reads
    A.category_of, A.is_shared, added = lambda d: u"Doors", lambda d: True, []
    A.compare = lambda d, study: ([x for x in study["fields"] if x["name"] in (u"Leaf", u"Glass")], [], [u"Sum"])
    A.shown, A.takes_empty, loaded, made = lambda d, f: None, lambda d, all, f: False, set(), []
    A.code_type = lambda d, code: code if code in loaded else None
    A.make_code = lambda app, template, category, code, folder: made.append((code, category, template)) or os.path.join(folder, code + u".rfa")
    good = {"added": [{"name": u"Leaf", "shows": u"C1"}], "broke": None, "at": u"", "undone": False, "kept": True, "file": None}
    A.add = lambda d, fields, codes: added.append(([f["name"] for f in fields], [(f["name"], c) for f, c in codes])) or dict(good)
    poche_dialogs.confirm = lambda *a, **k: said.append((a, k)) or len(said) > 1
    template = os.path.join(work, "t.rft")
    io.open(template, "w").close()
    pyrevit.HOST_APP = Plain(app=Plain(FamilyTemplatePath=u"x"))
    pyrevit.forms.pick_file = lambda **k: template
    typed = {u"Leaf": u"C1"}
    poche_dialogs.fill_in = lambda rows, *a, **k: ASKED.append(rows) or typed
    assert press(door, []) and not made and not added and len(ASKED[0]) == 2, "nothing ticked, nothing done"
    typed[u"Leaf"] = u"C:1"
    assert press(door, [u"Leaf"]) and not made and u"can't be a family's name" in SAID[0][0]
    typed[u"Leaf"] = u"C1"
    assert press(door, [u"Leaf"]) and made == [(u"C1", u"Doors", template)] and not added and SAID[-1][0] == u"Load C1, then click again"
    loaded.add(u"C1")
    assert press(door, [u"Leaf"]) and not added and not SAID and u"Add 1 field to Door.rfa?" == said[0][0][0], "a no changes nothing"
    assert ASKED[1][0][3] == u"C1", "the code is remembered"
    assert u"row of its own" in said[0][0][1] and u"Leaf \u00b7 new, C1" in said[0][1]["detail"] and u"same name: Sum" in said[0][1]["detail"]
    assert press(door, [u"Leaf"]) and added == [([u"Leaf"], [(u"Leaf", u"C1")])] and SAID[0][0] == u"The fields are in"
    reports = [n for n in os.listdir(os.path.join(work, "schedules")) if n.startswith(u"Fields added Door ")]
    assert len(reports) == 1 and reports[0].endswith(u".txt")
    typed[u"Leaf"] = u""
    assert press(door, [u"Leaf"]) and made[-1][0] == u"-" and u"a dash is used" in SAID[-1][1], "Revit won't leave it empty"
    A.takes_empty = lambda d, all, f: True
    assert press(door, [u"Leaf"]) and added[-1] == ([u"Leaf"], [(u"Leaf", u"")]) and u"new, empty" in said[-1][1]["detail"]
    typed[u"Leaf"] = u"C1"
    good.update(added=[], broke=u"no", undone=True, kept=False)
    assert press(door, [u"Leaf"]) and SAID[0][0] == u"It didn't work" and u"as it was" in SAID[0][1]
    A.category_of = lambda d: u"Windows"
    assert press(door) and u"doesn't fit" in SAID[0][0]
    os.environ["POCHE_EXCHANGE"] = os.path.join(work, "a file")
    with io.open(os.environ["POCHE_EXCHANGE"], "w") as out:
        out.write(u"")
    assert press(project(), u"u70") and u"The file couldn" in PAGES[0] and u"1 of 5" in PAGES[0]
finally:
    shutil.rmtree(work)
source = u"".join(io.open(p, encoding="utf-8").read() for p in (BUTTON, os.path.join(ROOT, "lib", "poche_fields.py"), os.path.join(ROOT, "lib", "poche_fields_revit.py")))
assert not [w for w in (u"Transaction(", u".Set(", u"LoadFamily(", u"EditFamily(", u"AddField(", u"SetFilter") if w in source], "read only"
print("STUDY SCHEDULE PASSED")
