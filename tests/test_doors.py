# -*- coding: utf-8 -*-
"""The Door Check rules, on invented doors."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import poche_doors as C

COLS = [u"Door material", u"Fire rating", u"Hardware set"]


def door(mark, rating=u"", wall=u"", hw=u"HW-01", mat=u"Hollow metal", walled=True, scheduled=True):
    door.n = getattr(door, "n", 0) + 1
    return {"id": door.n, "mark": mark, "level": u"Level 1", "room": u"", "type": u"Single", "rating": rating, "wall_rating": wall,
            "walled": walled, "scheduled": scheduled,
            "values": {u"Door material": mat, u"Fire rating": rating, u"Hardware set": hw}}


def told(doors, cols=(u"Door material", u"Hardware set")):
    found, notes = C.check(doors, list(cols), u"Fire rating")
    mark = dict((d["id"], d["mark"]) for d in doors)
    return [(mark[f["id"]], f["kind"], f["text"]) for f in found], notes


good = [door(u"%d" % i, u"45 min", u"1 h") for i in range(1, 6)]
assert told(good) == ([], [])

# marks
r, n = told(good + [door(u"5", u"45 min", u"1 h"), door(None, u"45 min", u"1 h"), door(u" ", u"45 min", u"1 h")])
assert [x[1] for x in r] == [C.NOMARK, C.NOMARK, C.TWICE, C.TWICE] and r[2][2] == u"Mark 5 is on 2 doors", r

# empty fields, and a rating that is told once only
assert told(good + [door(u"9", u"45 min", u"1 h", hw=None, mat=u"  ")])[0] == \
    [(u"9", C.EMPTY, u"Door material and Hardware set are empty")]
assert told(good + [door(u"9", u"", u"1 h", hw=u"")], COLS)[0] == \
    [(u"9", C.EMPTY, u"Hardware set is empty"), (u"9", C.RATE, u"Wall says 1 h, door has no fire rating")]
assert told(good + [door(u"9", u"", u"", walled=False)], COLS)[0] == [(u"9", C.EMPTY, u"Fire rating is empty")]

# ratings: a door and its wall may differ, but not be alone in it
assert told(good + [door(u"9", u"45 min", u"")])[0] == [(u"9", C.RATE, u"Door says 45 min, wall has no rating")]
assert told(good + [door(u"9", u"20 min", u"1H")])[0] == \
    [(u"9", C.ODD, u"Says 20 min. The 5 other doors in 1H walls say 45 min")]
assert told(good[:2] + [door(u"9", u"20 min", u"1 h")])[0] == []                    # two others are too few
assert told(good[:3] + [door(u"%d" % i, u"20 min", u"1 h") for i in (7, 8, 9)])[0] == []    # no usual one
assert told(good + [door(u"9", u"90 min", u"2 h")])[0] == []                        # another kind of wall
r, n = told([door(u"1", u"45 min"), door(u"2")])
assert r == [] and len(n) == 1                                                      # nobody filled the walls in

# the usual words for no rating
for w in (u"NR", u"N.R.", u"0 HR", u"0 min.", u"0", u"-", u"\u2013", u"N/A", u"None", u"Non-rated", u"UNRATED", u"Not Rated"):
    assert C.rated(w) == u"" and told(good + [door(u"9", u"", w)])[0] == [], w
for w in (u"20 min", u"1 h", u"0.75 h", u"10", u"45", u"C", u"FRR 1.5"):
    assert C.rated(w) == w, w
assert told(good + [door(u"9", u"NR", u"1 h")], COLS)[0] == [(u"9", C.RATE, u"Wall says 1 h, door says NR")]
assert told(good + [door(u"9", u"45 min", u"NR")])[0] == [(u"9", C.RATE, u"Door says 45 min, wall has no rating")]

# one thing written two ways
r, n = told(good + [door(u"9", u"45MIN", u"1 h")], COLS)
assert r == [(u"9", C.SPELT, u"Fire rating: written “45MIN”. Others are written “45 min”")], r
assert len(told([door(u"1", hw=u"HW-1"), door(u"2", hw=u"HW1")])[0]) == 2             # no usual one: both
assert C.same(u"1 1/2 h") != C.same(u"11/2 h") and C.same(u"HW-04") == C.same(u"hw 04") == C.same(u"HW04")
assert C.same(u"1-2") != C.same(u"12") and C.same(u"1.5") != C.same(u"15")

assert told(good + [door(u"9", u"45 min", u"1 h", scheduled=False)])[0] == [(u"9", C.OUT, u"Not in the schedule")]

r, n = told(good + [door(u"%d" % i, u"45 min", u"1 h", scheduled=False) for i in range(6, 12)])      # a filtered schedule
assert r == [] and n[0].startswith(u"6 of the 11 doors"), n

# order, counts, first ticks
r, n = told([door(u"10", hw=u""), door(u"9", hw=u""), door(u"A1", hw=u"")])
assert [x[0] for x in r] == [u"9", u"10", u"A1"]
two = door(None, hw=u"")
f = C.check([two], COLS)[0]
assert C.counts(f)[None] == 1 and C.counts(f)[C.EMPTY] == 1 and C.counts([]) == {None: 0}
assert C.first_ticks([door(u"1"), door(u"2"), door(u"3", u"45 min")], COLS) == [u"Door material", u"Hardware set"]
assert C.first_ticks([], COLS) == [] and C.check([], COLS) == ([], [])
print("DOORS PASSED")
