# -*- coding: utf-8 -*-
"""Rename Views end to end on a fake Revit model: two runs (second with a changed prefix and a
read-only Title on Sheet). Run: python tests/test_rename_views.py"""
import os, sys, types, io
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
class EID:
    def __init__(s, v): s.v = v
    def ToString(s): return str(s.v)
    def __eq__(s, o): return isinstance(o, EID) and o.v == s.v
    def __ne__(s, o): return not s == o
    def __hash__(s): return hash(s.v)
EID.InvalidElementId = EID(-1)
class Param:
    def __init__(s, v, ro=False): s.v, s.IsReadOnly = v, ro
    def AsString(s): return s.v
    def Set(s, v):
        assert TX["open"], "Set outside a transaction"; s.v = v
class View:
    def __init__(s, i, name, title="", vt="FloorPlan", ro=False):
        s.Id, s._name, s.ViewType, s.title = EID(i), name, vt, Param(title, ro)
    @property
    def Name(s): return s._name
    @Name.setter
    def Name(s, v):
        assert TX["open"], "rename outside a transaction"
        assert v.upper() not in [x._name.upper() for x in VIEWS if x is not s], "duplicate name " + v
        s._name = v
    def get_Parameter(s, b): return s.title
class Sheet(View):
    def __init__(s, i, num, col, vps):
        View.__init__(s, i, "Sheet " + num, vt="DrawingSheet"); s.SheetNumber, s.IsPlaceholder = num, False
        s.SheetCollectionId, s.vps = (EID(col) if col else EID.InvalidElementId), vps
    def GetAllViewports(s): return [EID(1000 + v) for v in s.vps]
class Coll:
    def __init__(s, i, n): s.Id, s.Name = EID(i), n
VIEWS = [View(1, "LEVEL 2 - FLOOR PLAN"), View(2, "SECTION A", title="BUILDING SECTION"),
         View(3, "QT5C - ENLARGED PLAN"), View(4, "LEGEND", vt="Legend"), View(5, "DETAIL 1"),
         View(6, "QT5C - LEVEL 2 - FLOOR PLAN"), View(7, "ROOF PLAN", ro=True)]   # 6 is NOT on a sheet: name taken
SHEETS = [Sheet(100, "A101", 50, [1, 2, 3, 4]), Sheet(101, "A201", 51, [5, 4]), Sheet(102, "A301", None, [7])]
COLS = {50: Coll(50, "90% REVIEW - ZONE 5C"), 51: Coll(51, "90% REVIEW - ZONE 6C")}
VP = dict((1000 + v.Id.v, types.SimpleNamespace(ViewId=v.Id)) for v in VIEWS)
class Doc:
    Title = "PROJ"
    def GetElement(s, i):
        v = i.v
        if v in COLS: return COLS[v]
        if v in VP: return VP[v]
        return next((x for x in VIEWS + SHEETS if x.Id.v == v), None)
TX = {"open": False}
class Transaction:
    def __init__(s, d, n): pass
    def Start(s): TX["open"] = True
    def Commit(s): TX["open"] = False
    def HasStarted(s): return True
    def HasEnded(s): return not TX["open"]
    def RollBack(s): TX["open"] = False
class FEC:
    def __init__(s, d): pass
    def OfClass(s, k): return list(SHEETS) if k is ViewSheet else list(VIEWS) + list(SHEETS)
class ViewSheet: pass
DB = types.SimpleNamespace(FilteredElementCollector=FEC, ViewSheet=ViewSheet, View=View, Transaction=Transaction,
     ElementId=EID, ViewType=types.SimpleNamespace(Legend="Legend"),
     BuiltInParameter=types.SimpleNamespace(VIEW_DESCRIPTION="vd"))
class Exit(Exception): pass
cfg_store = {}
class Cfg:
    def get_option(s, k, d): return cfg_store.get(k, d)
    def set_option(s, k, v): cfg_store[k] = v
class Out:
    def print_html(s, h): s.h = h
    def clear(s): pass
OUT = Out()
script = types.SimpleNamespace(get_output=lambda: OUT, get_config=lambda: Cfg(), save_config=lambda: None,
                               exit=lambda: (_ for _ in ()).throw(Exit()))
pr = types.ModuleType("pyrevit"); pr.DB = DB; pr.script = script; pr.revit = types.SimpleNamespace(doc=Doc())
sys.modules["pyrevit"] = pr
ui = types.ModuleType("poche_ui")
for n in ("setup", "esc", "glyph", "dot", "header", "stats", "footer"):
    setattr(ui, n, lambda *a, **k: u"")
sys.modules["poche_ui"] = ui
D = types.ModuleType("poche_dialogs"); SEEN = {}
def fill_in(rows, title, **kw):
    SEEN["rows"] = rows
    SEEN["example"] = kw["example"](rows[0][0], u"QT5C")
    return {u"90% REVIEW - ZONE 5C": u"QT5C", u"90% REVIEW - ZONE 6C": u" QT{6}C ", u"(no sheet collection)": u""}
D.fill_in = fill_in; D.confirm = lambda *a, **k: True
def _n(*a, **k):
    SEEN.setdefault("notice", a); D.notice_last = a
D.notice = _n
sys.modules["poche_dialogs"] = D
sys.modules["poche_schedule"] = types.ModuleType("poche_schedule")   # no naming system: suggest() falls back
src = io.open(os.path.join(HERE, "..", "Poche.tab", "Sheets.panel", "Rename Views.pushbutton", "script.py"), encoding="utf-8").read()
try:
    exec(compile(src, "Rename Views", "exec"), {"__name__": "__main__", "__file__": "x"})
except Exit:
    pass
SHEETS[2].SheetCollectionId = EID(50)
D.fill_in = lambda rows, title, **kw: {u"90% REVIEW - ZONE 5C": u"Z5C", u"90% REVIEW - ZONE 6C": u"QT6C"}
try:
    exec(compile(src, "Rename Views", "exec"), {"__name__": "__main__", "__file__": "x"})
except Exit:
    pass
names = dict((v.Id.v, (v.Name, v.title.v)) for v in VIEWS)
assert names[1] == (u"Z5C - LEVEL 2 - FLOOR PLAN (2)", u"LEVEL 2 - FLOOR PLAN"), names[1]   # taken name: (2); title copied
assert names[2] == (u"Z5C - SECTION A", u"BUILDING SECTION")                       # existing title kept
assert names[3] == (u"Z5C - ENLARGED PLAN", u"QT5C - ENLARGED PLAN")               # old prefix replaced; title = what printed
assert names[4] == (u"LEGEND", u"")                                                 # legends untouched
assert names[5] == (u"QT6C - DETAIL 1", u"DETAIL 1")                               # {} taken out of the prefix
assert names[6] == (u"QT5C - LEVEL 2 - FLOOR PLAN", u"")                            # not on a sheet: untouched
assert names[7] == (u"ROOF PLAN", u"")                                              # read-only title: not renamed
assert D.notice_last[0] == u"3 views renamed" and u"1 could not" in D.notice_last[1]
assert not TX["open"]
# a prefix with an accent is still there the next time
D.fill_in = lambda rows, title, **kw: {u"90% REVIEW - ZONE 5C": u"\u00c9T5", u"90% REVIEW - ZONE 6C": u"QT6C"}
for again in (1, 2):
    try:
        exec(compile(src, "Rename Views", "exec"), {"__name__": "__main__", "__file__": "x"})
    except Exit:
        pass
    D.fill_in = lambda rows, title, **kw: SEEN.update(again=rows)
assert any(u"\u00c9T5" in r for r in SEEN["again"]), SEEN["again"]
print("RENAME VIEWS PASSED")
