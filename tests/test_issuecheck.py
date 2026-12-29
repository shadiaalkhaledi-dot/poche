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
assert "A1.1.02" not in leads(res, "clouds") and res["notes"]["clouds"][0].startswith("3 clouds on these sheets are")
# hidden revision, no set picked, set deleted sheets
ex["revisions"][2]["visibility"] = "Hidden"
res = I.check(run, ex, 3, None)
assert leads(res, "clouds")[0] == "All" and not res["found"]["set"] and not res["found"]["rev"] and res["notes"]["set"]
run["models"][0]["print_sets"]["GONE"] = ["u-deleted"]
assert I.check(run, ex, 3, "GONE")["issue"]["in_set"] == 0
# a working number is skipped, unless it goes out in this issue; two spellings of one number clash
run, ex = fresh()
run["sheets"] += [S.sheet("ZZZ", "Other", model="link"), S.sheet("A1.01.01", "Twin")]
assert leads(I.check(run, ex, 3, S.SET), "number") == ["A1.1.01", "A3.1.01"]
run["models"][0]["print_sets"][S.SET].append(S.u("ZZZ"))
assert leads(I.check(run, ex, 3, S.SET), "number") == ["A1.1.01", "A3.1.01"]   # the link's ZZZ is still a working sheet
# placeholders never count
run, ex = fresh()
ph = S.sheet("A7.1.01", "Later", 3); ph["placeholder"] = True
run["sheets"].append(ph)
assert "A7.1.01" not in leads(I.check(run, ex, 3, S.SET), "set")

for n in ("Section 12", "Elevation 1 - a", "Callout of Level 1", "Level 1 Copy 1", "CD_PK3_PLAN", "PK5.3 - PLAN", "3D View 2",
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
assert "Nothing found" in html and html.count("Clear") == 5
print("ISSUE CHECK RULES PASSED")


# ---- the reader on a fake model ------------------------------------------------------------------
class EID(object):
    def __init__(s, v): s.v = v
    def ToString(s): return str(s.v)
class Obj(object):
    def __init__(s, **kw): s.__dict__.update(kw)
class Par(object):
    def __init__(s, v): s.v = v
    def AsString(s): return s.v
    def AsValueString(s): return s.v
els = {}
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
DB.ViewType = Obj(Legend="Legend")
pr = types.ModuleType("pyrevit"); pr.DB = DB; sys.modules["pyrevit"] = pr
import poche_issuecheck_revit as RD  # noqa: E402

vis = Obj(ToString=lambda: "CloudAndTagVisible")
for i, per in ((1, False), (2, True)):
    el(RevApi, i, SequenceNumber=i, RevisionDate=None, Description="R%d" % i, Issued=False, Visibility=vis, per_sheet=per)
el(PType, 50, get_Parameter=lambda b: Par("No")); el(PType, 51, get_Parameter=lambda b: Par("Yes"))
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
src = open(os.path.join(HERE, "..", "lib", "poche_issuecheck_revit.py"), encoding="utf-8").read()
assert "DB.Transaction" not in src and ".Set(" not in src
print("ISSUE CHECK READER PASSED")
