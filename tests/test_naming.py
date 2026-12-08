# -*- coding: utf-8 -*-
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import poche_naming as N

SYS = {
 "poche_system": 1, "pattern": "{CODE} {KIND} - {ITEM}", "pad": 3, "stage_parameter": "Stage",
 "codes": [
  {"code": "ER", "name": "Elevator Removal", "stages": ["CENTRALIZED PBS - ELEVATOR REMOVAL"], "keywords": ["ER", "ELEVATOR"]},
  {"code": "FIDS", "name": "FIDS/GIDS", "stages": ["FIDS/GIDS MODERNIZATION"], "keywords": ["FIDS", "GIDS"]},
  {"code": "NPS", "name": "NPS-C", "stages": ["CENTRALIZED PBS - NPS-C"], "keywords": ["NPS-C"]},
  {"code": "CR1", "name": "Ceiling Replacement Ph1", "stages": ["CENTRALIZED PBS - CEILING REPLACEMENT"], "keywords": ["CEILING - P1"]},
  {"code": "CR2", "name": "Ceiling Replacement Ph2", "stages": ["CENTRALIZED PBS - CEILING REPLACEMENT - PHASE 02"], "keywords": []},
  {"code": "FP", "name": "Fire Protection", "stages": ["ZONE - WT10A", "ZONE - WT16C", "ZONE - WT16D", "ZONE - WT17C"], "keywords": []},
  {"code": "CPBS", "name": "Centralized PBS", "stages": ["CENTRALIZED PBS"], "keywords": []},
 ],
 "fallback_code": "CPBS",
 "kinds": N.DEFAULT_KINDS,
 "default_kind": "ISS",
}
CPBS = {"CENTRALIZED PBS": 5}
cases = [
 ("PCN-133", CPBS, "CPBS PCN - 133"),
 ("PCN 158", CPBS, "CPBS PCN - 158"),
 ("PCN 155.1", CPBS, "CPBS PCN - 155.1"),
 ("PCN 1.1 _ ER", CPBS, "ER PCN - 1.1"),
 ("SI-52", CPBS, "CPBS SI - 052"),
 ("RECORD -  PHASE 01", CPBS, "CPBS RECORD - Phase 01"),
 ("CONFORMANCE (IFC) - ELEVATOR", {"CENTRALIZED PBS": 7}, "ER IFC - Conformance (IFC)"),
 ("BID - AMENDEMENT 01 - FIDS", {"FIDS/GIDS MODERNIZATION": 6}, "FIDS BID - Amendement 01"),
 ("ISSUED FOR TENDER", CPBS, "CPBS IFT - Issued For Tender"),
 ("90% REVIEW - WT9C", {"ZONE - WT16C": 3}, "FP ISS - 90% Review - WT9C"),
 ("BUILDING PERMIT AMENDMENT 2", {"CENTRALIZED PBS - CEILING REPLACEMENT - PHASE 02": 11}, "CR2 ISS - Building Permit Amendment 2"),
 ("ISSUED FOR PRICING", {"Unknown stage": 3}, "CPBS ISS - Issued For Pricing"),
 ("ISSUED FOR TENDER - ADDENDUM 01", CPBS, "CPBS IFT - Addendum 01"),
 ("SI48 (AV-5 ACM)", CPBS, "CPBS SI - 048 (AV-5 ACM)"),
]
bad = 0
for desc, stages, want in cases:
    got, notes = N.suggest_name(SYS, desc, stages)
    flag = "ok " if got == want else "XX "
    if got != want: bad += 1
    print(flag, repr(desc), "->", repr(got), "" if got == want else "(want %r)" % want)
# no system: plain tidy description
assert N.suggest_name(None, "PCN-133", {})[0] == "PCN-133"
# Excel round trip of a system
rows = N.system_rows(SYS); s2 = N.system_from_rows(rows, SYS)
assert [c["code"] for c in s2["codes"]] == [c["code"] for c in SYS["codes"]] and s2["codes"][0]["keywords"] == ["ER", "ELEVATOR"]
assert [k["kind"] for k in s2["kinds"]] == [k["kind"] for k in N.DEFAULT_KINDS], s2["kinds"]
assert s2["kinds"][2]["match"] == "IFT|ISSUED FOR TENDER|TENDER" and s2["kinds"][2]["numbered"] is False
# rename a kind in Excel: RECORD -> REC
rows2 = [r if r[1] != "RECORD" else ["kind", "REC", "", "RECORD", "", "no"] for r in rows]
assert N.suggest_name(N.system_from_rows(rows2, SYS), "RECORD - PHASE 01", CPBS)[0] == "CPBS REC - Phase 01"
print("FAILED", bad) if bad else print("ALL NAMING TESTS PASSED")
# wildcard stages + parts/join
SYS2 = dict(SYS); SYS2["codes"] = SYS["codes"] + [{"code": "FPX", "name": "x", "stages": ["ZONE - *"], "keywords": []}]
assert N.suggest_name(SYS2, "PCN 02", {"ZONE - WT99Z": 4})[0] == "FPX PCN - 002"
pre, item, _ = N.suggest_parts(SYS, "PCN-105", CPBS)
assert (pre, item) == ("CPBS PCN", "105"), (pre, item)
assert N.join_name("CPBS PCN", "105", "Arrivals Elevator Renovation") == "CPBS PCN - 105 Arrivals Elevator Renovation"
assert N.join_name("", "PCN-133", "") == "PCN-133"
print("PARTS/WILDCARD PASSED")
# blank template: kinds listed, example code row ignored, no codes until a person adds them
t = N.system_from_rows(N.template_rows(), N.empty_system())
assert t["codes"] == [] and [k["kind"] for k in t["kinds"]] == [k["kind"] for k in N.DEFAULT_KINDS]
rows = N.template_rows() + [["code", "CPBS", "Centralized Pre-Board Screening", "CENTRALIZED PBS", "", ""]]
t = N.system_from_rows(rows, N.empty_system())
assert [c["code"] for c in t["codes"]] == ["CPBS"] and t["fallback_code"] == "CPBS"
assert N.suggest_name(t, "PCN-133", {"CENTRALIZED PBS": 2})[0] == "CPBS PCN - 133"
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
FPS = N.system_from_rows([["code", "FPX", "Fire", "ZONE - *", r"WT\d+[A-Z]?", "yes"]], N.empty_system())
assert FPS["codes"][0].get("keep_keywords") is True
tmp = os.path.join(tempfile.gettempdir(), "poche_sys_rt.xlsx")
X.write_table(tmp, N.SYSTEM_HEADERS, N.system_rows(FPS))
back = N.system_from_rows(X.read_table(tmp)[1], N.empty_system())
assert back["codes"][0].get("keep_keywords") is True
assert N.suggest_name(back, "90% REVIEW - WT9C", {}, {"ZONE - WT9C": 3})[0] == "FPX ISS - 90% Review - WT9C"
print("KEEP KEYWORD ROUND TRIP PASSED")
