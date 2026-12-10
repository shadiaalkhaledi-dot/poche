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
print("VIEWNAMES PASSED")
