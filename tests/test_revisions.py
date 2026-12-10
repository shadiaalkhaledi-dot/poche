# -*- coding: utf-8 -*-
"""Combine Clouds / Wrap Clouds: the pure part, then both buttons on a fake Revit model.
The rule that matters most: existing clouds and revisions are never deleted, moved or re-assigned.
Run: python tests/test_revisions.py"""
import io, os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_revisions as R  # noqa: E402

clouds = [{"id": "c1", "rev": "1", "view": "V1", "sheets": ["A"]},
          {"id": "c2", "rev": "2", "view": "V1", "sheets": ["A"]},
          {"id": "c3", "rev": "3", "view": "V1", "sheets": ["A"]},
          {"id": "c4", "rev": "2", "view": "V2", "sheets": ["B"]},
          {"id": "c5", "rev": "4", "view": "V1", "sheets": ["A"]},
          {"id": "c6", "rev": "1", "view": "SA", "sheets": ["A"]}]          # drawn on sheet A itself
g = R.group(clouds, ["1", "2", "3"])
assert g["order"] == ["V1", "V2", "SA"] and g["views"]["V1"] == ["c1", "c2", "c3"]
assert g["revs"]["V1"] == ["1", "2", "3"] and g["per_sheet"] == {"A": 2, "B": 1}
g = R.group(clouds, ["2"], sheets=["B"])
assert g["order"] == ["V2"] and g["views"] == {"V2": ["c4"]}
assert R.group(clouds, ["9"])["order"] == []
assert R.box([(0, 0), (2, 1), (1, 3)], 0.5) == (-0.5, -0.5, 2.5, 3.5)
assert R.corners((0, 0, 2, 3)) == [(0, 0), (2, 0), (2, 3), (0, 3)]
w, h = R.paper_mm((0, 0, 100 / 304.8 * 50, 40 / 304.8 * 50), 50)
assert round(w) == 100 and round(h) == 40
assert abs(R.pad_ft(100) - 5 / 304.8 * 100) < 1e-9 and abs(R.pad_ft(0) - 5 / 304.8) < 1e-9
print("REVISIONS PLAN PASSED")


# ---- both buttons on a fake model ---------------------------------------------------------------
class EID:
    def __init__(s, v): s.v = v
    def ToString(s): return str(s.v)
    def __eq__(s, o): return isinstance(o, EID) and o.v == s.v
    def __hash__(s): return hash(s.v)
class XYZ:
    def __init__(s, x, y, z): s.X, s.Y, s.Z = x, y, z
    def DotProduct(s, o): return s.X * o.X + s.Y * o.Y + s.Z * o.Z
    def Multiply(s, f): return XYZ(s.X * f, s.Y * f, s.Z * f)
    def Add(s, o): return XYZ(s.X + o.X, s.Y + o.Y, s.Z + o.Z)
class Seg:
    def __init__(s, a, b): s.a, s.b = a, b
    def Tessellate(s): return [s.a, s.b]
TX = {"open": False}
class Rev:
    def __init__(s, i, seq, desc, issued=False):
        s.Id, s.SequenceNumber, s.Description, s.RevisionDate, s._issued = EID(i), seq, desc, "2026-0%d-01" % seq, issued
    @property
    def Issued(s): return s._issued
    @Issued.setter
    def Issued(s, v): assert TX["open"]; s._issued = v
class Param:
    def __init__(s, v=None): s.v, s.IsReadOnly = v, False
    @property
    def HasValue(s): return s.v is not None
    def AsString(s): return s.v
    def Set(s, v): assert TX["open"]; s.v = v
class Cloud:
    def __init__(s, i, rev, view, sheets, box, comment=None):
        s.Id, s.OwnerViewId, s._sheets, s._typ = EID(i), EID(view), [EID(x) for x in sheets], EID(77)
        s._rev = EID(rev)
        x0, y0, x1, y1 = box
        s._curves = [Seg(XYZ(x0, y0, 10), XYZ(x1, y0, 10)), Seg(XYZ(x1, y0, 10), XYZ(x1, y1, 10)),
                     Seg(XYZ(x1, y1, 10), XYZ(x0, y1, 10)), Seg(XYZ(x0, y1, 10), XYZ(x0, y0, 10))]
        s._p = Param(comment)
    @property
    def RevisionId(s): return s._rev
    @RevisionId.setter
    def RevisionId(s, v): raise AssertionError("an existing cloud was re-assigned")
    def GetSheetIds(s): return s._sheets
    def GetSketchCurves(s): return list(s._curves)
    def GetTypeId(s): return s._typ
    def ChangeTypeId(s, t): assert TX["open"]; s._typ = t
    def get_Parameter(s, bip): return s._p
class View:
    ViewType = "FloorPlan"
    def __init__(s, i, name, scale):
        s.Id, s.Name, s.Scale = EID(i), name, scale
        s.RightDirection, s.UpDirection, s.ViewDirection = XYZ(1, 0, 0), XYZ(0, 1, 0), XYZ(0, 0, 1)
class Sheet(View):
    ViewType = "DrawingSheet"
    def __init__(s, i, num):
        View.__init__(s, i, "Sheet " + num, 1)
        s.SheetNumber, s.IsPlaceholder = num, False
class Legend(View):
    ViewType = "Legend"
NEWC = []
def create_cloud(doc, view, rid, curves):
    assert TX["open"] and not REVS[rid.v].Issued, "Revit refuses new clouds on an issued revision"
    c = Cloud(500 + len(NEWC), rid.v, view.Id.v, [], (0, 0, 0, 0))
    c._typ, c._curves, c._p = EID(1), list(curves), Param()
    c.view = view
    NEWC.append(c)
    CLOUDS_ALL.append(c)
    return c
def create_rev(doc):
    assert TX["open"]
    r = Rev(len(REVS) + 1, len(REVS) + 1, "")
    REVS[r.Id.v] = r
    return r
class RevisionCloud:
    Create = staticmethod(create_cloud)
class Line:
    CreateBound = staticmethod(lambda a, b: Seg(a, b))
class Transaction:
    def __init__(s, d, n): pass
    def Start(s): TX["open"] = True
    def Commit(s): TX["open"] = False
    def HasStarted(s): return True
    def HasEnded(s): return not TX["open"]
    def RollBack(s): TX["open"] = False
class Doc:
    def GetElement(s, i): return ELEMS.get(i.v)
    def Delete(s, ids): raise AssertionError("something was deleted")
class FEC:
    def __init__(s, d): pass
    def OfClass(s, c): return list(CLOUDS_ALL) if c is RevisionCloud else [e for e in ELEMS.values() if isinstance(e, Sheet)]
DB = types.SimpleNamespace(
    Revision=types.SimpleNamespace(GetAllRevisionIds=lambda d: [r.Id for r in sorted(REVS.values(), key=lambda r: r.SequenceNumber)],
                                   Create=create_rev),
    RevisionCloud=RevisionCloud, ViewSheet=Sheet, FilteredElementCollector=FEC, Transaction=Transaction,
    ElementId=EID, Curve=object, Line=Line, ViewType=types.SimpleNamespace(Legend="Legend"),
    BuiltInParameter=types.SimpleNamespace(ALL_MODEL_INSTANCE_COMMENTS=1))
class Exit(Exception): pass
class Out:
    def print_html(s, h): s.h = h
pr = types.ModuleType("pyrevit"); pr.DB = DB; pr.revit = types.SimpleNamespace(doc=Doc())
pr.script = types.SimpleNamespace(get_output=lambda: Out(), exit=lambda: (_ for _ in ()).throw(Exit()))
sys.modules["pyrevit"] = pr
class _L:
    def __getitem__(s, t):
        class L(list):
            Add = list.append
        return L
gen = types.ModuleType("System.Collections.Generic"); gen.List = _L()
sys.modules["System"] = types.ModuleType("System"); sys.modules["System.Collections"] = types.ModuleType("System.Collections")
sys.modules["System.Collections.Generic"] = gen
ui = types.ModuleType("poche_ui")
for n in ("setup", "esc", "glyph", "dot", "header", "stats", "footer"):
    setattr(ui, n, lambda *a, **kw: u"")
sys.modules["poche_ui"] = ui
D = types.ModuleType("poche_dialogs"); ANS = []; SEEN = {}
D.pick = lambda rows, title, **kw: (SEEN.__setitem__(title, rows), ANS.pop(0))[1]
D.choose = lambda title, opts, **kw: (SEEN.__setitem__("confirm", kw.get("message")), ANS.pop(0))[1]
D.notice = lambda title, msg, **kw: SEEN.__setitem__("notice", (title, msg, kw.get("detail")))
sys.modules["poche_dialogs"] = D
PANEL = os.path.join(HERE, "..", "Poche.tab", "Sheets.panel", "Revisions.pulldown")


def reset():
    global REVS, ELEMS, CLOUDS_ALL, NEWC
    REVS = {1: Rev(1, 1, "Bid", issued=True), 2: Rev(2, 2, "Working A"), 3: Rev(3, 3, "Working B"), 4: Rev(4, 4, "Addendum")}
    ELEMS = dict((r.Id.v, r) for r in REVS.values())
    for v in (View(900, "L1 PLAN", 100), View(901, "L2 PLAN", 50), Sheet(101, "A101"), Sheet(102, "A102"), Legend(902, "KEY", 1)):
        ELEMS[v.Id.v] = v
    CLOUDS_ALL = [Cloud(11, 1, 900, [101], (0, 0, 2, 2), u"door moved"),
                  Cloud(12, 2, 900, [101], (5, 5, 6, 7), u"wall"),
                  Cloud(13, 3, 900, [101], (1, 8, 3, 9), u"door moved"),
                  Cloud(14, 2, 901, [102], (0, 0, 1, 1)),
                  Cloud(15, 3, 902, [], (0, 0, 1, 1)),            # legend sample: never read
                  Cloud(16, 4, 900, [101], (9, 9, 10, 10))]       # another revision: left out
    NEWC[:] = []
    ELEMS.update((c.Id.v, c) for c in CLOUDS_ALL)
    pr.DB.Revision.GetAllRevisionIds = lambda d: [r.Id for r in sorted(REVS.values(), key=lambda r: r.SequenceNumber)]


def run(button, answers):
    ANS[:] = answers
    src = io.open(os.path.join(PANEL, button + ".pushbutton", "script.py"), encoding="utf-8").read()
    before = [(c.Id.v, c._rev.v, c._typ.v, c._p.v, [(p.a.X, p.a.Y, p.b.X, p.b.Y) for p in c._curves]) for c in CLOUDS_ALL]
    try:
        exec(compile(src, button, "exec"), {"__name__": "__main__", "__file__": "x"})
    except Exit:
        pass
    after = [(c.Id.v, c._rev.v, c._typ.v, c._p.v, [(p.a.X, p.a.Y, p.b.X, p.b.Y) for p in c._curves]) for c in CLOUDS_ALL[:len(before)]]
    assert before == after, "an existing cloud changed"
    assert not TX["open"]


# Combine Clouds: revisions 1, 2, 3 into 4, whole project
reset()
run("Combine Clouds", [["1", "2", "3"], "4", "all", "go"])
assert [c.view.Name for c in NEWC] == ["L1 PLAN", "L2 PLAN"], [c.view.Name for c in NEWC]   # one per view, legend skipped
assert all(c._rev.v == 4 for c in NEWC)
assert len(NEWC[0]._curves) == 12 and len(NEWC[1]._curves) == 4                  # every outline, nothing redrawn
assert NEWC[0]._typ.v == 77 and NEWC[0]._p.v == u"door moved; wall"
assert len(REVS) == 4 and REVS[1].Issued is True                                   # nothing added or un-issued
assert SEEN["notice"][0] == u"Clouds added", SEEN["notice"]
assert [r[0] for r in SEEN["Put the new clouds on which revision?"]] == [u"__new__", "4"]
print("COMBINE CLOUDS PASSED")

# Combine into the issued Bid revision, only sheet A101: Bid is opened for the change and issued again
reset()
run("Combine Clouds", [["2", "3"], "1", "some", ["101"], "go"])
assert len(NEWC) == 1 and NEWC[0]._rev.v == 1 and len(NEWC[0]._curves) == 8 and REVS[1].Issued is True
assert u"un-issues it" in SEEN["confirm"]
print("COMBINE INTO ISSUED PASSED")

# Wrap Clouds into a new revision: one rectangle per view, 5 mm clear on paper
reset()
run("Wrap Clouds", [["1", "2", "3"], "__new__", "all", "go"])
assert len(REVS) == 5 and REVS[5].Description == u"Combined: Seq 1, Seq 2, Seq 3"
assert [c._rev.v for c in NEWC] == [5, 5] and all(len(c._curves) == 4 for c in NEWC)
pad = 5 / 304.8 * 100
xs = [p.a.X for p in NEWC[0]._curves]; ys = [p.a.Y for p in NEWC[0]._curves]
assert abs(min(xs) + pad) < 1e-9 and abs(max(xs) - (6 + pad)) < 1e-9 and abs(max(ys) - (9 + pad)) < 1e-9
assert all(p.a.Z == 10 for p in NEWC[0]._curves)                                  # stays in the clouds' plane
assert u"Clouds added" == SEEN["notice"][0]
print("WRAP CLOUDS PASSED")

# Revit refuses the joined sketch: each outline is copied on its own, still nothing removed
reset()
real = RevisionCloud.Create
def picky(doc, view, rid, curves):
    if len(curves) > 4:
        raise Exception("curves cannot be used")
    return real(doc, view, rid, curves)
RevisionCloud.Create = staticmethod(picky)
run("Combine Clouds", [["1", "2", "3"], "4", "all", "go"])
RevisionCloud.Create = staticmethod(real)
assert len(NEWC) == 4 and u"each was copied" in SEEN["notice"][2]
print("COMBINE FALLBACK PASSED")
