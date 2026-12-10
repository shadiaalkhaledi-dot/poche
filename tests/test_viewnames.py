# -*- coding: utf-8 -*-
"""Rename Views logic: prefixes per collection, titles kept, reruns, unique names."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_viewnames as VN  # noqa: E402


def it(i, name, col, title=u""):
    return {u"id": i, u"name": name, u"collection": col, u"title": title, u"sheet": u"A%d" % i}


items = [it(1, u"LEVEL 2 - FLOOR PLAN", u"90% REVIEW - ZONE 9C"),
         it(2, u"SECTION A", u"90% REVIEW - ZONE 9C", title=u"BUILDING SECTION"),
         it(3, u"WT12C - ENLARGED PLAN", u"90% REVIEW - ZONE 12C"),       # already prefixed
         it(4, u"DETAIL 1", u"(no sheet collection)"),
         it(5, u"OLD - LEVEL 3 PLAN", u"90% REVIEW - ZONE 1D")]           # old prefix, rerun
pre = {u"90% REVIEW - ZONE 9C": u"WT9C", u"90% REVIEW - ZONE 12C": u"WT12C", u"90% REVIEW - ZONE 1D": u"WT1D"}
plan = dict((r[u"id"], r) for r in VN.plan(items, pre, {u"90% REVIEW - ZONE 1D": [u"OLD"]},
                                         other_names=[u"WT9C - LEVEL 2 - FLOOR PLAN"]))

# name taken by a view off the sheets: gets (2); current name goes to the empty title
assert plan[1][u"new"] == u"WT9C - LEVEL 2 - FLOOR PLAN (2)", plan[1]
assert plan[1][u"set_title"] == u"LEVEL 2 - FLOOR PLAN"
# title already filled in: never overwritten
assert plan[2][u"new"] == u"WT9C - SECTION A" and plan[2][u"set_title"] is None
# already prefixed: left alone
assert plan[3][u"status"] == u"already" and plan[3][u"new"] is None
# no prefix: left alone
assert plan[4][u"status"] == u"skip" and plan[4][u"new"] is None
# rerun with a new prefix: replaces, doesn't stack; an empty title gets the name exactly as it prints today
assert plan[5][u"new"] == u"WT1D - LEVEL 3 PLAN" and plan[5][u"set_title"] == u"OLD - LEVEL 3 PLAN"

# two views that would end up with the same name
p2 = VN.plan([it(1, u"PLAN", u"A"), it(2, u"PLAN", u"B")], {u"A": u"X", u"B": u"X"})
assert sorted(r[u"new"] for r in p2) == [u"X - PLAN", u"X - PLAN (2)"]
# a view staying put keeps its name; a renamed one can't take it
p3 = VN.plan([it(1, u"X - PLAN", u"A"), it(2, u"PLAN", u"A")], {u"A": u"X"})
assert p3[0][u"status"] == u"already" and p3[1][u"new"] == u"X - PLAN (2)"

# prefixes: characters Revit refuses are taken out, trailing dash dropped
assert VN.clean_prefix(u" WT{9}C - ") == (u"WT9C", u"{}")
assert VN.clean_prefix(u"") == (u"", u"")
assert VN.example(u"WT9C", u"PLAN") == u"WT9C - PLAN" and VN.example(u"", u"PLAN") == u"Left as it is"
# names that already carry the package, in other shapes, are left alone (no "TP - TP4.2 - ...")
p6 = VN.plan([it(1, u"TP4.2 - PLAN DETAIL 1", u"P42"), it(2, u"CD_TP2_DEMO_DEPARTURES", u"P2"), it(3, u"LEVEL 1", u"P42")],
             {u"P42": u"TP", u"P2": u"TP2"})
assert [r[u"status"] for r in p6] == [u"already", u"already", u"rename"], [r[u"status"] for r in p6]
assert VN.has_prefix(u"STP4 X", u"TP4") is False and VN.has_prefix(u"cd_tp2_x", u"TP2") is True
assert VN.detect_prefix([u"TP4.2 - A", u"TP4.2 - B", u"TP4.2_C", u"LEVEL 1"]) == u"TP4.2"
assert VN.detect_prefix([u"LEVEL 1", u"LEVEL 2", u"TP4.2 - A"]) == u""
assert VN.tally([u"TP4.2 - A", u"B"], u"TP4.2") == (1, 1) and VN.tally([u"A"], u"") == (0, 0)
# the project's own form wins, per collection (real names from a TP2 collection, after a mixed earlier run)
P2 = [u"CD_TP2_ENLARGED ELEVATION - DEMO EXT", u"CD_TP2_SHAFT INFILL AT CORE", u"CD_TP2_STAIR ENCLOSURE",
      u"TP2 - CD_PH2_DEMO_ELEVATION_NORTH_20", u"TP2 - CD_PH2_DEMO_ELEVATION_SOUTH_20", u"LEVEL 1 PLAN"]
P42 = [u"TP4.2 - PLAN DETAIL 1", u"TP4.2 - SECTION", u"TP4.2 - ELEV", u"LEVEL 2 PLAN"]
proj = VN.detect_style(P2 + P42)
styles = {u"P2": VN.pick_style(P2, proj), u"P42": VN.pick_style(P42, proj)}
assert styles[u"P2"][u"form"] == u"lead" and styles[u"P2"][u"lead"] == u"CD" and styles[u"P42"][u"form"] == u"dash"
assert VN.detect_prefix(P2) == u"TP2" and VN.detect_prefix(P42) == u"TP4.2"
items7 = [it(i, n, u"P2") for i, n in enumerate(P2)] + [it(10 + i, n, u"P42") for i, n in enumerate(P42)]
got = dict((r[u"name"], r[u"new"]) for r in VN.plan(items7, {u"P2": u"TP2", u"P42": u"TP4.2"}, style=styles))
assert got[u"CD_TP2_SHAFT INFILL AT CORE"] is None                                   # already right
assert got[u"TP2 - CD_PH2_DEMO_ELEVATION_NORTH_20"] == u"CD_TP2_DEMO_ELEVATION_NORTH_20"   # earlier mix repaired
assert got[u"LEVEL 1 PLAN"] == u"CD_TP2_LEVEL 1 PLAN"
assert got[u"TP4.2 - SECTION"] is None and got[u"LEVEL 2 PLAN"] == u"TP4.2 - LEVEL 2 PLAN"   # 4.2 keeps its own form
assert VN.tally(P2, u"TP2", styles[u"P2"]) == (3, 3)
print("VIEWNAMES PASSED")
