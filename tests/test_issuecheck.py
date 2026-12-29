# -*- coding: utf-8 -*-
"""Issue Check: the five checks on an invented issue, then the reader on a fake Revit model.
Run: python tests/test_issuecheck.py"""
import copy, os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "lib"), HERE]
import poche_issuecheck as I  # noqa: E402
import poche_printsets as P  # noqa: E402
import issuecheck_sample as S  # noqa: E402

leads = lambda res, k: [r["lead"] for r in res["found"][k]]
fresh = lambda: (copy.deepcopy(S.RUN), copy.deepcopy(S.EXTRA))

# what it proposes. Addendum 1 is newest and open; once issued, 90% Review is next
run, ex = fresh()
assert I.propose_revision(run, ex)["seq"] == 4
ex["revisions"][3]["issued"] = True
assert I.propose_revision(run, ex)["seq"] == 3
for r in ex["revisions"]: r["issued"] = True
assert I.propose_revision(run, ex)["seq"] == 4
assert I.propose_revision(dict(run, sheets=[]), ex) is None
assert I.propose_set(run, 3) == S.SET and I.propose_set(run, 99) is None
assert I.propose_set(run, 4) is None                                         # one sheet of ten: no good guess
assert [r[0] for r in I.set_rows(run, 3)] == [S.SET, "50% REVIEW - ZONE 9C", "EMPTY"] and I.set_rows(run, 3)[0][1:] == (10, 8)
assert P.closest({"a": [1, 2], "b": [1, 2, 3], "c": []}, [1, 2, 3]) == ("b", 1.0) and P.closest({}, [1]) == (None, 0.0)

# the five checks
run, ex = fresh()
res = I.check(run, ex, 3, S.SET)
assert leads(res, "set") == ["A5.1.02", "A6.1.01"]
assert leads(res, "rev") == ["A2.1.01", "A5.1.01", "A6.1.02"]
assert "Rev 1" in res["found"]["rev"][0]["why"] and "Rev 4" in res["found"]["rev"][1]["why"]
assert "no revision" in res["found"]["rev"][2]["why"]
c = res["found"]["clouds"]
assert [r["lead"] for r in c] == ["A1.1.02", "A2.1.02", "No sheet"]          # A9.9.99 isn't in this issue
assert c[0]["why"].startswith("2 clouds on Rev 2") and "no revision tag" in c[1]["why"] and "see it" in c[2]["why"]
assert [r["name"] for r in res["found"]["titles"]] == ["Section 12", "CD_PK3_STAIR 2"]
assert res["notes"]["titles"][0].startswith("1 more view has")
assert leads(res, "number") == ["A3.1.01"] and "Canopy Sections in Canopy" in res["found"]["number"][0]["why"]
assert "Site" in res["notes"]["number"][0]
assert res["total"] == 11 and res["issue"]["sheets"] == 12
assert run["sheets"][0].get("norm") is None                                 # the run handed in isn't changed

# no revision marked Issued: say so instead of flagging every old cloud
run, ex = fresh()
for r in ex["revisions"]: r["issued"] = False
res = I.check(run, ex, 3, S.SET)
assert res["part"] == ["clouds", "number"] and "A1.1.02" not in leads(res, "clouds") and res["notes"]["clouds"][0].startswith("3 clouds on these sheets are")
ex2 = dict(ex, clouds=[c for c in ex["clouds"] if c["seq"] != 3], views=[])
assert "right revision, tagged" not in I.page(I.check(run, ex2, 3, S.SET))      # can't tell, so never "Clear"
# hidden revision, no set picked, set deleted sheets
ex["revisions"][2]["visibility"] = "Hidden"
res = I.check(run, ex, 3, None)
assert leads(res, "clouds")[0] == "All" and not res["found"]["set"] and not res["found"]["rev"] and res["notes"]["set"]
run["models"][0]["print_sets"]["GONE"] = ["u-deleted"]
assert I.check(run, ex, 3, "GONE")["issue"]["in_set"] == 0
# clouds on another revision that is hidden don't print
run, ex = fresh()
ex["revisions"][1]["visibility"] = "Hidden"
assert "A1.1.02" not in leads(I.check(run, ex, 3, S.SET), "clouds")
# a working number is skipped, unless it goes out in this issue; two spellings of one number clash
run, ex = fresh()
run["sheets"] += [S.sheet("ZZZ", "Other", model="link"), S.sheet("A1.01.01", "Twin")]
assert leads(I.check(run, ex, 3, S.SET), "number") == ["A1.1.01", "A3.1.01"]
run["models"][0]["print_sets"][S.SET].append(S.u("ZZZ"))
assert leads(I.check(run, ex, 3, S.SET), "number") == ["A1.1.01", "A3.1.01"]   # the link's ZZZ is still a working sheet
# how serious a clash is comes from Sheet Clash: a Block here, only a warning between disciplines
run, ex = fresh()
assert I.check(run, ex, 3, S.SET)["found"]["number"][0]["level"] == "blocked"
run["sheets"] += [S.sheet("M%d" % i, "Duct plan", model="link") for i in range(5)]     # the link reads as Mechanical
assert I.check(run, ex, 3, S.SET)["found"]["number"][0]["level"] == "attention"
# placeholders never count
run, ex = fresh()
ph = S.sheet("A7.1.01", "Later", 3); ph["placeholder"] = True
run["sheets"].append(ph)
assert "A7.1.01" not in leads(I.check(run, ex, 3, S.SET), "set")

for n in ("Section 12", "Elevation 1 - a", "Callout of Level 1", "Level 1 Copy 1", "CD_PK3_PLAN", "PK5.3 - PLAN", "3D View 2", "{3D}",
          "Level 1 - Dependent 2"):
    assert I.working_name(n), n
for n in ("LEVEL 1 FLOOR PLAN", "SECTION THROUGH LOBBY", "DETAIL AT SILL", "NORTH ELEVATION", "VIEW FROM PLAZA"):
    assert not I.working_name(n), n

# the page
run, ex = fresh()
html = I.page(I.check(run, ex, 3, S.SET), lambda i, t: u"<a>%s</a>" % t)
assert "11 things to look at" in html and "<a>A5.1.02</a>" in html and html.count("<div") == html.count("</div>")
clean = {"models": [dict(S.RUN["models"][0], print_sets={"S": [S.u("A1")]})], "sheets": [S.sheet("A1", "Plan & <b>", 3)]}
html = I.page(I.check(clean, dict(ex, clouds=[], views=[]), 3, "S"))
assert "Nothing found" in html and html.count("Clear") == 4 and "0 views with a printed title" in html
many = {"models": [dict(S.RUN["models"][0], print_sets={"S": []})], "sheets": [S.sheet("A%d" % i, "N", 3) for i in range(1, 46)]}
html = I.page(I.check(many, dict(ex, clouds=[], views=[]), 3, "S"))
assert "5 more like these: A41, A42" in html and html.count(">Fix<") == 40
print("ISSUE CHECK RULES PASSED")


# ---- the reader on a fake model ------------------------------------------------------------------
class EID(object):
    def __init__(s, v): s.v = v
    def ToString(s): return str(s.v)
class Obj(object):
    def __init__(s, **kw): s.__dict__.update(kw)
class Par(object):
    def __init__(s, v): s.v = v
    StorageType = "Integer"
    def AsString(s): return s.v
    def AsValueString(s): return s.v
    def AsInteger(s): return {"No": 0, "Nein": 0, "Yes": 1}[s.v]
import collections
els = collections.OrderedDict()                # IronPython dicts keep no order
def el(cls, i, **kw):
    e = cls(); e.__dict__.update(kw); e.Id = EID(i); els[str(i)] = e
    e.GetTypeId = lambda: EID(kw.get("typ", 0)); return e
class Rev(Obj):
    @property
    def RevisionNumber(s):
        if s.per_sheet: raise Exception("numbering is per sheet")
        return "7"
class Sheet(Obj): pass
class Cloud(Obj): pass
class Tag(Obj): pass
class View(Obj): pass
class Port(Obj): pass
class PType(Obj): pass
class Col(object):
    def __init__(s, doc): s.x = list(els.values())
    def OfClass(s, c): s.x = [e for e in s.x if isinstance(e, c)]; return s
    def OfCategory(s, c): s.x = [e for e in s.x if isinstance(e, c)]; return s
    def WhereElementIsNotElementType(s): return s
    def __iter__(s): return iter(s.x)
class RevApi(Rev):
    GetAllRevisionIds = staticmethod(lambda doc: [EID(1), EID(2)])
DB = types.ModuleType("DB")
DB.Revision, DB.ViewSheet, DB.RevisionCloud, DB.FilteredElementCollector = RevApi, Sheet, Cloud, Col
DB.BuiltInCategory = Obj(OST_RevisionCloudTags=Tag)
DB.BuiltInParameter = Obj(VIEW_DESCRIPTION="title", VIEWPORT_ATTR_SHOW_LABEL="show")
DB.StorageType = Obj(Integer="Integer")
DB.ViewType = Obj(Legend="Legend")
pr = types.ModuleType("pyrevit"); pr.DB = DB; sys.modules["pyrevit"] = pr
import poche_issuecheck_revit as RD  # noqa: E402

vis = Obj(ToString=lambda: "CloudAndTagVisible")
for i, per in ((1, False), (2, True)):
    el(RevApi, i, SequenceNumber=i, RevisionDate=None, Description="R%d" % i, Issued=False, Visibility=vis, per_sheet=per)
el(PType, 50, get_Parameter=lambda b: Par("Nein")); el(PType, 51, get_Parameter=lambda b: Par("Yes"))
for i, vt in ((20, "Section"), (21, "Legend"), (22, "FloorPlan")):
    el(View, i, Name="View %d" % i, ViewType=vt, get_Parameter=lambda b: Par(None))
el(Port, 30, ViewId=EID(20), typ=51); el(Port, 31, ViewId=EID(21), typ=51); el(Port, 32, ViewId=EID(22), typ=50)
el(Sheet, 10, UniqueId="S10", IsPlaceholder=False, GetAllViewports=lambda: [EID(30), EID(31), EID(32)])
def orphan(): raise Exception("orphaned")
for i, v in ((40, 20), (41, 21), (42, 22)):
    el(Cloud, i, RevisionId=EID(2), OwnerViewId=EID(v), GetSheetIds=lambda: [EID(10)])
el(Tag, 60, GetTaggedLocalElementIds=lambda: [EID(40)]); el(Tag, 61, GetTaggedLocalElementIds=orphan)
x = RD.read_extra(Obj(GetElement=lambda e: els.get(e.ToString())))
assert [(r["seq"], r["number"]) for r in x["revisions"]] == [(1, "7"), (2, "")]
assert [(v["id"], v["shown"], v["title"]) for v in x["views"]] == [("20", True, ""), ("22", False, "")]   # no legend
assert [(c["id"], c["seq"], c["tagged"], c["sheets"]) for c in x["clouds"]] == [("40", 2, True, ["S10"]), ("42", 2, False, ["S10"])]
import io
els["51"].get_Parameter = lambda b: Obj(StorageType="String", AsInteger=lambda: 0, AsValueString=lambda: "Yes")
assert RD.read_extra(Obj(GetElement=lambda e: els.get(e.ToString())))["views"][0]["shown"]   # 0 only counts for a whole number
src = io.open(os.path.join(HERE, "..", "lib", "poche_issuecheck_revit.py"), encoding="utf-8").read()
assert "DB.Transaction" not in src and ".Set(" not in src
print("ISSUE CHECK READER PASSED")


# ---- the button: what each click leads to ----------------------------------------------------------
class Out(object):
    def __init__(s): s.html, s.links = [], []
    def linkify(s, i, t): s.links.append(i.ToString()); return u"<a>%s</a>" % t
    def print_html(s, h): s.html.append(h)
    def set_title(s, t): pass
    def add_style(s, t): pass
ANS, SEEN, SAID = [], [], []
D = types.ModuleType("poche_dialogs")
D.choose = lambda title, opts, **kw: (SEEN.append(opts), ANS.pop(0))[1]
D.pick = lambda rows, title, **kw: (SEEN.append(rows), ANS.pop(0))[1]
D.notice = lambda title, *a, **kw: SAID.append(title)
sys.modules["poche_dialogs"] = D
now = {}
RV = types.ModuleType("poche_sheetcheck_revit")
RV.read_run = lambda doc, **kw: now["run"]
sys.modules["poche_sheetcheck_revit"] = RV
RD.read_extra = lambda doc: now["ex"]
DB.ElementId = lambda i: EID(i)
pr.revit = Obj(doc=Obj())
pr.script = Obj(get_output=lambda: now["out"])
import poche_issuecheck_run as RUN  # noqa: E402

def press(*answers, **kw):
    run, ex = fresh()
    ex["revisions"][3]["issued"] = True
    kw.get("change", lambda r, e: None)(run, ex)
    now.update(run=run, ex=ex, out=Out())
    ANS[:], SEEN[:], SAID[:] = answers, [], []
    RUN.main()
    assert not ANS
    return u"".join(now["out"].html)

html = press("go")
assert [o[0] for o in SEEN[0]] == ["go", "rev", "set"] and "Rev 3" in SEEN[0][0][2] and S.SET in SEEN[0][0][2]
assert "11 things" in html and len(now["out"].links) == 11
assert press(None) == u"" and press("rev", None, None) == u""
html = press("rev", "4", "go")                                # Addendum 1: no set fits, so it says so
assert "no print set" in html and "Not checked" in html and [o[0] for o in SEEN[2]] == ["set", "go", "rev"]
assert [r[0] for r in SEEN[1]] == ["4", "3", "2", "1"]
html = press("set", "1", "go")                                # the set's place in the list, not its name
assert "50% REVIEW" in html
assert press(change=lambda r, e: e.update(revisions=[])) == u"" and SAID
assert press(change=lambda r, e: r["models"][0].update(print_sets={}) or None, *["go"]) and [o[0] for o in SEEN[0]] == ["go", "rev"]
print("ISSUE CHECK BUTTON PASSED")
