# -*- coding: utf-8 -*-
"""The Walls half of the library: the words, then the window and the button between two fake projects, with every name made up.
It borrows the fakes of test_types_bring.py, so that test runs first. Run: python tests/test_wall_library.py . The words run in
IronPython 2.7 too."""
from __future__ import print_function
import io, json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
import poche_wall_library as L

BOARD, STUD = u"Gypsum Board \u00e9", u"Steel Stud"


def wall(name, layers, mark=u"", rating=u"", function=u"Interior", **params):
    layers = [{"function": f, "material": m, "mm": float(mm), "core": f == u"Structure", "wraps": True, "variable": False} for f, m, mm in layers]
    params = dict((k.replace("_", u" "), v) for k, v in params.items())
    return {"group": u"Walls", "family": u"Basic Wall", "name": name, "type_mark": mark, "fire_rating": rating, "function": function, "layers": layers,
            "width": sum(x["mm"] for x in layers), "params": params, "texts": sorted(params), "wraps_at_openings": u"None", "wraps_at_ends": u"None"}


two = [(u"Finish1", BOARD, 16), (u"Structure", STUD, 92), (u"Finish2", BOARD, 16)]
rated = wall(u"X9eR1", two, u"P9eR1", u"60", XX_Wall_Assembly=u"16mm BOARD\r\nACOUSTIC INSULATION\r\n- EXTENDING FROM FLOOR TO UNDERSIDE OF DECK.", XX_Fire_Reference=u"ULC X1",
             XX_STC_Rating=u"41", XX_STC_Reference=u"Table 1", Assembly_Code=u"C1")
wrong = wall(u"X9zR2", two, u"P9", u"60", Note=u"ULC X2")
smoke = wall(u"X9eR0", two, u"P9", u"0", Notes=u"SMOKE SEPARATION", Other=u"ULC X3")
block = wall(u"Block 200", [(u"Structure", u"Concrete Block", 190)], XX_Wall_Assembly=u"200mm BLOCK")
shaft = wall(u"Shaft", [(u"Finish1", BOARD, 16), (u"Finish1", BOARD, 16), (u"Structure", u"Shaftwall c/w panel", 64)], u"S3")
bare = wall(u"Bare", [(u"Structure", None, 100)])
template = wall(u"W#_Brick", [(u"Finish1", u"Brick Veneer", 90), (u"Insulation", u"Air Space", 25), (u"Insulation", u"Rigid Insulation", 50), (u"Membrane", None, 0),
                              (u"Structure", u"Wood Stud", 140)], u"W#", function=u"Exterior")
finish = wall(u"FIN_Tile", [(u"Structure", u"Porcelain Tile", 6)], u"P9")

# ---- the words ----
assert L.layers(rated) == u"16 board + 92 stud + 16 board + insulation" and L.layers(shaft) == u"2 \u00d7 16 board + 64 stud"
assert L.layers(template) == u"90 brick + 25 air + 50 insulation + no material + 140 wood stud" and L.layers(bare) == u"100 no material"
assert L.what(rated) == u"Partition, 92 stud, board on both sides, 1 hour" and L.what(shaft) == u"Shaft wall, 64 stud, board on one side"
assert L.what(block) == u"Solid wall, 190 block" and L.what(bare) == u"Stand-in wall" and L.what(wall(u"Ply", [(u"Finish1", u"Plywood", 19)])) == u"Partition, 19 plywood"
assert L.rating(smoke) == u"smoke separation"
for said, hours in ((u"60", 1), (u"1 HR", 1), (u"45", .75), (u"90 min", 1.5), (u"2", 2), (u"0", 0), (u"", None), (u"see plan", None)):
    assert L.rated_hours({"fire_rating": said}) == hours, said
assert [L.hour_words(n) for n in (0, .75, 1, 1.5, 2)] == [u"smoke separation", u"45 min", u"1 hour", u"1.5 hours", u"2 hours"]
assert L.rating({"fire_rating": u"see plan"}) == u"see plan"
assert L.facts(rated) == [(u"Type", u"P9eR1", u""), (u"Assembly", u"16mm BOARD\nACOUSTIC INSULATION\n- EXTENDING FROM FLOOR TO UNDERSIDE OF DECK.", u""), (u"Fire rating (mins)", u"60", u"1 hour"),
                          (u"Fire rating (ref)", u"ULC X1", u""), (u"STC", u"41", u""), (u"STC reference", u"Table 1", u""), (u"Notes", u"\u2013", u"")], L.facts(rated)
assert [f[1] for f in L.facts(bare)] == [u"\u2013"] * 7 and L.facts(smoke)[-1][1] == u"SMOKE SEPARATION"
assert (u"XX Fire Reference", u"ULC X1") in L.rest(rated) and L.rest(dict(bare, params={u"B10": u"x", u"Category": u"Walls"}, empty=[u"B2", u"B10"])) == [(u"B2", u""), (u"B10", u"x")]
assert [L.group(t) for t in (rated, shaft, block, template, wall(u"P", two), bare)] == [L.ORDER[i] for i in (0, 1, 2, 6, 4, 5)]
marks = {u"P9": 2}
assert L.faults(wrong, marks) == [u"Name says 2 hours", u"P9 is used twice"] and L.faults(rated, marks) == [] and L.faults(smoke, {}) == []
assert L.faults(wall(u"n", two, u"P2"), {}) == [u"Stud 92, P2 is 42", u"Layers don\u2019t fit P2"] and L.faults(wall(u"n", two, u"P4e"), {}) == [] and L.faults(wall(u"X9R0", two, u"P4e", u"60", N=u"ULC X1"), {}) == [u"Name says smoke separation"]
soft = dict(XX_Wall_Assembly=u"ACOUSTIC INSULATION")
assert not L.wrong_layers(wall(u"n", two, u"P4fR1", **soft)) and L.wrong_layers(wall(u"n", two, u"P4f")) == u"P4f has insulation" and L.wrong_layers(wall(u"n", two, u"P4e", **soft)) == u"P4e has no insulation"
assert not L.wrong_layers(wall(u"n", two[1:], u"P4a")) and L.wrong_layers(wall(u"n", two, u"P4a")) == u"Layers don\u2019t fit P4a" and not L.wrong_layers(wall(u"n", two, u"P4l"))
assert not L.wrong_layers(wall(u"n", two[:1] + two + two[2:], u"P4jR2")) and not L.wrong_layers(wall(u"n", two, u"P9"))
assert L.faults(block, {}) == [u"Note says 200 mm"] and L.faults(template, {u"W#": 4}) == []
assert L.faults(wall(u"MT-## 1 Hour", two), {}) == [u"No fire rating filled in", u"Name isn\u2019t finished"]
assert L.faults(wall(u"X9zR1", two, rating=u"60"), {}) == [u"No ULC number"]
stone = [(u"Structure", u"Concrete Block", 240)]
assert L.faults(wall(u"X9R2", stone, rating=u"120"), {}) == [u"No fire reference"] and L.faults(wall(u"X9R2", stone, rating=u"120", Fire_Reference=u"Code, table 1"), {}) == []
assert L.faults(wall(u"Wall Tile", [(u"Structure", u"Rubber Base", 6)]), {}) == [u"Named tile, made of rubber"]

# ---- where they come from ----
assert [n for n in (u"FIN_Tile", u"FIN Tile", u"Finned", u"X_Existing Wall", u"Preexisting") if L.LEFT_OUT.match(n)] == [u"FIN_Tile", u"FIN Tile", u"X_Existing Wall"]
other = dict(block, fire_rating=u"120")
SHOW, L.SHOW = L.SHOW, None                          # every type first, the choice further down
rows, left = L.rows([rated, block, finish], [(u"Main", 7, [rated, other, wrong, finish, wall(u"X_Existing Concrete", two, u"P9")]), (u"Link", 8, [wrong, smoke])], [(u"Old", [smoke, shaft, finish])], u"Mine")
assert left == 2                                     # the finish and the existing one
assert [(r.name, r.state, r.of, r.source) for r in rows] == [(u"X9eR0", L.NEW, u"Link", 8), (u"X9zR2", L.NEW, u"Main", 7), (u"X9eR1", L.SAME, u"Mine", None),
                                                             (u"Shaft", L.KEPT, u"Old", None), (u"Block 200", L.DIFFERENT, u"Mine", None)], [(r.name, r.state) for r in rows]
assert [r.can_come for r in rows] == [True, True, False, False, False]
assert [L.state(r)[1] for r in rows] == [u"P9 is used twice", u"Name says 2 hours", u"In this project", u"Its project is closed", u"Note says 200 mm"]
assert L.here_words(rows[4])[2] == u"Main has another fire rating. This project\u2019s own stays." and u"Open Old" in L.here_words(rows[3])[2]
assert L.here_words(rows[0])[2] == u"From Link. Its 2 materials come along." and L.here_words(rows[2])[2] == u"The same as in Main."
some = lambda what, text=u"": [r.name for r in L.shown(rows, what, text)]
assert len(some(L.ALL)) == 5 and some(L.NEW) == [u"X9eR0", u"X9zR2", u"Shaft"] and some(L.HERE) == [u"X9eR1", u"Block 200"]
assert some(L.RATED) == [u"X9eR0", u"X9zR2", u"X9eR1"] and some(L.CHECK) == [u"X9eR0", u"X9zR2", u"Block 200"] and some(L.ALL, u"BLOCK 190") == [u"Block 200"]
assert L.top(rows, u"Mine") == u"5 wall types. 2 are already in this project." and L.top(rows[:1], None) == u"1 wall type."
assert not L.rows([], [(u"Main", None, [rated])], [])[0][0].can_come, "a project that can't be changed"
ask, words, detail = L.preview(rows[:2], set([STUD]))
assert ask == u"Bring 2 wall types into this project?" and words.startswith(u"1 new material comes along.") and u"New materials:\n" + BOARD in detail and u"X9zR2: Name says" in detail
assert L.after([(u"a", [])], [])[0] == u"1 wall is in" and u"look at 1 of them" in L.after([(u"a", []), (u"b", [u"lost"])], [BOARD])[1]

# ---- which ones belong ----
L.SHOW = SHOW
solid = lambda name, mark, rating=u"": wall(name, [(u"Structure", u"Concrete", 200)], mark, rating)
main = [wall(u"a", two, u"P4eR1"), wall(u"b", two, u"W3"), wall(u"c", two, u"S5R1"), wall(u"d", two, u"PT1"), wall(u"e", two, u"W#"), wall(u"f", two), wall(u"FIN_g", two, u"P1"),
        wall(u"h", [(u"Structure", u"Concrete Block", 190)], u"B7"), wall(u"m", [(u"Structure", u"Concrete Block", 240)], u"B4R2", u"120"), wall(u"n", two, u"B2"), solid(u"i", u"W1"), solid(u"j", u"W11", u"120"), solid(u"k", u""),
        wall(u"l", [(u"Structure", u"Concrete", 200), (u"Finish1", BOARD, 16)], u"W4")]
some, left = L.rows([], [(u"Main", 1, main)], [])
assert sorted(r.name for r in some) == [u"a", u"b", u"c", u"j", u"l", u"m"] and left == 8, [r.name for r in some]
some, left = L.rows([solid(u"z", u"W9", u"60")], [(u"Main", 1, main)], [(u"Old", main)])
assert sorted(r.name for r in some) == [u"a", u"b", u"c", u"l", u"m", u"z"] and left == 9 and not [r for r in some if r.checks and r.name == u"z" and u"used" in r.checks[0]]
some, left = L.rows([solid(u"z", u"W9")], [(u"Main", 1, main)], [])
assert u"j" in [r.name for r in some] and u"z" not in [r.name for r in some], "the rated one"
kinds = [u"S3", u"W10", u"P5f", u"P10", u"P5", u"W2", u"P5eR1", u"P2a", u"P5e", u"P2"]
some, _ = L.rows([wall(u"n" + m, two, m) for m in kinds] + [solid(u"j", u"W11", u"120"), wall(u"m", [(u"Structure", u"Concrete Block", 240)], u"B4")], [], [])
assert [r.mark for r in some] == [u"P2", u"P2a", u"P5", u"P5e", u"P5eR1", u"P5f", u"P10", u"S3", u"W2", u"W10", u"B4", u"W11"], [r.mark for r in some]
assert [r.group for r in some][::4] == [u"P2, 42 mm stud", u"P5, 152 mm stud", u"W walls"] and some[-1].group == u"Concrete wall" and some[-2].group == u"Block wall"
aged = [dict(main[0], used={"count": 1, "phases": {u"New": 1}}), dict(main[1], used={"count": 1, "phases": {u"Old": 1}}), main[2]]
some, left = L.rows([main[2]], [(u"Main", 1, L.of_phase(aged, u"New"))], [])
assert [(r.name, r.state) for r in some] == [(u"a", L.NEW), (u"c", L.SAME)] and left == 1, "an old one is not offered, but still compared"
assert len(L.rows([], [(u"Main", 1, L.of_phase(aged, u""))], [])[0]) == 3
at = lambda phase, *a: dict(wall(*a), used={"count": 1, "phases": {phase: 1}})
aged = [at(u"New", u"new", two, u"P4e"), at(u"Old", u"fits", two, u"P4eR1"), at(u"Old", u"look-alike", two, u"P2e"), at(u"Old", u"same mark", two, u"P4e"),
        at(u"Old", u"shaft", two, u"S4"), dict(wall(u"nowhere", two, u"P4f"), used={"count": 0, "phases": {}})]
aged = L.of_phase(aged, u"New")
assert [(r.name, r.can_come) for r in L.rows([], [(u"Main", 1, aged)], [])[0]] == [(u"new", True), (u"fits", True)], "an older partition that completes the set"
assert [(r.name, r.state) for r in L.rows([], [], [(u"Main", aged)])[0]] == [(u"new", L.KEPT), (u"fits", L.KEPT)]
assert [r.name for r in L.rows([wall(u"mine", two, u"P4eR1")], [(u"Main", 1, aged)], [])[0]] == [u"new", u"mine"]
named = lambda *a: [r.name for r in L.rows([wall(u"P0a_19", two, u"P4e")], [(u"Main", 1, [wall(u"P0a_16", two, u"P4e"), wall(u"b", two, u"P4f")] + list(a))], [])[0]]
assert named() == [u"P0a_19", u"b"], "a wall that only has another name in the other project is not offered again"
hat = L.Row(wall(u"hat", [(u"Structure", u"Hat Track", 22), (u"Finish1", u"Gypsum Board", 16)], u"P1a"), L.HERE, u"Main")
assert hat.group == u"P1, furring" and not L.wrong_stud(hat.t) and not L.wrong_layers(hat.t)
old = wall(u"old", two, u"P2")
assert [r.name for r in L.rows([], [(u"Main", 1, [old, wall(u"new", two, u"P4e")])], [])[0]] == [u"new"] and len(L.rows([old], [], [])[0]) == 1
L.SHOW = None

work = tempfile.mkdtemp()
def save(name, data):
    with io.open(os.path.join(work, name), "w", encoding="utf-8") as f:
        f.write(u"" + (data if data == u"no" else json.dumps(data, ensure_ascii=False)))
survey = lambda model, *types: {"format": u"poche-types", "model": model, "types": list(types) + [dict(bare, layers=[]), dict(bare, group=u"Floors")]}
save(u"Types Old \u00e9 2026-12-28 0900.json", survey(u"Old \u00e9", bare)); save(u"Types Old \u00e9 2026-12-29 225434.json", survey(u"Old \u00e9", shaft))
save(u"Types Mine 2026-12-29 225434.json", survey(u"Mine", shaft)); save(u"Types Bad 2026-12-29 225434.json", u"no")
save(u"Types brought into Old 2026-12-29 225434.json", {"format": u"poche-types-brought", "types": []})
assert [(m, [t["name"] for t in ts]) for m, ts in L.kept(work, [u"mine"])] == [(u"Old \u00e9", [u"Shaft"])] and L.kept(os.path.join(work, "none"), []) == []
assert not [t for t in L.kept(work, [u"mine"], {u"Old \u00e9": u"New"})[0][1] if not t["old"]]
asked = os.path.join(work, u"new", u"library phases.txt")
assert L.phases(asked) == {} and L.phases(asked, {u"A \u00e9": u"New", u"B": u""}) == L.phases(asked) == {u"A \u00e9": u"New", u"B": u""}
assert L.phases(asked, {u"B": u"Old"}) == {u"A \u00e9": u"New", u"B": u"Old"}
shutil.rmtree(work)

# ---- the drawing ----
for t in (rated, shaft, block, template, bare, wall(u"C", [(u"Structure", u"Concrete", 900)])):
    s = L.scale(t, 144, .4)
    shapes, bands = L.drawing(t, 10, 9, 100, s)
    assert abs(bands[-1][0] + bands[-1][1] - 10 - t["width"] * s) < .01 and t["width"] * s <= 144.01 and len(bands) == len(t["layers"])
    numbers = [float(n) for p in shapes for n in L.re.findall(r"-?\d+\.\d+", p[0])]
    assert min(numbers) >= 0 and max(numbers) <= 160, t["name"]

# ---- how a mark reads, and the places by build-up ----
import poche_wall_marks as M          # noqa: E402
layered = lambda a, size, b: [(u"Finish1", BOARD, 16)] * a + [(u"Structure", STUD, size)] + [(u"Finish2", BOARD, 16)] * b
row = lambda mark, layers, rating=u"", **k: L.Row(wall(u"n " + mark, layers, mark, rating, **k), L.NEW, u"Main", 1)
assert M.MANY == 11 and sorted(list(M.LETTERS.values()) + list(M.SOFT.values())) == [u"", u"a", u"b", u"c", u"d", u"e", u"f", u"g", u"h", u"j", u"k"]
assert M.place(row(u"P4", layered(0, 92, 0))) == (4, u"") and M.place(row(u"P4fR1", layered(1, 92, 1), **soft)) == (4, u"f") and M.place(row(u"P4", layered(0, 92, 0), **soft)) is None
assert M.place(row(u"P5h", layered(1, 152, 2), **soft)) == (5, u"h") and M.place(row(u"P5MR2", layered(2, 152, 2))) == (5, u"j"), "by its layers, not by its letter"
assert M.place(row(u"P2", layered(1, 92, 0))) == (4, u"a") and not M.place(row(u"P9", layered(1, 92, 0))) and not M.place(row(u"S3", layered(1, 64, 1)))
assert not M.place(row(u"P3l", [(u"Finish1", u"Plywood", 19)] + layered(1, 64, 0))) and not M.place(row(u"P3", [(u"Structure", u"Steel Stud", 64)] * 2)) and not M.place(row(u"P4", layered(0, 80, 0)))
some = [row(u"P4eR1", layered(1, 92, 1), u"60"), row(u"P4e", layered(1, 92, 1)), row(u"P4eR0", layered(1, 92, 1), u"0"), row(u"P3l", [(u"Finish1", u"Plywood", 19)] + layered(0, 64, 0)), row(u"P4b", layered(1, 92, 0), **soft)]
places, others = M.table(some)
assert places[4] == {u"e": [1, 2, 0], u"b": [4]} and others[3] == [3] and not places[3] and sorted(places) == [1, 2, 3, 4, 5, 6]
assert [M.way(r.t) for r in some[:3]] == [u"1 hour", u"No rating", u"Smoke"] and M.way({"name": u"n", "fire_rating": u"see plan"}) == u"see plan"
assert M.hours(wall(u"X9eR2", two)) == 2, "a rating that is only in the name still counts"
assert M.short(4, u"g") == u"2 boards, 92 stud, 1 board" and M.short(1, u"b") == u"1 board, 22 furring, insulation" and M.short(4, u"") == u"92 stud"
assert M.sentence(4, u"f", some[0].t) == u"92 mm stud, one board on each side, with insulation. Its fire rating is 1 hour."
assert M.sentence(1, u"a", some[1].t) == u"22 mm furring, one board on one side. It has no fire rating." and M.sentence(4, u"e", some[2].t).endswith(u"It is a smoke separation.")
assert M.key(u"P4fR1") == [(u"P", u"Partition"), (u"4", u"92 mm stud"), (u"f", u"One board on each side, insulation"), (u"R1", u"Fire rating of 1 hour")]
assert M.key(u"P5") == [(u"P", u"Partition"), (u"5", u"152 mm stud")] and M.key(u"P5MR0")[2:] == [(u"M", u"Not one of the usual letters"), (u"R0", u"Smoke separation")] and M.key(u"P9") == M.key(u"W1") == []
assert M.family(some, [1, 0], 4, u"e") == [(1, u"P4e", u"No rating", u"Not here yet"), (None, u"P4eR0", u"Smoke", u"None found"), (0, u"P4eR1", u"1 hour", u"Not here yet"),
                                           (None, u"P4eR2", u"2 hours", u"Needs a ULC design")], M.family(some, [1, 0], 4, u"e")

# ---- a wall that nobody has ----
import poche_wall_new as N            # noqa: E402
said = lambda a, size, b, more=u"", tail=u"": u"\r\n".join(([u"2 LAYERS 16mm X BOARD" if a == 2 else u"16mm X BOARD "] if a else []) + [u"%dmm X STUD AT 406mm " % size] + ([more] if more else []) + [u"16mm X BOARD"] * b + ([tail] if tail else []))
def own(name, mark, a, size, b, more=u"", tail=u"", rating=u"", **k):
    t = wall(name, layered(a, size, b), mark, rating, **dict({"XX_Wall_Assembly": said(a, size, b, more, tail)}, **k))
    t["params"].update({u"Type Name": name, u"Type Mark": mark})
    return dict(t, element=mark, empty=[u"XX Fire Reference"], texts=sorted(t["params"]))
mine = [own(u"In_P4a_16 X_92SS", u"P4a", 1, 92, 0, tail=u"UP TO THE DECK"), own(u"In_P4e_16 X_92SS_16 X", u"P4e", 1, 92, 1, XX_STC_Rating=u"38"),
        own(u"In_P4eR1_16 X_92SS_16 X", u"P4eR1", 1, 92, 1, rating=u"60"), own(u"In_P5b_16 X_152SS_Soft Insul", u"P5b", 1, 152, 0, u"X INSULATION"), own(u"In_P6_203SS", u"P6", 0, 203, 0)]
here = lambda types: L.rows(types, [], [], u"Mine")[0]
r, why = N.make(here(mine), 4, u"c")
assert why is None and r.name == u"In_P4c_2x16 X_92SS" and r.mark == u"P4c" and r.start.mark == u"P4a" and [x["mm"] for x in r.t["layers"]] == [16, 16, 92] and r.t["width"] == 124, (why, r and r.name)
assert L.note(r.t) == u"2 LAYERS 16mm X BOARD\n92mm X STUD AT 406mm\nUP TO THE DECK" and r.t["fire_rating"] == u"" and r.t["params"][u"Type Mark"] == u"P4c"
r, why = N.make(here(mine), 4, u"h")
assert r.name == u"In_P4h_2x16 X_92SS_16 X_Soft Insul" and r.start.mark == u"P4e" and L.note(r.t) == u"2 LAYERS 16mm X BOARD\n92mm X STUD AT 406mm\nX INSULATION\n16mm X BOARD"
assert r.empty == [u"XX Fire Reference", u"XX STC Rating"] and u"XX STC Rating" not in r.t["params"], r.empty
r, why = N.make(here(mine), 6, u"b")
assert r.name == u"In_P6b_16 X_203SS_Soft Insul" and [x["core"] for x in r.t["layers"]] == [False, True] and r.t["layers"][0]["material"] == BOARD
r, why = N.make(here(mine), 4, u"")
assert r.name == u"In_P4_92SS" and L.note(r.t) == u"92mm X STUD AT 406mm\nUP TO THE DECK"
for types, n, letter, words in ((mine, 2, u"a", u"no P2 wall"), (mine[2:3], 4, u"c", u"no P4 wall without a rating"), (mine[4:], 6, u"a", u"with a board"), (mine[:2], 4, u"f", u"names"),
                                (mine + [own(u"In_P4c_other", u"P4c", 1, 92, 0)], 4, u"c", u"another way"), ([dict(mine[0], name=u"Odd name")], 4, u"c", u"no P4 wall")):
    r, why = N.make(here(types), n, letter)
    assert r is None and words in why, (words, why)
coded = [dict(mine[0]), own(u"In_P4e_16 X_92SS_16 X", u"P4e", 1, 92, 1, XX_STC_Rating=u"38", XX_STC_Reference=u"Code"), mine[2], mine[3], mine[4]]
coded = [dict(t, empty=[u"XX Fire Reference"] + [k for k in (u"XX STC Rating", u"XX STC Reference") if k not in t["params"]]) for t in coded]
r, _ = N.make(here(coded), 4, u"h")
assert r.t["params"][u"XX STC Rating"] == u"52" and r.t["params"][u"XX STC Reference"] == u"NBC2023(AE) [S5b] TABLE 9.10.3.1.-A" and r.empty == [u"XX Fire Reference"] and len(r.write) == 3
assert u"STC:    52, from row S5b" in N.preview([r])[2] and u"Type X board on every layer, and insulation that fills the stud space (89 mm)." in N.preview([r])[2] and u"no STC" not in N.preview([r])[1]
r, _ = N.make(here(coded), 4, u"c")
assert r.sound is None and list(r.write) == [u"XX Wall Assembly"] and u"XX STC Rating" in r.empty and u"no STC" in N.preview([r])[1], "no row in the code, so nothing is filled in"
wide = [dict(t, params=dict(t["params"], **{u"XX Wall Assembly": t["params"][u"XX Wall Assembly"].replace(u"406", u"610")})) for t in coded]
assert N.make(here(wide), 4, u"g")[0].sound is None, "the rows are for studs at 400 mm"
assert N.make(L.rows([], [(u"Main", 1, mine)], [])[0], 4, u"c")[0] is None, "only from this project's own walls"
r, _ = N.make(here(mine), 4, u"g")
ask, words, detail = N.preview([r])
assert ask == u"Make P4g in this project?" and u"no fire rating and no STC" in words and u"In_P4g_2x16 X_92SS_16 X" in detail and u"Left empty" in detail and u"XX STC Rating" in detail
assert N.after([r], [(r.name, [])])[1].startswith(u"Poch\u00e9 read it again: it is as") and u"odd" in N.after([r], [(r.name, [u"odd"])])[2]
trio = [N.make(here(coded), *k)[0] for k in ((4, u"c"), (4, u"h"), (5, u"a"))]
ask, words, detail = N.preview(trio)
assert ask == u"Make these 3 walls in this project?" and u"None gets a fire rating" in words and u"P4h   In_P4h_2x16 X_92SS_16 X_Soft Insul\n   Layers: 16 %s" % BOARD in detail, detail
assert u"= 140 mm\n   With insulation, in the note\n   STC: 52, code row S5b" in detail and u"STC: left empty" in detail and u": 89 mm in a 92 stud." in detail and u"XX STC Rating" in detail
title, words, detail = N.after(trio, [(trio[0].name, []), (trio[1].name, [u"odd"]), (trio[2].name, [])])
assert title == u"3 walls are made" and u"the 1 marked" in words and u"LOOK   In_P4h" in detail and detail.count(u"\nOK   ") == 1, detail
print("WALL WORDS PASSED")
if sys.version_info[0] < 3:
    sys.exit()

# ---- the window, with stand-in controls ----
import test_types_bring as B          # noqa: E402   (runs its own tests first)
F = B.F
import types                          # noqa: E402
held_forms = sys.modules["pyrevit"].forms
for n in ("poche_dialogs", "poche_types_bring", "poche_types_revit", "poche_sheetcheck_revit", "poche_names"):
    sys.modules.pop(n, None)
fake = sys.modules["pyrevit"]
import test_dialogs as T              # noqa: E402
import poche_dialogs as D             # noqa: E402
import poche_family_library_window as W   # noqa: E402
import poche_wall_library_window as WW    # noqa: E402
W.brush = lambda colour: colour
T.El.ScrollToTop = lambda s: None
WW.parse = lambda xaml: (T.check_xaml(xaml), xaml)[1]
seen = lambda w, n: getattr(w, n).Visibility == T.Vis.Visible
odd = L.rows([], [(u"Main", 1, [dict(wall(u"{odd} & \"name\"", two, u"{X}", Note=u"{Binding} <b>\r\nline"), empty=[u"Sound"])])], [])[0]
many = rows + odd


def look_round(w):
    cells = lambda: [r.name for i, r in enumerate(many) if seen(w, "cell_%d" % i)]
    assert len(cells()) == 6 and w.all_b.Content == u"All 6" and w.message_tb.Text.startswith(u"6 wall types. 2 are")
    assert w.open == 0 and u"smoke separation" in w.side_g.Child and u'Text="Smoke"' in w.xaml and w.tile_0.Tag == u"on" and not w.bring_b.IsEnabled
    assert w.FindName("tick_2") is None and w.FindName("tick_3") is None and w.tab_families.Content == u"Families 55" and w.tab_walls.Content == u"Walls 6"
    T.click(w.check_b)
    assert cells() == [u"X9eR0", u"X9zR2", u"Block 200"] and not seen(w, "group_1")
    T.click(w.all_b)
    w.search_tb.Text = u"zzz"
    assert not cells() and seen(w, "none_tb") and w.none_tb.Text
    w.search_tb.Text = u""
    for i in range(6):
        T.click(getattr(w, "tile_%d" % i))
    assert u"{}{odd} &amp;" in w.side_g.Child and u"{}{Binding}" in w.side_g.Child and u'"empty"' in w.side_g.Child and u'"Sound"' in w.side_g.Child
    T.click(w.tile_4)
    assert u"190" in w.side_g.Child and u"Concrete Block" in w.side_g.Child and u"Here, but different" in w.side_g.Child
    T.click(w.tick_0); T.click(w.tick_1); T.click(w.tick_1)
    assert w.bring_b.Content == u"Bring in 1 wall" and w.tick_0.Tag == u"on" and w.tick_1.Tag == u""
    T.click(w.clear_b); T.click(w.bring_b); T.press(w, T.Key.Enter)
    assert not w.closed and w.bring_b.Content == u"Bring in walls"
    T.click(w.tick_1); T.click(w.tick_0); T.click(w.bring_b)


T.SCRIPT.append(look_round)
assert WW.show(many, u"Mine", 55, 3) == (WW.BRING, rows[:2]) and u"3 other wall types are left out" in T.SHOWN[-1].xaml
T.SCRIPT.append(lambda w: (None if w.ticked == set([1]) and w.open == 1 and w.tick_1.Tag == u"on" else 1 / 0, T.click(w.tab_families)))
assert WW.show(many, u"Mine", ticked=rows[1:2]) == (WW.FAMILIES, None)
T.SCRIPT.append(lambda w: (None if w.none_tb.Text and seen(w, "pick_tb") and not seen(w, "here_b") and u"open your project" in w.foot_tb.Text else 1 / 0, T.press(w, T.Key.Escape)))
assert WW.show([], None) == (None, None)
L.SHOW = SHOW
real_rows = L.rows([wall(u"m", layered(1, 92, 0), u"P4a")], [(u"Main", 1, [wall(u"n" + m, l, m, f, **k) for m, l, f, k in (
    (u"P4eR1", layered(1, 92, 1), u"60", dict(N=u"ULC W1")), (u"P4e", layered(1, 92, 1), u"", {}), (u"P5", layered(0, 152, 0), u"", {}), (u"P3l", [(u"Finish1", u"Plywood", 19)] + layered(0, 64, 0), u"", {}))])], [], u"Mine")[0]
L.SHOW = None
mark = lambda w: w.rows[w.one].mark if w.one is not None else None
at = dict((r.mark, i) for i, r in enumerate(real_rows))


def helped(w):
    assert not w.helping and seen(w, "every_g") and not seen(w, "choose_g") and w.every_b.Tag == u"on"
    T.click(w.tile_0); T.click(w.help_b)
    assert w.helping and seen(w, "choose_g") and not seen(w, "every_g") and not seen(w, "find_g") and not seen(w, "clear_b") and mark(w) != u"P3l", mark(w)
    T.click(w.stud_4)
    assert seen(w, "table_4") and not seen(w, "table_5") and mark(w) == u"P4a" and not w.bring_b.IsEnabled and w.stud_4.Content.endswith(u"2 of 11")
    assert u"In this project" in w.help_g.Child and u"One board on one side" in w.help_g.Child and u"P4aR2" in w.help_g.Child
    T.click(getattr(w, "way_%d" % at[u"P4eR1"]))
    assert mark(w) == u"P4eR1" and w.bring_b.IsEnabled and w.bring_b.Content == u"Bring in P4eR1" and w.place_4_e.BorderBrush == WW.ACCENT != w.place_4_a.BorderBrush
    T.click(w.rate_none)
    assert mark(w) == u"P4a" and w.place_4_e.Opacity == 1
    T.click(w.rate_one)
    assert mark(w) == u"P4eR1" and w.place_4_a.Opacity < 1 and w.rate_one.Tag == u"on"
    T.click(w.picture_4_a)
    assert mark(w) == u"P4a" and w.rate == WW.M.ANY, "a wall picked by hand goes before the filter"
    T.click(w.stud_6)
    assert mark(w) is None and seen(w, "nopick_tb") and not w.bring_b.IsEnabled and w.nopick_tb.Text
    T.click(w.bring_b); T.press(w, T.Key.Enter)
    assert not w.closed
    T.click(w.every_b)
    assert seen(w, "every_g") and w.bring_b.Content == u"Bring in walls"
    T.click(w.help_b); T.click(w.stud_4); T.click(w.picture_4_e); T.click(getattr(w, "way_%d" % at[u"P4eR1"])); T.click(w.bring_b)


T.SCRIPT.append(helped)
assert WW.show(real_rows, u"Mine") == (WW.ONE, [real_rows[at[u"P4eR1"]]])
assert u"None found" in T.SHOWN[-1].xaml and u"only in All walls: P3l" in T.SHOWN[-1].xaml and u"2 boards, 92 stud, 1 board" in T.SHOWN[-1].xaml
gaps = here(mine)


def gap(w):
    T.click(w.help_b); T.click(w.stud_4); T.click(w.gap_4_c)
    assert w.gap == (4, u"c") and w.bring_b.Content == u"Make P4c" and w.bring_b.IsEnabled and u"In_P4c_2x16 X_92SS" in w.help_g.Child and w.line_4_c.Stroke == WW.ACCENT
    assert not [i for i in w.at if getattr(w, "way_%d" % i).Tag == u"on"]
    T.click(w.picture_4_e)
    assert w.gap is None and w.bring_b.Content.startswith(u"Bring in") and w.line_4_c.Stroke != WW.ACCENT
    T.click(w.stud_2); T.click(w.gap_2_a)
    assert w.bring_b.Content == u"Make P2a" and not w.bring_b.IsEnabled and u"no P2 wall" in w.help_g.Child
    T.click(w.bring_b)
    assert not w.closed
    T.click(w.every_b)
    assert w.bring_b.Content == u"Bring in walls"
    T.click(w.help_b); T.click(w.stud_4); T.click(w.rate_one); T.click(w.gap_4_c); T.click(w.bring_b)


T.SCRIPT.append(gap)
answer, new = WW.show(gaps, u"Mine")
assert answer == WW.MAKE and new[0].name == u"In_P4c_2x16 X_92SS"
T.SCRIPT.append(lambda w: (None if w.gap == (4, u"c") and not w.bring_b.IsEnabled and u"read-only" in w.help_g.Child else 1 / 0, T.press(w, T.Key.Escape)))
assert WW.show(gaps, u"Mine", one=[(4, u"c")], changes=False) == (None, None)


def several(w):
    T.click(w.help_b); T.click(w.stud_4)
    assert not seen(w, "clear_b")
    T.click(w.many_4_c); T.click(w.many_4_g); T.click(w.stud_5); T.click(w.many_5_c); T.click(w.stud_2); T.click(w.many_2_a)
    assert sorted(w.marked) == [(4, u"c"), (4, u"g"), (5, u"c")] and w.many_2_a.Tag != u"on" and u"no P2 wall" in w.help_g.Child, "one that can't be made gets no tick"
    assert w.bring_b.Content == u"Make 3 walls" and w.bring_b.IsEnabled and w.foot_tb.Text.startswith(u"Ticked: P4c, P4g, P5c.") and seen(w, "clear_b")
    T.click(w.stud_4); T.click(w.picture_4_e)
    assert w.bring_b.Content == u"Make 3 walls" and w.many_4_c.Tag == u"on"
    T.click(w.every_b)
    assert w.bring_b.Content == u"Bring in walls" and not w.bring_b.IsEnabled and u"Ticked" not in w.foot_tb.Text
    T.click(w.help_b); T.click(w.many_4_g); T.click(w.many_5_c)
    assert w.bring_b.Content == u"Make P4c" and w.many_4_g.Tag == u""
    T.click(w.clear_b)
    assert not w.marked and not seen(w, "clear_b") and w.many_4_c.Tag == u""
    T.click(w.many_5_c); T.click(w.many_4_c); T.click(w.bring_b)


T.SCRIPT.append(several)
answer, new = WW.show(gaps, u"Mine")
assert answer == WW.MAKE and [r.mark for r in new] == [u"P4c", u"P5c"]
T.SCRIPT.append(lambda w: (None if sorted(w.marked) == [(4, u"c"), (5, u"c")] and w.gap == (4, u"c") and w.many_5_c.Tag == u"on" else 1 / 0, T.press(w, T.Key.Escape)))
assert WW.show(gaps, u"Mine", one=[(4, u"c"), (5, u"c")]) == (None, None), "after a preview that was left, the ticks are still there"
rated_only = here([mine[2]])
T.SCRIPT.append(lambda w: (T.click(w.help_b), T.click(w.gap_4_e), None if w.gap_4_e.Tag == u"on" and w.place_4_e.BorderBrush == WW.ACCENT else 1 / 0, T.press(w, T.Key.Escape)))
assert WW.show(rated_only, u"Mine") == (None, None)
T.SCRIPT.append(lambda w: (None if w.helping and mark(w) == u"P4eR1" and not w.ticked else 1 / 0, T.press(w, T.Key.Escape)))
assert WW.show(real_rows, u"Mine", one=real_rows[at[u"P4eR1"]]) == (None, None)
print("WALL WINDOW PASSED")

# ---- the button, from the families to the walls and into a fake project ----
class Group(object):
    def __init__(s, doc, name): s.doc, s.on, s.over = doc, False, False
    def Start(s): s.kept, s.on = dict(s.doc.all), True; s.doc.log.append("group")
    def Assimilate(s): s.over = True; s.doc.log.append("kept")
    def RollBack(s): s.doc.all, s.over = s.kept, True; s.doc.log.append("all undone")
    def HasStarted(s): return s.on
    def HasEnded(s): return s.over
F.DB.TransactionGroup = Group
F.DB.WallKind = F.Plain(Basic=F.WallType.Kind)
real = sys.modules["pyrevit"]
real.DB, real.script = F.DB, F.Plain(exit=lambda: 1 / 0)
real.revit = F.Plain(doc=None)
real.forms.pick_folder = lambda title=None: None
for n in ("System.Collections", "System.Collections.Generic"):
    sys.modules[n] = types.ModuleType(n)
sys.modules["System.Collections.Generic"].List = B.Lists()
sys.modules["System"].Environment = F.Plain(GetFolderPath=lambda x: os.path.join(F.work, "docs"), SpecialFolder=F.Plain(MyDocuments=5))
BUTTON = os.path.join(HERE, "..", "Poche.tab", "Families.panel", "Family Builder.pulldown", "Family Library.pushbutton", "script.py")
F.work = os.environ["POCHE_EXCHANGE"] = tempfile.mkdtemp()
SAID, ASKED = [], []
D.notice = lambda title, message, detail=None, **k: SAID.append((title, message, detail))
D.confirm = lambda title, message, detail=None, **k: ASKED.append((title, detail)) or YES[0]


def press(steps, others=True, **change):
    del SAID[:], ASKED[:]
    theirs, mine = B.made(u"\\\\s\\There.rvt", B.theirs), B.made(u"\\\\s\\Here.rvt", B.ours)
    mine.__dict__.update(change)
    mine.Application = F.Plain(VersionNumber="2025", Documents=[mine] + ([theirs] if others else []))
    mine.before = dict(mine.all)
    real.revit.doc = mine
    T.SCRIPT[:] = steps
    with io.open(BUTTON, encoding="utf-8") as f:
        exec(compile(f.read(), BUTTON, "exec"), {"__file__": BUTTON, "__name__": "__main__"})
    assert not T.SCRIPT, "a window was not shown"
    return mine


try:
    over = lambda w: T.click(w.tab_walls)
    shut = lambda w: T.click(w.close_b)
    def tick(w):
        assert sorted((r.name, r.state) for r in w.rows) == [(u"Changed", L.DIFFERENT), (u"Shared", L.SAME), (u"X9zR1 \u00e9", L.NEW)], [(r.name, r.state) for r in w.rows]
        assert u"2 other wall types are left out" in w.xaml
        T.click(getattr(w, "tick_%d" % [i for i, r in enumerate(w.rows) if r.can_come][0])); T.click(w.bring_b)
    back = lambda w: T.click(w.tab_families)
    YES = [False]
    doc = press([over, back, lambda w: (None if w.tab_walls.Content == u"Walls 3" else 1 / 0, shut(w))])
    assert doc.log == [] and doc.all == doc.before
    still = lambda w: (None if len(w.ticked) == 1 else 1 / 0, shut(w))
    doc = press([over, tick, still])
    assert doc.log == [] and ASKED[0][0] == u"Bring 1 wall type into this project?", "no to the preview changes nothing, and the tick stays"
    one = lambda w: w.done((WW.ONE, [r for r in w.rows if r.can_come]))
    again = lambda w: (None if not w.ticked else 1 / 0, shut(w))
    doc = press([over, one, again])
    assert doc.log == [] and ASKED[0][0] == u"Bring 1 wall type into this project?", "one picked in Help me choose goes the same way"
    YES = [True]
    doc = press([over, tick])
    assert doc.log == ["group", "start", "commit", "kept"] and SAID[0][0] == u"1 wall is in" and u"all the same" in SAID[0][1], SAID
    assert [e._name for k, e in doc.all.items() if k not in doc.before] == [u"X9zR1 \u00e9"] and all(doc.all[k] is e for k, e in doc.before.items())
    files = os.listdir(os.path.join(F.work, "types"))
    with io.open(os.path.join(F.work, "types", files[0]), encoding="utf-8") as f:
        got = json.loads(f.read())
    assert len(files) == 1 and files[0].startswith(u"Types brought into Here ") and got["types"] == [{"name": u"X9zR1 \u00e9", "wrong": []}] and got["from"] == u"There"
    for B.TROUBLE[0] in ("family", "error"):
        doc = press([over, tick])
        assert doc.log == ["group", "start", "undo", "all undone"] and doc.all == doc.before and SAID[0][0] == u"Nothing was changed", doc.log
    B.TROUBLE[0] = None
    closed = lambda w: (None if not [r for r in w.rows if r.can_come] else 1 / 0, shut(w))
    press([over, closed], IsReadOnly=True)
    press([over, closed], others=False)
    # ---- the walls of one phase, asked once ----
    B.PHASES.append(1)
    PICKED, REPLY = [], []
    D.pick = lambda options, title, **k: PICKED.append((title, options)) or REPLY.pop(0)
    names = lambda w: sorted(r.name for r in w.rows if r.can_come)
    REPLY[:] = [None]
    press([over, shut])                                # closing the question goes back to the families
    REPLY[:] = [u"Now \u00e9"]
    only = lambda w: (None if names(w) == [u"X9a"] and u"built in Now \u00e9" in w.xaml and w.phase_b else 1 / 0, shut(w))
    press([over, only])
    assert PICKED[-1][0] == u"New in which phase?" and [(o[0], o[3]) for o in PICKED[-1][1]] == [(u"Now \u00e9", u"2 wall types"), (u"Before", u"1 wall type"), (u"", u"also what is not placed")], PICKED[-1]
    press([over, only])
    assert len(PICKED) == 2, "asked once, then remembered"
    REPLY[:] = [None, u""]
    press([over, lambda w: T.click(w.phase_b), lambda w: (None if names(w) == [u"X9a"] else 1 / 0, T.click(w.phase_b)), lambda w: (None if names(w) == [u"X9a", u"X9zR1 \u00e9"] else 1 / 0, shut(w))])
    del B.PHASES[:]
    linked = B.made
    B.made = lambda path, fill: (lambda d: (setattr(d, "IsLinked", u"There" in path), d)[1])(linked(path, fill))
    press([over, closed])
    B.made = linked

    # ---- a wall that no project has ----
    def few():
        F.Material(50, u"Steel Stud"); F.Material(51, u"Gypsum Board")
        def one(i, name, mark, note, *layers):
            tm = B.writable(F.Param(u"Type Mark", mark))
            F.WallType(i, name, [F.Param(u"XX Wall Assembly", note), F.Param(u"XX STC Rating", u"38"), F.Param(u"XX Include", u"yes")], cs=F.Structure(*layers), built={"ALL_MODEL_TYPE_MARK": tm})
        one(60, u"In_P4e_16 X_92SS_16 X", u"P4e", u"16mm BOARD \r\n92mm STUD\r\n16mm BOARD", (u"Finish1", 51, 16), (u"Structure", 50, 92), (u"Finish1", 51, 16))
    def wraps(s, i, on): s.rows[i].LayerCapFlag = on
    B.Made.SetParticipatesInWrapping = wraps
    F.Param.Set = lambda p, v: (B.set_value(p, v), True)[1]
    ours_before, B.ours = B.ours, few
    made_before = B.made
    def remembered(path, fill):
        B.HERE = made_before(path, fill)
        return B.HERE
    B.made = remembered
    import poche_types_make as B_write
    gap_c = lambda w: (T.click(w.help_b), T.click(w.stud_4), T.click(w.gap_4_c), T.click(w.bring_b))
    YES = [False]
    doc = press([over, gap_c, lambda w: (None if w.gap == (4, u"c") else 1 / 0, shut(w))])
    assert doc.log == [] and doc.all == doc.before and ASKED[0][0] == u"Make P4c in this project?", "no to the preview changes nothing"
    YES = [True]
    doc = press([over, gap_c])
    assert doc.log == ["start", "commit"] and SAID[0][0] == u"P4c is made" and u"as in the preview" in SAID[0][1], (doc.log, SAID)
    new = [e for k, e in doc.all.items() if k not in doc.before]
    value = lambda name: [p.value for p in new[0].Parameters if p.Definition.Name == name][0]
    assert len(new) == 1 and new[0]._name == u"In_P4c_2x16 X_92SS" and [(x.MaterialId.v, round(x.Width / F.FT)) for x in new[0].cs.rows] == [(51, 16), (51, 16), (50, 92)]
    assert value(u"XX STC Rating") == u"" and value(u"XX Include") == u"yes" and value(u"XX Wall Assembly") == u"2 LAYERS 16mm BOARD\r\n92mm STUD" and new[0].built["ALL_MODEL_TYPE_MARK"].value == u"P4c"
    assert new[0].cs.shells == {"Exterior": 2, "Interior": 0} and doc.all[60].Parameters[1].value == u"38", "the wall it starts from stays as it was"
    two = lambda w: (T.click(w.help_b), T.click(w.stud_4), T.click(w.many_4_c), T.click(w.many_4_g), T.click(w.bring_b))
    doc = press([over, two])
    new = sorted(e._name for k, e in doc.all.items() if k not in doc.before)
    assert doc.log == ["start", "commit"] and new == [u"In_P4c_2x16 X_92SS", u"In_P4g_2x16 X_92SS_16 X"] and ASKED[0][0] == u"Make these 2 walls in this project?" and SAID[0][0] == u"2 walls are made" and u"all are as" in SAID[0][1], (doc.log, SAID)
    write, done = B_write.__dict__["_write"], []
    def second_fails(*a):
        done.append(1)
        if len(done) == 2:
            raise ValueError(u"no room")
        return write(*a)
    B_write._write = second_fails
    doc = press([over, two])
    B_write._write = write
    assert doc.log == ["start", "undo"] and doc.all == doc.before and SAID[0][0] == u"Nothing was changed" and SAID[0][2] == u"P4g: no room", "one that fails takes the others back"
    B.TROUBLE[0] = "make"
    doc = press([over, gap_c])
    assert doc.log == ["start", "undo"] and doc.all == doc.before and SAID[0][0] == u"Nothing was changed"
    B.TROUBLE[0] = None
    B.ours, B.made, F.Param.Set = ours_before, made_before, B.set_value

    import poche_wall_library_revit as WR
    keep, WR.checked = WR.checked, None
    doc = press([over, tick])
    assert doc.log[-1] == "kept" and SAID[0][0] == u"The walls are in, but not checked"
    WR.checked = keep
finally:
    shutil.rmtree(F.work)
print("WALL BUTTON PASSED")

sys.path.insert(0, os.path.join(HERE, "simulator"))
import subprocess                     # noqa: E402
import in_ironpython                  # noqa: E402
console = in_ironpython.console()
if console is None:
    print("NOT TRIED IN IRONPYTHON: .NET is not installed here")
else:
    done = subprocess.run(["dotnet", console, os.path.abspath(__file__)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    assert "WALL WORDS PASSED" in done.stdout, done.stdout[-3000:]
    print("THE SAME IN IRONPYTHON PASSED")
