# -*- coding: utf-8 -*-
"""Rename Views logic: prefixes per collection, titles kept, reruns, unique names."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_viewnames as VN  # noqa: E402


def it(i, name, col, title=u""):
    return {u"id": i, u"name": name, u"collection": col, u"title": title, u"sheet": u"A%d" % i}


items = [it(1, u"LEVEL 2 - FLOOR PLAN", u"90% REVIEW - ZONE 5C"),
         it(2, u"SECTION A", u"90% REVIEW - ZONE 5C", title=u"BUILDING SECTION"),
         it(3, u"QT6C - ENLARGED PLAN", u"90% REVIEW - ZONE 6C"),       # already prefixed
         it(4, u"DETAIL 1", u"(no sheet collection)"),
         it(5, u"OLD - LEVEL 3 PLAN", u"90% REVIEW - ZONE 2D")]           # old prefix, rerun
pre = {u"90% REVIEW - ZONE 5C": u"QT5C", u"90% REVIEW - ZONE 6C": u"QT6C", u"90% REVIEW - ZONE 2D": u"QT2D"}
plan = dict((r[u"id"], r) for r in VN.plan(items, pre, {u"90% REVIEW - ZONE 2D": [u"OLD"]},
                                         other_names=[u"QT5C - LEVEL 2 - FLOOR PLAN"]))

# name taken by a view off the sheets: gets (2); current name goes to the empty title
assert plan[1][u"new"] == u"QT5C - LEVEL 2 - FLOOR PLAN (2)", plan[1]
assert plan[1][u"set_title"] == u"LEVEL 2 - FLOOR PLAN"
# title already filled in: never overwritten
assert plan[2][u"new"] == u"QT5C - SECTION A" and plan[2][u"set_title"] is None
# already prefixed: left alone
assert plan[3][u"status"] == u"already" and plan[3][u"new"] is None
# no prefix: left alone
assert plan[4][u"status"] == u"skip" and plan[4][u"new"] is None
# rerun with a new prefix: replaces, doesn't stack; an empty title gets the name exactly as it prints today
assert plan[5][u"new"] == u"QT2D - LEVEL 3 PLAN" and plan[5][u"set_title"] == u"OLD - LEVEL 3 PLAN"

# two views that would end up with the same name
p2 = VN.plan([it(1, u"PLAN", u"A"), it(2, u"PLAN", u"B")], {u"A": u"X", u"B": u"X"})
assert sorted(r[u"new"] for r in p2) == [u"X - PLAN", u"X - PLAN (2)"]
# a view staying put keeps its name; a renamed one can't take it
p3 = VN.plan([it(1, u"X - PLAN", u"A"), it(2, u"PLAN", u"A")], {u"A": u"X"})
assert p3[0][u"status"] == u"already" and p3[1][u"new"] == u"X - PLAN (2)"

# prefixes: characters Revit refuses are taken out, trailing dash dropped
assert VN.clean_prefix(u" QT{5}C - ") == (u"QT5C", u"{}")
assert VN.clean_prefix(u"") == (u"", u"")
assert VN.example(u"QT5C", u"PLAN") == u"QT5C - PLAN" and VN.example(u"", u"PLAN") == u"Left as it is"
# names that already carry the package, in other shapes, are left alone (no "PK - PK5.3 - ...")
p6 = VN.plan([it(1, u"PK5.3 - PLAN DETAIL 1", u"P53"), it(2, u"CD_PK3_DEMO_LOBBY", u"P2"), it(3, u"LEVEL 1", u"P53")],
             {u"P53": u"PK", u"P2": u"PK3"})
assert [r[u"status"] for r in p6] == [u"already", u"already", u"rename"], [r[u"status"] for r in p6]
assert VN.has_prefix(u"SPK5 X", u"PK5") is False and VN.has_prefix(u"cd_pk3_x", u"PK3") is True
assert VN.detect_prefix([u"PK5.3 - A", u"PK5.3 - B", u"PK5.3_C", u"LEVEL 1"]) == u"PK5.3"
assert VN.detect_prefix([u"LEVEL 1", u"LEVEL 2", u"PK5.3 - A"]) == u""
assert VN.tally([u"PK5.3 - A", u"B"], u"PK5.3") == (1, 1) and VN.tally([u"A"], u"") == (0, 0)
# the project's own form wins, per collection (after a mixed earlier run)
P2 = [u"CD_PK3_ENLARGED ELEVATION - DEMO EXT", u"CD_PK3_SHAFT INFILL AT CORE", u"CD_PK3_STAIR ENCLOSURE",
      u"PK3 - CD_PH1_DEMO_ELEVATION_NORTH_20", u"PK3 - CD_PH1_DEMO_ELEVATION_SOUTH_20", u"LEVEL 1 PLAN"]
P53 = [u"PK5.3 - PLAN DETAIL 1", u"PK5.3 - SECTION", u"PK5.3 - ELEV", u"LEVEL 2 PLAN"]
proj = VN.detect_style(P2 + P53)
styles = {u"P2": VN.pick_style(P2, proj), u"P53": VN.pick_style(P53, proj)}
assert styles[u"P2"][u"form"] == u"lead" and styles[u"P2"][u"lead"] == u"CD" and styles[u"P53"][u"form"] == u"dash"
assert VN.detect_prefix(P2) == u"PK3" and VN.detect_prefix(P53) == u"PK5.3"
items7 = [it(i, n, u"P2") for i, n in enumerate(P2)] + [it(10 + i, n, u"P53") for i, n in enumerate(P53)]
got = dict((r[u"name"], r[u"new"]) for r in VN.plan(items7, {u"P2": u"PK3", u"P53": u"PK5.3"}, style=styles))
assert got[u"CD_PK3_SHAFT INFILL AT CORE"] is None                                   # already right
assert got[u"PK3 - CD_PH1_DEMO_ELEVATION_NORTH_20"] == u"CD_PK3_DEMO_ELEVATION_NORTH_20"   # earlier mix repaired
assert got[u"LEVEL 1 PLAN"] == u"CD_PK3_LEVEL 1 PLAN"
assert got[u"PK5.3 - SECTION"] is None and got[u"LEVEL 2 PLAN"] == u"PK5.3 - LEVEL 2 PLAN"   # 4.2 keeps its own form
assert VN.tally(P2, u"PK3", styles[u"P2"]) == (3, 3)
# what is remembered: accents in a prefix or a collection, kept in plain letters and read back the same
import json  # noqa: E402
kept = {u"model": {u"\u00c9TAGE 2 \u2013 \u201cA\u201d": u"\u00c9T\u00c92", u"plain \\u00e9": u"a\"b"}}
text = VN.as_json(kept)
assert json.loads(text) == kept and max(text) < u"\x7f" and u"\\u00c9T\\u00c92".lower() in text.lower(), text
print("VIEWNAMES PASSED")
if sys.platform != "cli":                                    # the same in real IronPython, when .NET is there
    import subprocess
    sys.path.insert(0, os.path.join(HERE, "simulator"))
    import in_ironpython
    if in_ironpython.console() is None:
        print("IronPython skipped: no .NET here")
    else:
        done = subprocess.run(["dotnet", in_ironpython.console(), os.path.abspath(__file__)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, universal_newlines=True)
        print("IronPython: " + done.stdout.strip())
        assert done.returncode == 0
