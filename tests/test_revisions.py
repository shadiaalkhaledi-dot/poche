# -*- coding: utf-8 -*-
"""Combine Revisions: the plan, then the whole button on a fake Revit model. Run: python tests/test_revisions.py"""
import io, os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_revisions as R  # noqa: E402

revs = {"1": {"issued": True}, "2": {"issued": False}, "3": {"issued": False}, "4": {"issued": False}}
clouds = [{"id": "c1", "rev": "2", "sheets": ["A"]}, {"id": "c2", "rev": "3", "sheets": ["A", "B"]},
          {"id": "c3", "rev": "3", "sheets": ["C"]}, {"id": "c4", "rev": "4", "sheets": []},
          {"id": "c5", "rev": "1", "sheets": ["A"]}]
extra = {"A": ["2"], "B": ["2", "4"], "C": []}

# whole project: 2 and 3 into 4
p = R.plan(revs, clouds, extra, ["2", "3"], "4")
assert sorted(p["clouds"]) == ["c1", "c2", "c3"] and p["per_sheet"] == {"A": 2, "B": 1, "C": 1}
assert p["extra"] == {"A": ["4"], "B": ["4"]}                 # replaced, no duplicate 4 on B
assert p["unissue"] == [] and sorted(p["emptied"]) == ["2", "3"]
# into an issued revision: it must be opened, and the target never counts as a source
p = R.plan(revs, clouds, extra, ["2", "1"], "1")
assert p["clouds"] == ["c1"] and p["unissue"] == ["1"]
# an issued source is opened too
p = R.plan(revs, clouds, extra, ["1"], "2")
assert p["clouds"] == ["c5"] and p["unissue"] == ["1"]
# only sheet C: c3 moves, c2 (A+B) doesn't; nothing deleted in sheet scope
p = R.plan(revs, clouds, extra, ["3"], "4", sheets=["C"])
assert p["clouds"] == ["c3"] and p["emptied"] == [] and p["extra"] == {}
# sheet B: c2 moves and also shows on A (shared view)
p = R.plan(revs, clouds, extra, ["3", "2"], "4", sheets=["B"])
assert p["clouds"] == ["c2"] and p["elsewhere"] == {"c2": ["A"]} and p["extra"] == {"B": ["4"]}
# a source still on a sheet list outside the scope is not emptied
p = R.plan(revs, clouds, {"A": ["2"], "Z": ["2"]}, ["2"], "4", sheets=["A"])
assert p["emptied"] == []
assert R.plan(revs, clouds, extra, ["2", "3"], "4", held=["2"])["emptied"] == ["3"]
print("REVISIONS PLAN PASSED")

# ---- the whole button on a fake model ---------------------------------------------------------
class EID:
    def __init__(s, v): s.v = v
    def ToString(s): return str(s.v)
    def __eq__(s, o): return isinstance(o, EID) and o.v == s.v
    def __hash__(s): return hash(s.v)
TX = {"open": False}
class Rev:
    def __init__(s, i, seq, desc, issued=False):
        s.Id, s.SequenceNumber, s.Description, s.RevisionDate, s._issued = EID(i), seq, desc, "2026-0%d-01" % seq, issued
        s.RevisionNumber = str(seq)
    @property
    def Issued(s): return s._issued
    @Issued.setter
    def Issued(s, v): assert TX["open"]; s._issued = v
class Cloud:
    def __init__(s, i, rev, sheets, owner=900):
        s.Id, s._rev, s._sheets, s.OwnerViewId = EID(i), EID(rev), [EID(x) for x in sheets], EID(owner)
    @property
    def RevisionId(s): return s._rev
    @RevisionId.setter
    def RevisionId(s, v):
        assert TX["open"]
        assert not REVS[v.v].Issued and not REVS[s._rev.v].Issued, "Revit refuses clouds on an issued revision"
        s._rev = v
    def GetSheetIds(s): return s._sheets
class Sheet:
    def __init__(s, i, num, extra=()):
        s.Id, s.SheetNumber, s.Name, s.IsPlaceholder, s._extra = EID(i), num, "Sheet " + num, False, [EID(x) for x in extra]
    def GetAdditionalRevisionIds(s): return s._extra
    def SetAdditionalRevisionIds(s, ids): assert TX["open"]; s._extra = list(ids)
REVS = {1: Rev(1, 1, "Bid", issued=True), 2: Rev(2, 2, "Working A"), 3: Rev(3, 3, "Working B"), 4: Rev(4, 4, "Addendum 1")}
CLOUDS = [Cloud(11, 2, [101]), Cloud(12, 3, [101, 102]), Cloud(13, 3, [103]), Cloud(14, 2, [101], owner=901)]
SHEETS = [Sheet(101, "A101", [2]), Sheet(102, "A102"), Sheet(103, "A103")]
DELETED = []
class Doc:
    def GetElement(s, i):
        if i.v == 900: return types.SimpleNamespace(ViewType="FloorPlan")
        if i.v == 901: return types.SimpleNamespace(ViewType="Legend")
        return REVS.get(i.v)
    def Delete(s, ids): assert TX["open"]; DELETED.extend(x.v for x in ids)
class FEC:
    def __init__(s, d): pass
    def OfClass(s, c): return CLOUDS if c is RevisionCloud else SHEETS
class RevisionCloud: pass
class ViewSheet: pass
class Transaction:
    def __init__(s, d, n): pass
    def Start(s): TX["open"] = True
    def Commit(s): TX["open"] = False
    def HasStarted(s): return True
    def HasEnded(s): return not TX["open"]
    def RollBack(s): TX["open"] = False
DB = types.SimpleNamespace(Revision=types.SimpleNamespace(GetAllRevisionIds=lambda d: [r.Id for r in REVS.values()]),
                           RevisionCloud=RevisionCloud, ViewSheet=ViewSheet, FilteredElementCollector=FEC,
                           Transaction=Transaction, ElementId=EID, ViewType=types.SimpleNamespace(Legend="Legend"))
class Exit(Exception): pass
class Out:
    def print_html(s, h): s.h = h
pr = types.ModuleType("pyrevit"); pr.DB = DB; pr.revit = types.SimpleNamespace(doc=Doc())
pr.script = types.SimpleNamespace(get_output=lambda: Out(), exit=lambda: (_ for _ in ()).throw(Exit()))
sys.modules["pyrevit"] = pr
gen = types.ModuleType("System.Collections.Generic"); gen.List = types.SimpleNamespace(__getitem__=None)
class _L:
    def __getitem__(s, t): return list
gen.List = _L()
sys.modules["System"] = types.ModuleType("System"); sys.modules["System.Collections"] = types.ModuleType("System.Collections")
sys.modules["System.Collections.Generic"] = gen
ui = types.ModuleType("poche_ui")
for n in ("setup", "esc", "glyph", "dot", "header", "stats", "footer"):
    setattr(ui, n, lambda *a, **k: u"")
sys.modules["poche_ui"] = ui
D = types.ModuleType("poche_dialogs"); ANS = []; SEEN = {}
D.pick = lambda rows, title, **kw: (SEEN.setdefault(title, rows), ANS.pop(0))[1]
D.choose = lambda title, opts, **kw: (SEEN.setdefault(title, (opts, kw.get("message"))), ANS.pop(0))[1]
D.notice = lambda title, msg, **kw: SEEN.setdefault("notice", (title, msg))
sys.modules["poche_dialogs"] = D
src = io.open(os.path.join(HERE, "..", "Poche.tab", "Sheets.panel", "Revisions.pulldown", "Combine Revisions.pushbutton",
                           "script.py"), encoding="utf-8").read()
# Working A and Working B into Bid (issued), whole project, delete the emptied ones
ANS[:] = ["1", ["2", "3"], "all", "go_del"]
try:
    exec(compile(src, "Combine Revisions", "exec"), {"__name__": "__main__", "__file__": "x"})
except Exit:
    pass
assert [c._rev.v for c in CLOUDS] == [1, 1, 1, 2], [c._rev.v for c in CLOUDS]   # legend cloud untouched
assert [x.v for x in SHEETS[0]._extra] == [1]
assert REVS[1].Issued is True and not TX["open"]
assert DELETED == [3], DELETED          # Working A keeps its legend sample cloud, so it is NOT deleted
print("COMBINE REVISIONS PASSED", SEEN["notice"])
