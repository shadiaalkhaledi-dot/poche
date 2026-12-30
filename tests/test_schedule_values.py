# -*- coding: utf-8 -*-
"""Schedule Values (lib/poche_schedule_values.py) with every name and id made up: the button end to end on a fake project and a fake family, then the
family side in the Revit simulator. Passing here never means that it works in Revit. It runs in IronPython 2.7 too, without the simulator part."""
from __future__ import print_function
import io, json, os, shutil, sys, tempfile, types
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
LIB = os.path.join(ROOT, "lib")
sys.path.insert(0, LIB)
BUTTON = os.path.join(ROOT, "Poche.tab", "Families.panel", "Schedule Values.pushbutton", "script.py")
TEXT, MATERIAL = u"autodesk.spec:spec.string-2.0.0", u"autodesk.spec.aec:material-1.0.0"


class Plain(object):
    def __init__(s, **k): s.__dict__.update(k)
class EID(object):
    def __init__(s, v): s.v = v
    def __str__(s): return str(s.v)
    ToString = __unicode__ = __str__
EID.InvalidElementId = EID(-1)
class Material(object):
    def __init__(s, i, name): s.Id, s.Name = EID(i), name
class Param(object):
    IsShared, IsReadOnly, IsDeterminedByFormula = True, False, False
    def __init__(s, guid, v, doc=None): s.GUID, s.v, s.doc = guid, v, doc
    def AsString(s): return s.v
    def AsElementId(s): return s.v
    def Set(s, v): s.v = v; return s.doc.takes
class Doc(object):
    IsFamilyDocument, Title, takes, commits, log = False, u"Sample", True, True, ()
    def __init__(s): s.all, s.log = {}, []
    def GetElement(s, i): return s.all.get(i.v)
    def Regenerate(s): pass
class Collector(object):
    def __init__(s, d): s.d = d
    def OfClass(s, c): return [e for e in s.d.all.values() if isinstance(e, c)]
class Change(object):
    """a transaction that puts every value and name back"""
    def __init__(s, d, name): s.d, s.on = d, "none"
    def Start(s):
        s.on, s.was = "Started", [(p, "v", p.v) for e in s.d.all.values() for p in getattr(e, "Parameters", [])]
        s.was += [(m, "Name", m.Name) for m in s.d.all.values() if isinstance(m, Material)]
    def GetStatus(s): return s.on
    def GetFailureHandlingOptions(s): return Plain(SetClearAfterRollback=lambda x: x)
    def RollBack(s, *a):
        for o, k, v in s.was: setattr(o, k, v)
        s.on = "RolledBack"; s.d.log.append("undone"); return s.on
    def Commit(s):
        if not s.d.commits: return s.RollBack()
        s.on = "Committed"; s.d.log.append("kept"); return s.on
DB = Plain(ElementId=EID, Material=Material, FilteredElementCollector=Collector, Transaction=Change,
           TransactionStatus=Plain(Started="Started", Committed="Committed", RolledBack="RolledBack"))


def field(name, guid, kind, **more):
    return dict({"name": name, "guid": guid, "heading": name.upper(), "hidden": False, "of": "Instance", "source": "shared", "kind_id": kind}, **more)


FIELDS = [field(u"Stuff", u"id-stuff", TEXT), field(u"Skin", u"id-skin", MATERIAL), field(u"Edge", u"id-edge", MATERIAL), field(u"Wide", u"id-wide", u"autodesk.spec.aec:length-2.0.1"),
          field(u"Hid", u"id-hid", TEXT, hidden=True), field(u"Own", None, TEXT, source="project")]


def project():
    d = Doc()
    for i, n in ((1, u"01_Old"), (2, u"Other")):
        d.all[i] = Material(i, n)
    for i, words in ((10, u"AA"), (11, u"BB")):
        d.all[i] = Plain(Id=EID(i), Category=Plain(Name=u"Doors"), Parameters=[Param(u"ID-stuff", words, d), Param(u"id-skin", EID(1), d),
                         Param(u"id-edge", EID(2), d), Param(u"id-hid", u"", d)])
    d.all[12] = Plain(Id=EID(12), Category=Plain(Name=u"Doors"), SuperComponent=d.all[10])
    d.all[13] = Plain(Id=EID(13), Category=Plain(Name=u"Walls"), Parameters=[])
    return d


def has(d, i):
    a, b, c = [p.v for p in d.all[i].Parameters[:3]]
    return [a, d.all[b.v].Name if b.v in d.all else None, d.all[c.v].Name]


SAID, ASKED, YES, TYPED = [], [], [], {}
pyrevit = types.ModuleType("pyrevit")
pyrevit.DB, pyrevit.revit, pyrevit.HOST_APP = DB, Plain(doc=None), None
pyrevit.script, pyrevit.forms = Plain(), Plain(WPFWindow=object)
sys.modules["pyrevit"] = pyrevit
import poche_dialogs
import poche_fields_family as A
poche_dialogs.notice = lambda *a, **k: SAID.append((a, k))
poche_dialogs.confirm = lambda *a, **k: ASKED.append((a, k)) or YES[0]
poche_dialogs.fill_in = lambda rows, *a, **k: ROWS.append(rows) or (None if TYPED is None else dict(((r[0], r[3]) for r in rows), **TYPED))
ROWS = []


def press(doc, picked=(), yes=True, **typed):
    del SAID[:], ASKED[:], ROWS[:]
    TYPED.clear()
    TYPED.update(("id-" + k, v) for k, v in typed.items())
    YES[:] = [yes]
    pyrevit.revit.doc, pyrevit.revit.uidoc = doc, Plain(Selection=Plain(GetElementIds=lambda: [EID(i) for i in picked]))
    with io.open(BUTTON, encoding="utf-8") as f:
        code = f.read().replace(u"# -*- coding: utf-8 -*-", u"", 1)
    exec(compile(code, BUTTON, "exec"), {"__file__": BUTTON, "__name__": "__main__"})
    return SAID[-1][0][0] if SAID else None


work = tempfile.mkdtemp()
os.environ["POCHE_EXCHANGE"] = work
try:
    assert press(None) == u"Open a project first"
    assert press(project(), [10]) == u"Study the schedule first"
    folder = os.path.join(work, "schedules")
    os.makedirs(folder)
    with io.open(os.path.join(folder, "a.json"), "w", encoding="utf-8") as f:
        f.write(u"" + json.dumps({"format": u"poche-schedule/1", "schedule": u"List", "model": u"M", "read": u"2026-01-01 10:00", "category": u"Doors", "fields": FIELDS}))
    assert press(project()) == press(project(), [10, 13]) == u"Select it first" and press(project(), [13]).startswith(u"No studied schedule")

    d = project()
    assert press(d, [12]) == u"Nothing changed" and not d.log and not ASKED, "a part stands for the whole one"
    assert [(r[0], r[3]) for r in ROWS[0]] == [(u"id-stuff", u"AA"), (u"id-skin", u"01_Old"), (u"id-edge", u"Other")]
    assert press(d, [10], yes=False, stuff=u"CC") is None and has(d, 10)[0] == u"AA" and not d.log, "a no changes nothing"
    assert press(d, [10], stuff=u"CC", skin=u"M1") == u"It's changed" and has(d, 10) == [u"CC", u"M1", u"Other"] and d.log == ["kept"]
    assert has(d, 11) == [u"BB", u"M1", u"Other"] and u"01_Old is renamed to M1" in ASKED[0][1]["detail"] and u"Everything else" in ASKED[0][0][1]
    assert [n for n in os.listdir(folder) if n.startswith(u"Values set ")]
    assert press(d, [10], skin=u"Other") == u"It's changed" and has(d, 10)[1] == u"Other" and d.all[1].Name == u"M1" and u"Everything else" not in ASKED[0][0][1]
    assert press(d, [10, 11]) == u"Nothing changed" and ROWS[0][0][3] == u"" and u"not all the same" in ROWS[0][0][2], "different ones are left alone"
    assert press(d, [10, 11], stuff=u"DD") == u"It's changed" and has(d, 10)[0] == has(d, 11)[0] == u"DD"
    assert press(d, [10, 11], skin=u"New") == u"That can't be done yet" and u"several materials" in SAID[0][0][1]
    assert press(d, [10], skin=u"") == u"It's changed" and has(d, 10)[1] is None
    assert press(d, [10], skin=u"New") == u"That can't be done yet" and u"no material" in SAID[0][0][1]
    d = project()
    assert press(d, [10], skin=u"a:b") == press(d, [10], skin=u"New", edge=u"01_Old") == u"That can't be done yet" and not d.log
    d.all[10].Parameters[2].v = EID(1)
    assert press(d, [10], skin=u"X", edge=u"Y") == u"That can't be done yet" and u"both" in SAID[0][0][1]
    assert press(d, [10], skin=u"X", edge=u"X") == u"It's changed" and has(d, 10)[1:] == [u"X", u"X"]
    for how in ("takes", "commits"):
        d = project()
        setattr(d, how, False)
        assert press(d, [10], stuff=u"CC", skin=u"M1") == u"It didn't work" and u"undone" in SAID[0][0][1] and has(d, 10) == [u"AA", u"01_Old", u"Other"]
    d = project()
    d.all[10].Parameters[0].IsReadOnly = True
    assert press(d, [10]) and [r[0] for r in ROWS[0]] == [u"id-skin", u"id-edge"], "what can't be changed isn't shown"

    # an open family: the starting value, in every type
    d = project()
    values = d.all[10].Parameters
    class Type(object):
        def __init__(s, words): s.has = dict((p.GUID, p.v) for p in values); s.has[values[0].GUID] = words
        def AsString(s, p): return s.has[p.GUID]
        AsElementId = AsString
    fm = Plain(Types=[Type(u"AA"), Type(u"AA")], GetParameters=lambda: values)
    fm.CurrentType = first = fm.Types[1]
    fm.Set = lambda p, v: fm.CurrentType.has.update({p.GUID: v})
    d.IsFamilyDocument, d.FamilyManager = True, fm
    A.category_of = lambda d: u"Doors"
    assert press(d, stuff=u"CC") == u"It's changed" and [t.has[u"ID-stuff"] for t in fm.Types] == [u"CC", u"CC"] and fm.CurrentType is first
    assert u"counts for new ones" in ASKED[0][0][1]
    print("SCHEDULE VALUES PASSED")

    # the family side again, on the simulator's stand-in for Revit
    if sys.version_info[0] > 2:
        sys.path.insert(0, os.path.join(HERE, "simulator"))
        import simulate
        if simulate.data_folder() is None:
            print("SIMULATOR PART SKIPPED: no call list here. Set POCHE_SIM_DATA (see tests/simulator/README.md)")
            sys.exit(0)
        import hosts
        import leaves
        CALLS, TEMPLATES = simulate.data()
        GO = os.path.join(work, "go.py")
        with io.open(GO, "w", encoding="utf-8") as f:
            f.write(u"import poche_fields_family as A\nimport poche_schedule_values as V\nfrom pyrevit import DB\nA.GROUPS = A.GROUPS[:3]\nA.add(DOC, FIELDS)\n"
                    u"t = DB.Transaction(DOC, 'x')\nt.Start()\nm = DB.Material.Create(DOC, u'Old')\nDOC.FamilyManager.Set(A._find(DOC.FamilyManager, FIELDS[1]['guid']), m)\nt.Commit()\n"
                    u"place = V.Family(DOC)\nBEFORE = [n for _, n in V.read(place, FIELDS)]\nw, r = V.plan(place, [(FIELDS[0], u'CC'), (FIELDS[1], u'M1')])\n"
                    u"DONE = V.change(place, w, r)\nAFTER = [n for _, n in V.read(V.Family(DOC), FIELDS)]\n")
        def go(**change):
            sim = hosts.new_sim(CALLS, TEMPLATES["Generic Models"], "pyrevit")
            sim.state = leaves.door(TEMPLATES)
            for k, v in change.items(): setattr(sim, k, v)
            names = {"DOC": sim.document, "FIELDS": [dict(field(n, u"00000000-0000-4000-8000-%012d" % i, k), bound=[], group=u"Construction", kind=n)
                                                     for i, (n, k) in enumerate(((u"Stuff", TEXT), (u"Skin", MATERIAL)))]}
            result = hosts.run_script(GO, sim, [LIB], names, watch=os.path.join(LIB, "poche_schedule_values.py"))
            if "AFTER" not in names: raise result.error
            assert not sim.open, "a transaction is still open"
            return names
        n = go()
        assert n["BEFORE"][1] == [u"Old"] and n["DONE"]["kept"] and not n["DONE"]["broke"] and n["AFTER"] == [[u"CC"], [u"M1"]], (n["BEFORE"], n["DONE"], n["AFTER"])
        n = go(deny=lambda where, args: "no" if where == "FamilyManager.Set" and args[1] == u"CC" else None)
        assert n["DONE"]["undone"] and n["DONE"]["broke"] and n["AFTER"] == n["BEFORE"], "all or nothing"
        print("AND IN THE SIMULATOR")
finally:
    shutil.rmtree(work)
