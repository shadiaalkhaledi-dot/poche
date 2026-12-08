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
# suggest a system from stages
s = N.suggest_system({"CENTRALIZED PBS": 101, "CENTRALIZED PBS - NPS-C": 12, "ZONE - WT16C": 17, "NOT USED": 7})
print("suggested codes:", [(c["code"], c["stages"][0]) for c in s["codes"]])
assert "NOT USED" not in [c["stages"][0] for c in s["codes"]]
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
# learn the system back from the organized names of this project's plan
import json
snap = "/mnt/user-data/uploads/Claude--Datum/exchange/printsets_DLG_AB002763_YYC_Centralized_PBS.json"
if os.path.isfile(snap):
    import collections, poche_printsets as P
    d = json.load(open(snap, encoding="utf-8"))
    sh = dict((s["id"], s) for s in d["sheets"])
    ch, w = P.read_plan("/mnt/user-data/outputs/printsets_DLG_AB002763_YYC_Centralized_PBS_plan.xlsx",
                        dict((s["id"], s["name"]) for s in d["sets"]))
    sets = dict((s["id"], s) for s in d["sets"])
    pairs = []
    for c in ch:
        if c.action == "rename":
            st = collections.Counter(sh[i]["params"].get("Stage", "") for i in sets[c.id]["sheets"] if i in sh)
            pairs.append((c.new, dict(st)))
    learned, n = N.learn_system(pairs)
    print("learned from", n, "names:", [(c["code"], c["stages"][:2]) for c in learned["codes"]])
    print("kinds:", [k["kind"] for k in learned["kinds"]])
    # the learned system names real revisions the same way as the hand-made one
    for desc, st, want in [("PCN-133", {"CENTRALIZED PBS": 3}, "CPBS PCN - 133"),
                           ("RECORD -  PHASE 01", {"CENTRALIZED PBS": 5}, "CPBS RECORD - Phase 01"),
                           ("BUILDING PERMIT AMENDMENT 2", {"CENTRALIZED PBS - CEILING REPLACEMENT - PHASE 02": 11}, "CR2 ISS - Building Permit Amendment 2")]:
        got = N.suggest_name(learned, desc, st)[0]
        assert got == want, (desc, got, want)
    assert [c for c in learned["codes"] if c["code"] == "FP"][0]["stages"] == ["ZONE - *"]
    assert N.suggest_name(learned, "PCN 02 - WT16D", {"ZONE - WT16D": 5})[0].startswith("FP PCN")
    print("LEARN PASSED")
