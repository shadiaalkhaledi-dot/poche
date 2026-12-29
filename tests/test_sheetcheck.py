# -*- coding: utf-8 -*-
"""Sheet Clash single-run rules against the brief's failure cases (fixture shared with the HTML)."""
import io, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_sheetcheck as SC  # noqa: E402

F = json.load(io.open(os.path.join(HERE, "fixtures", "sheetcheck_fixture.json"), encoding="utf-8"))
S, (run1, run2), E = F["settings"], F["runs"], F["expect"]

assert SC.norm_number(u" m42.07.60 ") == u"M42.7.60" and SC.norm_number(u"M42.10.0") == u"M42.10.0"
assert SC.norm_number(u"A  1.01") == u"A 1.1"
assert SC.prefix(u"FP-101") == u"FP" and SC.discipline_of_prefix(u"FPX") == u"Fire Protection"

got = SC.check(run2, S, [run1])
pairs = set((f["rule"], f["uid"]) for f in got["flags"])
for rule, uid in E["run2"]:
    assert (rule, uid) in pairs, "run2 missing %s %s; got %s" % (rule, uid, sorted(pairs))
# unassigned model: proposal comes from its sheet prefixes, and its sheets are still checked
x = got["models"]["x"]
assert not x["assigned"] and x["discipline"] == u"Mechanical" and x["confidence"] == 1.0, x
# only the zoning plan's '07' is a format problem; '02', '10' are how the project writes numbers
assert [u for r, u in pairs if r == "NUM-FMT"] == ["a-zone"], sorted(pairs)
# the zoning plan's leading zero is a format flag, not a duplicate
assert ("NUM-DUP-IN", "a-zone") not in pairs
# no collections anywhere: collection rules are N/A, not flags
assert got["na"] == E["na_without_collections"], got["na"]
assert not [f for f in got["flags"] if f["rule"].startswith("COL-")]

got2 = SC.check(F["case2"], S, [run1])
pairs2 = set((f["rule"], f["uid"]) for f in got2["flags"])
for rule, uid in E["case2"]:
    assert (rule, uid) in pairs2, "case2 missing %s %s" % (rule, uid)
assert ("NUM-DUP-DISC", "e-501") not in pairs2       # different disciplines: Warn, not Block

# collections used: none / placeholder / hidden / empty
run_c = json.loads(json.dumps(run2))
for m in run_c["models"]:
    if m["key"] == "mech-b":
        m.update(has_collections=True, collections=["90% REVIEW", "OLD SET"])
for s in run_c["sheets"]:
    if s["uid"] == "b-vent": s["collection"] = "90% REVIEW"
    if s["uid"] == "b-ahu": s.update(collection="90% REVIEW", in_list=False)
    if s["uid"] == "b-cool": s.update(collection="90% REVIEW", placeholder=True)
got3 = SC.check(run_c, S, [run1])
p3 = set((f["rule"], f["uid"]) for f in got3["flags"])
assert ("COL-NONE", "b-san") in p3 and ("LIST-HIDDEN", "b-ahu") in p3 and ("PLACEHOLDER-IN-SET", "b-cool") in p3
assert ("COL-EMPTY", None) in p3 and ("COL-NONE", "a-dw") not in p3      # mech-a doesn't use collections
assert got3["na"] == []

# Appears In Sheet List off on a sheet with a revision: flagged, collections or not
run_h = json.loads(json.dumps(run2))
for s in run_h["sheets"]:
    if s["uid"] == "a-501": s["in_list"] = False
    if s["uid"] == "x-1": s["in_list"] = False          # no revisions: not flagged
ph = set((f["rule"], f["uid"]) for f in SC.check(run_h, S, [run1])["flags"])
assert ("LIST-HIDDEN-REV", "a-501") in ph and ("LIST-HIDDEN-REV", "x-1") not in ph

# number blocks
S2 = json.loads(json.dumps(S)); S2["roster"][1]["blocks"] = ["M42.8.01-M42.8.99", "M42.10.51-M42.10.59"]
p4 = set((f["rule"], f["uid"]) for f in SC.check(run2, S2, [run1])["flags"])
assert ("NUM-BLOCK", "b-vent") in p4
assert set(r[0] for r in SC.RULES) >= set(r for r, _ in E["run2"] + E["case2"])
assert set(SC.WORDS) == set(r[0] for r in SC.RULES)
print("SHEETCLASH PASSED (%d flags in run 2)" % len(got["flags"]))
