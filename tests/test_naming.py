# -*- coding: utf-8 -*-
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import poche_naming as N

SYS = {
 "poche_system": 1, "pattern": "{CODE} {KIND} - {ITEM}", "pad": 3, "stage_parameter": "Stage",
 "codes": [
  {"code": "SR", "name": "Stair Removal", "stages": ["MAIN HALL - STAIR REMOVAL"], "keywords": ["SR", "STAIR"]},
  {"code": "LTG", "name": "LTG/SGN", "stages": ["LTG/SGN UPGRADE"], "keywords": ["LTG", "SGN"]},
  {"code": "NWX", "name": "NWX-C", "stages": ["MAIN HALL - NWX-C"], "keywords": ["NWX-C"]},
  {"code": "CR1", "name": "Floor Replacement Ph1", "stages": ["MAIN HALL - FLOOR REPLACEMENT"], "keywords": ["FLOOR - P1"]},
  {"code": "CR2", "name": "Floor Replacement Ph2", "stages": ["MAIN HALL - FLOOR REPLACEMENT - PHASE 02"], "keywords": []},
  {"code": "FP", "name": "Fire Protection", "stages": ["ZONE - QT4A", "ZONE - QT7C", "ZONE - QT7D", "ZONE - QT8C"], "keywords": []},
  {"code": "HALL", "name": "Main Hall", "stages": ["MAIN HALL"], "keywords": []},
 ],
 "fallback_code": "HALL",
 "kinds": N.DEFAULT_KINDS,
 "default_kind": "ISS",
}
HALL = {"MAIN HALL": 5}
cases = [
 ("PCN-211", HALL, "HALL PCN - 211"),
 ("PCN 212", HALL, "HALL PCN - 212"),
 ("PCN 213.1", HALL, "HALL PCN - 213.1"),
 ("PCN 2.1 _ SR", HALL, "SR PCN - 2.1"),
 ("SI-61", HALL, "HALL SI - 061"),
 ("RECORD -  PHASE 01", HALL, "HALL RECORD - Phase 01"),
 ("CONFORMANCE (IFC) - STAIR", {"MAIN HALL": 7}, "SR IFC - Conformance (IFC)"),
 ("BID - AMENDEMENT 01 - LTG", {"LTG/SGN UPGRADE": 6}, "LTG BID - Amendement 01"),
 ("ISSUED FOR TENDER", HALL, "HALL IFT - Issued For Tender"),
 ("90% REVIEW - QT5C", {"ZONE - QT7C": 3}, "FP ISS - 90% Review - QT5C"),
 ("BUILDING PERMIT AMENDMENT 2", {"MAIN HALL - FLOOR REPLACEMENT - PHASE 02": 11}, "CR2 ISS - Building Permit Amendment 2"),
 ("ISSUED FOR PRICING", {"Unknown stage": 3}, "HALL ISS - Issued For Pricing"),
 ("ISSUED FOR TENDER - ADDENDUM 01", HALL, "HALL IFT - Addendum 01"),
 ("SI63 (AV-2 ACM)", HALL, "HALL SI - 063 (AV-2 ACM)"),
]
bad = 0
for desc, stages, want in cases:
    got, notes = N.suggest_name(SYS, desc, stages)
    flag = "ok " if got == want else "XX "
    if got != want: bad += 1
    print(flag, repr(desc), "->", repr(got), "" if got == want else "(want %r)" % want)
# no system: plain tidy description
assert N.suggest_name(None, "PCN-211", {})[0] == "PCN-211"
# Excel round trip of a system
rows = N.system_rows(SYS); s2 = N.system_from_rows(rows, SYS)
assert [c["code"] for c in s2["codes"]] == [c["code"] for c in SYS["codes"]] and s2["codes"][0]["keywords"] == ["SR", "STAIR"]
assert [k["kind"] for k in s2["kinds"]] == [k["kind"] for k in N.DEFAULT_KINDS], s2["kinds"]
assert s2["kinds"][2]["match"] == "IFT|ISSUED FOR TENDER|TENDER" and s2["kinds"][2]["numbered"] is False
# rename a kind in Excel: RECORD -> REC
rows2 = [r if r[1] != "RECORD" else ["kind", "REC", "", "RECORD", "", "no"] for r in rows]
assert N.suggest_name(N.system_from_rows(rows2, SYS), "RECORD - PHASE 01", HALL)[0] == "HALL REC - Phase 01"
print("FAILED", bad) if bad else print("ALL NAMING TESTS PASSED")
# wildcard stages + parts/join
SYS2 = dict(SYS); SYS2["codes"] = SYS["codes"] + [{"code": "FPX", "name": "x", "stages": ["ZONE - *"], "keywords": []}]
assert N.suggest_name(SYS2, "PCN 02", {"ZONE - QT99Z": 4})[0] == "FPX PCN - 002"
pre, item, _ = N.suggest_parts(SYS, "PCN-214", HALL)
assert (pre, item) == ("HALL PCN", "214"), (pre, item)
assert N.join_name("HALL PCN", "214", "Lobby Stair Renovation") == "HALL PCN - 214 Lobby Stair Renovation"
assert N.join_name("", "PCN-211", "") == "PCN-211"
print("PARTS/WILDCARD PASSED")
# blank template: kinds listed, example code row ignored, no codes until a person adds them
t = N.system_from_rows(N.template_rows(), N.empty_system())
assert t["codes"] == [] and [k["kind"] for k in t["kinds"]] == [k["kind"] for k in N.DEFAULT_KINDS]
rows = N.template_rows() + [["code", "HALL", "Main Hall Fit-out", "MAIN HALL", "", ""]]
t = N.system_from_rows(rows, N.empty_system())
assert [c["code"] for c in t["codes"]] == ["HALL"] and t["fallback_code"] == "HALL"
assert N.suggest_name(t, "PCN-211", {"MAIN HALL": 2})[0] == "HALL PCN - 211"
print("TEMPLATE PASSED")

# ---- sheet collections (Revit 2025+) match before Stage --------------------------
SYS3 = N.system_from_rows([
    ["code", "AAA", "Alpha", "ALPHA SET", "", ""],
    ["code", "BBB", "Bravo", "STAGE B", "", ""],
], N.empty_system())
assert N.suggest_name(SYS3, "PCN 7", {"STAGE B": 9}, {"ALPHA SET": 2})[0] == "AAA PCN - 007"
assert N.suggest_name(SYS3, "PCN 7", {"STAGE B": 9}, {"UNKNOWN": 5})[0] == "BBB PCN - 007"
assert N.suggest_name(SYS3, "PCN 7", {"STAGE B": 9})[0] == "BBB PCN - 007"
print("COLLECTIONS PASSED")

# ---- keep_keywords survives Excel (and the schedule's row format) -----------------
import os, tempfile, poche_xlsx as X
FPS = N.system_from_rows([["code", "FPX", "Fire", "ZONE - *", r"QT\d+[A-Z]?", "yes"]], N.empty_system())
assert FPS["codes"][0].get("keep_keywords") is True
tmp = os.path.join(tempfile.gettempdir(), "poche_sys_rt.xlsx")
X.write_table(tmp, N.SYSTEM_HEADERS, N.system_rows(FPS))
back = N.system_from_rows(X.read_table(tmp)[1], N.empty_system())
assert back["codes"][0].get("keep_keywords") is True
assert N.suggest_name(back, "90% REVIEW - QT5C", {}, {"ZONE - QT5C": 3})[0] == "FPX ISS - 90% Review - QT5C"
print("KEEP KEYWORD ROUND TRIP PASSED")
